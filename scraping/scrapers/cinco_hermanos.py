"""
Scraper real para 5 Hermanos (Argentina) — modo descubrimiento.
https://5hermanos.com.ar/ — WordPress + WooCommerce, tema Porto (child "5-hermanos").

robots.txt: Crawl-delay 30s, sin reglas Disallow — el buscador estándar de
WooCommerce (?s=termino&post_type=product) SÍ está permitido acá, así que se
usa el mismo patrón de california_supermercados.py (USA_DESCUBRIMIENTO) en
vez del modo por catálogo completo vía sitemap.

Particularidad ya conocida de este patrón (igual que en California):
cuando la búsqueda tiene una sola coincidencia exacta, WooCommerce
redirige directo a la página del producto en vez de mostrar un listado.
Acá la señal para detectarlo es distinta a la de California (este tema
no usa la clase ".summary.entry-summary"): se busca el wrapper propio
del producto, <div id="product-<id>">, que SOLO aparece en la página de
un producto individual — la página de resultados de búsqueda (varias
coincidencias) no lo tiene en ningún lado. Es importante chequear esto
ANTES de buscar tarjetas de listado: la página de producto individual
también trae un carrusel de "Productos relacionados" con el mismo
selector de tarjeta ([class*='product-col']) que el listado de
búsqueda (verificado a mano: la página de
"arroz-petirrojo-largo-fino-5-0-x-1-kg" tiene 5 tarjetas con esa clase
que NO son el producto buscado) — mirar tarjetas primero daría falsos
positivos, mismo tipo de bug que California ya evita con su propia
señal.

Estructura de tarjeta (listado) y de resumen (producto individual), tema
Porto: nombre en ".titulo-card-producto a" (listado) / ".product_title"
(individual, dentro del wrapper "div#product-<id>"); precio en
".price .woocommerce-Price-amount" (cuidado: también existe un precio
"sin impuestos" en un elemento aparte con clase "precio_sin_impuestos",
que no hay que confundir con el precio real); disponibilidad y
categoría vía las clases del wrapper (product_cat-*, outofstock) — sin
necesidad de decodificar ningún <script type="text/template">: el HTML viene
servido plano, sin carga progresiva.

Foto: en el listado (tema Porto) está en ".porto-tb-featured-image img" — OJO, acá NO es
".wp-post-image" como en California (ese es otro tema); en la página individual sí aparece
".wp-post-image" dentro de ".woocommerce-product-gallery" (verificado en vivo, sin
contaminación de "productos relacionados": solo 2 ".wp-post-image" en toda la página).
"""

from __future__ import annotations

import re
from urllib.parse import quote

from .base import BaseScraper

BASE_URL = "https://5hermanos.com.ar"
_PATRON_PRODUCT_DIV_ID = re.compile(r"^product-\d+$")


class CincoHermanosScraper(BaseScraper):
    spider_name = "cinco_hermanos"
    url = f"{BASE_URL}/"
    USA_DESCUBRIMIENTO = True
    SOPORTA_ACTUALIZACION_PRECIOS = True
    idioma = "es"
    pausa_entre_pedidos_segundos = 30.0  # Crawl-delay del robots.txt

    def leer_precio_actual(self, url: str) -> dict | None:
        """La url_origen guardada YA es la página del producto — se puede pedir directo, sin buscar."""
        soup = self.obtener_soup(self.descargar_html(url))
        wrapper_producto = soup.find("div", id=_PATRON_PRODUCT_DIV_ID)
        if wrapper_producto is None:
            return None
        return self._item_desde_pagina_producto(soup, wrapper_producto, url)

    def buscar_termino(self, termino: str) -> list[dict]:
        url_busqueda = f"{BASE_URL}/?s={quote(termino)}&post_type=product"
        soup = self.obtener_soup(self.descargar_html(url_busqueda))

        wrapper_producto = soup.find("div", id=_PATRON_PRODUCT_DIV_ID)
        if wrapper_producto is not None:
            item = self._item_desde_pagina_producto(soup, wrapper_producto, url_busqueda)
            return [item] if item else []

        return self._items_desde_listado(soup.select("[class*='product-col']"), url_busqueda)

    def _items_desde_listado(self, tarjetas, url_busqueda) -> list[dict]:
        items = []
        for card in tarjetas:
            enlace = card.select_one(".titulo-card-producto a")
            if enlace is None:
                continue

            precio = self._precio_woocommerce(card)
            if precio is None:
                continue

            clases = card.get("class") or []
            imagen = card.select_one(".porto-tb-featured-image img")
            items.append({
                "nombre_producto": self.limpiar_texto(enlace.get_text()),
                "categoria_sitio": self._categoria_desde_clases(clases),
                "disponible": "outofstock" not in clases,
                "url_origen": enlace.get("href", url_busqueda),
                "imagen_url": imagen.get("src", "") if imagen else "",
                **precio,
            })
        return items

    def _item_desde_pagina_producto(self, soup, wrapper_producto, url_busqueda) -> dict | None:
        titulo = wrapper_producto.select_one(".product_title") or soup.select_one("h1.product_title")
        if titulo is None:
            return None

        precio = self._precio_woocommerce(wrapper_producto)
        if precio is None:
            return None

        clases = wrapper_producto.get("class") or []

        canonical = soup.select_one('link[rel="canonical"]')
        url_producto = canonical.get("href", url_busqueda) if canonical else url_busqueda

        galeria = soup.select_one(".woocommerce-product-gallery")
        imagen_url = self._imagen_woocommerce(galeria) if galeria else ""

        return {
            "nombre_producto": self.limpiar_texto(titulo.get_text()),
            "categoria_sitio": self._categoria_desde_clases(clases),
            "disponible": "outofstock" not in clases,
            "url_origen": url_producto,
            "imagen_url": imagen_url,
            **precio,
        }

    @staticmethod
    def _categoria_desde_clases(clases: list[str]) -> str:
        categorias = [c.replace("product_cat-", "") for c in clases if c.startswith("product_cat-")]
        return ", ".join(categorias)
