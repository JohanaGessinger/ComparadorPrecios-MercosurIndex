"""
Scraper real para MultiExpress (Posadas, Misiones) — modo "catálogo completo".
https://multiexpressonline.com/ — sitio PHP a medida, HTML servido por el
servidor (no hace falta Selenium).

Particularidades de este sitio (investigadas antes de escribir esto):

1) **El catálogo está detrás de un login.** Sin sesión, cualquier ruta
   (`results_search.php?cat=1`, `/robots.txt`, `/sitemap.xml`) devuelve la
   misma pantalla de ingreso/registro. Se entra con un POST a
   `classes/login_pro.php` (campos `user_name`, `user_password` y
   `login`) y la sesión queda en una cookie (`requests.Session`). La
   cuenta es de una colaboradora del proyecto, que aceptó que se use.
   Las credenciales se leen de las variables de entorno
   `MULTIEXPRESS_USER` y `MULTIEXPRESS_PASSWORD` — NUNCA van en el
   código, en docs ni en la base. Ver `.env.example` y `docker-compose.yml`.

2) No tiene `robots.txt` ni sitemap (las dos URLs devuelven el HTML de
   la pantalla de login). No hay reglas explícitas del sitio que
   seguir; se usa una pausa de 2 s entre pedidos. El sitio muestra un
   texto de "Términos y Condiciones" cuyo contenido no se pudo leer
   (el link no apunta a una página accesible): revisar a mano si
   restringen el acceso automatizado antes de usarlo en producción.

3) **Es chiquito**: 21 categorías, ~1.250 productos en total, y cada
   categoría entera viene en UNA sola página (sin paginación) — así que
   todo el catálogo son ~22 pedidos. Por eso no hace falta ninguna
   estrategia de sitemap ni de término: se baja todo y BaseScraper
   decide a qué componente corresponde cada producto (modo
   `USA_DESCUBRIMIENTO_CATALOGO`).

4) Cada producto es una tarjeta `div.boxPrd` con la imagen
   (`img[id][price][title]`: id del producto, precio como "1326.00" con
   punto decimal y el nombre) y un `p.pStyle` con el nombre. No hay
   página de producto propia: `url_origen` apunta a la categoría con el
   id del producto como fragmento (`...cat=1#18250`).

5) Las categorías que no son de la canasta (limpieza, mascotas, higiene,
   bazar, lavandería, mamá y bebé) se saltean de antemano, no se confía
   en el filtrado posterior.

6) Los nombres vienen en mayúsculas, con la cantidad al final ("X 1 KG",
   "x 500 GR"), a veces con un "." adelante (".REINHARINA HARINA ...",
   que se limpia) o un código numérico ("308 FIDEOS ...", que se deja).
   No hay marca estructurada: la detecta la limpieza por texto.

7) Modo "actualizar precios" (leer_precio_actual): como no hay página propia de producto
   (punto 4), la url_origen guardada es "<categoría>#<id>" — para revisitar un producto hay
   que volver a loguearse (la sesión no sobrevive entre corridas) y volver a bajar ESA
   categoría entera, y recién ahí buscar la tarjeta con ese id. Varios productos de la misma
   categoría comparten la misma página, así que se cachea por categoría dentro de la corrida
   (una sola bajada por categoría, no una por producto). No se encontró indicador de oferta
   en la tarjeta (un solo precio, sin tachado) — queda sin marcar, igual que Superseis y Stock.

8) Foto: el mismo `img[id][price]` de cada tarjeta trae la imagen con carga diferida —
   `data-src`, no `src` — y con ruta RELATIVA ("images/products/...", sin dominio), hay que
   completarla con BASE_URL.
"""

from __future__ import annotations

import os
import re
from decimal import Decimal, InvalidOperation

import requests

from .base import BaseScraper

BASE_URL = "https://multiexpressonline.com"
LOGIN_URL = f"{BASE_URL}/classes/login_pro.php"
LISTADO_URL = f"{BASE_URL}/results_search.php"

# Categorías que no son de la canasta básica — se saltean sin bajarlas.
CATEGORIAS_EXCLUIDAS = {
    "limpieza", "bazar y hogar", "mascotas", "mama y bebe", "lavanderia", "higiene",
}

_PATRON_ID_CATEGORIA = re.compile(r"results_search\.php\?cat=(\d+)")
_PATRON_NOMBRE_CATEGORIA = re.compile(r"Buscando en:\s*<strong[^>]*>([^<]*)</strong>")


