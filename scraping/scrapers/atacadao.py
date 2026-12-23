"""
Scraper real para Atacadão (Brasil) — modo "catálogo completo", combinando la API
pública de búsqueda de VTEX con páginas de producto normales.
https://www.atacadao.com.br/

Plataforma: VTEX (la misma que Super Muffato).

robots.txt (atacadao.com.br/robots.txt): bloquea `/checkout`, `/busca/*`, `/account`,
`/orders`, `/api/io/login` y poco más. No bloquea páginas de producto ni
`/api/catalog_system/pub/products/search`. Sin Crawl-delay explícito (default de
BaseScraper).

DESCUBRIMIENTO (barato): `/api/catalog_system/pub/products/search?ft=<término>`
devuelve hasta 50 productos por pedido, ya con nombre, marca, categoría, SKU y la URL
("linkText") de cada producto — sin parsear HTML. Se usa solo para encontrar
candidatos; el precio que trae NO está regionalizado (ver próximo punto).

REGIONALIZACIÓN (decidido con el usuario: Foz do Iguaçu, misma ciudad que Super
Muffato) — esta fue la parte difícil de este scraper, documentada en detalle porque
no es obvia:

1) Atacadão ajusta precio Y disponibilidad por sucursal. Confirmado en vivo con
   Coca-Cola 1L: R$4,90 en San Pablo (sucursal por defecto del sitio) vs R$6,89/R$6,59
   (según cantidad) en Foz do Iguaçu.

2) El mecanismo de regionalización es una cookie `regionalization` con JSON:
   `{"salesChannel":"1","postalCode":"<CEP>","seller":"<id de sucursal>"}`. El
   `seller` de Foz do Iguaçu es `"atacadaobr178"` ("Foz do Iguaçu Ponte da Amizade"),
   resuelto una sola vez contra `/api/checkout/pub/regions?postalCode=85852010&country=BRA`
   (un CEP real de Foz do Iguaçu) y hardcodeado acá abajo — no hace falta repetir esa
   consulta en cada corrida.

3) INTENTO QUE NO FUNCIONÓ (documentado para no repetirlo): la forma "correcta" de
   VTEX de pedir precio por región es la API de simulación de checkout
   (`POST /api/checkout/pub/orderForms/simulation`) o la Intelligent Search con
   `regionId`. Verificado en vivo: **ambas devuelven 429 específicamente cuando el
   pedido se identifica con nuestro User-Agent de bot** (`MercosurIndexBot/1.0 ...`),
   mientras que el mismísimo pedido con un User-Agent de navegador normal responde
   200 — es decir, no es un límite de volumen, es un bloqueo activo (Cloudflare) a
   tráfico que se identifica como bot en esos endpoints puntuales (checkout /
   regionalización). Como este proyecto se identifica honestamente (RNF-08) y no
   evade bloqueos de bots, no se usan esos endpoints.

4) LO QUE SÍ FUNCIONA: una página de producto normal (`/<linkText>/p`), que **no**
   está bloqueada para nuestro User-Agent, ya trae el precio correcto de la sucursal
   si se le manda la cookie `regionalization` de arriba — confirmado en vivo (la
   misma Coca-Cola 1L pasó de mostrar R$6,49 con la cookie de San Pablo a R$6,89 con
   la de Foz do Iguaçu, en el mismo bloque JSON-LD estándar que ya lee el scraper de
   Super Muffato). Es un dato que el propio sitio ya le manda a cualquier visitante
   (regionalizar antes de mostrar precio es básicamente el propósito de esa cookie),
   no una vuelta por un endpoint restringido.

   LIMITACIÓN CONOCIDA: la disponibilidad ("availability") de ese JSON-LD no se
   verificó tan a fondo como el precio — en un caso puntual (un producto que la API
   de simulación bloqueada sí había marcado como "no vendido en Foz") la página
   igual mostraba "InStock". Es decir: el precio regionalizado se confirmó correcto,
   pero "disponible=True" puede ser optimista en el puñado de productos que una
   sucursal no tiene. Igual que Super Muffato, se acepta ese margen de error en vez
   de no tener disponibilidad en absoluto.

Precio: el JSON-LD trae el precio normal (no el de "comprá por caja" — ese viene en
otro bloque interno con precios por cantidad mínima, que no se usa acá).

Moneda: BRL (la define el País del Comercio, no hace falta tocarla acá).
"""

from __future__ import annotations

import json
import re

import requests

from .base import BaseScraper

BASE_URL = "https://www.atacadao.com.br"
SEARCH_URL = f"{BASE_URL}/api/catalog_system/pub/products/search"
# Foz do Iguaçu Ponte da Amizade — ver punto 2) del docstring.
COOKIE_REGIONALIZACION = '{"salesChannel":"1","postalCode":"85852010","seller":"atacadaobr178"}'
PAGE_SIZE = 50
MAX_PAGINAS_POR_TERMINO = 4  # hasta 200 resultados por término, tope pragmático de pedidos

