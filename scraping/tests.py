from decimal import Decimal

from bs4 import BeautifulSoup
from django.test import TestCase
from django.utils import timezone

from catalogo.models import Categoria, Comercio, ComponenteCanasta, Marca, Pais, Producto, Region, TipoConocido, UnidadMedida
from precios.models import Precio
from scraping.models import CandidatoProducto, FuenteScraping
from scraping.promocion import promover_candidato
from scraping.scrapers.base import BaseScraper
from scraping.scrapers.california_supermercados import CaliforniaSupermercadosScraper
from scraping.scrapers.cinco_hermanos import CincoHermanosScraper
from scraping.scrapers.italo import ItaloScraper
from scraping.scrapers.la_anonima import LaAnonimaScraper
from scraping.scrapers.multiexpress import MultiExpressScraper
from scraping.scrapers.stock import StockScraper
from scraping.scrapers.super_muffato import SuperMuffatoScraper
from scraping.scrapers.superseis import SuperseisScraper


class PrecioWooCommerceTests(TestCase):
    """El helper compartido _precio_woocommerce (California y 5 Hermanos lo usan)."""

    def setUp(self):
        self.scraper = CaliforniaSupermercadosScraper()

    def test_sin_oferta(self):
        soup = BeautifulSoup(
            '<div class="price"><span class="woocommerce-Price-amount">$100</span></div>', "lxml",
        )
        self.assertEqual(
            self.scraper._precio_woocommerce(soup),
            {"precio_texto": "$100", "en_oferta": False, "precio_original_texto": ""},
        )

    def test_con_oferta(self):
        html = (
            '<div class="price">'
            '<del><span class="woocommerce-Price-amount">$150</span></del>'
            '<ins><span class="woocommerce-Price-amount">$100</span></ins>'
            "</div>"
        )
        soup = BeautifulSoup(html, "lxml")
        self.assertEqual(
            self.scraper._precio_woocommerce(soup),
            {"precio_texto": "$100", "en_oferta": True, "precio_original_texto": "$150"},
        )

    def test_sin_precio(self):
        soup = BeautifulSoup('<div class="otra-cosa"></div>', "lxml")
        self.assertIsNone(self.scraper._precio_woocommerce(soup))


class CaliforniaListadoTests(TestCase):
    def setUp(self):
        self.scraper = CaliforniaSupermercadosScraper()

    def _tarjeta(self, html):
        return BeautifulSoup(html, "lxml").select_one("li")

    def test_producto_sin_oferta(self):
        card = self._tarjeta(
            '<li class="product product_cat-almacen">'
            '<h2 class="woocommerce-loop-product__title"><a href="/p/1">Arroz Gallo 1kg</a></h2>'
            '<img class="wp-post-image" src="data:image/svg+xml,vacio" data-src="https://x/foto.jpg">'
            '<span class="price"><span class="woocommerce-Price-amount">$100</span></span>'
            "</li>",
        )
        items = self.scraper._items_desde_listado([card], "https://x/")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["precio_texto"], "$100")
        self.assertFalse(items[0]["en_oferta"])
        self.assertEqual(items[0]["precio_original_texto"], "")
        self.assertEqual(items[0]["imagen_url"], "https://x/foto.jpg")

    def test_producto_con_oferta(self):
        card = self._tarjeta(
            '<li class="product">'
            '<h2 class="woocommerce-loop-product__title"><a href="/p/1">Arroz Gallo 1kg</a></h2>'
            '<span class="price">'
            '<del><span class="woocommerce-Price-amount">$150</span></del>'
            '<ins><span class="woocommerce-Price-amount">$100</span></ins>'
            "</span></li>",
        )
        items = self.scraper._items_desde_listado([card], "https://x/")
        self.assertTrue(items[0]["en_oferta"])
        self.assertEqual(items[0]["precio_original_texto"], "$150")


class CincoHermanosListadoTests(TestCase):
    def test_producto_con_oferta(self):
        scraper = CincoHermanosScraper()
        card = BeautifulSoup(
            '<li class="product-col outofstock">'
            '<a class="titulo-card-producto__inner"></a>'
            "</li>",
            "lxml",
        ).select_one("li")
        # sin enlace ".titulo-card-producto a" -> lo ignora (cubre el continue temprano)
        self.assertEqual(scraper._items_desde_listado([card], "https://x/"), [])

        card_valida = BeautifulSoup(
            '<li class="product-col">'
            '<span class="titulo-card-producto"><a href="/p/1">Fideos Matarazzo</a></span>'
            '<div class="porto-tb-featured-image"><img src="https://x/foto.jpg"></div>'
            '<span class="price">'
            '<del><span class="woocommerce-Price-amount">$80</span></del>'
            '<ins><span class="woocommerce-Price-amount">$60</span></ins>'
            "</span></li>",
            "lxml",
        ).select_one("li")
        items = scraper._items_desde_listado([card_valida], "https://x/")
        self.assertEqual(items[0]["precio_texto"], "$60")
        self.assertTrue(items[0]["en_oferta"])
        self.assertEqual(items[0]["precio_original_texto"], "$80")
        self.assertEqual(items[0]["imagen_url"], "https://x/foto.jpg")