class MultiExpressScraper(BaseScraper):
    spider_name = "multiexpress"
    url = f"{BASE_URL}/"
    USA_DESCUBRIMIENTO_CATALOGO = True
    SOPORTA_ACTUALIZACION_PRECIOS = True
    idioma = "es"
    pausa_entre_pedidos_segundos = 2.0

    def __init__(self, fuente=None):
        super().__init__(fuente)
        self._sesion = requests.Session()
        self._logueado = False
        self._cache_categorias: dict[str, object] = {}

    def leer_precio_actual(self, url: str) -> dict | None:
        url_categoria, separador, id_producto = url.partition("#")
        if not separador:
            return None  # url_origen mal formada, sin ancla de producto

        if not self._logueado:
            self._iniciar_sesion()
            self._logueado = True

        if url_categoria not in self._cache_categorias:
            self._cache_categorias[url_categoria] = self.obtener_soup(self.descargar_html(url_categoria))
        soup = self._cache_categorias[url_categoria]

        imagen = soup.select_one(f'img[id="{id_producto}"][price]')
        if imagen is None:
            return None
        try:
            if Decimal(imagen.get("price", "")) <= 0:
                return None
        except InvalidOperation:
            return None

        return {"precio_texto": imagen.get("price"), "disponible": True, "imagen_url": self._imagen_desde_tag(imagen)}

    def descargar_html(self, url: str | None = None) -> str:
        """Igual que BaseScraper.descargar_html pero conservando la cookie de sesión."""
        objetivo = url or self.url
        self._verificar_robots(objetivo)
        self._esperar_rate_limit()
        respuesta = self._sesion.get(
            objetivo, headers={"User-Agent": self.user_agent}, timeout=self.timeout_segundos,
        )
        respuesta.raise_for_status()
        return respuesta.text

    def _iniciar_sesion(self) -> str:
        usuario = os.environ.get("MULTIEXPRESS_USER", "")
        clave = os.environ.get("MULTIEXPRESS_PASSWORD", "")
        if not usuario or not clave:
            raise RuntimeError(
                "Faltan las variables de entorno MULTIEXPRESS_USER y MULTIEXPRESS_PASSWORD "
                "(el catálogo de MultiExpress requiere login)."
            )
        self._esperar_rate_limit()
        respuesta = self._sesion.post(
            LOGIN_URL,
            data={"user_name": usuario, "user_password": clave, "login": ""},
            headers={"User-Agent": self.user_agent},
            timeout=self.timeout_segundos,
        )
        respuesta.raise_for_status()
        if 'name="loginform"' in respuesta.text:
            raise RuntimeError("MultiExpress rechazó el login: revisar usuario y contraseña.")
        return respuesta.text

    def obtener_items_catalogo(self) -> list[dict]:
        landing = self._iniciar_sesion()
        ids_categoria = sorted(set(_PATRON_ID_CATEGORIA.findall(landing)), key=int)
        if not ids_categoria:
            ids_categoria = sorted(
                set(_PATRON_ID_CATEGORIA.findall(self.descargar_html(f"{LISTADO_URL}?cat=1"))), key=int,
            )
        if not ids_categoria:
            raise RuntimeError("No se encontraron categorías en MultiExpress después de iniciar sesión.")

        items = []
        vistos = set()
        for id_categoria in ids_categoria:
            url_categoria = f"{LISTADO_URL}?cat={id_categoria}"
            html = self.descargar_html(url_categoria)

            coincidencia = _PATRON_NOMBRE_CATEGORIA.search(html)
            nombre_categoria = self.limpiar_texto(coincidencia.group(1)) if coincidencia else ""
            if self._normalizar_categoria(nombre_categoria) in CATEGORIAS_EXCLUIDAS:
                continue

            soup = self.obtener_soup(html)
            for tarjeta in soup.select("div.boxPrd"):
                item = self._item_desde_tarjeta(tarjeta, url_categoria, nombre_categoria)
                if item is None or item["id_producto"] in vistos:
                    continue
                vistos.add(item.pop("id_producto"))
                items.append(item)
        return items

    def _item_desde_tarjeta(self, tarjeta, url_categoria: str, nombre_categoria: str) -> dict | None:
        imagen = tarjeta.select_one("img[id][price]")
        nombre_tag = tarjeta.select_one("p.pStyle")
        if imagen is None or nombre_tag is None:
            return None

        try:
            if Decimal(imagen.get("price", "")) <= 0:
                return None
        except InvalidOperation:
            return None

        nombre = re.sub(r"^\.+\s*", "", self.limpiar_texto(nombre_tag.get_text()))
        if not nombre:
            return None

        return {
            "id_producto": imagen.get("id"),
            "nombre_producto": nombre,
            "precio_texto": imagen.get("price"),
            "categoria_sitio": nombre_categoria,
            "disponible": True,
            "url_origen": f"{url_categoria}#{imagen.get('id')}",
            "imagen_url": self._imagen_desde_tag(imagen),
        }

    @staticmethod
    def _imagen_desde_tag(imagen) -> str:
        ruta = imagen.get("data-src", "")
        if not ruta:
            return ""
        return ruta if ruta.startswith("http") else f"{BASE_URL}/{ruta}"

    @staticmethod
    def _normalizar_categoria(texto: str) -> str:
        from scraping.limpieza import _normalizar

        return _normalizar(texto)
