"""
Carga las cotizaciones iniciales (provisorias) para comparar precios entre países.
Valores pasados por el usuario el 21/9/2026; reemplazar por una fuente oficial
cuando se defina y actualizar después desde el admin (Cotizaciones).

Uso: python manage.py cargar_cotizaciones
Idempotente: no pisa una cotización que ya exista para la misma moneda y fecha.
"""

from datetime import date
from decimal import Decimal

from django.core.management.base import BaseCommand

from precios.models import Cotizacion

FECHA = date(2026, 9, 21)
COTIZACIONES = {
    "ARS": Decimal("1514.2833"),
    "PYG": Decimal("5973.2138"),
    "BRL": Decimal("5.10661299"),
}


class Command(BaseCommand):
    help = "Carga las cotizaciones iniciales por 1 USD (ARS, PYG, BRL)."

    def handle(self, *args, **options):
        creadas = 0
        for moneda, valor in COTIZACIONES.items():
            _, creada = Cotizacion.objects.get_or_create(
                moneda=moneda, fecha=FECHA,
                defaults={"unidades_por_usd": valor, "fuente": "Provisoria (pasada por el usuario)"},
            )
            creadas += creada
        self.stdout.write(self.style.SUCCESS(f"{creadas} cotizaciones nuevas."))
