"""
Comando del modo "actualizar precios" del job periódico (acordado: lunes, miércoles y
viernes — ver docs/decisiones_general.md). A diferencia de run_scraping (que descubre
productos nuevos recorriendo el catálogo, modo mensual), este comando NO busca nada nuevo:
por cada producto YA aprobado de un comercio, vuelve a abrir esa única página y guarda un
precio nuevo con la fecha de hoy (a lo sumo uno por producto y comercio en la corrida).

Uso:
    python manage.py actualizar_precios                # corre todas las fuentes activas que lo soportan
    python manage.py actualizar_precios --fuente=1      # una FuenteScraping puntual por id
    python manage.py actualizar_precios --spider=stock  # por nombre de spider

Las fuentes cuyo scraper todavía no implementa el modo (SOPORTA_ACTUALIZACION_PRECIOS = False)
se saltean sin marcarse como error: es un estado esperado mientras se van sumando de a una.
"""

from django.core.management.base import BaseCommand, CommandError

from scraping.models import FuenteScraping
from scraping.scrapers.registry import obtener_clase_scraper


class Command(BaseCommand):
    help = "Vuelve a leer el precio de los productos ya conocidos de cada FuenteScraping y guarda un precio nuevo."

    def add_arguments(self, parser):
        parser.add_argument("--fuente", type=int, help="ID de una FuenteScraping puntual")
        parser.add_argument("--spider", type=str, help="spider_name puntual (corre para todas las fuentes con ese spider)")

    def handle(self, *args, **options):
        fuentes = FuenteScraping.objects.filter(activo=True)
        if options.get("fuente"):
            fuentes = fuentes.filter(id=options["fuente"])
        if options.get("spider"):
            fuentes = fuentes.filter(spider_name=options["spider"])

        if not fuentes.exists():
            raise CommandError("No hay FuenteScraping activas que coincidan con los filtros dados.")

        for fuente in fuentes:
            try:
                clase_scraper = obtener_clase_scraper(fuente.spider_name)
            except ValueError as exc:
                self.stderr.write(str(exc))
                continue

            if not clase_scraper.SOPORTA_ACTUALIZACION_PRECIOS:
                self.stdout.write(f"{fuente}: todavía no soporta el modo actualizar precios, se saltea.")
                continue

            self.stdout.write(f"Actualizando precios de {fuente} ...")
            scraper = clase_scraper(fuente=fuente)
            ejecucion = scraper.actualizar_precios()
            self.stdout.write(self.style.SUCCESS(
                f"  -> estado={ejecucion.estado} procesados={ejecucion.productos_procesados} "
                f"actualizados={ejecucion.precios_creados} errores={ejecucion.errores_detectados}"
            ))