class SuperseisTests(TestCase):
    def test_con_y_sin_oferta(self):
        scraper = SuperseisScraper()
        html = (
            '<div class="product-thumb"><div class="image"><a href="/p/1"><img src="https://x/normal.jpg"></a></div>'
            '<h4><a href="/p/1">Arroz normal</a></h4>'
            '<span class="price-normal">₲ 4.200</span></div>'
            '<div class="product-thumb"><div class="image"><a href="/p/2"><img src="https://x/oferta.jpg"></a></div>'
            '<h4><a href="/p/2">Arroz oferta</a></h4>'
            '<span class="price-new">₲ 6.800</span><span class="price-old">₲ 7.700</span></div>'
        )
        scraper.descargar_html = lambda *a, **k: html  # evita el pedido de red real
        items = scraper.buscar_termino("arroz")

        self.assertEqual(len(items), 2)
        normal, oferta = items
        self.assertFalse(normal["en_oferta"])
        self.assertEqual(normal["precio_original_texto"], "")
        self.assertEqual(normal["imagen_url"], "https://x/normal.jpg")
        self.assertTrue(oferta["en_oferta"])
        self.assertEqual(oferta["precio_texto"], "₲ 6.800")
        self.assertEqual(oferta["precio_original_texto"], "₲ 7.700")
        self.assertEqual(oferta["imagen_url"], "https://x/oferta.jpg")


class ItaloTests(TestCase):
    def setUp(self):
        self.scraper = ItaloScraper()

    def test_sin_oferta(self):
        bloque = "'name': 'Arroz Tio Joao 1kg', 'price': 'R$10.85', 'href': '/p/1', 'stock': '5', 'thumb': 'https://x/foto.jpg'"
        item = self.scraper._item_desde_bloque(bloque)
        self.assertEqual(item["precio_texto"], "R$10.85")
        self.assertFalse(item["en_oferta"])
        self.assertEqual(item["precio_original_texto"], "")
        self.assertEqual(item["imagen_url"], "https://x/foto.jpg")

    def test_special_igual_a_price_no_es_oferta(self):
        # 'special' viene SIEMPRE en el bloque real del sitio, tenga o no descuento —
        # si vale lo mismo que 'price' no hay que marcarlo como oferta (bug ya corregido una vez).
        bloque = "'name': 'Arroz Tio Joao 1kg', 'price': 'R$10.85', 'special': 'R$10.85', 'href': '/p/1', 'stock': '5'"
        item = self.scraper._item_desde_bloque(bloque)
        self.assertEqual(item["precio_texto"], "R$10.85")
        self.assertFalse(item["en_oferta"])
        self.assertEqual(item["precio_original_texto"], "")

    def test_con_oferta(self):
        bloque = "'name': 'Arroz Tio Joao 1kg', 'price': 'R$10.85', 'special': 'R$8.90', 'href': '/p/1', 'stock': '5'"
        item = self.scraper._item_desde_bloque(bloque)
        self.assertEqual(item["precio_texto"], "R$8.90")
        self.assertTrue(item["en_oferta"])
        self.assertEqual(item["precio_original_texto"], "R$10.85")


