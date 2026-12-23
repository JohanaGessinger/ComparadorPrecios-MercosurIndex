"""
Scraper real para California Supermercados (Posadas, Misiones) — modo descubrimiento.
https://www.californiasa.com.ar/ — WordPress + WooCommerce, HTML servido por
el servidor (no hace falta Selenium). robots.txt permite scrapear estas rutas.

En vez de matchear contra un ALIAS fijo, busca por cada componente (usando el
término en español cargado en TerminoBusqueda) y trae TODO lo que encuentra,
sin decidir validez todavía — eso lo hace la limpieza automática de BaseScraper
(scraping/limpieza.py), y lo que quede pendiente se revisa a mano en el admin.

Particularidad de este sitio: cuando la búsqueda tiene una sola coincidencia
exacta, WooCommerce redirige directo a la página del producto (no muestra un
listado) — por eso hay dos formas de leer un resultado, según a qué tipo de
página respondió la búsqueda.

ACTUALIZACIÓN (09/10/2026): el sitio cambió de plantilla — las clases estándar de
WooCommerce/WordPress que usaba este scraper (".summary.entry-summary", ".price",
".product_title", "li.product", ".woocommerce-loop-product__title",
".woocommerce-breadcrumb", ".wp-post-image") desaparecieron del HTML, reemplazadas por
un tema nuevo con todo prefijado "ktrsd-" (ej. ".ktrsd-summary-wrapper",
".ktrsd-product-price", ".ktrsd-product-card"). Se detectó porque el job de
"actualizar precios" del 09/10 falló los 174 productos de este comercio con "no se
pudo leer el precio" — verificado en vivo contra una URL real (HTTP 200, el producto
correcto en el <title>, pero ningún selector viejo matcheaba nada). Reescrito contra
las clases nuevas (ver _precio_california más abajo). El bloque <del>/<ins> de WooCommerce
para ofertas se mantiene igual, solo cambió el contenedor que lo envuelve.

LIMITACIÓN CONOCIDA: en el listado de búsqueda no se encontró una clase confiable para
"sin stock" (en la página de producto sí: ".stock" trae "in-stock"/"outofstock") — los
resultados de listado quedan con disponible=True fijo, igual que antes del rediseño no
se podía confirmar en el listado tampoco.
"""

from __future__ import annotations

from urllib.parse import quote

from .base import BaseScraper

BASE_URL = "https://www.californiasa.com.ar"


class CaliforniaSupermercadosScraper(BaseScraper):
    spider_name = "california_supermercados"
    url = f"{BASE_URL}/"
    USA_DESCUBRIMIENTO = True
    SOPORTA_ACTUALIZACION_PRECIOS = True
    idioma = "es"

    def leer_precio_actual(self, url: str) -> dict | None:
        soup = self.obtener_soup(self.descargar_html(url))
        return self._item_desde_pagina_producto(soup, url)

    def buscar_termino(self, termino: str) -> list[dict]:
        url_busqueda = f"{BASE_URL}/?s={quote(termino)}&post_type=product"
        soup = self.obtener_soup(self.descargar_html(url_busqueda))

        if soup.select_one(".ktrsd-summary-wrapper"):
            item = self._item_desde_pagina_producto(soup, url_busqueda)
            return [item] if item else []

        return self._items_desde_listado(soup.select("article.ktrsd-product-card"), url_busqueda)

    def _items_desde_listado(self, tarjetas, url_busqueda) -> list[dict]:
        items = []
        for card in tarjetas:
            enlace = card.select_one(".ktrsd-card-title a")
            if enlace is None:
                continue

            precio = self._precio_california(card)
            if precio is None:
                continue

            categoria_tag = card.select_one(".ktrsd-card-categories a")
            imagen_tag = card.select_one(".ktrsd-card-img")
            imagen_url = (imagen_tag.get("data-src") or imagen_tag.get("src") or "") if imagen_tag else ""

            items.append({
                "nombre_producto": self.limpiar_texto(enlace.get_text()),
                "categoria_sitio": self.limpiar_texto(categoria_tag.get_text()) if categoria_tag else "",
                "disponible": True,  # ver "LIMITACIÓN CONOCIDA" en el docstring del módulo
                "url_origen": enlace.get("href", url_busqueda),
                "imagen_url": imagen_url,
                **precio,
            })
        return items

    def _item_desde_pagina_producto(self, soup, url_busqueda) -> dict | None:
        """
        Cuando la búsqueda tuvo una sola coincidencia exacta y el sitio redirigió
        directo a la página del producto. Hay que acotar la lectura al bloque
        .ktrsd-summary-wrapper: esa página también muestra precios de
        "productos relacionados" que no son el que buscamos.
        """
        resumen = soup.select_one(".ktrsd-summary-wrapper")
        if resumen is None:
            return None

        titulo = resumen.select_one(".ktrsd-summary-title")
        if titulo is None:
            return None

        precio = self._precio_california(resumen)
        if precio is None:
            return None

        stock_tag = resumen.select_one(".stock")
        clases_stock = stock_tag.get("class") if stock_tag else []
        disponible = "outofstock" not in clases_stock

        canonical = soup.select_one('link[rel="canonical"]')
        url_producto = canonical.get("href", url_busqueda) if canonical else url_busqueda

        breadcrumb = soup.select_one(".ktrsd-breadcrumbs")
        categoria_sitio = self.limpiar_texto(breadcrumb.get_text()) if breadcrumb else ""

        # ".woocommerce-product-gallery" ya NO envuelve ningún elemento real (queda solo
        # como regla de CSS sin uso, verificado en vivo) — la imagen ahora es
        # ".ktrsd-gallery-main-img", con "src" directo (no hace falta mirar data-src acá).
        imagen_tag = soup.select_one(".ktrsd-gallery-main-img")
        imagen_url = imagen_tag.get("src", "") if imagen_tag else ""

        return {
            "nombre_producto": self.limpiar_texto(titulo.get_text()),
            "categoria_sitio": categoria_sitio,
            "disponible": disponible,
            "url_origen": url_producto,
            "imagen_url": imagen_url,
            **precio,
        }

    @staticmethod
    def _precio_california(contenedor) -> dict | None:
        """
        Como BaseScraper._precio_woocommerce, pero el contenedor del precio cambió de
        ".price" a ".ktrsd-product-price" (ver ACTUALIZACIÓN en el docstring del módulo).
        El patrón <ins>/<del> de WooCommerce para ofertas sigue igual adentro, verificado
        en vivo contra un producto con "OFERTA" real.
        """
        precio_oferta = contenedor.select_one(".ktrsd-product-price ins .woocommerce-Price-amount")
        if precio_oferta is not None:
            precio_original = contenedor.select_one(".ktrsd-product-price del .woocommerce-Price-amount")
            return {
                "precio_texto": BaseScraper.limpiar_texto(precio_oferta.get_text()),
                "en_oferta": True,
                "precio_original_texto": BaseScraper.limpiar_texto(precio_original.get_text()) if precio_original else "",
            }
        precio_normal = contenedor.select_one(".ktrsd-product-price .woocommerce-Price-amount")
        if precio_normal is None:
            return None
        return {"precio_texto": BaseScraper.limpiar_texto(precio_normal.get_text()), "en_oferta": False, "precio_original_texto": ""}
