"""
Cálculo de precios comparables entre productos, comercios y países.

Para poder ordenar "de menor a mayor" con sentido hacen falta dos
normalizaciones, que se hacen en la propia consulta (no se guardan, así un
cambio de cotización se refleja al instante):

1. Moneda: todo se pasa a la moneda elegida usando el dólar como pivote
   (ver `precios.cotizaciones`).
2. Unidad: 500 g y 1 kg no son comparables tal como vienen. Se llevan a una
   unidad base — kilo para g/kg, litro para cc/l, unidad para "u" — y se
   calcula el precio por unidad base. Los productos por unidad (huevos, por
   ejemplo) quedan en la familia "u" y no se comparan contra kilos ni litros.
"""

from __future__ import annotations

from decimal import Decimal

from django.db.models import Case, DecimalField, ExpressionWrapper, F, OuterRef, Q, Subquery, Value, When
from django.db.models.functions import Cast

from .cotizaciones import obtener_tasas
from .models import Precio

# abreviatura de UnidadMedida -> (familia de comparación, cuánto vale 1 de esa unidad en la unidad base)
FAMILIAS = {
    "g": ("kg", Decimal("0.001")),
    "kg": ("kg", Decimal(1)),
    "cc": ("l", Decimal("0.001")),
    "l": ("l", Decimal(1)),
    "u": ("u", Decimal(1)),
}

_DECIMAL = DecimalField(max_digits=30, decimal_places=10)


def familia_y_cantidad_base(abreviatura: str, cantidad: Decimal) -> tuple[str, Decimal]:
    """(familia, cantidad expresada en kg / l / u) — versión en Python de lo que hace la consulta."""
    familia, factor = FAMILIAS[abreviatura]
    return familia, cantidad * factor


def ultimos_precios():
    """Un solo Precio por (producto, comercio): el más reciente. Los comercios desactivados no cuentan."""
    mas_reciente = (
        Precio.objects.filter(producto=OuterRef("producto"), comercio=OuterRef("comercio"))
        .order_by("-fecha_relevamiento")
        .values("fecha_relevamiento")[:1]
    )
    return Precio.objects.filter(fecha_relevamiento=Subquery(mas_reciente), comercio__activo=True)


def anotar_comparables(queryset, moneda_destino: str = "ARS", tasas: dict | None = None):
    """
    Agrega a un queryset de Precio:
      - precio_convertido: el precio en `moneda_destino`.
      - familia: "kg", "l" o "u" (según la unidad del producto).
      - cantidad_base: cantidad del producto en kg / l / u.
      - precio_por_base: precio_convertido por kg / l / u (precio de góndola / cantidad_base).
    """
    tasas = tasas if tasas is not None else obtener_tasas()
    tasa_destino = tasas[moneda_destino]

    a_usd = Case(
        *[When(moneda=moneda, then=Value(Decimal(1) / tasa, output_field=_DECIMAL)) for moneda, tasa in tasas.items()],
        output_field=_DECIMAL,
    )
    unidad = "producto__unidad_medida__abreviatura"
    factor = Case(
        *[When(**{unidad: abrev}, then=Value(f, output_field=_DECIMAL)) for abrev, (_, f) in FAMILIAS.items()],
        default=Value(Decimal(1), output_field=_DECIMAL), output_field=_DECIMAL,
    )
    familia = Case(
        *[When(**{unidad: abrev}, then=Value(fam)) for abrev, (fam, _) in FAMILIAS.items()],
        default=Value("u"),
    )

    return queryset.annotate(
        precio_convertido=ExpressionWrapper(
            Cast(F("precio"), _DECIMAL) * a_usd * Value(tasa_destino, output_field=_DECIMAL), output_field=_DECIMAL,
        ),
        familia=familia,
        cantidad_base=ExpressionWrapper(
            Cast(F("producto__cantidad_referencia"), _DECIMAL) * factor, output_field=_DECIMAL,
        ),
    ).annotate(
        precio_por_base=ExpressionWrapper(F("precio_convertido") / F("cantidad_base"), output_field=_DECIMAL),
    )
