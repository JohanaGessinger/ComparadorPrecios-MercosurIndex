from datetime import timedelta
from decimal import Decimal

from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from catalogo.models import Categoria, Comercio, ComponenteCanasta, Pais, Producto, Region, UnidadMedida

from .comparador import anotar_comparables, familia_y_cantidad_base, ultimos_precios
from .cotizaciones import CotizacionFaltante, convertir
from .models import Precio

TASAS = {"USD": Decimal(1), "ARS": Decimal(1500), "PYG": Decimal(6000), "BRL": Decimal(5)}


class ConversionTests(SimpleTestCase):
    def test_pasa_por_el_dolar(self):
        self.assertEqual(convertir(Decimal(6000), "PYG", "ARS", TASAS), Decimal(1500))
        self.assertEqual(convertir(Decimal(10), "BRL", "USD", TASAS), Decimal(2))

    def test_misma_moneda_no_cambia(self):
        self.assertEqual(convertir(Decimal("12.5"), "ARS", "ARS", TASAS), Decimal("12.5"))

    def test_moneda_sin_cotizacion(self):
        with self.assertRaises(CotizacionFaltante):
            convertir(Decimal(1), "UYU", "ARS", TASAS)

    def test_unidades_base(self):
        self.assertEqual(familia_y_cantidad_base("g", Decimal(500)), ("kg", Decimal("0.5")))
        self.assertEqual(familia_y_cantidad_base("cc", Decimal(750)), ("l", Decimal("0.75")))
        self.assertEqual(familia_y_cantidad_base("u", Decimal(6)), ("u", Decimal(6)))


class ComparablesTests(TestCase):
    def setUp(self):
        pais = Pais.objects.create(nombre="Paraguay", codigo_iso="PRY", moneda="PYG")
        region = Region.objects.create(nombre="Encarnación", pais=pais)
        self.comercio = Comercio.objects.create(nombre="Super X", region=region)
        comp = ComponenteCanasta.objects.create(nombre="Arroz", categoria=Categoria.objects.create(nombre="Almacén"))
        g = UnidadMedida.objects.create(nombre="Gramo", abreviatura="g")
        kg = UnidadMedida.objects.create(nombre="Kilogramo", abreviatura="kg")
        self.medio = Producto.objects.create(nombre="Arroz 500g", slug="a500", componente=comp, unidad_medida=g, cantidad_referencia=500)
        self.uno = Producto.objects.create(nombre="Arroz 1kg", slug="a1", componente=comp, unidad_medida=kg, cantidad_referencia=1)

    def _precio(self, producto, valor, dias_atras=0):
        return Precio.objects.create(
            producto=producto, comercio=self.comercio, precio=valor, moneda="PYG",
            fecha_relevamiento=timezone.now() - timedelta(days=dias_atras),
        )

    def test_500g_y_1kg_se_comparan_por_kilo(self):
        self._precio(self.medio, 3000)   # 6000 por kg
        self._precio(self.uno, 5000)     # 5000 por kg
        qs = anotar_comparables(ultimos_precios(), "ARS", TASAS).order_by("precio_por_base")
        self.assertEqual([p.producto.slug for p in qs], ["a1", "a500"])
        self.assertEqual(qs[0].familia, "kg")
        self.assertEqual(round(qs[0].precio_por_base), 1250)  # 5000 PYG/kg * 1500/6000

    def test_solo_cuenta_el_ultimo_precio(self):
        self._precio(self.uno, 9999, dias_atras=5)
        self._precio(self.uno, 5000)
        self.assertEqual([p.precio for p in ultimos_precios()], [Decimal("5000.00")])