class PromoverCandidatoOfertaTests(TestCase):
    def setUp(self):
        pais = Pais.objects.create(nombre="Argentina", codigo_iso="ARG", moneda="ARS")
        self.comercio = Comercio.objects.create(nombre="Tienda", region=Region.objects.create(nombre="Misiones", pais=pais))
        cat_kg = UnidadMedida.objects.create(nombre="Kilogramo", abreviatura="kg")
        from catalogo.models import Categoria

        componente = ComponenteCanasta.objects.create(nombre="Arroz", categoria=Categoria.objects.create(nombre="Almacén"))
        self.marca = Marca.objects.create(nombre="Gallo")
        self.tipo = TipoConocido.objects.create(componente=componente, valor="largo fino")
        self.componente = componente
        self.kg = cat_kg

    def _candidato(self, **extra):
        return CandidatoProducto.objects.create(
            comercio=self.comercio, componente_buscado=self.componente, nombre_crudo="Arroz Gallo 1kg",
            precio_texto="$100", marca=self.marca, tipo=self.tipo, cantidad_referencia=1, unidad_medida=self.kg,
            **extra,
        )

    def test_promueve_con_oferta(self):
        candidato = self._candidato(en_oferta=True, precio_original_texto="$150")
        self.assertTrue(promover_candidato(candidato))
        precio = Precio.objects.get(producto=candidato.producto)
        self.assertTrue(precio.en_oferta)
        self.assertEqual(precio.precio_original, Decimal("150"))

    def test_promueve_sin_oferta(self):
        candidato = self._candidato()
        self.assertTrue(promover_candidato(candidato))
        precio = Precio.objects.get(producto=candidato.producto)
        self.assertFalse(precio.en_oferta)
        self.assertIsNone(precio.precio_original)

    def test_promueve_con_stock_por_defecto(self):
        candidato = self._candidato()
        self.assertTrue(promover_candidato(candidato))
        self.assertTrue(Precio.objects.get(producto=candidato.producto).disponible)

    def test_promueve_sin_stock(self):
        candidato = self._candidato(disponible=False)
        self.assertTrue(promover_candidato(candidato))
        self.assertFalse(Precio.objects.get(producto=candidato.producto).disponible)

    def test_promueve_con_imagen(self):
        candidato = self._candidato(imagen_url="https://x/foto.jpg")
        self.assertTrue(promover_candidato(candidato))
        self.assertEqual(Precio.objects.get(producto=candidato.producto).imagen_url, "https://x/foto.jpg")

    def test_candidato_con_nombre_distinto_no_se_fusiona_con_producto_existente(self):
        # Dos candidatos que matchean el mismo Producto (misma marca/tipo/cantidad/unidad)
        # en el mismo comercio, pero con nombre crudo distinto (acá agrega "Integral") —
        # típico de productos realmente distintos que caen en el mismo casillero porque
        # al catálogo le falta un TipoConocido más fino (ej: "Café - torrado" sin
        # distinguir sabor). En el mismo comercio el nombre tiene que matchear exacto;
        # si no, el segundo NO debe fusionarse solo: queda pendiente para revisión manual.
        primero = self._candidato()
        self.assertTrue(promover_candidato(primero))

        segundo = CandidatoProducto.objects.create(
            comercio=self.comercio, componente_buscado=self.componente, nombre_crudo="Arroz Gallo 1kg Integral",
            precio_texto="$130", marca=self.marca, tipo=self.tipo, cantidad_referencia=1, unidad_medida=self.kg,
        )
        self.assertFalse(promover_candidato(segundo))
        self.assertIsNone(segundo.producto)
        self.assertEqual(segundo.estado, CandidatoProducto.Estado.PENDIENTE)
        self.assertTrue(segundo.motivo_descarte)
        self.assertEqual(Precio.objects.filter(producto=primero.producto, comercio=self.comercio).count(), 1)

    def test_segundo_candidato_con_mismo_nombre_no_duplica_precio_del_dia(self):
        # Mismo nombre crudo (exacto, es decir el MISMO producto real) matcheado dos
        # veces en el mismo comercio el mismo día — ej: una recorrida que lo vuelve a
        # traer por otro término de búsqueda. Acá sí es el mismo producto, no debe
        # bloquearse por nombre, pero tampoco debe sumar un segundo precio ese día.
        primero = self._candidato()
        self.assertTrue(promover_candidato(primero))
        self.assertEqual(Precio.objects.filter(producto=primero.producto, comercio=self.comercio).count(), 1)

        segundo = CandidatoProducto.objects.create(
            comercio=self.comercio, componente_buscado=self.componente, nombre_crudo="Arroz Gallo 1kg",
            precio_texto="$130", marca=self.marca, tipo=self.tipo, cantidad_referencia=1, unidad_medida=self.kg,
        )
        self.assertTrue(promover_candidato(segundo))
        self.assertEqual(segundo.producto_id, primero.producto_id)
        self.assertEqual(Precio.objects.filter(producto=primero.producto, comercio=self.comercio).count(), 1)
        self.assertEqual(Precio.objects.get(producto=primero.producto, comercio=self.comercio).precio, Decimal("100"))


class CaliforniaLeerPrecioActualTests(TestCase):
    def test_lee_precio_de_la_pagina_directa(self):
        scraper = CaliforniaSupermercadosScraper()
        html = (
            '<div class="woocommerce-product-gallery">'
            '<img class="wp-post-image" src="data:image/svg+xml,vacio" data-src="https://x/foto-real.jpg" itemprop="image">'
            "</div>"
            '<div class="summary entry-summary">'
            '<h1 class="product_title">Arroz Gallo 1kg</h1>'
            '<p class="price"><span class="woocommerce-Price-amount">$100</span></p>'
            '<div class="stock in-stock">En stock</div>'
            "</div>"
            # "productos relacionados": misma clase, tiene que ignorarse (no está en la galería)
            '<li class="product"><img class="wp-post-image" src="data:image/svg+xml,vacio" data-src="https://x/otro-producto.jpg"></li>'
        )
        scraper.descargar_html = lambda *a, **k: html
        item = scraper.leer_precio_actual("https://x/producto/1/")
        self.assertEqual(item["precio_texto"], "$100")
        self.assertTrue(item["disponible"])
        self.assertEqual(item["imagen_url"], "https://x/foto-real.jpg")

    def test_sin_bloque_de_producto_no_rompe(self):
        scraper = CaliforniaSupermercadosScraper()
        scraper.descargar_html = lambda *a, **k: "<html><body>404</body></html>"
        self.assertIsNone(scraper.leer_precio_actual("https://x/producto/1/"))


