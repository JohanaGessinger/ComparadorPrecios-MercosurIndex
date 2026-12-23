"""
Scraper real para Ítalo Supermercados (Foz do Iguaçu, Brasil) — modo
descubrimiento por término. https://online.superitalo.com.br/ — OpenCart.

robots.txt: no existe (404) y tampoco hay sitemap (viene vacío): no hay reglas
explícitas, se usa la pausa por defecto de BaseScraper.

Sucursal: el sitio exige elegir tienda (ventana emergente). Esa ventana llama
a `index.php?route=product/storebyproduct/selectStore&store_id=N&pickup=0`
(un GET que fija la tienda en la sesión), así que se hace una vez con una
`requests.Session`. En Foz do Iguaçu hay tres tiendas con catálogo y precios
propios: Centro (id 15), Petrópolis (16) y República (14). Se usa Centro
(decisión del usuario); cambiar `STORE_ID` para usar otra.

Búsqueda: `busca?search=<termino>&page=<n>`, 24 productos por página. Los
datos de cada tarjeta no están en el HTML visible sino en un `<script>` inline
por producto (`const args = { 'name': ..., 'price': 'R$10.85', 'special': ...,
'href': ..., 'stock': '34.000', 'emb': 'UN' }; gridProducts(args);`), que es
lo que se lee. El paginador trae enlaces `page=N`; se sigue hasta el mayor.

Precio: `special` viene SIEMPRE en el bloque, tenga o no descuento — solo es una oferta real
cuando su valor difiere de `price` (verificado en vivo: de ~20 productos, casi todos traían
`special == price`). Cuando difieren, `price` es el precio de lista tachado (precio_original_texto)
y `special` el vigente; cuando son iguales, no hay oferta y se usa `price` solo.
Formato "R$10.85" con punto decimal. Productos por peso (`emb` = KG, ej. "Arroz P/Sushi Italo Kg"):
si el nombre no trae cantidad se le agrega " X 1 KG" para que el precio quede
por kilo, igual que en Stock.

Modo "actualizar precios" (leer_precio_actual): la página individual del producto (url_origen)
usa una plantilla totalmente distinta a la del listado, sin el bloque `const args` ni JSON-LD
(verificado en vivo). El precio vigente está en ".product-price .current-price" y, si hay
oferta, el de lista tachado en ".product-price .old-price" (mismo patrón "viene si hay oferta"
que en el listado). El stock no se repite en ningún atributo visible: solo aparece como tercer
argumento de `plus_product('<id>', '<peso>', '<stock>')` en el botón de sumar cantidad — se lee
con una regex anclada al id del producto (el mismo que termina la URL).

Foto: en el listado ya viene en el bloque `args` como `'thumb'`. En la página individual está
en `img[alt="product image"]` (se repite dos veces — imagen grande y miniatura del carrusel —
se usa la primera, misma URL en las dos).
"""

from __future__ import annotations

import re

import requests

from scraping.limpieza import extraer_cantidad_y_unidad

from .base import BaseScraper

BASE_URL = "https://online.superitalo.com.br"
STORE_ID = 15  # Foz do Iguaçu Centro
MAX_PAGINAS = 30

_PATRON_BLOQUE = re.compile(r"const args = \{(.*?)\};\s*gridProducts", re.DOTALL)
_PATRON_CAMPO = re.compile(r"""'(\w+)':\s*(?:'((?:[^'\\]|\\.)*)'|"((?:[^"\\]|\\.)*)")""")
_PATRON_PAGINA = re.compile(r"page=(\d+)")
_PATRON_ID_EN_URL = re.compile(r"-(\d+)/?$")


