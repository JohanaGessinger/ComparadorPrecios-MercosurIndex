"""
Scraper real para Supermercados Stock (Ciudad del Este, Paraguay) — modo
descubrimiento por término. https://www.stock.com.py/ — ASP.NET (nopCommerce
clásico, rutas ".aspx"), HTML servido por el servidor, sin JavaScript de por
medio para el listado.

robots.txt: solo prohíbe carrito, checkout, cuenta y pasarelas de pago; el
buscador (`search.aspx`) está permitido y no hay Crawl-delay, así que se usa
la pausa por defecto de BaseScraper.

Búsqueda: `search.aspx?searchterms=<termino>&pageindex=<n>` (la primera
página no lleva `pageindex`). Devuelve 21 tarjetas por página y un paginador
con enlaces numerados y "Siguiente"; se pagina hasta que no haya "Siguiente".

Cada tarjeta (`.product-item`) trae nombre (`.product-title-link`), precio
en guaraníes (`.price-label`, ej. " 2.850": el punto es separador de miles,
ver `BaseScraper.normalizar_precio`), enlace de producto y, a veces, una
marca (`.product-brand`) que NO se usa: viene vacía o mal escrita en mayúsculas
para muchos productos, y crear marcas desde ahí ensuciaría el catálogo que se
revisa a mano. La marca se detecta del nombre como en el resto de los comercios.

Productos por peso: la tarjeta muestra la unidad de venta (`.unidad-medida`).
Si es "Kg." y el nombre no trae cantidad ("ARROZ A GRANEL ARROCIN"), se le
agrega " X 1 KG" para que el precio quede expresado por kilo.

Conexión: ver `_AdaptadorTlsViejo` — el servidor usa una configuración TLS
antigua que Python/OpenSSL 3 no acepta por defecto.

Modo "actualizar precios" (leer_precio_actual): la página individual del producto usa una
marca distinta a la de la tarjeta de listado — el precio está en
`div.price[itemprop="price"] .productPrice` (sin `.price-label`, esa clase solo aparece en
las tarjetas y en el carrusel de "también compraron" de esta misma página) y el botón de
stock es `.productvariantaddtocartbutton` (no `.productlistaddtocartbutton`). No se encontró
ningún indicador de oferta/precio anterior en esta página (revisado en vivo, sin sección de
ofertas visible en el sitio) — queda sin marcar, igual que Superseis y MultiExpress.

Foto: en el listado está en ".picture img" (dentro de ".product-item"); en la página
individual, en ".ubislider-inner img" — ojo que ".picture" en la página individual pertenece
al carrusel de "también compraron", no al producto (verificado en vivo).
"""

from __future__ import annotations

from urllib.parse import quote

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.ssl_ import create_urllib3_context

from scraping.limpieza import extraer_cantidad_y_unidad

from .base import BaseScraper

BASE_URL = "https://www.stock.com.py"
MAX_PAGINAS = 30


class _AdaptadorTlsViejo(HTTPAdapter):
    """
    El servidor de Stock solo acepta TLS 1.2 con intercambio de claves RSA
    (AES256-GCM-SHA384, sin secreto hacia adelante). OpenSSL 3.x lo rechaza con
    su nivel de seguridad por defecto (el cierre de conexión aparece como
    "UNEXPECTED_EOF_WHILE_READING"), así que para este único sitio se baja el
    nivel de cifrados. El certificado se sigue verificando; los datos que se
    leen son precios públicos.
    """

    def init_poolmanager(self, *args, **kwargs):
        kwargs["ssl_context"] = create_urllib3_context(ciphers="DEFAULT:@SECLEVEL=0")
        super().init_poolmanager(*args, **kwargs)


class StockScraper(BaseScraper):
    spider_name = "stock"
    url = f"{BASE_URL}/"
    USA_DESCUBRIMIENTO = True
    SOPORTA_ACTUALIZACION_PRECIOS = True
    idioma = "es"
    #: el sitio es lento (cada página de resultados pesa ~500 KB y tarda ~5 s)
    timeout_segundos = 60

    def _http_get(self, url: str) -> requests.Response:
        if not hasattr(self, "_sesion"):
            self._sesion = requests.Session()
            self._sesion.mount("https://", _AdaptadorTlsViejo())
        return self._sesion.get(url, headers={"User-Agent": self.user_agent}, timeout=self.timeout_segundos)

    def leer_precio_actual(self, url: str) -> dict | None:
        soup = self.obtener_soup(self.descargar_html(url))
        precio_tag = soup.select_one('div.price[itemprop="price"] .productPrice')
        if precio_tag is None:
            return None
        imagen = soup.select_one(".ubislider-inner img")
        return {
            "precio_texto": f"Gs {self.limpiar_texto(precio_tag.get_text())}",
            "disponible": soup.select_one(".productvariantaddtocartbutton") is not None,
            "imagen_url": imagen.get("src", "") if imagen else "",
        }

    def buscar_termino(self, termino: str) -> list[dict]:
        items: list[dict] = []
        for pagina in range(1, MAX_PAGINAS + 1):
            url_busqueda = f"{BASE_URL}/search.aspx?searchterms={quote(termino)}"
            if pagina > 1:
                url_busqueda += f"&pageindex={pagina}"
            soup = self.obtener_soup(self.descargar_html(url_busqueda))

            tarjetas = soup.select(".product-item")
            for card in tarjetas:
                item = self._item_desde_tarjeta(card, url_busqueda)
                if item is not None:
                    items.append(item)

            hay_siguiente = any(
                a.get_text(strip=True) == "Siguiente" for a in soup.select(".product-pager a")
            )
            if not tarjetas or not hay_siguiente:
                break
        return items

    def _item_desde_tarjeta(self, card, url_busqueda: str) -> dict | None:
        enlace = card.select_one(".product-title-link")
        precio_tag = card.select_one(".productPrice .price-label")
        if enlace is None or precio_tag is None:
            return None

        nombre = self.limpiar_texto(enlace.get_text())
        unidad_tag = card.select_one(".unidad-medida")
        unidad_venta = self.limpiar_texto(unidad_tag.get_text()).lower() if unidad_tag else ""
        if unidad_venta.startswith("kg") and extraer_cantidad_y_unidad(nombre) is None:
            nombre = f"{nombre} X 1 KG"

        imagen = card.select_one(".picture img")
        return {
            "nombre_producto": nombre,
            "precio_texto": f"Gs {self.limpiar_texto(precio_tag.get_text())}",
            "categoria_sitio": "",
            "disponible": card.select_one(".productlistaddtocartbutton") is not None,
            "url_origen": enlace.get("href", url_busqueda),
            "imagen_url": imagen.get("src", "") if imagen else "",
        }
