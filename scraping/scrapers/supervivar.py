"""
Scraper real para Súper Vivar (Posadas, Misiones) — modo "catálogo completo" vía JSON.
https://supervivar.com.ar/

Particularidades de este sitio:

1) robots.txt permite todo ("Allow: /") — sin restricciones.

2) Sitio hecho a medida (no WooCommerce/VTEX/Tiendanube), una sola página con los
   productos cargados por JavaScript. En vez de parsear HTML, expone el catálogo
   entero en un único endpoint JSON (verificado en vivo): https://supervivar.com.ar/products.json
   — 768 productos con nombre, categoría, precio (ARS, con IVA ya incluido), unidad e
   imagen. No hay que pedir ninguna página por producto.

3) El sitio no tiene páginas individuales de producto (es todo "#productos" en la
   misma página) — no hay una URL puntual a la que mandar a un comprador. `url_origen`
   queda como la home con un parámetro ?producto=<sku> (no lleva a nada deep-linkeado,
   pero identifica al producto de forma única para "actualizar precios").

4) Categorías del propio sitio (campo "category") — solo se usan las de la canasta
   básica; se descartan antes de intentar matchear contra ningún componente (golosinas,
   limpieza, perfumería, mascotas, ferretería y "refrigerados" —casi todo levadura y
   tapas de empanada/pascualina, no son canasta básica— quedan afuera). Decidido con
   el usuario.

5) Unidad: "saleType" distingue venta por unidad ("unit", 642 productos) de venta a
   granel por kilogramo ("weight", 126 productos — carnicería/verdulería). Para estos
   últimos el precio YA es por kilogramo, así que se informa cantidad_parseada=(1, "kg")
   directo en vez de dejar que la heurística de texto adivine (no tendría de dónde: son
   productos sueltos, sin paquete). Para los de venta por unidad se usa el nombre con el
   tamaño incluido (sourceName, ej. "TURRON ARCOR 25gr.") para que la heurística general
   (extraer_cantidad_y_unidad) lo detecte igual que en los demás comercios.

6) Disponibilidad y oferta: el JSON no trae ningún campo de stock ni de precio anterior
   visible al público (hay un "previousPrice" pero es metadata interna de sincronización,
   no un "estaba antes a $X" mostrado en el sitio) — mismo caso que MultiExpress/Stock:
   disponible=True fijo, sin oferta.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

from .base import BaseScraper

BASE_URL = "https://supervivar.com.ar"
PRODUCTOS_URL = f"{BASE_URL}/products.json"

# Categorías del propio sitio relevantes para la canasta básica — charlado con el usuario.
CATEGORIAS_CANASTA = {
    "almacen", "bebidas", "lacteos", "carniceria", "congelados", "fiambreria", "verduras", "panificados",
}


class SupervivarScraper(BaseScraper):
    spider_name = "supervivar"
    url = PRODUCTOS_URL
    USA_DESCUBRIMIENTO_CATALOGO = True
    SOPORTA_ACTUALIZACION_PRECIOS = True
    idioma = "es"

    def __init__(self, fuente=None):
        super().__init__(fuente)
        self._catalogo_cache: dict[str, dict] | None = None  # sku -> producto crudo del JSON

    def obtener_items_catalogo(self) -> list[dict]:
        items = []
        for sku, producto in self._obtener_catalogo().items():
            item = self._item_desde_producto(sku, producto)
            if item is not None:
                items.append(item)
        return items

    def leer_precio_actual(self, url: str) -> dict | None:
        """La url_origen guardada es "...?producto=<sku>" — se busca ese sku en el catálogo completo."""
        sku = url.rsplit("producto=", 1)[-1]
        producto = self._obtener_catalogo().get(sku)
        if producto is None:
            return None
        return self._item_desde_producto(sku, producto)

    def _obtener_catalogo(self) -> dict[str, dict]:
        """Descarga products.json una sola vez por corrida (se reusa para todos los productos)."""
        if self._catalogo_cache is None:
            crudo = self.descargar_html(PRODUCTOS_URL)
            import json

            datos = json.loads(crudo)
            self._catalogo_cache = {p["sku"]: p for p in datos if p.get("category") in CATEGORIAS_CANASTA}
        return self._catalogo_cache

    def _item_desde_producto(self, sku: str, producto: dict) -> dict | None:
        nombre = self.limpiar_texto(producto.get("sourceName") or producto.get("name") or "")
        if not nombre:
            return None

        try:
            precio = Decimal(str(producto.get("price", "")))
        except InvalidOperation:
            return None

        cantidad_parseada = None
        if producto.get("saleType") == "weight":
            cantidad_parseada = (Decimal("1"), "kg")

        imagen_url = ""
        if not producto.get("imageMissing") and producto.get("image"):
            imagen_url = f"{BASE_URL}/{producto['image']}"

        return {
            "nombre_producto": nombre,
            "precio_texto": f"{precio:.2f}",
            "categoria_sitio": producto.get("categoryLabel", ""),
            "disponible": True,
            "en_oferta": False,
            "precio_original_texto": "",
            "imagen_url": imagen_url,
            "url_origen": f"{BASE_URL}/?producto={sku}",
            "cantidad_parseada": cantidad_parseada,
        }
