"""
Carga datos mínimos de demostración: países del Mercosur, una región (Misiones),
los componentes de la canasta (relevamiento propio de la cátedra, con su
categoría — no incluye Frutas ni Verduras: se sacaron del alcance porque no
tienen marca real y generaban demasiado ruido en el scraping), un puñado de
productos concretos (variantes de marca) para probar el flujo, y los comercios
reales con su fuente de scraping.

Uso: python manage.py seed_demo
Es idempotente: se puede correr varias veces sin duplicar datos.
"""

from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand
from django.utils.text import slugify

from catalogo.models import (
    Categoria,
    Comercio,
    ComponenteCanasta,
    Marca,
    Pais,
    Producto,
    Region,
    TipoConocido,
    UnidadMedida,
)
from scraping.models import FuenteScraping

# Canasta de Misiones (relevamiento de la cátedra): (nombre del componente, categoría).
COMPONENTES_CANASTA = [
    ("Aceite", "Almacén"),
    ("Arroz", "Almacén"),
    ("Azúcar", "Almacén"),
    ("Café", "Almacén"),
    ("Caldo", "Almacén"),
    ("Fideos", "Almacén"),
    ("Galletitas", "Almacén"),
    ("Harina", "Almacén"),
    ("Harina de maíz", "Almacén"),
    ("Fécula de mandioca", "Almacén"),
    ("Mayonesa", "Almacén"),
    ("Sal", "Almacén"),
    ("Vinagre", "Almacén"),
    ("Yerba", "Almacén"),
    ("Lenteja", "Legumbres"),
    ("Arveja", "Legumbres"),
    ("Poroto", "Legumbres"),
    ("Asado", "Carnes frescas"),
    ("Espinazo", "Carnes frescas"),
    ("Paleta", "Carnes frescas"),
    ("Carne Picada", "Carnes frescas"),
    ("Carne de Cerdo", "Carnes frescas"),
    ("Pollo", "Carnes frescas"),
    ("Pescado", "Carnes frescas"),
    ("Jamón", "Fiambres y embutidos"),
    ("Salame", "Fiambres y embutidos"),
    ("Chorizo", "Fiambres y embutidos"),
    ("Mortadela", "Fiambres y embutidos"),
    ("Leche", "Lácteos y huevos"),
    ("Manteca", "Lácteos y huevos"),
    ("Queso", "Lácteos y huevos"),
    ("Yogur", "Lácteos y huevos"),
    ("Dulce de leche", "Lácteos y huevos"),
    ("Pan", "Panificados"),
    ("Mermelada", "Dulces / endulzantes"),
    ("Miel", "Dulces / endulzantes"),
    ("Dulce de batata", "Dulces / endulzantes"),
    ("Tomate envasado", "Conservas"),
    ("Huevos", "Lácteos y huevos"),
    ("Gaseosa", "Bebidas"),
    ("Jugo Concentrado", "Bebidas"),
    ("Cerveza", "Bebidas"),
    ("Vino", "Bebidas"),
    ("Caña", "Bebidas"),
]

# Variantes concretas de ejemplo (las que trae el scraper de demostración),
# mapeadas a su componente de la canasta. (nombre, componente, unidad, cantidad, marca, tipo)
# Variantes reales verificadas contra el sitio de California Supermercados
# (nombre -> el mismo texto que el scraper matchea vía ALIAS en california_supermercados.py).
PRODUCTOS_CALIFORNIA = [
    ("Yerba Mate Campeche 500g", "Yerba", "kg", 0.5, "Campeche", ""),
    ("Polenta Presto Pronta 490g", "Harina de maíz", "kg", 0.49, "Presto Pronta", "polenta"),
    ("Galletitas Hogareña Mix Cereal 555g", "Galletitas", "kg", 0.555, "Hogareña", "Mix Cereal"),
    ("Puré Tomate La Campagnola 530g", "Tomate envasado", "kg", 0.53, "La Campagnola", "puré"),
]

# Variantes reales verificadas contra el sitio de La Anónima (nombre del Producto
# elegido para que slugify(nombre) coincida con el slug usado en el ALIAS de la_anonima.py).
PRODUCTOS_LA_ANONIMA = [
    ("Yerba Mate Tradicional Amanda 1kg", "Yerba", "kg", 1, "Amanda", "Tradicional"),
    ("Arroz Doble Carolina Molinos Ala 1kg", "Arroz", "kg", 1, "Molinos Ala", "Doble Carolina"),
    ("Aceite Mezcla Cocinero 900cc", "Aceite", "l", 0.9, "Cocinero", "mezcla"),
]