class ItaloScraper(BaseScraper):
    spider_name = "italo"
    url = f"{BASE_URL}/"
    USA_DESCUBRIMIENTO = True
    SOPORTA_ACTUALIZACION_PRECIOS = True
    idioma = "pt"
    timeout_segundos = 30

    def _http_get(self, url: str) -> requests.Response:
        # "_tienda_seleccionada" (no "hasattr(self, '_sesion')") es lo que marca que ya se puede
        # pedir cualquier URL: si selectStore falla (sitio lento, timeout, etc.) la sesión queda
        # creada pero SIN sucursal elegida, y _verificar_robots traga esa excepción (solo loguea
        # un warning) — si el chequeo fuera por "_sesion" ya creada, el resto de la corrida entera
        # pediría páginas sin sucursal y el sitio devolvería 404 en todas (bug real que pasó: los
        # 1343 productos de una corrida fallaron por un solo tropezón al principio). Así, en vez
        # de quedar pegado, se reintenta el selectStore en el próximo pedido.
        if not getattr(self, "_tienda_seleccionada", False):
            if not hasattr(self, "_sesion"):
                self._sesion = requests.Session()
                self._sesion.headers.update({"User-Agent": self.user_agent})
            self._sesion.get(f"{BASE_URL}/", timeout=self.timeout_segundos)
            self._sesion.get(
                f"{BASE_URL}/index.php?route=product/storebyproduct/selectStore&store_id={STORE_ID}&pickup=0",
                timeout=self.timeout_segundos,
            ).raise_for_status()
            self._tienda_seleccionada = True
        return self._sesion.get(url, timeout=self.timeout_segundos)

    def leer_precio_actual(self, url: str) -> dict | None:
        html = self.descargar_html(url)
        soup = self.obtener_soup(html)

        bloque_precio = soup.select_one(".product-price")
        if bloque_precio is None:
            return None
        precio_actual = bloque_precio.select_one(".current-price")
        if precio_actual is None:
            return None
        precio_original = bloque_precio.select_one(".old-price")

        disponible = True
        id_producto = _PATRON_ID_EN_URL.search(url)
        if id_producto:
            match_stock = re.search(
                r"plus_product\('" + re.escape(id_producto.group(1)) + r"',\s*'[^']*',\s*'([\d.]+)'\)", html,
            )
            if match_stock:
                disponible = float(match_stock.group(1)) > 0

        imagen = soup.select_one('img[alt="product image"]')

        return {
            "precio_texto": self.limpiar_texto(precio_actual.get_text()),
            "en_oferta": precio_original is not None,
            "precio_original_texto": self.limpiar_texto(precio_original.get_text()) if precio_original else "",
            "disponible": disponible,
            "imagen_url": imagen.get("src", "") if imagen else "",
        }

    def buscar_termino(self, termino: str) -> list[dict]:
        items: list[dict] = []
        # "erva+mate" es la sintaxis de "todas estas palabras" de termino_coincide, no algo que el buscador entienda
        consulta = requests.utils.quote(termino.replace("+", " "))
        for pagina in range(1, MAX_PAGINAS + 1):
            html = self.descargar_html(f"{BASE_URL}/busca?search={consulta}&page={pagina}")
            bloques = _PATRON_BLOQUE.findall(html)
            for bloque in bloques:
                item = self._item_desde_bloque(bloque)
                if item is not None:
                    items.append(item)
            ultima = max((int(n) for n in _PATRON_PAGINA.findall(html)), default=1)
            if not bloques or pagina >= ultima:
                break
        return items

    def _item_desde_bloque(self, bloque: str) -> dict | None:
        campos = {
            clave: (simple or doble).replace("\\'", "'").replace('\\"', '"')
            for clave, simple, doble in _PATRON_CAMPO.findall(bloque)
        }
        nombre = self.limpiar_texto(campos.get("name", ""))
        precio_normal = campos.get("price")
        # 'special' viene SIEMPRE en el bloque, tenga o no descuento — solo es una oferta real
        # cuando difiere de 'price' (verificado en vivo: de ~20 productos, casi todos traían
        # special == price). Si fueran iguales no hay que tratarlo como oferta.
        precio_special = campos.get("special")
        en_oferta = bool(precio_special) and precio_special != precio_normal
        precio = precio_special if en_oferta else precio_normal
        if not nombre or not precio:
            return None

        if campos.get("emb", "").upper() == "KG" and extraer_cantidad_y_unidad(nombre) is None:
            nombre = f"{nombre} X 1 KG"

        try:
            disponible = float(campos.get("stock", "0") or 0) > 0
        except ValueError:
            disponible = True

        return {
            "nombre_producto": nombre,
            "precio_texto": precio,
            "en_oferta": en_oferta,
            "precio_original_texto": precio_normal if en_oferta else "",
            "categoria_sitio": "",
            "disponible": disponible,
            "url_origen": campos.get("href", f"{BASE_URL}/"),
            "imagen_url": campos.get("thumb", ""),
        }
