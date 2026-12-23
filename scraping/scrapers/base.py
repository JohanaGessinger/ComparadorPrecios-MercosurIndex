"""
Clase base para todos los scrapers del proyecto.

Cada scraper concreto (uno por comercio/fuente) hereda de BaseScraper y
solo debe implementar `obtener_items`, que devuelve una lista de dicts
crudos extraídos del HTML. BaseScraper se encarga de: descargar la página
(con headers y timeout razonables), normalizar precios/nombres, y
persistir los resultados como objetos Precio, dejando un registro en
EjecucionScraping.
"""

from __future__ import annotations

import html
import logging
import re
import time
from abc import ABC
from decimal import Decimal, InvalidOperation
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup
from django.utils import timezone

logger = logging.getLogger("scraping")

USER_AGENT = (
    "MercosurIndexBot/1.0 (+https://github.com/; proyecto academico de comparacion "
    "de precios; contacto: definir-email-de-contacto)"
)


class BaseScraper(ABC):
    """Scraper base: define el flujo común de descarga -> parseo -> normalización -> persistencia."""

    #: nombre único usado en FuenteScraping.spider_name para asociar este scraper a un Comercio
    spider_name: str = ""
    #: URL de la que se obtienen los precios (puede overridearse por instancia)
    url: str = ""
    timeout_segundos: int = 15
    #: pausa mínima entre pedidos HTTP, para no bombardear el sitio de origen
    pausa_entre_pedidos_segundos: float = 1.5
    #: identificación que se manda en cada pedido. Por defecto el bot se identifica
    #: honestamente (ver RNF-08 del proyecto). Un scraper concreto puede pisar este
    #: valor SOLO cuando el sitio bloquea a nivel de infraestructura (CDN/WAF) a
    #: cualquier User-Agent no-navegador de forma indiscriminada, pero su robots.txt
    #: sí permite lo que hacemos — documentar el caso puntual en ese scraper.
    user_agent: str = USER_AGENT

    #: Modo "descubrimiento": en vez de matchear contra un ALIAS fijo (obtener_items),
    #: busca ampliamente por cada componente (vía buscar_termino) y crea
    #: CandidatoProducto crudos, sin decidir validez todavía (ver scraping/limpieza.py).
    USA_DESCUBRIMIENTO: bool = False
    #: Modo "descubrimiento por catálogo": para sitios sin buscador permitido
    #: por robots.txt. En vez de buscar componente por componente, recorre
    #: TODO el catálogo una sola vez (vía obtener_items_catalogo) y recién
    #: ahí decide a qué componente corresponde cada producto encontrado
    #: (o lo ignora si no corresponde a ninguno).
    USA_DESCUBRIMIENTO_CATALOGO: bool = False
    #: idioma de los términos de búsqueda a usar (TerminoBusqueda.idioma) en modo descubrimiento
    idioma: str = "es"
    #: True en los scrapers que ya implementan leer_precio_actual (modo "actualizar precios":
    #: revisitar productos YA conocidos y guardar un precio nuevo, sin descubrir productos nuevos).
    #: Los que todavía no lo implementan se saltean en ese modo, no es un error.
    SOPORTA_ACTUALIZACION_PRECIOS: bool = False

    _robots_cache: dict[str, RobotFileParser] = {}
    _ultimo_pedido_ts: float = 0.0

    def __init__(self, fuente=None):
        self.fuente = fuente  # instancia de scraping.models.FuenteScraping (opcional en tests)

    def descargar_html(self, url: str | None = None) -> str:
        """Descarga el HTML de `url` (o self.url) respetando robots.txt y un rate-limit básico."""
        target = url or self.url
        self._verificar_robots(target)
        self._esperar_rate_limit()
        respuesta = self._http_get(target)
        respuesta.raise_for_status()
        return respuesta.text    #devuelve texto plano, pero ese texto contiene código HTML (las etiquetas <html>, <div>, <p>, etc. tal cual vienen del servidor, sin procesar)

    def _http_get(self, url: str) -> requests.Response:
        """GET con nuestro User-Agent; un scraper puede sobreescribirlo si el sitio necesita algo especial (ej. TLS viejo)."""
        return requests.get(url, headers={"User-Agent": self.user_agent}, timeout=self.timeout_segundos)

    def _verificar_robots(self, url: str) -> None:
        """
        Corta la descarga si robots.txt del sitio no permite scrapear esa URL.

        Importante: no se usa `RobotFileParser.read()` porque descarga el robots.txt
        con el User-Agent por defecto de Python (no el nuestro) — si un sitio bloquea
        ese User-Agent genérico a nivel de CDN (403/401), `read()` interpreta eso como
        "no está permitido nada" para todo el sitio, aunque el robots.txt real sí
        permita lo que hacemos. Por eso lo bajamos nosotros mismos, con self.user_agent.
        """
        partes = urlparse(url)
        origen = f"{partes.scheme}://{partes.netloc}"
        parser = self._robots_cache.get(origen)
        if parser is None:
            parser = RobotFileParser()
            try:
                respuesta = self._http_get(f"{origen}/robots.txt")
                if respuesta.status_code in (401, 403):
                    parser = None  # el sitio no nos deja ni ver el robots.txt: no bloqueamos por las dudas
                elif respuesta.ok:
                    parser.parse(respuesta.text.splitlines())
                else:
                    parser = None
            except requests.RequestException:
                logger.warning("No se pudo leer robots.txt de %s, se continúa igual.", origen)
                parser = None
            self._robots_cache[origen] = parser

        if parser is not None and not parser.can_fetch(self.user_agent, url):
            raise PermissionError(f"robots.txt de {origen} no permite scrapear {url}")

    @classmethod
    def _esperar_rate_limit(cls) -> None:
        ahora = time.monotonic()
        transcurrido = ahora - cls._ultimo_pedido_ts
        pausa = cls.pausa_entre_pedidos_segundos
        if cls._ultimo_pedido_ts and transcurrido < pausa: #la primera vez no entra al if porque _ultimo_pedido_ts=0.0 osea False se interpreta
            time.sleep(pausa - transcurrido)
        cls._ultimo_pedido_ts = time.monotonic()

    @staticmethod                    #Un staticmethod es un método que no necesita ni self ni cls.solo recibe texto
    def limpiar_texto(texto: str) -> str: 
        return re.sub(r"\s+", " ", texto or "").strip() #"Arroz   gallo "   queda "Arroz gallo"

    @staticmethod
    def normalizar_precio(texto_precio: str) -> Decimal | None:
        """
        Convierte strings de precio heterogéneos (ej: "$ 1.234,56", "R$ 12,90",
        "1234.56") a un Decimal. Devuelve None si no se puede interpretar
        (se registra como error, no se descarta silenciosamente).
        """
        if not texto_precio:
            return None
        limpio = re.sub(r"[^\d,.]", "", texto_precio) #Elimina todo lo que NO sea número, coma o punto
        if not limpio:
            return None

        if "," in limpio and "." in limpio:
            # formato latino: 1.234,56 -> separador de miles "." y decimal ","
            if limpio.rfind(",") > limpio.rfind("."):
                limpio = limpio.replace(".", "").replace(",", ".")
            else:
                limpio = limpio.replace(",", "")
        elif "," in limpio:
            # solo coma: se asume separador decimal
            limpio = limpio.replace(".", "").replace(",", ".")
        elif "." in limpio:
            # solo punto: si el último grupo tiene 3 dígitos es separador de
            # miles (ej. guaraníes "₲ 4.200" = 4200, no 4.2 — el guaraní no
            # tiene subdivisión decimal en la práctica); si tiene 1-2 dígitos
            # es separador decimal (ej. "4.5").
            _, _, ultimo_grupo = limpio.rpartition(".")
            if len(ultimo_grupo) == 3:
                limpio = limpio.replace(".", "")

        try:
            return Decimal(limpio)
        except InvalidOperation:
            logger.warning("No se pudo normalizar el precio: %r", texto_precio)
            return None

    def obtener_soup(self, html: str) -> BeautifulSoup:
        return BeautifulSoup(html, "lxml") #Devuelve un objeto BeautifulSoup, que ya no es texto plano — es una estructura navegable.

    def _precio_woocommerce(self, contenedor) -> dict | None:
        """
        Lee un precio de un bloque WooCommerce estándar (".price"), usado por más de
        un scraper (California, 5 Hermanos): si el producto está en oferta, WooCommerce
        muestra el precio de lista tachado en ".price del" y el vigente en ".price ins";
        si no hay oferta, el único precio está directo en ".price" (sin ins/del).
        Devuelve None si el contenedor no tiene ningún precio.
        """
        precio_oferta = contenedor.select_one(".price ins .woocommerce-Price-amount")
        if precio_oferta is not None:
            precio_original = contenedor.select_one(".price del .woocommerce-Price-amount")
            return {
                "precio_texto": self.limpiar_texto(precio_oferta.get_text()),
                "en_oferta": True,
                "precio_original_texto": self.limpiar_texto(precio_original.get_text()) if precio_original else "",
            }
        precio_normal = contenedor.select_one(".price .woocommerce-Price-amount")
        if precio_normal is None:
            return None
        return {"precio_texto": self.limpiar_texto(precio_normal.get_text()), "en_oferta": False, "precio_original_texto": ""}

    @staticmethod
    def _imagen_woocommerce(contenedor) -> str:
        """
        Lee la foto de un bloque WooCommerce estándar (usado por California y 5 Hermanos, en
        listado y en página individual): la imagen viene con carga diferida en algunos temas
        (la Californiasa) — ahí "src" es un placeholder SVG vacío y la URL real está en
        "data-src"; en otros (5 Hermanos) "src" ya es la URL real. Se prueba data-src primero.
        """
        img = contenedor.select_one(".wp-post-image")
        if img is None:
            return ""
        return img.get("data-src") or img.get("src") or ""

    def obtener_items(self) -> list[dict]:
        """
        Modo "directo" (ALIAS fijo): debe devolver una lista de dicts con al menos
        las claves nombre_producto, precio_texto, moneda, url_origen. Lo implementa
        cada scraper que use este modo (no hace falta si USA_DESCUBRIMIENTO=True).
        """
        raise NotImplementedError

    def buscar_termino(self, termino: str) -> list[dict]:
        """
        Modo "descubrimiento": dado un término de búsqueda, devuelve todos los
        resultados crudos encontrados (sin filtrar validez), cada uno con al
        menos: nombre_producto, precio_texto, url_origen, y opcionalmente
        categoria_sitio y disponible. Lo implementa cada scraper que use este modo.
        """
        raise NotImplementedError

    def obtener_componentes_a_buscar(self):
        """Componentes por los que buscar en modo descubrimiento. Un scraper puede acotar esto."""
        from catalogo.models import ComponenteCanasta

        return ComponenteCanasta.objects.all()

    def obtener_items_catalogo(self) -> list[dict]:
        """
        Modo "descubrimiento por catálogo": debe devolver TODOS los items
        crudos encontrados recorriendo el sitio (categorías, sitemap, lo que
        el robots.txt permita), sin apuntar a un componente en particular.
        Cada dict acepta además, si el sitio los expone estructurados:
        marca_texto, tipo_texto, cantidad_texto (ej: "1-kg", "500-gr").
        """
        raise NotImplementedError

    def leer_precio_actual(self, url: str) -> dict | None:
        """
        Modo "actualizar precios": dada la url_origen de un producto YA conocido, vuelve a leer
        SOLO ese producto (sin pasar por el buscador) y devuelve precio_texto y opcionalmente
        disponible, en_oferta, precio_original_texto. None si no se pudo leer. Lo implementa
        cada scraper con SOPORTA_ACTUALIZACION_PRECIOS = True.
        """
        raise NotImplementedError

    def actualizar_precios(self) -> "EjecucionScraping":  # noqa: F821
        """
        Modo "actualizar precios": por cada Producto ya aprobado de este comercio (uno por cada
        CandidatoProducto en estado APROBADO), vuelve a abrir su url_origen vía
        leer_precio_actual() y guarda un Precio nuevo con la fecha de hoy — a lo sumo uno por
        producto en esta corrida. No crea productos nuevos ni CandidatoProducto: descubrir
        productos nuevos es tarea de ejecutar() (modo mensual), este modo es más frecuente y
        más liviano (una sola página por producto, no todo el catálogo).
        """
        from precios.models import Precio
        from scraping.models import CandidatoProducto, EjecucionScraping

        ejecucion = EjecucionScraping.objects.create(fuente=self.fuente) if self.fuente else None
        comercio = self.fuente.comercio

        candidatos = (
            CandidatoProducto.objects.filter(
                comercio=comercio, estado=CandidatoProducto.Estado.APROBADO, producto__isnull=False,
            ).exclude(url_origen="").select_related("producto")
        )

        hoy = timezone.localdate()
        ya_actualizados = set(
            Precio.objects.filter(comercio=comercio, fecha_relevamiento__date=hoy)
            .values_list("producto_id", flat=True)
        )

        procesados = 0
        actualizados = 0
        errores = 0
        mensajes = []

        for candidato in candidatos:
            procesados += 1
            if candidato.producto_id in ya_actualizados:
                continue

            try:
                item = self.leer_precio_actual(candidato.url_origen)
            except Exception as exc:  # noqa: BLE001 - un producto que falla no debe tirar abajo el resto
                errores += 1
                mensajes.append(f"Error leyendo {candidato.producto} ({candidato.url_origen}): {exc}")
                logger.exception("Fallo leyendo precio actual de %s en %s", candidato.producto, self.spider_name)
                continue

            if item is None:
                errores += 1
                mensajes.append(f"No se pudo leer el precio de {candidato.producto} ({candidato.url_origen})")
                continue

            precio_valor = self.normalizar_precio(item.get("precio_texto", ""))
            if precio_valor is None:
                errores += 1
                mensajes.append(f"Precio inválido para {candidato.producto}: {item.get('precio_texto')!r}")
                continue

            precio_original = (
                self.normalizar_precio(item.get("precio_original_texto", ""))
                if item.get("en_oferta") and item.get("precio_original_texto") else None
            )
            Precio.objects.create(
                producto=candidato.producto,
                comercio=comercio,
                precio=precio_valor,
                moneda=comercio.pais.moneda,
                disponible=item.get("disponible", True),
                en_oferta=item.get("en_oferta", False),
                precio_original=precio_original,
                url_origen=candidato.url_origen,
                imagen_url=item.get("imagen_url") or candidato.imagen_url,
                fecha_relevamiento=timezone.now(),
            )
            actualizados += 1
            ya_actualizados.add(candidato.producto_id)  # por si dos candidatos de este comercio apuntan al mismo Producto

        if self.fuente:
            self.fuente.ultima_ejecucion = timezone.now()
            self.fuente.save(update_fields=["ultima_ejecucion"])

        if ejecucion:
            ejecucion.productos_procesados = procesados
            ejecucion.precios_creados = actualizados
            ejecucion.errores_detectados = errores
            ejecucion.estado = (
                EjecucionScraping.Estado.OK if errores == 0
                else EjecucionScraping.Estado.PARCIAL if actualizados > 0
                else EjecucionScraping.Estado.ERROR
            )
            ejecucion.mensaje = "\n".join(mensajes[:50])
            ejecucion.fecha_fin = timezone.now()
            ejecucion.save()

        return ejecucion

    def ejecutar(self) -> "EjecucionScraping":  # noqa: F821 (import diferido para evitar ciclos)
        from scraping.models import EjecucionScraping

        ejecucion = EjecucionScraping.objects.create(fuente=self.fuente) if self.fuente else None

        if self.USA_DESCUBRIMIENTO:
            return self._ejecutar_descubrimiento(ejecucion)

        if self.USA_DESCUBRIMIENTO_CATALOGO:
            return self._ejecutar_descubrimiento_catalogo(ejecucion)

        from catalogo.models import Producto
        from precios.models import Precio

        procesados = 0
        creados = 0
        errores = 0
        mensajes = []

        try:
            items = self.obtener_items()
        except Exception as exc:  # noqa: BLE001 - se registra y se corta la corrida, no se rompe el proceso general
            logger.exception("Fallo al obtener items en %s", self.spider_name)
            if ejecucion:
                ejecucion.estado = EjecucionScraping.Estado.ERROR
                ejecucion.mensaje = f"Error de descarga/parseo: {exc}"
                ejecucion.fecha_fin = timezone.now()
                ejecucion.save()  #Django guarda estos cambios en MariaDB.
            raise

        for item in items:
            procesados += 1
            precio_valor = self.normalizar_precio(item.get("precio_texto", ""))
            if precio_valor is None:
                errores += 1
                mensajes.append(f"Precio inválido para {item.get('nombre_producto')!r}")
                continue #"Este producto no lo puedo procesar. Saltá al siguiente.

            producto = item.get("producto") or self._resolver_producto(item, Producto)
            if producto is None:
                errores += 1
                mensajes.append(f"Producto no reconocido: {item.get('nombre_producto')!r}")
                continue

            precio_original = (
                self.normalizar_precio(item.get("precio_original_texto", ""))
                if item.get("en_oferta") and item.get("precio_original_texto") else None
            )
            Precio.objects.create(
                producto=producto,
                comercio=self.fuente.comercio if self.fuente else item["comercio"], #De esta fuente de scraping, decime qué comercio corresponde
                precio=precio_valor,
                moneda=item.get("moneda", "ARS"),  ####ARS por def
                url_origen=item.get("url_origen", self.url),
                disponible=item.get("disponible", True),
                en_oferta=item.get("en_oferta", False),
                precio_original=precio_original,
                imagen_url=item.get("imagen_url", ""),
                fecha_relevamiento=timezone.now(),
            )
            creados += 1

        if self.fuente:
            self.fuente.ultima_ejecucion = timezone.now()
            self.fuente.save(update_fields=["ultima_ejecucion"])

        if ejecucion:
            ejecucion.productos_procesados = procesados
            ejecucion.precios_creados = creados
            ejecucion.errores_detectados = errores
            ejecucion.estado = (
                EjecucionScraping.Estado.OK if errores == 0
                else EjecucionScraping.Estado.PARCIAL if creados > 0
                else EjecucionScraping.Estado.ERROR
            )
            ejecucion.mensaje = "\n".join(mensajes[:50])
            ejecucion.fecha_fin = timezone.now()
            ejecucion.save() #Django guarda estos cambios en MariaDB.

        return ejecucion

    @staticmethod
    def _resolver_producto(item: dict, Producto):
        """Intenta matchear el nombre crudo del sitio contra el catálogo normalizado (match exacto por ahora)."""
        nombre = BaseScraper.limpiar_texto(item.get("nombre_producto", ""))
        return Producto.objects.filter(nombre__iexact=nombre).first() #trabajar con los registros del modelo Producto #hablando con la base de datos de Django

    @staticmethod
    def _refrescar_url_si_cambio(comercio, componente, nombre_crudo: str, url_nueva: str) -> bool:
        """
        Busca un CandidatoProducto ya conocido con este mismo nombre crudo en este comercio/
        componente. Si lo encuentra Y el sitio le dio ahora una URL distinta a la guardada
        (el sitio le cambió de URL/ID al producto pero lo sigue vendiendo bajo el mismo nombre),
        actualiza la URL guardada en vez de ignorarlo — antes, como el descubrimiento solo
        comparaba por nombre, un cambio de URL dejaba "actualizar precios" fallando contra la
        URL vieja para siempre (nadie volvía a tocarla). Devuelve True si ya existía (haya
        cambiado la URL o no, importa para decidir si hay que crear un candidato nuevo), False
        si es la primera vez que se ve este nombre.
        """
        from scraping.models import CandidatoProducto

        existente = CandidatoProducto.objects.filter(
            comercio=comercio, componente_buscado=componente, nombre_crudo=nombre_crudo,
        ).first()
        if existente is None:
            return False
        if url_nueva and existente.url_origen != url_nueva:
            existente.url_origen = url_nueva
            existente.save(update_fields=["url_origen"])
        return True

    def _ejecutar_descubrimiento(self, ejecucion):
        """
        Fase 1 (+ 1.5): por cada componente y cada término de búsqueda en
        self.idioma, trae TODO lo que encuentra buscar_termino() y crea un
        CandidatoProducto crudo por cada resultado nuevo. Después aplica la
        limpieza automática (exclusión, detección de marca/tipo/cantidad): si
        queda TODO reconocido sin ambigüedad (marca, tipo, cantidad y unidad),
        se promueve solo a Producto/Precio; si falta algo, queda pendiente
        para revisión manual (Fase 3) en vez de adivinar.
        """
        from scraping.limpieza import (
            debe_excluirse,
            detectar_marca,
            detectar_tipo,
            extraer_cantidad_y_unidad,
            es_venta_a_granel,
            sugerir_marca_por_eliminacion,
            sugerir_tipo_por_eliminacion,
            termino_coincide,
        )
        from scraping.models import CandidatoProducto, EjecucionScraping
        from scraping.promocion import promover_candidato

        procesados = 0
        creados = 0
        auto_promovidos = 0
        errores = 0
        mensajes = []

        for componente in self.obtener_componentes_a_buscar():
            terminos = list(componente.terminos_busqueda.filter(idioma=self.idioma))
            for termino_obj in terminos:
                try:
                    items_crudos = self.buscar_termino(termino_obj.termino)
                except Exception as exc:  # noqa: BLE001 - un término que falla no debe tirar abajo el resto
                    errores += 1
                    mensajes.append(f"Error buscando {termino_obj.termino!r} ({componente}): {exc}")
                    logger.exception("Fallo buscando término %r en %s", termino_obj.termino, self.spider_name)
                    continue

                for item in items_crudos:
                    procesados += 1
                    nombre_crudo = html.unescape(item.get("nombre_producto", ""))

                    ya_existe = self._refrescar_url_si_cambio(
                        self.fuente.comercio, componente, nombre_crudo, item.get("url_origen", ""),
                    )
                    if ya_existe:
                        continue

                    candidato = CandidatoProducto(
                        comercio=self.fuente.comercio,
                        componente_buscado=componente,
                        nombre_crudo=nombre_crudo,
                        precio_texto=item.get("precio_texto", ""),
                        categoria_sitio=item.get("categoria_sitio", ""),
                        disponible=item.get("disponible", True),
                        en_oferta=item.get("en_oferta", False),
                        precio_original_texto=item.get("precio_original_texto", ""),
                        imagen_url=item.get("imagen_url", ""),
                        url_origen=item.get("url_origen", ""),
                    )

                    if not termino_coincide(nombre_crudo, termino_obj.termino):
                        candidato.estado = CandidatoProducto.Estado.DESCARTADO_AUTOMATICO
                        candidato.motivo_descarte = f"no matchea '{termino_obj.termino}' como palabra"
                        candidato.save()
                        creados += 1
                        continue

                    motivo = debe_excluirse(nombre_crudo, componente)
                    if motivo:
                        candidato.estado = CandidatoProducto.Estado.DESCARTADO_AUTOMATICO
                        candidato.motivo_descarte = motivo
                    else:
                        candidato.marca = detectar_marca(nombre_crudo, pais=self.fuente.comercio.pais)
                        if candidato.marca is None and es_venta_a_granel(nombre_crudo):
                            # Venta "por kilo" (carnicería, fiambrería, panadería,
                            # granel) casi nunca tiene marca real — es la
                            # convención del rubro, no un catálogo incompleto.
                            # Sin esto, nunca podrían auto-promoverse ni
                            # compararse entre comercios.
                            from catalogo.models import Marca

                            candidato.marca, _ = Marca.objects.get_or_create(nombre="Sin marca")
                        candidato.tipo = detectar_tipo(nombre_crudo, componente)
                        if candidato.tipo is None:
                            candidato.tipo = sugerir_tipo_por_eliminacion(
                                nombre_crudo, componente, candidato.marca,
                            )
                        resultado_cantidad = extraer_cantidad_y_unidad(nombre_crudo)
                        if resultado_cantidad:
                            from catalogo.models import UnidadMedida

                            cantidad, abreviatura = resultado_cantidad
                            candidato.cantidad_referencia = cantidad
                            candidato.unidad_medida = UnidadMedida.objects.filter(abreviatura=abreviatura).first()

                        if candidato.marca is None:
                            candidato.marca_sugerida = sugerir_marca_por_eliminacion(
                                nombre_crudo, componente, candidato.tipo,
                            )

                        candidato.estado = CandidatoProducto.Estado.PENDIENTE

                    candidato.save()
                    creados += 1

                    if candidato.estado == CandidatoProducto.Estado.PENDIENTE and promover_candidato(candidato):
                        auto_promovidos += 1

        if self.fuente:
            self.fuente.ultima_ejecucion = timezone.now()
            self.fuente.save(update_fields=["ultima_ejecucion"])

        if ejecucion:
            ejecucion.productos_procesados = procesados
            ejecucion.precios_creados = auto_promovidos
            ejecucion.errores_detectados = errores
            ejecucion.estado = (
                EjecucionScraping.Estado.OK if errores == 0
                else EjecucionScraping.Estado.PARCIAL if creados > 0
                else EjecucionScraping.Estado.ERROR
            )
            ejecucion.mensaje = "\n".join(mensajes[:50] + [f"{creados} candidatos creados, {auto_promovidos} auto-promovidos a Producto."])
            ejecucion.fecha_fin = timezone.now()
            ejecucion.save()

        return ejecucion

    def _ejecutar_descubrimiento_catalogo(self, ejecucion):
        """
        Fase 1 (+1.5) para sitios sin buscador permitido: trae TODO el
        catálogo de una vez (obtener_items_catalogo) y, para cada item,
        prueba contra qué componente de la canasta matchea su término de
        búsqueda (termino_coincide) — el mismo criterio de "palabra
        completa" que en el modo por término, solo que acá se prueba
        contra todos los componentes en vez de saber de antemano cuál se
        buscó. Si no coincide con ninguno, se ignora (no es un producto de
        la canasta). Si el item ya trae marca/tipo/cantidad estructurados
        del propio sitio, se usan directo en vez de las heurísticas.
        """
        from scraping.limpieza import (
            debe_excluirse,
            detectar_marca,
            detectar_tipo,
            es_venta_a_granel,
            extraer_cantidad_y_unidad,
            sugerir_marca_por_eliminacion,
            sugerir_tipo_por_eliminacion,
            termino_coincide,
        )
        from scraping.models import CandidatoProducto, EjecucionScraping
        from scraping.promocion import promover_candidato

        procesados = 0
        creados = 0
        auto_promovidos = 0
        errores = 0
        mensajes = []

        try:
            items_crudos = self.obtener_items_catalogo()
        except Exception as exc:  # noqa: BLE001
            logger.exception("Fallo al obtener el catálogo en %s", self.spider_name)
            if ejecucion:
                ejecucion.estado = EjecucionScraping.Estado.ERROR
                ejecucion.mensaje = f"Error de descarga/parseo: {exc}"
                ejecucion.fecha_fin = timezone.now()
                ejecucion.save()
            raise

        componentes = list(self.obtener_componentes_a_buscar().prefetch_related("terminos_busqueda"))

        for item in items_crudos:
            procesados += 1
            nombre_crudo = html.unescape(item.get("nombre_producto", ""))

            # Puede haber más de un componente cuyo término matchea (ej: varios
            # componentes de queso comparten el término genérico "queijo") —
            # no alcanza con quedarse con el primero que matchea e ignorar el
            # resto: si ESE primero lo termina excluyendo (porque en realidad
            # es de otro tipo de queso, o ni siquiera es queso), hay que
            # seguir probando los demás candidatos antes de descartarlo del
            # todo, para no perder productos reales por el orden en que se
            # evalúan los componentes.
            componente = None
            motivo = None
            for candidato_componente in componentes:
                terminos = [
                    t.termino for t in candidato_componente.terminos_busqueda.all() if t.idioma == self.idioma
                ]
                if not any(termino_coincide(nombre_crudo, t) for t in terminos):
                    continue
                motivo_candidato = debe_excluirse(nombre_crudo, candidato_componente)
                if motivo_candidato is None:
                    componente = candidato_componente
                    motivo = None
                    break
                if componente is None:
                    componente = candidato_componente
                    motivo = motivo_candidato
            if componente is None:
                continue  # no corresponde a ningun componente de la canasta

            ya_existe = self._refrescar_url_si_cambio(
                self.fuente.comercio, componente, nombre_crudo, item.get("url_origen", ""),
            )
            if ya_existe:
                continue

            candidato = CandidatoProducto(
                comercio=self.fuente.comercio,
                componente_buscado=componente,
                nombre_crudo=nombre_crudo,
                precio_texto=item.get("precio_texto", ""),
                categoria_sitio=item.get("categoria_sitio", ""),
                disponible=item.get("disponible", True),
                en_oferta=item.get("en_oferta", False),
                precio_original_texto=item.get("precio_original_texto", ""),
                imagen_url=item.get("imagen_url", ""),
                url_origen=item.get("url_origen", ""),
            )

            if motivo:
                candidato.estado = CandidatoProducto.Estado.DESCARTADO_AUTOMATICO
                candidato.motivo_descarte = motivo
            else:
                marca_texto = item.get("marca_texto")
                if marca_texto:
                    from catalogo.models import Marca

                    candidato.marca = Marca.objects.filter(nombre__iexact=marca_texto).first()
                    if candidato.marca is None:
                        # el sitio ya confirmó la marca de forma estructurada,
                        # no es una simple sugerencia de texto libre — se crea directo.
                        candidato.marca, _ = Marca.objects.get_or_create(nombre=marca_texto)
                else:
                    candidato.marca = detectar_marca(nombre_crudo, pais=self.fuente.comercio.pais)

                if candidato.marca is None and es_venta_a_granel(nombre_crudo):
                    from catalogo.models import Marca

                    candidato.marca, _ = Marca.objects.get_or_create(nombre="Sin marca")

                tipo_texto = item.get("tipo_texto")
                if tipo_texto:
                    from catalogo.models import TipoConocido

                    candidato.tipo, _ = TipoConocido.objects.get_or_create(
                        componente=componente, valor=tipo_texto.lower(),
                    )
                else:
                    candidato.tipo = detectar_tipo(nombre_crudo, componente)
                    if candidato.tipo is None:
                        candidato.tipo = sugerir_tipo_por_eliminacion(nombre_crudo, componente, candidato.marca)

                resultado_cantidad = item.get("cantidad_parseada") or extraer_cantidad_y_unidad(nombre_crudo)
                if resultado_cantidad:
                    from catalogo.models import UnidadMedida

                    cantidad, abreviatura = resultado_cantidad
                    candidato.cantidad_referencia = cantidad
                    candidato.unidad_medida = UnidadMedida.objects.filter(abreviatura=abreviatura).first()

                if candidato.marca is None:
                    candidato.marca_sugerida = sugerir_marca_por_eliminacion(nombre_crudo, componente, candidato.tipo)

                candidato.estado = CandidatoProducto.Estado.PENDIENTE

            candidato.save()
            creados += 1

            if candidato.estado == CandidatoProducto.Estado.PENDIENTE and promover_candidato(candidato):
                auto_promovidos += 1

        if self.fuente:
            self.fuente.ultima_ejecucion = timezone.now()
            self.fuente.save(update_fields=["ultima_ejecucion"])

        if ejecucion:
            ejecucion.productos_procesados = procesados
            ejecucion.precios_creados = auto_promovidos
            ejecucion.errores_detectados = errores
            ejecucion.estado = (
                EjecucionScraping.Estado.OK if errores == 0
                else EjecucionScraping.Estado.PARCIAL if creados > 0
                else EjecucionScraping.Estado.ERROR
            )
            ejecucion.mensaje = "\n".join(mensajes[:50] + [f"{creados} candidatos creados, {auto_promovidos} auto-promovidos a Producto."])
            ejecucion.fecha_fin = timezone.now()
            ejecucion.save()

        return ejecucion