class Command(BaseCommand):
    help = "Carga países, región Misiones, los componentes de la canasta con su categoría, productos y comercio de demo."

    def handle(self, *args, **options):
        for nombre in ("Administrador", "Analista", "Usuario"):
            Group.objects.get_or_create(name=nombre)

        argentina, _ = Pais.objects.get_or_create(nombre="Argentina", codigo_iso="ARG", defaults={"moneda": "ARS"})
        brasil, _ = Pais.objects.get_or_create(nombre="Brasil", codigo_iso="BRA", defaults={"moneda": "BRL"})
        paraguay, _ = Pais.objects.get_or_create(nombre="Paraguay", codigo_iso="PRY", defaults={"moneda": "PYG"})
        Pais.objects.get_or_create(nombre="Uruguay", codigo_iso="URY", defaults={"moneda": "UYU"})

        misiones, _ = Region.objects.get_or_create(nombre="Misiones", pais=argentina)
        encarnacion, _ = Region.objects.get_or_create(nombre="Encarnación", pais=paraguay)
        foz_do_iguacu, _ = Region.objects.get_or_create(nombre="Foz do Iguaçu", pais=brasil)
        ciudad_del_este, _ = Region.objects.get_or_create(nombre="Ciudad del Este", pais=paraguay)

        unidades = {}
        for nombre, abreviatura in (("Gramo", "g"), ("Centímetro cúbico", "cc"), ("Kilogramo", "kg"), ("Litro", "l")):
            unidad, _ = UnidadMedida.objects.get_or_create(nombre=nombre, defaults={"abreviatura": abreviatura})
            unidades[abreviatura] = unidad

        categorias = {}
        componentes = {}
        for nombre, nombre_categoria in COMPONENTES_CANASTA:
            categoria = categorias.get(nombre_categoria)
            if categoria is None:
                categoria, _ = Categoria.objects.get_or_create(nombre=nombre_categoria)
                categorias[nombre_categoria] = categoria

            componente, _ = ComponenteCanasta.objects.get_or_create(
                nombre=nombre,
                defaults={"categoria": categoria},
            )
            componentes[nombre] = componente

        productos_totales = PRODUCTOS_CALIFORNIA + PRODUCTOS_LA_ANONIMA
        for nombre, nombre_componente, abrev_unidad, cantidad, nombre_marca, valor_tipo in productos_totales:
            componente = componentes[nombre_componente]

            marca = None
            if nombre_marca:
                marca, _ = Marca.objects.get_or_create(nombre=nombre_marca)

            tipo = None
            if valor_tipo:
                tipo, _ = TipoConocido.objects.get_or_create(componente=componente, valor=valor_tipo)

            Producto.objects.get_or_create(
                nombre=nombre,
                defaults={
                    "slug": slugify(nombre),
                    "componente": componente,
                    "unidad_medida": unidades[abrev_unidad],
                    "cantidad_referencia": cantidad,
                    "marca": marca,
                    "tipo": tipo,
                },
            )

        # (Antes se creaba acá un comercio de prueba, "Almacén Misionero (demo)", con su
        # scraper de ejemplo "ejemplo_supermercado" y 4 productos demo: se sacaron el
        # 02/11/2026, ya hay comercios reales.)

        california, _ = Comercio.objects.get_or_create(
            nombre="California Supermercados",
            defaults={
                "tipo": Comercio.TipoComercio.SUPERMERCADO,
                "region": misiones,
                "sitio_web": "https://www.californiasa.com.ar/",
            },
        )
        FuenteScraping.objects.get_or_create(
            comercio=california,
            defaults={"spider_name": "california_supermercados", "intervalo_horas": 24},
        )

        la_anonima, _ = Comercio.objects.get_or_create(
            nombre="La Anónima",
            defaults={
                "tipo": Comercio.TipoComercio.SUPERMERCADO,
                "region": misiones,
                "sitio_web": "https://www.laanonima.com.ar/supermercado/",
            },
        )
        FuenteScraping.objects.get_or_create(
            comercio=la_anonima,
            defaults={"spider_name": "la_anonima", "intervalo_horas": 24},
        )

        cinco_hermanos, _ = Comercio.objects.get_or_create(
            nombre="5 Hermanos",
            defaults={
                "tipo": Comercio.TipoComercio.SUPERMERCADO,
                "region": misiones,
                "sitio_web": "https://5hermanos.com.ar/",
            },
        )
        FuenteScraping.objects.get_or_create(
            comercio=cinco_hermanos,
            defaults={"spider_name": "cinco_hermanos", "intervalo_horas": 24},
        )

        superseis, _ = Comercio.objects.get_or_create(
            nombre="Superseis",
            defaults={
                "tipo": Comercio.TipoComercio.SUPERMERCADO,
                "region": encarnacion,
                "sitio_web": "https://www.superseis.com.py/",
            },
        )
        FuenteScraping.objects.get_or_create(
            comercio=superseis,
            defaults={"spider_name": "superseis", "intervalo_horas": 24},
        )

        multiexpress, _ = Comercio.objects.get_or_create(
            nombre="MultiExpress",
            defaults={
                "tipo": Comercio.TipoComercio.SUPERMERCADO,
                "region": misiones,
                "sitio_web": "https://multiexpressonline.com/",
            },
        )
        FuenteScraping.objects.get_or_create(
            comercio=multiexpress,
            defaults={"spider_name": "multiexpress", "intervalo_horas": 24},
        )

        stock, _ = Comercio.objects.get_or_create(
            nombre="Stock",
            defaults={
                "tipo": Comercio.TipoComercio.SUPERMERCADO,
                "region": ciudad_del_este,
                "sitio_web": "https://www.stock.com.py/",
            },
        )
        FuenteScraping.objects.get_or_create(
            comercio=stock,
            defaults={"spider_name": "stock", "intervalo_horas": 24},
        )

        italo, _ = Comercio.objects.get_or_create(
            nombre="Ítalo",
            defaults={
                "tipo": Comercio.TipoComercio.SUPERMERCADO,
                "region": foz_do_iguacu,
                "sitio_web": "https://online.superitalo.com.br/",
            },
        )
        FuenteScraping.objects.get_or_create(
            comercio=italo,
            defaults={"spider_name": "italo", "intervalo_horas": 24},
        )

        muffato, _ = Comercio.objects.get_or_create(
            nombre="Super Muffato",
            defaults={
                "tipo": Comercio.TipoComercio.SUPERMERCADO,
                "region": foz_do_iguacu,
                "sitio_web": "https://www.supermuffato.com.br/",
            },
        )
        FuenteScraping.objects.get_or_create(
            comercio=muffato,
            defaults={"spider_name": "super_muffato", "intervalo_horas": 24},
        )

        self.stdout.write(self.style.SUCCESS(
            f"Datos de demostración cargados: {len(COMPONENTES_CANASTA)} componentes "
            f"({len(categorias)} categorías), {len(productos_totales)} productos."
        ))