class CincoHermanosLeerPrecioActualTests(TestCase):
    def test_lee_precio_de_la_pagina_directa(self):
        scraper = CincoHermanosScraper()
        html = (
            '<html><body><div id="product-123">'
            '<h1 class="product_title">Fideos Matarazzo</h1>'
            '<span class="price"><span class="woocommerce-Price-amount">$60</span></span>'
            "</div>"
            '<div class="woocommerce-product-gallery">'
            '<img class="wp-post-image" src="https://x/foto-real.jpg">'
            "</div>"
            "</body></html>"
        )
        scraper.descargar_html = lambda *a, **k: html
        item = scraper.leer_precio_actual("https://x/producto/2/")
        self.assertEqual(item["precio_texto"], "$60")
        self.assertTrue(item["disponible"])
        self.assertEqual(item["imagen_url"], "https://x/foto-real.jpg")


class SuperseisLeerPrecioActualTests(TestCase):
    def test_sin_oferta(self):
        scraper = SuperseisScraper()
        html = (
            '<script type="application/ld+json">'
            '{"@type":"Product","image":"https://x/foto.jpg","offers":{"price":"4200","priceCurrency":"PYG",'
            '"availability":"https://schema.org/InStock"}}'
            "</script>"
        )
        scraper.descargar_html = lambda *a, **k: html
        item = scraper.leer_precio_actual("https://x/product/1")
        self.assertEqual(item["precio_texto"], "4200")
        self.assertFalse(item["en_oferta"])
        self.assertTrue(item["disponible"])
        self.assertEqual(item["imagen_url"], "https://x/foto.jpg")

    def test_con_oferta(self):
        scraper = SuperseisScraper()
        html = (
            '<script type="application/ld+json">'
            '{"@type":"Product","offers":{"price":"6800","priceCurrency":"PYG",'
            '"availability":"https://schema.org/InStock","priceSpecification":{"price":"7700"}}}'
            "</script>"
        )
        scraper.descargar_html = lambda *a, **k: html
        item = scraper.leer_precio_actual("https://x/product/2")
        self.assertEqual(item["precio_texto"], "6800")
        self.assertTrue(item["en_oferta"])
        self.assertEqual(item["precio_original_texto"], "7700")

    def test_sin_json_ld_no_rompe(self):
        scraper = SuperseisScraper()
        scraper.descargar_html = lambda *a, **k: "<html></html>"
        self.assertIsNone(scraper.leer_precio_actual("https://x/product/3"))


class ItaloLeerPrecioActualTests(TestCase):
    def test_sin_oferta(self):
        scraper = ItaloScraper()
        html = (
            '<div class="product-price"><span class="current-price">R$10,85</span></div>'
            '<img alt="product image" src="https://x/foto.jpg">'
            "<script>plus_product('363405', '1.00000000', '34.000')</script>"
        )
        scraper.descargar_html = lambda *a, **k: html
        item = scraper.leer_precio_actual("https://x/arroz-zaeli-agulha-1kg-363405")
        self.assertEqual(item["precio_texto"], "R$10,85")
        self.assertFalse(item["en_oferta"])
        self.assertTrue(item["disponible"])
        self.assertEqual(item["imagen_url"], "https://x/foto.jpg")

    def test_con_oferta_y_sin_stock(self):
        scraper = ItaloScraper()
        html = (
            '<div class="product-price"><span class="old-price">R$24,79</span>'
            '<span class="current-price">R$19,91</span></div>'
            "<script>plus_product('329100', '1.00000000', '0.000')</script>"
        )
        scraper.descargar_html = lambda *a, **k: html
        item = scraper.leer_precio_actual("https://x/arroz-branco-tio-urbano-5kg-329100")
        self.assertEqual(item["precio_texto"], "R$19,91")
        self.assertTrue(item["en_oferta"])
        self.assertEqual(item["precio_original_texto"], "R$24,79")
        self.assertFalse(item["disponible"])


class _ScraperFalso(BaseScraper):
    """Scraper mínimo para testear la orquestación de actualizar_precios() sin red."""

    spider_name = "falso"
    SOPORTA_ACTUALIZACION_PRECIOS = True

    def __init__(self, fuente=None, respuestas=None):
        super().__init__(fuente=fuente)
        self.respuestas = respuestas or {}

    def leer_precio_actual(self, url):
        return self.respuestas.get(url)


