from django.contrib import admin

from .models import (
    Categoria,
    Comercio,
    ComponenteCanasta,
    AliasMarca,
    Marca,
    Pais,
    PalabraExcluida,
    Producto,
    Region,
    SinonimoTipo,
    TerminoBusqueda,
    TipoConocido,
    UnidadMedida,
)


@admin.register(Pais)
class PaisAdmin(admin.ModelAdmin):
    list_display = ("nombre", "codigo_iso", "moneda")
    search_fields = ("nombre", "codigo_iso")


@admin.register(Region)
class RegionAdmin(admin.ModelAdmin):
    list_display = ("nombre", "pais")
    list_filter = ("pais",)
    search_fields = ("nombre",)


@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    list_display = ("nombre",)
    search_fields = ("nombre",)


@admin.register(UnidadMedida)
class UnidadMedidaAdmin(admin.ModelAdmin):
    list_display = ("nombre", "abreviatura")


class AliasMarcaInline(admin.TabularInline):
    model = AliasMarca
    extra = 1


@admin.register(Marca)
class MarcaAdmin(admin.ModelAdmin):
    list_display = ("nombre",)
    search_fields = ("nombre", "alias__texto")
    inlines = [AliasMarcaInline]


class PalabraExcluidaInline(admin.TabularInline):
    model = PalabraExcluida
    extra = 1


class SinonimoTipoInline(admin.TabularInline):
    model = SinonimoTipo
    extra = 1


class TerminoBusquedaInline(admin.TabularInline):
    model = TerminoBusqueda
    extra = 1


@admin.register(ComponenteCanasta)
class ComponenteCanastaAdmin(admin.ModelAdmin):
    list_display = ("nombre", "categoria", "descripcion")
    list_filter = ("categoria",)
    search_fields = ("nombre", "descripcion")
    inlines = [PalabraExcluidaInline, TerminoBusquedaInline]


@admin.register(TipoConocido)
class TipoConocidoAdmin(admin.ModelAdmin):
    list_display = ("componente", "valor")
    list_filter = ("componente",)
    search_fields = ("valor", "componente__nombre")
    inlines = [SinonimoTipoInline]


@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    list_display = ("nombre", "componente", "tipo", "marca", "unidad_medida", "activo")
    list_filter = ("componente__categoria", "componente", "unidad_medida", "activo")
    search_fields = ("nombre", "marca__nombre", "tipo__valor")
    prepopulated_fields = {"slug": ("nombre",)}


@admin.register(Comercio)
class ComercioAdmin(admin.ModelAdmin):
    list_display = ("nombre", "tipo", "pais", "region", "activo")
    list_filter = ("tipo", "region__pais", "activo")
    search_fields = ("nombre",)
