"""
Scraper real para La Anónima (Posadas, Misiones) — modo "catálogo completo" vía sitemap.
https://www.laanonima.com.ar/

Particularidades de este sitio, ya charladas con el usuario:

1) Ética/User-Agent: el CDN (CloudFront) devuelve 403 a cualquier User-Agent que
   no "parezca" un navegador, incluso antes de llegar a robots.txt. El robots.txt
   real (visible con un User-Agent de navegador) SÍ permite lo que hacemos acá
   (páginas de producto puntuales, vía sitemap) y prohíbe explícitamente /buscar,
   que por eso no usamos. Se decidió, a propósito, pisar `user_agent` con uno
   genérico de navegador para este scraper puntual — ver `BaseScraper.user_agent`.

2) Cada página de producto trae los datos en JSON-LD (schema.org/Product):
   nombre, marca, precio, moneda, disponibilidad y foto ya vienen separados por
   el propio sitio — no hace falta parsear HTML suelto como en California.

3) Oferta: "offers.priceSpecification" (priceType "ListPrice") viene SIEMPRE en el JSON-LD,
   tenga o no descuento el producto — solo es una oferta real cuando su precio difiere del
   de "offers.price" (verificado en vivo: de 3 productos de prueba, 2 traían el mismo valor
   en ambos y solo 1 difería de verdad). Mismo cuidado que con "special" en Ítalo.

4) Catálogo completo vía sitemap (patrón "sitemap + filtro por componente ANTES de pedir
   cada página", ver docs/decisiones_scraping.md): robots.txt prohíbe /buscar, así que no se
   puede usar el patrón de California (buscar por término). En cambio se baja
   sitemap-productos.xml completo (18.917 URLs, un solo archivo plano, sin índice de
   sub-sitemaps — verificado en vivo) y se filtran las URLs cuyo slug matchea algún término
   de componente, antes de visitar cada una (evita gastar ~16.500 pedidos de más). Con 7
   palabras clave de prueba ya daban 903 matches; se estima según la medición original
   ~2.400 productos reales de la canasta en todo el sitio.

   Antes de esta versión, el scraper solo cubría 3 productos fijos (modo directo, con
   ALIAS/PRODUCTOS_URLS) porque no se había migrado a descubrimiento todavía. Migrado ahora,
   igual que Super Muffato (misma plataforma de patrón: sitemap + JSON-LD).
"""

from __future__ import annotations

import json
import re

from .base import BaseScraper

BASE_URL = "https://www.laanonima.com.ar"
SITEMAP_URL = f"{BASE_URL}/sitemap-productos.xml"

_PATRON_LOC = re.compile(r"<loc>([^<]+)</loc>")


class LaAnonimaScraper(BaseScraper):
    spider_name = "la_anonima"
    url = f"{BASE_URL}/"
    USA_DESCUBRIMIENTO_CATALOGO = True
    SOPORTA_ACTUALIZACION_PRECIOS = True
    idioma = "es"
    user_agent = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/128.0 Safari/537.36"
    )

    def leer_precio_actual(self, url: str) -> dict | None:
        """La url_origen guardada ya es la página del producto — se puede pedir directo."""
        return self._item_desde_producto(url)

    def obtener_items_catalogo(self) -> list[dict]:
        from catalogo.models import ComponenteCanasta
        from scraping.limpieza import termino_coincide

        componentes = ComponenteCanasta.objects.all().prefetch_related("terminos_busqueda")
        terminos = sorted({
            termino_busqueda.termino
            for componente in componentes
            for termino_busqueda in componente.terminos_busqueda.all()
            if termino_busqueda.idioma == self.idioma
        })

        items = []
        for url_producto in self._urls_de_productos():
            # ".../<slug-descriptivo>/art_<sku>/" — el slug siempre es el
            # anteúltimo segmento, el sku (art_NNNNNNN) el último.
            partes = url_producto.rstrip("/").split("/")
            if len(partes) < 2:
                continue
            texto_slug = partes[-2].replace("-", " ")
            if not any(termino_coincide(texto_slug, termino) for termino in terminos):
                continue
            item = self._item_desde_producto(url_producto)
            if item is not None:
                items.append(item)
        return items

    def _urls_de_productos(self) -> list[str]:
        html_sitemap = self.descargar_html(SITEMAP_URL)
        return _PATRON_LOC.findall(html_sitemap)

    def _item_desde_producto(self, url_producto: str) -> dict | None:
        try:
            html = self.descargar_html(url_producto)
        except Exception:
            return None

        soup = self.obtener_soup(html)
        script = soup.find("script", {"type": "application/ld+json"})
        if script is None or not script.string:
            return None
        try:
            data = json.loads(script.string)
        except ValueError:
            return None

        nombre = data.get("name")
        if not nombre:
            return None

        oferta = data.get("offers") or {}
        precio_vigente = oferta.get("price")
        if precio_vigente is None:
            return None
        precio_lista = (oferta.get("priceSpecification") or {}).get("price")
        en_oferta = precio_lista is not None and precio_lista != precio_vigente

        marca = (data.get("brand") or {}).get("name")

        return {
            "nombre_producto": self.limpiar_texto(nombre),
            "precio_texto": str(precio_vigente),
            "en_oferta": en_oferta,
            "precio_original_texto": str(precio_lista) if en_oferta else "",
            "categoria_sitio": "",
            "disponible": "InStock" in (oferta.get("availability") or ""),
            "url_origen": oferta.get("url", url_producto),
            "imagen_url": data.get("image", ""),
            "marca_texto": marca,
        }