class ActualizarPreciosTests(TestCase):
    def setUp(self):
        pais = Pais.objects.create(nombre="Argentina", codigo_iso="ARG", moneda="ARS")
        self.comercio = Comercio.objects.create(nombre="Tienda", region=Region.objects.create(nombre="Misiones", pais=pais))
        self.fuente = FuenteScraping.objects.create(comercio=self.comercio, spider_name="falso")
        kg = UnidadMedida.objects.create(nombre="Kilogramo", abreviatura="kg")
        componente = ComponenteCanasta.objects.create(nombre="Arroz", categoria=Categoria.objects.create(nombre="Almacén"))
        marca = Marca.objects.create(nombre="Gallo")
        tipo = TipoConocido.objects.create(componente=componente, valor="largo fino")
        self.producto = Producto.objects.create(
            nombre="Arroz Gallo 1kg", slug="arroz-gallo-1kg", componente=componente, marca=marca, tipo=tipo,
            cantidad_referencia=1, unidad_medida=kg,
        )
        self.candidato = CandidatoProducto.objects.create(
            comercio=self.comercio, componente_buscado=componente, nombre_crudo="Arroz Gallo 1kg",
            precio_texto="$100", estado=CandidatoProducto.Estado.APROBADO, producto=self.producto,
            url_origen="https://x/producto/1",
        )

    def test_crea_precio_nuevo_con_la_fecha_de_hoy(self):
        scraper = _ScraperFalso(fuente=self.fuente, respuestas={
            "https://x/producto/1": {"precio_texto": "$120", "disponible": True, "en_oferta": False},
        })
        ejecucion = scraper.actualizar_precios()
        self.assertEqual(ejecucion.precios_creados, 1)
        self.assertEqual(ejecucion.productos_procesados, 1)
        precio = Precio.objects.get(producto=self.producto)
        self.assertEqual(precio.precio, Decimal("120"))
        # .date() directo daría la fecha en UTC, no en la zona horaria del proyecto (America/Argentina/
        # Buenos_Aires) — cerca de la medianoche UTC pueden diferir del día local; hay que convertir antes.
        self.assertEqual(timezone.localtime(precio.fecha_relevamiento).date(), timezone.localdate())

    def test_no_duplica_si_ya_hay_un_precio_de_hoy(self):
        Precio.objects.create(
            producto=self.producto, comercio=self.comercio, precio=100, moneda="ARS", fecha_relevamiento=timezone.now(),
        )
        scraper = _ScraperFalso(fuente=self.fuente, respuestas={"https://x/producto/1": {"precio_texto": "$999"}})
        ejecucion = scraper.actualizar_precios()
        self.assertEqual(ejecucion.precios_creados, 0)
        self.assertEqual(Precio.objects.filter(producto=self.producto).count(), 1)

    def test_usa_la_imagen_fresca_del_item(self):
        scraper = _ScraperFalso(fuente=self.fuente, respuestas={
            "https://x/producto/1": {"precio_texto": "$120", "imagen_url": "https://x/nueva.jpg"},
        })
        scraper.actualizar_precios()
        self.assertEqual(Precio.objects.get(producto=self.producto).imagen_url, "https://x/nueva.jpg")

    def test_si_el_item_no_trae_imagen_usa_la_del_candidato(self):
        self.candidato.imagen_url = "https://x/vieja.jpg"
        self.candidato.save(update_fields=["imagen_url"])
        scraper = _ScraperFalso(fuente=self.fuente, respuestas={"https://x/producto/1": {"precio_texto": "$120"}})
        scraper.actualizar_precios()
        self.assertEqual(Precio.objects.get(producto=self.producto).imagen_url, "https://x/vieja.jpg")

    def test_no_se_pudo_leer_cuenta_como_error_y_no_rompe(self):
        scraper = _ScraperFalso(fuente=self.fuente, respuestas={})  # None -> no se pudo leer
        ejecucion = scraper.actualizar_precios()
        self.assertEqual(ejecucion.errores_detectados, 1)
        self.assertEqual(ejecucion.precios_creados, 0)

    def test_no_toca_candidatos_de_otro_comercio_ni_sin_promover(self):
        otro_comercio = Comercio.objects.create(nombre="Otra", region=self.comercio.region)
        CandidatoProducto.objects.create(
            comercio=otro_comercio, componente_buscado=self.candidato.componente_buscado, nombre_crudo="Otro",
            precio_texto="$1", estado=CandidatoProducto.Estado.APROBADO, producto=self.producto, url_origen="https://otro/1",
        )
        CandidatoProducto.objects.create(
            comercio=self.comercio, componente_buscado=self.candidato.componente_buscado, nombre_crudo="Pendiente",
            precio_texto="$1", url_origen="https://x/producto/2",  # sin promover, no tiene producto
        )
        scraper = _ScraperFalso(fuente=self.fuente, respuestas={
            "https://x/producto/1": {"precio_texto": "$120"},
        })
        ejecucion = scraper.actualizar_precios()
        self.assertEqual(ejecucion.productos_procesados, 1)  # ni "otro" ni el pendiente


