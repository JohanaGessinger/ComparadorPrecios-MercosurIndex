from django.contrib import admin

from .models import Cotizacion, Precio


@admin.register(Precio)
class PrecioAdmin(admin.ModelAdmin):
    list_display = ("producto", "comercio", "precio", "moneda", "disponible", "en_oferta", "fecha_relevamiento")
    list_filter = ("moneda", "disponible", "en_oferta", "comercio__region__pais")
    search_fields = ("producto__nombre", "comercio__nombre")
    date_hierarchy = "fecha_relevamiento"


@admin.register(Cotizacion)
class CotizacionAdmin(admin.ModelAdmin):
    list_display = ("moneda", "unidades_por_usd", "fecha", "fuente")
    list_filter = ("moneda",)
    ordering = ("-fecha", "moneda")
