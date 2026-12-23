"""
Búsqueda de precios para el comparador: aplica los filtros pedidos (componente,
categoría, marca, país, comercio, texto libre, stock, familia de unidad, solo
ofertas) sobre el
último precio de cada producto en cada comercio, lo convierte a la moneda
elegida y lo ordena. La pantalla no carga nada hasta que hay algún filtro.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from functools import reduce
from operator import and_

from django.db.models import Q

from precios.comparador import anotar_comparables, ultimos_precios
from precios.cotizaciones import obtener_tasas

TAMANO_PAGINA = 50
FAMILIAS_VALIDAS = {"kg", "l", "u"}
ORDENES = {
    # por kilo/litro/unidad: se agrupa por familia para no mezclar kilos con litros
    "base_asc": ("familia", "precio_por_base"),
    "base_desc": ("familia", "-precio_por_base"),
    "precio_asc": ("precio_convertido",),
    "precio_desc": ("-precio_convertido",),
}


@dataclass
class Filtros:
    componente: int | None = None
    categoria: int | None = None
    marca: int | None = None
    pais: int | None = None
    comercio: int | None = None
    texto: str = ""
    familia: str = ""
    solo_stock: bool = True
    solo_ofertas: bool = False
    moneda: str = "ARS"
    orden: str = "base_asc"
    pagina: int = 1

    @property
    def hay_filtro(self) -> bool:
        # "Ver ofertas" cuenta como filtro por sí solo: apretarlo sin nada más lista todas las ofertas.
        return any([
            self.componente, self.categoria, self.marca, self.pais, self.comercio, self.texto, self.familia,
            self.solo_ofertas,
        ])


# ---- Equivalencias español <-> portugués para el buscador ----
# Cada palabra que se escribe busca también sus equivalentes (ej. "girasol" también
# "girassol", "leche" también "leite"), así los productos de Brasil aparecen igual.
# Sale de lo que YA está cargado en la base:
#   - TerminoBusqueda: los términos de cada componente en es/pt (Leche: leche/leite...).
#   - SinonimoTipo: cada tipo con sus sinónimos (Aceite girasol: girasol/aceite de girasol).
# más estos grupos agregados a mano:
EQUIVALENCIAS_EXTRA = [
    {"girasol", "girassol"},
    {"descremada", "desnatado", "desnatada"},
]
# Las equivalencias cambian muy de vez en cuando: se arman una vez y se reusan unos minutos
# (el buscador pide resultados a cada tecla, no tiene sentido releerlas cada vez).
_SEGUNDOS_CACHE_EQUIVALENCIAS = 300
_cache_equivalencias = {"armado": 0.0, "grupos": {}}


def _normalizar(texto: str) -> str:
    from scraping.limpieza import _normalizar as normalizar

    return normalizar(texto)


def _grupos_equivalencias() -> dict[str, set[str]]:
    """{palabra normalizada: conjunto de textos equivalentes (con su escritura original)}"""
    if time.time() - _cache_equivalencias["armado"] < _SEGUNDOS_CACHE_EQUIVALENCIAS:
        return _cache_equivalencias["grupos"]

    from catalogo.models import SinonimoTipo, TerminoBusqueda

    grupos: list[set[str]] = [set(grupo) for grupo in EQUIVALENCIAS_EXTRA]
    por_componente: dict[int, set[str]] = {}
    for termino in TerminoBusqueda.objects.values_list("componente_id", "termino"):
        por_componente.setdefault(termino[0], set()).add(termino[1])
    grupos.extend(por_componente.values())
    por_tipo: dict[int, set[str]] = {}
    for tipo_id, valor, sinonimo in SinonimoTipo.objects.values_list("tipo_id", "tipo__valor", "texto"):
        por_tipo.setdefault(tipo_id, {valor}).add(sinonimo)
    grupos.extend(por_tipo.values())

    indice: dict[str, set[str]] = {}
    for grupo in grupos:
        for texto in grupo:
            indice.setdefault(_normalizar(texto), set()).update(grupo)
    _cache_equivalencias.update(armado=time.time(), grupos=indice)
    return indice


def _condicion_palabra(palabra: str) -> Q:
    """
    La palabra escrita (en el nombre o la marca, como siempre) O cualquiera de sus
    equivalentes en el nombre. Un equivalente con "+" (ej. "erva+mate") pide todas sus
    partes, en cualquier orden — igual que en los scrapers.
    """
    condicion = Q(producto__nombre__icontains=palabra) | Q(producto__marca__nombre__icontains=palabra)
    for equivalente in _grupos_equivalencias().get(_normalizar(palabra), ()):
        partes = [p.strip() for p in equivalente.split("+") if p.strip()]
        if partes:
            condicion |= reduce(and_, [Q(producto__nombre__icontains=p) for p in partes])
    return condicion


def _entero(valor) -> int | None:
    try:
        numero = int(valor)
    except (TypeError, ValueError):
        return None
    return numero if numero > 0 else None


def filtros_desde_parametros(params, monedas_validas) -> Filtros:
    moneda = (params.get("moneda") or "ARS").upper()
    orden = params.get("orden") or "base_asc"
    familia = params.get("familia") or ""
    return Filtros(
        componente=_entero(params.get("componente")),
        categoria=_entero(params.get("categoria")),
        marca=_entero(params.get("marca")),
        pais=_entero(params.get("pais")),
        comercio=_entero(params.get("comercio")),
        texto=(params.get("q") or "").strip()[:80],
        familia=familia if familia in FAMILIAS_VALIDAS else "",
        solo_stock=params.get("stock", "1") != "0",
        solo_ofertas=params.get("ofertas") == "1",
        moneda=moneda if moneda in monedas_validas else "ARS",
        orden=orden if orden in ORDENES else "base_asc",
        pagina=_entero(params.get("pagina")) or 1,
    )


def buscar(filtros: Filtros, tasas: dict | None = None):
    """Queryset de Precio anotado y ordenado según los filtros (vacío si no hay ningún filtro)."""
    tasas = tasas if tasas is not None else obtener_tasas()
    consulta = ultimos_precios().filter(producto__activo=True)
    if not filtros.hay_filtro:
        return consulta.none()

    if filtros.componente:
        consulta = consulta.filter(producto__componente_id=filtros.componente)
    if filtros.categoria:
        consulta = consulta.filter(producto__componente__categoria_id=filtros.categoria)
    if filtros.marca:
        consulta = consulta.filter(producto__marca_id=filtros.marca)
    if filtros.pais:
        consulta = consulta.filter(comercio__region__pais_id=filtros.pais)
    if filtros.comercio:
        consulta = consulta.filter(comercio_id=filtros.comercio)
    if filtros.solo_stock:
        consulta = consulta.filter(disponible=True)
    if filtros.solo_ofertas:
        consulta = consulta.filter(en_oferta=True)
    # Cada palabra tiene que aparecer (ella o un equivalente es/pt, ver _condicion_palabra).
    for palabra in filtros.texto.split():
        consulta = consulta.filter(_condicion_palabra(palabra))

    consulta = anotar_comparables(consulta, filtros.moneda, tasas)
    if filtros.familia:
        consulta = consulta.filter(familia=filtros.familia)
    return (
        consulta.select_related(
            "producto", "producto__marca", "producto__tipo", "producto__unidad_medida",
            "producto__componente", "producto__componente__categoria",
            "comercio", "comercio__region__pais",
        ).order_by(*ORDENES[filtros.orden], "id")
    )