class LaAnonimaItemDesdeProductoTests(TestCase):
    """priceSpecification viene SIEMPRE en el JSON-LD; solo es oferta real si difiere de price."""

    def _json_ld(self, precio_vigente, precio_lista):
        return (
            '<script type="application/ld+json">'
            '{"@type":"Product","sku":"1766272","name":"Yerba Mate Amanda 1kg","image":"https://x/foto.jpg",'
            '"brand":{"name":"Amanda"},'
            '"offers":{"price":%s,"priceCurrency":"ARS","availability":"https://schema.org/InStock",'
            '"priceSpecification":{"price":%s},"url":"https://x/p/1"}}'
            "</script>"
        ) % (precio_vigente, precio_lista)

    def test_con_oferta_real(self):
        scraper = LaAnonimaScraper()
        scraper.descargar_html = lambda *a, **k: self._json_ld(3290, 5400)
        item = scraper._item_desde_producto("https://x/p/1")
        self.assertTrue(item["en_oferta"])
        self.assertEqual(item["precio_texto"], "3290")
        self.assertEqual(item["precio_original_texto"], "5400")
        self.assertEqual(item["imagen_url"], "https://x/foto.jpg")
        self.assertEqual(item["marca_texto"], "Amanda")

    def test_pricespecification_igual_no_es_oferta(self):
        scraper = LaAnonimaScraper()
        scraper.descargar_html = lambda *a, **k: self._json_ld(3950, 3950)
        item = scraper._item_desde_producto("https://x/p/1")
        self.assertFalse(item["en_oferta"])
        self.assertEqual(item["precio_original_texto"], "")

    def test_leer_precio_actual_usa_el_mismo_parser(self):
        scraper = LaAnonimaScraper()
        scraper.descargar_html = lambda *a, **k: self._json_ld(3290, 5400)
        item = scraper.leer_precio_actual("https://x/p/1")
        self.assertEqual(item["precio_texto"], "3290")

    def test_sin_json_ld_no_rompe(self):
        scraper = LaAnonimaScraper()
        scraper.descargar_html = lambda *a, **k: "<html></html>"
        self.assertIsNone(scraper._item_desde_producto("https://x/p/1"))


class LaAnonimaObtenerItemsCatalogoTests(TestCase):
    def test_filtra_por_termino_antes_de_visitar_cada_pagina(self):
        from catalogo.models import Categoria

        pais = Pais.objects.create(nombre="Argentina", codigo_iso="ARG", moneda="ARS")
        Comercio.objects.create(nombre="La Anónima", region=Region.objects.create(nombre="Misiones", pais=pais))
        componente = ComponenteCanasta.objects.create(nombre="Yerba", categoria=Categoria.objects.create(nombre="Almacén"))
        componente.terminos_busqueda.create(termino="yerba", idioma="es")

        scraper = LaAnonimaScraper()
        sitemap = (
            "<urlset>"
            "<url><loc>https://x/yerba-mate-amanda-1kg/art_111/</loc></url>"
            "<url><loc>https://x/pantuflas-invierno/art_222/</loc></url>"  # no matchea ningún término, se ignora
            "</urlset>"
        )
        pedidos = []

        def descargar_falso(url=None):
            pedidos.append(url)
            if "sitemap-productos" in (url or ""):
                return sitemap
            return (
                '<script type="application/ld+json">'
                '{"@type":"Product","name":"Yerba Mate Amanda","offers":{"price":3290,'
                '"availability":"https://schema.org/InStock"}}'
                "</script>"
            )

        scraper.descargar_html = descargar_falso
        items = scraper.obtener_items_catalogo()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["nombre_producto"], "Yerba Mate Amanda")
        # solo se pidió el sitemap + la URL que sí matcheó "yerba" (no la de pantuflas)
        self.assertEqual(len(pedidos), 2)


class _ScraperModoDirectoFalso(BaseScraper):
    """Scraper mínimo en modo directo (sin USA_DESCUBRIMIENTO/USA_DESCUBRIMIENTO_CATALOGO)."""

    spider_name = "falso_directo"

    def __init__(self, fuente=None, items=None):
        super().__init__(fuente=fuente)
        self.items = items or []

    def obtener_items(self):
        return self.items


