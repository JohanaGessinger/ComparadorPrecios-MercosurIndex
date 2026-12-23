"""
Scraper real para Superseis (Encarnación, Paraguay) — modo descubrimiento.
https://www.superseis.com.py/ — OpenCart (rutas "index.php?route=...",
carpetas "catalog/view/..." típicas de esta plataforma).

No tiene robots.txt (404 en /robots.txt) — no hay reglas explícitas que
seguir, se usa la pausa por defecto de BaseScraper entre pedidos.

Búsqueda: la ruta estándar de OpenCart `index.php?route=product/search&
search=<termino>` funciona directo (permitida, sin redirección a un
producto único aunque el término sea exacto — a diferencia de California/
5 Hermanos, acá SIEMPRE devuelve una página de listado, así que no hace
falta detectar el caso de "una sola coincidencia").

Cada tarjeta (`.product-thumb`) trae el precio ya en un atributo
`data-product-price`, pero se lee del DOM visible (`.price-new` si hay
descuento, si no `.price-normal`) para evitar depender de un atributo que
podría no actualizarse en todas las tarjetas. Cuando hay descuento, el
precio de lista tachado está en `.price-old`, al lado de `.price-new`
(verificado en vivo).

Precio en guaraníes (₲, moneda PYG del país Paraguay — ver
`Comercio.pais.moneda`, usado por `scraping/promocion.py`). El guaraní no
tiene subdivisión decimal en la práctica: precios como "₲ 4.200" usan el
punto como separador de miles, no decimal — motivó un fix en
`BaseScraper.normalizar_precio` (antes interpretaba "4.200" como 4,2) y
en `scraping/limpieza.py` para reconocer "kilo"/"kilos" como sinónimo de
"kg" (acá los nombres dicen "Arroz a granel por kilo", no "kg").

Modo "actualizar precios" (leer_precio_actual): la página individual de cada producto
(url_origen) trae un <script type="application/ld+json"> con @type "Product" — mucho más
robusto que repetir los selectores de la tarjeta de listado (que además se repiten, sin
relación con el producto, en el carrusel de "productos relacionados" de esa misma página).
Si hay oferta, "offers.priceSpecification.price" es el precio de lista tachado (verificado
en vivo: producto en oferta trae ambos; uno sin oferta no trae priceSpecification). Ese
mismo JSON-LD trae "image" directo. En el listado, la foto está en ".image img" de la
tarjeta (".product-thumb"), sin carga diferida (src ya es la URL real).
"""

from __future__ import annotations

import json
from urllib.parse import quote

from .base import BaseScraper

BASE_URL = "https://www.superseis.com.py"


class SuperseisScraper(BaseScraper):
    spider_name = "superseis"
    url = f"{BASE_URL}/"
    USA_DESCUBRIMIENTO = True
    SOPORTA_ACTUALIZACION_PRECIOS = True
    idioma = "es"

    def leer_precio_actual(self, url: str) -> dict | None:
        soup = self.obtener_soup(self.descargar_html(url))
        for bloque in soup.select('script[type="application/ld+json"]'):
            try:
                data = json.loads(bloque.string or "")
            except (TypeError, ValueError):
                continue
            if data.get("@type") != "Product":
                continue
            oferta = data.get("offers") or {}
            precio_original = (oferta.get("priceSpecification") or {}).get("price")
            return {
                "precio_texto": str(oferta.get("price", "")),
                "en_oferta": bool(precio_original),
                "precio_original_texto": str(precio_original) if precio_original else "",
                "disponible": "InStock" in (oferta.get("availability") or ""),
                "imagen_url": data.get("image", ""),
            }
        return None

    def buscar_termino(self, termino: str) -> list[dict]:
        url_busqueda = f"{BASE_URL}/index.php?route=product/search&search={quote(termino)}"
        soup = self.obtener_soup(self.descargar_html(url_busqueda))

        items = []
        for card in soup.select(".product-thumb"):
            enlace = card.select_one("h4 a")
            if enlace is None:
                continue

            precio_oferta = card.select_one(".price-new")
            if precio_oferta is not None:
                precio_original = card.select_one(".price-old")
                precio = {
                    "precio_texto": self.limpiar_texto(precio_oferta.get_text()),
                    "en_oferta": True,
                    "precio_original_texto": self.limpiar_texto(precio_original.get_text()) if precio_original else "",
                }
            else:
                precio_normal = card.select_one(".price-normal")
                if precio_normal is None:
                    continue
                precio = {"precio_texto": self.limpiar_texto(precio_normal.get_text()), "en_oferta": False, "precio_original_texto": ""}

            imagen = card.select_one(".image img")
            items.append({
                "nombre_producto": self.limpiar_texto(enlace.get_text()),
                "categoria_sitio": "",
                "disponible": True,
                "url_origen": enlace.get("href", url_busqueda),
                "imagen_url": imagen.get("src", "") if imagen else "",
                **precio,
            })
        return items
