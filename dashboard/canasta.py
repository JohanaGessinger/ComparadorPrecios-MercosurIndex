"""
Cálculo del dashboard: precio promedio de cada componente de la canasta, por kilo / litro /
unidad, entre los productos con stock — opcionalmente acotado a un comercio.

Cada componente se promedia en una sola familia de unidad (la que más usan sus productos:
arroz en kilos, aceite en litros, huevos por unidad), para no mezclar kilos con litros.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from decimal import Decimal

from django.db.models import Count

from catalogo.models import Producto
from precios.comparador import FAMILIAS, anotar_comparables, ultimos_precios
from precios.cotizaciones import obtener_tasas

ETIQUETA_UNIDAD = {"kg": "kg", "l": "litros", "u": "unidades"}
# Presentaciones plausibles (en kg / litros / unidades). Fuera de estos rangos casi siempre es un error de
# lectura del nombre (ej. "vinagre 4075 L") o una venta mayorista que distorsiona el promedio.
RANGO_CANTIDAD = {"kg": (Decimal("0.02"), Decimal(25)), "l": (Decimal("0.02"), Decimal(20)), "u": (Decimal(1), Decimal(100))}


def familia_por_componente() -> dict[int, str]:
    """{componente_id: 'kg' | 'l' | 'u'} según la unidad que más usan sus productos activos."""
    conteo: dict[int, Counter] = defaultdict(Counter)
    for fila in (
        Producto.objects.filter(activo=True)
        .values("componente_id", "unidad_medida__abreviatura").annotate(n=Count("id"))
    ):
        conteo[fila["componente_id"]][FAMILIAS[fila["unidad_medida__abreviatura"]][0]] += fila["n"]
    return {componente: contador.most_common(1)[0][0] for componente, contador in conteo.items()}


def _redondear(valor: Decimal, moneda: str) -> float:
    return round(float(valor), 3 if moneda == "USD" else 2)


def promedio_por_componente(
    moneda: str = "ARS", comercio_id: int | None = None, componente_id: int | None = None, tipo_id: int | None = None,
) -> dict:
    """
    Precio promedio por kg/l/unidad de cada componente, entre los últimos precios con stock
    (de todos los comercios, o de uno solo si se pasa `comercio_id`; de todos los componentes,
    o de uno solo si se pasa `componente_id`; y de un tipo puntual dentro de ese componente si
    se pasa `tipo_id`).
    """
    tasas = obtener_tasas()
    moneda = moneda if moneda in tasas else "ARS"
    familias = familia_por_componente()

    consulta = anotar_comparables(
        ultimos_precios().filter(disponible=True, producto__activo=True), moneda, tasas,
    )
    if comercio_id:
        consulta = consulta.filter(comercio_id=comercio_id)
    if componente_id:
        consulta = consulta.filter(producto__componente_id=componente_id)
    if tipo_id:
        consulta = consulta.filter(producto__tipo_id=tipo_id)

    filas = consulta.values_list(
        "producto__componente_id", "producto__componente__nombre", "precio_por_base", "familia", "cantidad_base",
    )

    acumulado: dict[int, list] = defaultdict(lambda: [Decimal(0), 0])  # componente_id -> [suma, cantidad]
    nombres: dict[int, str] = {}
    for componente_id, nombre, por_base, familia, cantidad in filas.iterator():
        if familia != familias.get(componente_id) or por_base is None or por_base <= 0:
            continue
        minimo, maximo = RANGO_CANTIDAD[familia]
        if not minimo <= cantidad <= maximo:
            continue
        nombres[componente_id] = nombre
        acumulado[componente_id][0] += por_base
        acumulado[componente_id][1] += 1

    resultado = []
    for componente_id, (suma, cantidad) in acumulado.items():
        resultado.append({
            "componente": nombres[componente_id],
            "unidad": ETIQUETA_UNIDAD[familias[componente_id]],
            "promedio": _redondear(suma / cantidad, moneda),
            "productos": cantidad,
        })
    resultado.sort(key=lambda f: f["componente"])
    return {"moneda": moneda, "filas": resultado}


def precio_por_base_por_comercio(
    componente_id: int, moneda: str, tasas: dict, marca_id: int | None = None,
) -> dict[int, dict]:
    """
    {comercio_id: {comercio, pais, precio_por_base}} — precio promedio por kg/l/unidad de un
    componente (opcionalmente de una marca puntual), en cada comercio que tenga algún producto
    de ese componente con stock. Los comercios sin ningún producto que cumpla no aparecen.
    """
    familias = familia_por_componente()
    familia = familias.get(componente_id)
    if not familia:
        return {}

    consulta = anotar_comparables(
        ultimos_precios().filter(disponible=True, producto__activo=True, producto__componente_id=componente_id),
        moneda, tasas,
    )
    if marca_id:
        consulta = consulta.filter(producto__marca_id=marca_id)

    filas = consulta.values_list(
        "comercio_id", "comercio__nombre", "comercio__region__pais__codigo_iso", "precio_por_base", "familia", "cantidad_base",
    )
    minimo, maximo = RANGO_CANTIDAD[familia]
    acumulado: dict[int, list] = defaultdict(lambda: [Decimal(0), 0, "", ""])
    for comercio_id, nombre_comercio, pais, por_base, fam, cantidad in filas.iterator():
        if fam != familia or por_base is None or por_base <= 0 or not minimo <= cantidad <= maximo:
            continue
        fila = acumulado[comercio_id]
        fila[0] += por_base
        fila[1] += 1
        fila[2] = nombre_comercio
        fila[3] = pais

    return {
        comercio_id: {"comercio": nombre, "pais": pais, "precio_por_base": suma / cantidad}
        for comercio_id, (suma, cantidad, nombre, pais) in acumulado.items() if cantidad > 0
    }