#: la página trae VARIOS bloques ld+json (breadcrumb, producto, a veces más) — no
#: alcanza con un regex ingenuo tipo `\{.*?\}` porque con DOTALL ".*?" puede saltar
#: por encima de un "}</script>" de un bloque que NO es el de producto y seguir
#: buscando "@type":"Product" en el bloque siguiente, capturando una mezcla inválida
#: de ambos (verificado en vivo: pasaba justo eso, "Extra data" al hacer json.loads).
#: Por eso se capturan todos los bloques por separado (sin cruzar "</script>", gracias
#: al lookahead negativo) y se elige el que tenga "@type": "Product" ya parseado.
_PATRON_SCRIPTS_LD_JSON = re.compile(
    r'<script type="application/ld\+json"[^>]*>((?:(?!</script>).)*?)</script>', re.DOTALL,
)


class AtacadaoScraper(BaseScraper):
    spider_name = "atacadao"
    url = f"{BASE_URL}/"
    USA_DESCUBRIMIENTO_CATALOGO = True
    SOPORTA_ACTUALIZACION_PRECIOS = True
    idioma = "pt"

    def leer_precio_actual(self, url: str) -> dict | None:
        """La url_origen guardada ya es la página del producto."""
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

        candidatos: dict[str, dict] = {}  # link_text -> crudo de la búsqueda (no repetir pedidos de página)
        for termino in terminos:
            for crudo in self._buscar_termino_vtex(termino):
                if crudo["link_text"] in candidatos:
                    continue
                if not termino_coincide(crudo["nombre_producto"], termino):
                    continue
                candidatos[crudo["link_text"]] = crudo

        items = []
        for link_text, crudo in candidatos.items():
            item = self._item_desde_producto(f"{BASE_URL}/{link_text}/p")
            if item is None:
                continue
            items.append({**crudo, **item})
        return items

    def _buscar_termino_vtex(self, termino: str) -> list[dict]:
        resultados = []
        for pagina in range(MAX_PAGINAS_POR_TERMINO):
            desde = pagina * PAGE_SIZE
            hasta = desde + PAGE_SIZE - 1
            url = f"{SEARCH_URL}?ft={termino}&_from={desde}&_to={hasta}"
            try:
                crudo = self.descargar_html(url)
            except Exception:
                break
            try:
                productos = json.loads(crudo)
            except ValueError:
                break
            if not productos:
                break

            for producto in productos:
                link_text = producto.get("linkText")
                if not link_text:
                    continue
                categorias = producto.get("categories") or [""]
                resultados.append({
                    "link_text": link_text,
                    "nombre_producto": self.limpiar_texto(producto.get("productName", "")),
                    "marca_texto": producto.get("brand") or None,
                    "categoria_sitio": " > ".join(
                        segmento for segmento in categorias[0].strip("/").split("/") if segmento
                    ),
                })

            if len(productos) < PAGE_SIZE:
                break  # última página
        return resultados

    def _item_desde_producto(self, url_producto: str) -> dict | None:
        try:
            html = self._descargar_regionalizado(url_producto)
        except Exception:
            return None

        data = None
        for bloque in _PATRON_SCRIPTS_LD_JSON.findall(html):
            try:
                candidato = json.loads(bloque)
            except ValueError:
                continue
            if candidato.get("@type") == "Product":
                data = candidato
                break
        if data is None:
            return None

        nombre = data.get("name")
        if not nombre:
            return None

        oferta = data.get("offers") or {}
        precio = oferta.get("price")
        if precio is None:
            return None

        marca = (data.get("brand") or {}).get("name")
        disponible = "InStock" in (oferta.get("availability") or "")
        imagen = data.get("image", "")
        if isinstance(imagen, list):
            imagen = imagen[0] if imagen else ""

        return {
            "nombre_producto": self.limpiar_texto(nombre),
            "precio_texto": str(precio),
            "disponible": disponible,
            "en_oferta": False,
            "precio_original_texto": "",
            "url_origen": url_producto,
            "marca_texto": marca,
            "imagen_url": imagen,
        }

    def _descargar_regionalizado(self, url: str) -> str:
        """Como descargar_html, pero mandando la cookie de regionalización para que el
        precio embebido sea el de la sucursal de Foz do Iguaçu (ver punto 4 del docstring)."""
        self._verificar_robots(url)
        self._esperar_rate_limit()
        respuesta = requests.get(
            url,
            headers={"User-Agent": self.user_agent, "Cookie": f"regionalization={COOKIE_REGIONALIZACION}"},
            timeout=self.timeout_segundos,
        )
        respuesta.raise_for_status()
        return respuesta.text
