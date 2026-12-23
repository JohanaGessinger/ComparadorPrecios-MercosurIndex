"""
Comando de automatización del scraping.

Uso:
    python manage.py run_scraping                # corre todas las fuentes activas
    python manage.py run_scraping --fuente=1      # corre una FuenteScraping puntual por id
    python manage.py run_scraping --spider=stock  # corre por nombre de spider

Pensado para dispararse periódicamente (cron / Celery beat / tarea programada del
contenedor) para cumplir con el requerimiento de automatización de la recolección.
"""

from django.core.management.base import BaseCommand, CommandError

from scraping.models import FuenteScraping
from scraping.scrapers.registry import obtener_clase_scraper


class Command(BaseCommand):
    help = "Ejecuta uno o todos los scrapers configurados como FuenteScraping."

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
            self.stdout.write(f"Ejecutando {fuente} ...")
            try:
                clase_scraper = obtener_clase_scraper(fuente.spider_name)
            except ValueError as exc:
                self.stderr.write(str(exc))
                continue

            scraper = clase_scraper(fuente=fuente)
            ejecucion = scraper.ejecutar()
            self.stdout.write(self.style.SUCCESS(
                f"  -> estado={ejecucion.estado} procesados={ejecucion.productos_procesados} "
                f"creados={ejecucion.precios_creados} errores={ejecucion.errores_detectados}"
            ))


"""cualquier archivo .py que pongamos dentro de <app>/management/commands/
 se convierte automáticamente en un comando disponible por manage.py, usando 
 el nombre del archivo (sin .py) como nombre del comando. Por eso run_scraping.py
   se corre como python manage.py run_scraping — no hay que registrarlo en ningún 
   lado más, Django escanea esa carpeta sola."""