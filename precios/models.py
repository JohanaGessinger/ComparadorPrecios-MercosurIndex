from django.db import models

from catalogo.models import Comercio, Producto


class Precio(models.Model):
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name="precios")
    comercio = models.ForeignKey(Comercio, on_delete=models.CASCADE, related_name="precios")
    precio = models.DecimalField(max_digits=12, decimal_places=2)
    moneda = models.CharField(max_length=10, help_text="Ej: ARS, BRL, PYG, UYU")
    precio_normalizado_ars = models.DecimalField(
        max_digits=14, decimal_places=2, null=True, blank=True,
        help_text="Precio del día convertido a pesos argentinos, para comparar entre países limítrofes.",
    )
    disponible = models.BooleanField(default=True, help_text="False si el producto figuraba sin stock.")
    en_oferta = models.BooleanField(default=False, help_text="El comercio mostraba este precio como una oferta/descuento.")
    precio_original = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        help_text="Precio de lista tachado por el sitio, en la misma moneda (solo si en_oferta).",
    )
    url_origen = models.URLField(blank=True)
    imagen_url = models.URLField(
        blank=True, max_length=500,
        help_text="Dirección de la foto del producto en el sitio del comercio (se enlaza, no se descarga).",
    )
    fecha_relevamiento = models.DateTimeField(help_text="Momento en que se capturó el precio.")
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Precio relevado"
        verbose_name_plural = "Precios relevados"
        ordering = ["-fecha_relevamiento"]
        indexes = [
            models.Index(fields=["producto", "comercio", "fecha_relevamiento"]),
        ]

    def __str__(self):
        return f"{self.producto} en {self.comercio} - {self.precio} {self.moneda} ({self.fecha_relevamiento:%Y-%m-%d})"


class Cotizacion(models.Model):
    """
    Cuántas unidades de una moneda equivalen a 1 USD en una fecha (ej: 1 USD =
    1.514,28 ARS). El dólar es la moneda pivote para comparar precios entre
    países: cualquier precio se pasa a USD y de ahí a la moneda que se quiera
    mostrar. Se usa la cotización más reciente de cada moneda; para ARS se usa
    el dólar oficial. Se carga a mano desde el admin.
    """

    moneda = models.CharField(max_length=10, help_text="Ej: ARS, BRL, PYG (la misma de Precio.moneda)")
    unidades_por_usd = models.DecimalField(
        "Unidades por 1 USD", max_digits=18, decimal_places=6,
        help_text="Cuántas unidades de esta moneda valen 1 dólar. Ej: 1514.2833 para ARS.",
    )
    fecha = models.DateField()
    fuente = models.CharField(max_length=120, blank=True, help_text="De dónde salió el valor (ej: BCRA oficial)")

    class Meta:
        verbose_name = "Cotización"
        verbose_name_plural = "Cotizaciones"
        unique_together = ("moneda", "fecha")
        ordering = ["-fecha", "moneda"]

    def __str__(self):
        return f"1 USD = {self.unidades_por_usd} {self.moneda} ({self.fecha})"