class ModoDirectoOfertaTests(TestCase):
    """El camino "modo directo" de ejecutar() también debe guardar oferta/stock/imagen (ya no lo usa
    ningún scraper real — La Anónima migró a descubrimiento por catálogo — pero el camino sigue
    existiendo en BaseScraper por si algún scraper futuro lo necesita)."""

    def setUp(self):
        pais = Pais.objects.create(nombre="Argentina", codigo_iso="ARG", moneda="ARS")
        self.comercio = Comercio.objects.create(nombre="Tienda", region=Region.objects.create(nombre="Misiones", pais=pais))
        self.fuente = FuenteScraping.objects.create(comercio=self.comercio, spider_name="falso_directo")
        kg = UnidadMedida.objects.create(nombre="Kilogramo", abreviatura="kg")
        componente = ComponenteCanasta.objects.create(nombre="Yerba", categoria=Categoria.objects.create(nombre="Almacén"))
        marca = Marca.objects.create(nombre="Amanda")
        tipo = TipoConocido.objects.create(componente=componente, valor="tradicional")
        self.producto = Producto.objects.create(
            nombre="Yerba Amanda 1kg", slug="yerba-amanda-1kg", componente=componente, marca=marca, tipo=tipo,
            cantidad_referencia=1, unidad_medida=kg,
        )

    def test_guarda_oferta_en_modo_directo(self):
        scraper = _ScraperModoDirectoFalso(fuente=self.fuente, items=[{
            "nombre_producto": "Yerba Amanda 1kg", "producto": self.producto,
            "precio_texto": "3290", "en_oferta": True, "precio_original_texto": "5400",
            "moneda": "ARS", "disponible": True, "url_origen": "https://x/p/1",
        }])
        scraper.ejecutar()
        precio = Precio.objects.get(producto=self.producto)
        self.assertTrue(precio.en_oferta)
        self.assertEqual(precio.precio_original, Decimal("5400"))

    def test_sin_oferta_en_modo_directo(self):
        scraper = _ScraperModoDirectoFalso(fuente=self.fuente, items=[{
            "nombre_producto": "Yerba Amanda 1kg", "producto": self.producto,
            "precio_texto": "3950", "moneda": "ARS", "disponible": True, "url_origen": "https://x/p/1",
        }])
        scraper.ejecutar()
        precio = Precio.objects.get(producto=self.producto)
        self.assertFalse(precio.en_oferta)
        self.assertIsNone(precio.precio_original)

    def test_guarda_imagen_en_modo_directo(self):
        scraper = _ScraperModoDirectoFalso(fuente=self.fuente, items=[{
            "nombre_producto": "Yerba Amanda 1kg", "producto": self.producto,
            "precio_texto": "3950", "moneda": "ARS", "disponible": True, "url_origen": "https://x/p/1",
            "imagen_url": "https://x/foto.jpg",
        }])
        scraper.ejecutar()
        self.assertEqual(Precio.objects.get(producto=self.producto).imagen_url, "https://x/foto.jpg")


class SuperMuffatoLeerPrecioActualTests(TestCase):
    """El precio de lista vive en un bloque de estado interno de VTEX, aparte del JSON-LD."""

    def _html(self, precio_vigente, disponible=True, list_price=None):
        json_ld = (
            '{"@type":"Product","name":"Arroz Teste 5kg","brand":{"name":"Marca"},"image":"https://x/foto.jpg",'
            '"offers":{"offers":[{"price":%s,"availability":"https://schema.org/%s"}]}}'
        ) % (precio_vigente, "InStock" if disponible else "OutOfStock")
        html = f'<script type="application/ld+json">{json_ld}</script>'
        if list_price is not None:
            html += (
                '"x.priceRange.sellingPrice":{"highPrice":%s,"lowPrice":%s},'
                '"x.priceRange.listPrice":{"highPrice":%s,"lowPrice":%s}'
            ) % (precio_vigente, precio_vigente, list_price, list_price)
        return html

    def test_sin_oferta(self):
        scraper = SuperMuffatoScraper()
        scraper.descargar_html = lambda *a, **k: self._html(24.6, list_price=24.6)
        item = scraper.leer_precio_actual("https://x/p/1")
        self.assertEqual(item["precio_texto"], "24.6")
        self.assertFalse(item["en_oferta"])
        self.assertTrue(item["disponible"])
        self.assertEqual(item["imagen_url"], "https://x/foto.jpg")

    def test_con_oferta(self):
        scraper = SuperMuffatoScraper()
        scraper.descargar_html = lambda *a, **k: self._html(20.8, list_price=26.8)
        item = scraper.leer_precio_actual("https://x/p/1")
        self.assertEqual(item["precio_texto"], "20.8")
        self.assertTrue(item["en_oferta"])
        self.assertEqual(item["precio_original_texto"], "26.8")

    def test_sin_bloque_de_precios_no_es_oferta(self):
        scraper = SuperMuffatoScraper()
        scraper.descargar_html = lambda *a, **k: self._html(24.6)  # sin listPrice/sellingPrice
        item = scraper.leer_precio_actual("https://x/p/1")
        self.assertFalse(item["en_oferta"])

    def test_sin_stock(self):
        scraper = SuperMuffatoScraper()
        scraper.descargar_html = lambda *a, **k: self._html(24.6, disponible=False)
        item = scraper.leer_precio_actual("https://x/p/1")
        self.assertFalse(item["disponible"])


