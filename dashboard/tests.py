from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from catalogo.models import Categoria, Comercio, ComponenteCanasta, Marca, Pais, Producto, Region, TipoConocido, UnidadMedida
from precios.models import Cotizacion, Precio

from .busqueda import Filtros, buscar, filtros_desde_parametros
from .canasta import promedio_por_componente

TASAS = {"USD": Decimal(1), "ARS": Decimal(1500), "PYG": Decimal(6000)}


class BusquedaTests(TestCase):
    def setUp(self):
        arg = Pais.objects.create(nombre="Argentina", codigo_iso="ARG", moneda="ARS")
        pry = Pais.objects.create(nombre="Paraguay", codigo_iso="PRY", moneda="PYG")
        self.tienda_arg = Comercio.objects.create(nombre="Tienda AR", region=Region.objects.create(nombre="Misiones", pais=arg))
        self.tienda_pry = Comercio.objects.create(nombre="Tienda PY", region=Region.objects.create(nombre="Encarnación", pais=pry))
        cat = Categoria.objects.create(nombre="Almacén")
        self.arroz = ComponenteCanasta.objects.create(nombre="Arroz", categoria=cat)
        self.fideos = ComponenteCanasta.objects.create(nombre="Fideos", categoria=cat)
        g = UnidadMedida.objects.create(nombre="Gramo", abreviatura="g")
        kg = UnidadMedida.objects.create(nombre="Kilogramo", abreviatura="kg")
        marca = Marca.objects.create(nombre="Gallo")
        self.a1 = Producto.objects.create(nombre="Arroz Gallo 1kg", slug="a1", componente=self.arroz, unidad_medida=kg, cantidad_referencia=1, marca=marca)
        self.a500 = Producto.objects.create(nombre="Arroz Otra 500g", slug="a500", componente=self.arroz, unidad_medida=g, cantidad_referencia=500)
        self.f = Producto.objects.create(nombre="Fideos 500g", slug="f", componente=self.fideos, unidad_medida=g, cantidad_referencia=500)
        ahora = timezone.now()
        Precio.objects.create(producto=self.a1, comercio=self.tienda_arg, precio=1500, moneda="ARS", fecha_relevamiento=ahora)
        Precio.objects.create(producto=self.a500, comercio=self.tienda_pry, precio=3000, moneda="PYG", fecha_relevamiento=ahora)
        Precio.objects.create(producto=self.f, comercio=self.tienda_arg, precio=900, moneda="ARS", fecha_relevamiento=ahora, disponible=False)

    def test_sin_filtro_no_trae_nada(self):
        self.assertEqual(buscar(Filtros(), TASAS).count(), 0)

    def test_filtra_por_componente_y_compara_por_kilo(self):
        resultado = list(buscar(Filtros(componente=self.arroz.id), TASAS))
        self.assertEqual(len(resultado), 2)
        # 1 kg a 1500 ARS = 1500 ARS/kg; 500 g a 3000 PYG = 6000 PYG/kg = 1500 ARS/kg
        por_kilo = {p.producto.slug: round(p.precio_por_base) for p in resultado}
        self.assertEqual(por_kilo, {"a1": 1500, "a500": 1500})

    def test_orden_de_mayor_a_menor_por_precio_de_gondola(self):
        resultado = buscar(Filtros(componente=self.arroz.id, orden="precio_desc"), TASAS)
        # gondola: 1500 ARS vs 3000 PYG (= 750 ARS)
        self.assertEqual([p.producto.slug for p in resultado], ["a1", "a500"])

    def test_solo_stock_por_defecto(self):
        self.assertEqual(buscar(Filtros(componente=self.fideos.id), TASAS).count(), 0)
        self.assertEqual(buscar(Filtros(componente=self.fideos.id, solo_stock=False), TASAS).count(), 1)

    def test_filtra_por_pais_marca_y_texto(self):
        self.assertEqual([p.producto.slug for p in buscar(Filtros(pais=self.tienda_pry.region.pais_id), TASAS)], ["a500"])
        self.assertEqual([p.producto.slug for p in buscar(Filtros(marca=self.a1.marca_id), TASAS)], ["a1"])
        self.assertEqual([p.producto.slug for p in buscar(Filtros(texto="gallo 1kg"), TASAS)], ["a1"])

    def test_solo_el_ultimo_precio(self):
        Precio.objects.create(
            producto=self.a1, comercio=self.tienda_arg, precio=9999, moneda="ARS",
            fecha_relevamiento=timezone.now() - timedelta(days=3),
        )
        self.assertEqual(buscar(Filtros(componente=self.arroz.id), TASAS).filter(producto=self.a1).count(), 1)

    def test_parametros_invalidos_se_ignoran(self):
        f = filtros_desde_parametros({"componente": "abc", "moneda": "xxx", "orden": "raro", "familia": "z"}, TASAS)
        self.assertEqual((f.componente, f.moneda, f.orden, f.familia), (None, "ARS", "base_asc", ""))


class ApiTests(TestCase):
    def test_api_sin_filtro(self):
        r = self.client.get(reverse("dashboard:api_buscar"))
        self.assertEqual(r.json()["hay_filtro"], False)

    def test_pagina_principal_carga(self):
        Cotizacion.objects.create(moneda="ARS", unidades_por_usd=1500, fecha=timezone.now().date())
        self.assertEqual(self.client.get(reverse("dashboard:index")).status_code, 200)


