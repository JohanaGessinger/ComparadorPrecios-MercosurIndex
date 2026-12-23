from django.db import models

from catalogo.models import Comercio, ComponenteCanasta, Marca, TipoConocido, UnidadMedida


class FuenteScraping(models.Model):
    comercio = models.OneToOneField(Comercio, on_delete=models.CASCADE, related_name="fuente_scraping")
    spider_name = models.SlugField(max_length=80, help_text="Nombre del scraper registrado en scraping/scrapers/")
    intervalo_horas = models.PositiveIntegerField(default=24)
    activo = models.BooleanField(default=True)
    ultima_ejecucion = models.DateTimeField(null=True, blank=True)
    detecta_ofertas = models.BooleanField(
        default=True,
        help_text="False si el scraper de este comercio no tiene cómo detectar ofertas en el sitio "
                   "(no hay precio tachado/de lista para comparar) — en ese caso 'en_oferta' en Precio "
                   "siempre da False para este comercio porque no se puede ver, no porque no haya ofertas "
                   "reales. Se usa para excluirlo de los gráficos de ofertas en vez de mostrarlo con 0.",
    )

    class Meta:
        verbose_name = "Fuente de scraping"
        verbose_name_plural = "Fuentes de scraping"
        ordering = ["comercio__nombre"]

    def __str__(self):
        return f"{self.comercio} -> {self.spider_name}"


class EjecucionScraping(models.Model):
    class Estado(models.TextChoices):
        OK = "OK", "Exitosa"
        PARCIAL = "PARCIAL", "Parcial (con errores)"
        ERROR = "ERROR", "Fallida"

    fuente = models.ForeignKey(FuenteScraping, on_delete=models.CASCADE, related_name="ejecuciones")
    fecha_inicio = models.DateTimeField(auto_now_add=True)
    fecha_fin = models.DateTimeField(null=True, blank=True)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.OK)
    productos_procesados = models.PositiveIntegerField(default=0)
    precios_creados = models.PositiveIntegerField(default=0)
    errores_detectados = models.PositiveIntegerField(default=0)
    mensaje = models.TextField(blank=True)

    class Meta:
        verbose_name = "Ejecución de scraping"
        verbose_name_plural = "Ejecuciones de scraping"
        ordering = ["-fecha_inicio"]

    def __str__(self):
        return f"{self.fuente} - {self.fecha_inicio:%Y-%m-%d %H:%M} ({self.estado})"


class CandidatoProducto(models.Model):
    """
    "Cajón de espera": lo que trae el scraper al buscar un componente, antes
    de convertirse en un Producto real. Se crea uno por cada resultado crudo
    encontrado; después una limpieza automática intenta completar marca/tipo/
    cantidad y descarta lo obviamente inválido, y el resto queda pendiente
    para revisión manual desde el admin.
    """

    class Estado(models.TextChoices):
        PENDIENTE = "PENDIENTE", "Pendiente de revisión"
        DESCARTADO_AUTOMATICO = "DESCARTADO_AUTOMATICO", "Descartado automático"
        APROBADO = "APROBADO", "Aprobado (ya es un Producto)"
        RECHAZADO = "RECHAZADO", "Rechazado a mano"

    comercio = models.ForeignKey(Comercio, on_delete=models.CASCADE, related_name="candidatos")
    componente_buscado = models.ForeignKey(ComponenteCanasta, on_delete=models.CASCADE, related_name="candidatos")

    nombre_crudo = models.CharField(max_length=255, help_text="Tal cual vino del sitio, nunca se modifica.")
    precio_texto = models.CharField(max_length=40)
    categoria_sitio = models.CharField(max_length=150, blank=True, help_text="Categoría propia del sitio, si la expone.")
    disponible = models.BooleanField(default=True, help_text="False si el sitio lo mostraba sin stock.")
    en_oferta = models.BooleanField(default=False, help_text="El sitio mostraba este precio como una oferta/descuento.")
    precio_original_texto = models.CharField(
        max_length=40, blank=True, help_text="Precio de lista tachado por el sitio, tal cual vino (solo si en_oferta).",
    )

    marca = models.ForeignKey(Marca, on_delete=models.SET_NULL, null=True, blank=True, related_name="candidatos")
    marca_sugerida = models.CharField(
        max_length=100, blank=True,
        help_text="Lo que sobra del nombre tras sacar componente/tipo/cantidad — probable marca, sin confirmar.",
    )
    tipo = models.ForeignKey(TipoConocido, on_delete=models.SET_NULL, null=True, blank=True, related_name="candidatos")
    cantidad_referencia = models.DecimalField(max_digits=8, decimal_places=3, null=True, blank=True)
    unidad_medida = models.ForeignKey(
        UnidadMedida, on_delete=models.SET_NULL, null=True, blank=True, related_name="candidatos",
    )

    estado = models.CharField(max_length=25, choices=Estado.choices, default=Estado.PENDIENTE)
    motivo_descarte = models.CharField(max_length=100, blank=True)

    producto = models.ForeignKey(
        "catalogo.Producto", on_delete=models.SET_NULL, null=True, blank=True, related_name="candidatos_origen",
        help_text="El Producto al que se promovió este candidato, una vez aprobado.",
    )

    url_origen = models.URLField(blank=True)
    imagen_url = models.URLField(
        blank=True, max_length=500, help_text="Dirección de la foto del producto en el sitio del comercio.",
    )
    fecha_scrapeo = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Candidato a producto"
        verbose_name_plural = "Candidatos a producto"
        ordering = ["-fecha_scrapeo"]
        indexes = [
            models.Index(fields=["estado", "componente_buscado"]),
        ]

    def __str__(self):
        return f"{self.nombre_crudo} ({self.comercio}) - {self.estado}"