class StockListadoTests(TestCase):
    def test_lee_imagen_de_la_tarjeta(self):
        scraper = StockScraper()
        card = BeautifulSoup(
            '<div class="product-item">'
            '<a class="product-title-link" href="/p/1">Arroz</a>'
            '<span class="productPrice"><span class="price-label"> 4.200</span></span>'
            '<div class="picture"><img src="https://x/foto.jpg"></div>'
            "</div>",
            "lxml",
        ).select_one(".product-item")
        item = scraper._item_desde_tarjeta(card, "https://x/busqueda")
        self.assertEqual(item["imagen_url"], "https://x/foto.jpg")


class StockLeerPrecioActualTests(TestCase):
    def test_con_stock(self):
        scraper = StockScraper()
        html = (
            '<div class="price" itemprop="price">'
            '<span class="productPrice"><span class="price-gs">Gs </span>   2.850</span>'
            "</div>"
            '<div class="productvariantaddtocartbutton" onclick="addToCartDetail()">AGREGAR</div>'
            # "también compraron": misma clase ".picture", tiene que ignorarse
            '<div class="picture"><img src="https://x/otro-producto.jpg"></div>'
            '<div class="ubislider-inner"><img src="https://x/foto-real.jpg"></div>'
        )
        scraper.descargar_html = lambda *a, **k: html
        item = scraper.leer_precio_actual("https://x/p/1")
        self.assertIn("2.850", item["precio_texto"])
        self.assertTrue(item["disponible"])
        self.assertEqual(item["imagen_url"], "https://x/foto-real.jpg")

    def test_sin_stock(self):
        scraper = StockScraper()
        html = (
            '<div class="price" itemprop="price">'
            '<span class="productPrice"><span class="price-gs">Gs </span>   2.850</span>'
            "</div>"
        )
        scraper.descargar_html = lambda *a, **k: html
        item = scraper.leer_precio_actual("https://x/p/1")
        self.assertFalse(item["disponible"])

    def test_sin_precio_no_rompe(self):
        scraper = StockScraper()
        scraper.descargar_html = lambda *a, **k: "<html></html>"
        self.assertIsNone(scraper.leer_precio_actual("https://x/p/1"))


class MultiExpressListadoTests(TestCase):
    def test_arma_url_absoluta_desde_data_src_relativo(self):
        scraper = MultiExpressScraper()
        tarjeta = BeautifulSoup(
            '<div class="boxPrd">'
            '<img id="18250" price="1326.00" data-src="images/products/foto.png">'
            '<p class="pStyle">Arroz</p>'
            "</div>",
            "lxml",
        ).select_one(".boxPrd")
        item = scraper._item_desde_tarjeta(tarjeta, "https://multiexpressonline.com/results_search.php?cat=1", "Almacén")
        self.assertEqual(item["imagen_url"], "https://multiexpressonline.com/images/products/foto.png")


class MultiExpressLeerPrecioActualTests(TestCase):
    def test_lee_precio_y_cachea_la_categoria(self):
        scraper = MultiExpressScraper()
        scraper._iniciar_sesion = lambda: None  # evita el login real
        html_categoria = (
            '<div class="boxPrd"><img id="18250" price="1326.00" title="Arroz" data-src="images/products/a.png"></div>'
            '<div class="boxPrd"><img id="99999" price="500.00" title="Otro" data-src="images/products/b.png"></div>'
        )
        llamadas = []

        def descargar_falso(url=None):
            llamadas.append(url)
            return html_categoria

        scraper.descargar_html = descargar_falso

        item1 = scraper.leer_precio_actual("https://x/cat=1#18250")
        item2 = scraper.leer_precio_actual("https://x/cat=1#99999")
        self.assertEqual(item1["precio_texto"], "1326.00")
        self.assertEqual(item2["precio_texto"], "500.00")
        self.assertEqual(item1["imagen_url"], "https://multiexpressonline.com/images/products/a.png")
        self.assertEqual(len(llamadas), 1)  # la categoría se cacheó, no se pidió dos veces

    def test_sin_ancla_no_rompe(self):
        scraper = MultiExpressScraper()
        self.assertIsNone(scraper.leer_precio_actual("https://x/cat=1"))

    def test_id_no_encontrado(self):
        scraper = MultiExpressScraper()
        scraper._iniciar_sesion = lambda: None
        scraper.descargar_html = lambda *a, **k: "<div></div>"
        self.assertIsNone(scraper.leer_precio_actual("https://x/cat=1#123"))
