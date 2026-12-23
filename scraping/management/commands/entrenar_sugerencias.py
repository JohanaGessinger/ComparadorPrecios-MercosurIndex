"""
Entrena (o reentrena) el modelo de sugerencia de marca para la pantalla de Candidatos
de Gestión — ver scraping/ml_sugerencias.py para el detalle de cómo funciona.

Uso:
    python manage.py entrenar_sugerencias

Correrlo de nuevo pisa el modelo anterior con uno nuevo entrenado con el estado actual
de los candidatos aprobados — conviene correrlo después de limpiar/corregir candidatos
a mano, para que el modelo no siga aprendiendo de los errores ya corregidos.
"""

from django.core.management.base import BaseCommand

from scraping.ml_sugerencias import entrenar_modelo_marca


class Command(BaseCommand):
    help = "Entrena el modelo de sugerencia de marca con los candidatos ya aprobados."

    def handle(self, *args, **options):
        resultado = entrenar_modelo_marca()

        if not resultado["entrenado"]:
            self.stderr.write(resultado["motivo"])
            return

        self.stdout.write(self.style.SUCCESS(
            f"Modelo entrenado con {resultado['ejemplos']} candidatos aprobados "
            f"({resultado['marcas']} marcas distintas)."
        ))
        if resultado["precision_estimada"] is not None:
            self.stdout.write(f"Precisión estimada (cross-validation): {resultado['precision_estimada']:.0%}")
        else:
            self.stdout.write("(no se pudo estimar la precisión: alguna marca tiene muy pocos ejemplos)")
