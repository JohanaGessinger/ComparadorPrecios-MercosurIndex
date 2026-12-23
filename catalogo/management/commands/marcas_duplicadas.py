"""
Reporte de marcas que podrían ser la misma, cargadas dos veces con nombre distinto
(typos, variantes de escritura — ej. "Hellmans" vs "Hellmann's"). Compara cada marca
contra todas las demás con la misma técnica de "parecido" que ya usa la sugerencia de
marca de Candidatos (scraping/ml_sugerencias._ratio_parecido) — no modifica nada, solo
informa: la decisión de fusionar o no queda en manos del gestor.

Uso:
    python manage.py marcas_duplicadas
    python manage.py marcas_duplicadas --umbral=0.8    # más estricto (menos pares, más seguros)
"""

from django.core.management.base import BaseCommand
from django.db.models import Count

from catalogo.models import Marca
from scraping.ml_sugerencias import MINIMO_LETRAS_COMUNES, UMBRAL_FUZZY, _ratio_parecido


class Command(BaseCommand):
    help = "Lista pares de marcas con nombres parecidos — posibles duplicados cargados dos veces."

    def add_arguments(self, parser):
        parser.add_argument(
            "--umbral", type=float, default=UMBRAL_FUZZY,
            help=f"Umbral de parecido 0-1 (default {UMBRAL_FUZZY}, el mismo que usa la sugerencia de Candidatos).",
        )

    def handle(self, *args, **options):
        umbral = options["umbral"]
        marcas = list(
            Marca.objects.annotate(cantidad_productos=Count("productos")).values(
                "id", "nombre", "cantidad_productos",
            )
        )

        pares = []
        for i in range(len(marcas)):
            for j in range(i + 1, len(marcas)):
                a, b = marcas[i], marcas[j]
                ratio = _ratio_parecido(a["nombre"].strip().lower(), b["nombre"].strip().lower())
                if ratio >= umbral:
                    pares.append((ratio, a, b))

        if not pares:
            self.stdout.write(self.style.SUCCESS("No se encontraron pares parecidos con ese umbral."))
            return

        pares.sort(key=lambda p: p[0], reverse=True)
        self.stdout.write(f"{len(pares)} pares encontrados (umbral={umbral}, mínimo {MINIMO_LETRAS_COMUNES} letras en común):\n")
        for ratio, a, b in pares:
            self.stdout.write(
                f"  {ratio:.0%}  «{a['nombre']}» ({a['cantidad_productos']} productos, id={a['id']})"
                f"  <->  «{b['nombre']}» ({b['cantidad_productos']} productos, id={b['id']})"
            )
