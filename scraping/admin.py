from django.contrib import admin

from .models import CandidatoProducto, EjecucionScraping, FuenteScraping


@admin.register(FuenteScraping)
class FuenteScrapingAdmin(admin.ModelAdmin):
    list_display = ("comercio", "spider_name", "intervalo_horas", "activo", "detecta_ofertas", "ultima_ejecucion")
    list_filter = ("activo", "detecta_ofertas")


@admin.register(EjecucionScraping)
class EjecucionScrapingAdmin(admin.ModelAdmin):
    list_display = ("fuente", "fecha_inicio", "estado", "productos_procesados", "precios_creados", "errores_detectados")
    list_filter = ("estado", "fuente")
    date_hierarchy = "fecha_inicio"


@admin.action(description="Promover a Producto (y crear su Precio)")
def promover_a_producto(modeladmin, request, queryset):
    from scraping.promocion import promover_candidato

    promovidos = 0
    incompletos = 0

    for candidato in queryset.filter(estado=CandidatoProducto.Estado.PENDIENTE):
        if promover_candidato(candidato):
            promovidos += 1
        else:
            incompletos += 1

    if promovidos:
        modeladmin.message_user(request, f"{promovidos} candidato(s) promovido(s) a Producto.")
    if incompletos:
        modeladmin.message_user(
            request,
            f"{incompletos} candidato(s) sin marca/tipo/cantidad completos — se omitieron, completalos primero.",
            level="warning",
        )


@admin.action(description="Rechazar seleccionados")
def rechazar_candidatos(modeladmin, request, queryset):
    actualizados = queryset.filter(estado=CandidatoProducto.Estado.PENDIENTE).update(
        estado=CandidatoProducto.Estado.RECHAZADO,
    )
    modeladmin.message_user(request, f"{actualizados} candidato(s) rechazado(s).")


@admin.register(CandidatoProducto)
class CandidatoProductoAdmin(admin.ModelAdmin):
    list_display = (
        "nombre_crudo", "comercio", "componente_buscado", "marca", "marca_sugerida", "tipo",
        "cantidad_referencia", "unidad_medida", "estado", "disponible", "en_oferta",
    )
    list_filter = ("estado", "componente_buscado", "comercio", "disponible", "en_oferta")
    search_fields = ("nombre_crudo", "motivo_descarte")
    autocomplete_fields = ["marca"]
    actions = [promover_a_producto, rechazar_candidatos]

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        """
        El desplegable de "Tipo" solo debe mostrar los tipos del MISMO
        componente que este candidato (ej: editando un Arroz, no mostrar los
        tipos de Harina) — evita elegir mal por error y de paso ya no hace
        falta mostrar el nombre del componente en cada opción, alcanza con el valor.
        """
        if db_field.name == "tipo":
            object_id = request.resolver_match.kwargs.get("object_id") if request.resolver_match else None
            candidato = (
                CandidatoProducto.objects.filter(pk=object_id).select_related("componente_buscado").first()
                if object_id else None
            )
            if candidato:
                kwargs["queryset"] = candidato.componente_buscado.tipos_conocidos.all()

            formfield = super().formfield_for_foreignkey(db_field, request, **kwargs)
            if candidato:
                formfield.label_from_instance = lambda tipo: tipo.valor
            return formfield

        return super().formfield_for_foreignkey(db_field, request, **kwargs)
