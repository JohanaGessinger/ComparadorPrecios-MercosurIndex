"""
Conversión de monedas para comparar precios entre países. El dólar (USD) es
la moneda pivote: `unidades_por_usd` de cada moneda sale de la cotización más
reciente cargada en `Cotizacion`.
"""

from __future__ import annotations

from decimal import Decimal

from .models import Cotizacion

MONEDA_PIVOTE = "USD"


class CotizacionFaltante(Exception):
    """No hay cotización cargada para alguna de las monedas pedidas."""


def obtener_tasas() -> dict[str, Decimal]:
    """{moneda: unidades por 1 USD} con la cotización más reciente de cada moneda."""
    tasas = {MONEDA_PIVOTE: Decimal(1)}
    for cotizacion in Cotizacion.objects.order_by("moneda", "-fecha").iterator():
        tasas.setdefault(cotizacion.moneda, cotizacion.unidades_por_usd)
    return tasas


def convertir(monto: Decimal, origen: str, destino: str, tasas: dict[str, Decimal] | None = None) -> Decimal:
    """Pasa `monto` de la moneda `origen` a `destino` usando USD como pivote."""
    if origen == destino:
        return monto
    tasas = tasas if tasas is not None else obtener_tasas()
    try:
        return monto / tasas[origen] * tasas[destino]
    except KeyError as exc:
        raise CotizacionFaltante(f"Falta la cotización de {exc.args[0]} (cargala en el admin)") from exc
