"""
Scraper real para Super Muffato (Foz do Iguaçu, Brasil) — modo "catálogo
completo" vía sitemap.
https://www.supermuffato.com.br/ — VTEX IO (render-server), la misma
plataforma que usan muchos supermercados grandes de Brasil.

robots.txt: sin Crawl-delay explícito (se usa el default de BaseScraper).
Bloquea rutas de checkout/cuenta/búsqueda legacy (`/Busca/`, `/Control/`,
varios `.aspx` de un sistema anterior a VTEX) pero permite páginas de
producto y sitemaps. El robots.txt declara
`Sitemap: https://delivery.supermuffato.com.br//sitemap.xml`, pero ese
subdominio no responde desde acá (timeout de conexión) — se usa en
cambio `https://www.supermuffato.com.br/sitemap.xml`, que sí funciona y
tiene el mismo contenido (un índice que apunta a
`sitemap/product-0.xml` .. `product-7.xml`, ~7.260 URLs de producto en
total).

Patrón de "sitemap + filtro por componente ANTES de pedir cada página"
(ver docs/decisiones_scraping.md para la justificación completa: evita
gastar pedidos en productos que nunca van a matchear ningún componente de
la canasta).

La página de producto trae los datos limpios y completos en un bloque
JSON-LD estándar
(`<script type="application/ld+json">`, schema.org/Product) — nombre,
marca, precio, moneda (BRL) y disponibilidad ya vienen separados por el
propio sitio, igual que en La Anónima. No hace falta parsear HTML suelto
ni decodificar ningún <script type="text/template">.

IMPORTANTE: hay que decodificar la respuesta comprimida (gzip/brotli) —
si se pide sin negociar compresión, `requests` ya lo hace solo via su
decodificación automática, no hace falta configuración extra (a
diferencia de las pruebas manuales con curl, que necesitaron
`--compressed` explícito).

Sales channel (`?sc=28`): VTEX usa este parámetro para fijar precio y
stock según sucursal/región — sin especificarlo, la respuesta puede
corresponder a un canal de venta por defecto que no es necesariamente
Foz do Iguaçu. Se agrega a cada pedido de página de producto.

Oferta: el JSON-LD (schema.org) solo trae el precio vigente, no uno "antes" —
pero la página también incrusta un bloque de estado interno de VTEX
(Apollo/GraphQL) con "...priceRange.listPrice" (precio de lista) Y
"...priceRange.sellingPrice" (precio vigente) por separado. Si difieren, es
una oferta real. Verificado en vivo con una muestra de 40 productos al azar:
7 tenían ambos precios distintos (ej: desodorante Rexona 250ml a R$20,80 con
lista R$26,80). Se lee con una regex apuntada a esas dos claves — no hace
falta parsear el blob completo (es un cache de Apollo con referencias
cruzadas, no un JSON limpio de un solo objeto).
"""

from __future__ import annotations

import json
import re

from .base import BaseScraper

BASE_URL = "https://www.supermuffato.com.br"
SITEMAP_INDEX_URL = f"{BASE_URL}/sitemap.xml"
SALES_CHANNEL = "28"  # Foz do Iguaçu

_PATRON_LOC = re.compile(r"<loc>([^<]+)</loc>")
_PATRON_JSON_LD = re.compile(
    r'<script type="application/ld\+json">(\{.*?"@type":"Product".*?\})</script>', re.DOTALL,
)
_PATRON_LIST_PRICE = re.compile(r'\.priceRange\.listPrice":\{"highPrice":[\d.]+,"lowPrice":([\d.]+)')
_PATRON_SELLING_PRICE = re.compile(r'\.priceRange\.sellingPrice":\{"highPrice":[\d.]+,"lowPrice":([\d.]+)')


class SuperMuffatoScraper(BaseScraper):
    spider_name = "super_muffato"
    url = f"{BASE_URL}/"
    USA_DESCUBRIMIENTO_CATALOGO = True
    SOPORTA_ACTUALIZACION_PRECIOS = True
    idioma = "pt"

    def leer_precio_actual(self, url: str) -> dict | None:
        """La url_origen guardada ya es la página del producto (el ?sc= se agrega solo)."""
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
            # las URLs de producto terminan en "/p" (convención VTEX, ej:
            # ".../coco-ralado-sococo-integral-100g-12449/p") -- el slug
            # real es el segmento anterior, no "p".
            partes = url_producto.rstrip("/").split("/")
            slug = partes[-2] if partes[-1] == "p" else partes[-1]
            texto_slug = slug.replace("-", " ")
            if not any(termino_coincide(texto_slug, termino) for termino in terminos):
                continue
            item = self._item_desde_producto(url_producto)
            if item is not None:
                items.append(item)
        return items

    def _urls_de_productos(self) -> list[str]:
        html_index = self.descargar_html(SITEMAP_INDEX_URL)
        urls_sitemaps = [
            enlace for enlace in _PATRON_LOC.findall(html_index)
            if "/sitemap/product-" in enlace
        ]

        urls_productos = []
        for url_sitemap in urls_sitemaps:
            html_sitemap = self.descargar_html(url_sitemap)
            urls_productos.extend(_PATRON_LOC.findall(html_sitemap))
        return urls_productos

    def _item_desde_producto(self, url_producto: str) -> dict | None:
        try:
            html = self.descargar_html(f"{url_producto}?sc={SALES_CHANNEL}")
        except Exception:
            return None

        match = _PATRON_JSON_LD.search(html)
        if match is None:
            return None
        try:
            data = json.loads(match.group(1))
        except ValueError:
            return None

        nombre = data.get("name")
        if not nombre:
            return None

        oferta = (data.get("offers") or {}).get("offers", [{}])[0]
        precio = oferta.get("price")
        if precio is None:
            return None

        marca = (data.get("brand") or {}).get("name")
        disponible = "InStock" in (oferta.get("availability") or "")

        return {
            "nombre_producto": self.limpiar_texto(nombre),
            "precio_texto": str(precio),
            "categoria_sitio": "",
            "disponible": disponible,
            "url_origen": data.get("@id", url_producto),
            "marca_texto": marca,
            "imagen_url": data.get("image", ""),
            **self._oferta_desde_html(html),
        }

    @staticmethod
    def _oferta_desde_html(html: str) -> dict:
        precio_lista = _PATRON_LIST_PRICE.search(html)
        precio_venta = _PATRON_SELLING_PRICE.search(html)
        if not precio_lista or not precio_venta or precio_lista.group(1) == precio_venta.group(1):
            return {"en_oferta": False, "precio_original_texto": ""}
        return {"en_oferta": True, "precio_original_texto": precio_lista.group(1)}