class PromedioPorComponenteTests(TestCase):
    def setUp(self):
        Cotizacion.objects.create(moneda="ARS", unidades_por_usd=1500, fecha=timezone.now().date())
        Cotizacion.objects.create(moneda="PYG", unidades_por_usd=6000, fecha=timezone.now().date())
        arg = Pais.objects.create(nombre="Argentina", codigo_iso="ARG", moneda="ARS")
        pry = Pais.objects.create(nombre="Paraguay", codigo_iso="PRY", moneda="PYG")
        self.ar = Comercio.objects.create(nombre="Tienda AR", region=Region.objects.create(nombre="Misiones", pais=arg))
        self.py = Comercio.objects.create(nombre="Tienda PY", region=Region.objects.create(nombre="Encarnación", pais=pry))
        cat = Categoria.objects.create(nombre="Almacén")
        kg = UnidadMedida.objects.create(nombre="Kilogramo", abreviatura="kg")
        g = UnidadMedida.objects.create(nombre="Gramo", abreviatura="g")
        self.arroz = ComponenteCanasta.objects.create(nombre="Arroz", categoria=cat)
        self.sal = ComponenteCanasta.objects.create(nombre="Sal", categoria=cat)  # solo está en Argentina
        ahora = timezone.now()

        def cargar(nombre, comp, unidad, cantidad, comercio, valor, moneda, disponible=True):
            producto = Producto.objects.create(nombre=nombre, slug=nombre.lower().replace(" ", "-"), componente=comp, unidad_medida=unidad, cantidad_referencia=cantidad)
            Precio.objects.create(producto=producto, comercio=comercio, precio=valor, moneda=moneda, fecha_relevamiento=ahora, disponible=disponible)

        cargar("Arroz AR 1kg", self.arroz, kg, 1, self.ar, 1500, "ARS")   # 1500 ARS/kg
        cargar("Arroz AR caro", self.arroz, kg, 1, self.ar, 3000, "ARS")  # 3000 ARS/kg
        cargar("Arroz PY 5kg", self.arroz, kg, 5, self.py, 15000, "PYG")  # 3000 PYG/kg = 750 ARS/kg
        cargar("Sal AR 1kg", self.sal, kg, 1, self.ar, 600, "ARS")

        self.integral = TipoConocido.objects.create(componente=self.arroz, valor="integral")
        Producto.objects.filter(nombre="Arroz AR caro").update(tipo=self.integral)

    def test_promedia_por_kilo_entre_todos_los_comercios(self):
        r = promedio_por_componente("ARS")
        filas = {f["componente"]: f for f in r["filas"]}
        self.assertAlmostEqual(filas["Arroz"]["promedio"], (1500 + 3000 + 750) / 3, places=2)
        self.assertEqual(filas["Arroz"]["productos"], 3)
        self.assertEqual(filas["Sal"]["promedio"], 600.0)

    def test_filtra_por_comercio(self):
        r = promedio_por_componente("ARS", comercio_id=self.ar.id)
        filas = {f["componente"]: f for f in r["filas"]}
        self.assertEqual(filas["Arroz"]["promedio"], 2250.0)  # (1500 + 3000) / 2, sin el de Paraguay
        self.assertEqual(filas["Arroz"]["productos"], 2)

    def test_filtra_por_componente(self):
        r = promedio_por_componente("ARS", componente_id=self.sal.id)
        self.assertEqual([f["componente"] for f in r["filas"]], ["Sal"])

    def test_filtra_por_tipo(self):
        r = promedio_por_componente("ARS", tipo_id=self.integral.id)
        filas = {f["componente"]: f for f in r["filas"]}
        self.assertEqual(filas["Arroz"]["promedio"], 3000.0)  # solo "Arroz AR caro", que es integral
        self.assertEqual(filas["Arroz"]["productos"], 1)

    def test_api_tipos(self):
        r = self.client.get(reverse("dashboard:api_tipos"), {"componente": self.arroz.id, "q": "inte"})
        self.assertEqual(r.json()["tipos"], [{"id": self.integral.id, "valor": "integral"}])
        # sin componente, o con texto muy corto, no devuelve nada
        self.assertEqual(self.client.get(reverse("dashboard:api_tipos"), {"q": "inte"}).json()["tipos"], [])
        self.assertEqual(
            self.client.get(reverse("dashboard:api_tipos"), {"componente": self.arroz.id, "q": "i"}).json()["tipos"], [],
        )

    def test_ignora_sin_stock(self):
        Precio.objects.filter(producto__nombre="Sal AR 1kg").update(disponible=False)
        r = promedio_por_componente("ARS")
        self.assertNotIn("Sal", {f["componente"] for f in r["filas"]})

    def test_ignora_presentaciones_absurdas(self):
        kg = UnidadMedida.objects.get(abreviatura="kg")
        producto = Producto.objects.create(nombre="Arroz mayorista", slug="mayorista", componente=self.arroz, unidad_medida=kg, cantidad_referencia=1000)
        Precio.objects.create(producto=producto, comercio=self.py, precio=1000, moneda="PYG", fecha_relevamiento=timezone.now())
        r = promedio_por_componente("ARS")
        filas = {f["componente"]: f for f in r["filas"]}
        self.assertEqual(filas["Arroz"]["productos"], 3)  # el mayorista queda afuera

    def test_cambia_de_moneda(self):
        r = promedio_por_componente("USD")
        self.assertEqual(r["moneda"], "USD")

    def test_pagina_y_api(self):
        self.assertEqual(self.client.get(reverse("dashboard:panel")).status_code, 200)
        r = self.client.get(reverse("dashboard:api_promedio"), {"comercio": self.ar.id})
        self.assertEqual(r.json()["moneda"], "ARS")
