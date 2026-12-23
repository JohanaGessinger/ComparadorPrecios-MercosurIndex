"""
Funciones de limpieza/extracción automática para candidatos de scraping (Fase 1.5).
Puras: no tocan la base más que para leer catálogos ya cargados (Marca,
PalabraExcluida, TipoConocido, SinonimoTipo). Nunca inventan datos: si no
reconocen algo, devuelven None y el candidato queda pendiente de revisión.
"""

from __future__ import annotations

import re
import unicodedata
from decimal import Decimal


def _normalizar(texto: str) -> str:
    """minúsculas, sin tildes, espacios de sobra colapsados — para comparar sin ruido."""
    texto = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", texto).strip().lower()


def _contiene_como_palabra(texto_normalizado: str, fragmento: str) -> bool:
    """
    True si `fragmento` aparece en `texto_normalizado` como palabra completa,
    tolerando una "s" de plural de más o de menos al final (ej: "galleta" ->
    "galletas", pero también "fideos" -> "fideo" o "papas" -> "papa": el
    fragmento puede venir en plural aunque el nombre real del producto esté
    en singular, algo frecuente en sitios que no siguen la misma convención
    que el nombre del componente). Evita dos tipos de falso positivo: "rina"
    adentro de "haRINA" (exige límite de palabra al inicio) y "pan" adentro
    de "PANtene" o "sal" adentro de "SALteado" (exige límite de palabra al
    final, salvo por esa "s" opcional de plural).
    """
    fragmento_normalizado = _normalizar(fragmento)
    raiz = fragmento_normalizado[:-1] if fragmento_normalizado.endswith("s") else fragmento_normalizado
    patron = r"(?<!\w)" + re.escape(raiz) + r"s?(?!\w)"
    return re.search(patron, texto_normalizado) is not None


def termino_coincide(nombre_crudo: str, termino: str) -> bool:
    """
    True si `termino` (el que se mandó a buscar al sitio) aparece en el
    nombre crudo como palabra real, no como fragmento de otra palabra más
    larga. El buscador DE CADA SITIO no respeta límites de palabra (por eso
    buscar "ajo" trae "Alfajor", o "pan" trae "Pantene") — esto filtra ese
    tipo de falso positivo una sola vez, para cualquier componente, antes
    de crear el candidato, en vez de tener que listar cada palabra que lo
    causó como si fuera una exclusión propia del componente.
    """
    texto = _normalizar(nombre_crudo)
    if "+" in termino:
        # "erva+mate": todas las partes tienen que aparecer como palabra,
        # en cualquier orden y sin importar que haya otras palabras en
        # el medio (ej: "Erva Cimarrao Mate").
        partes = [p for p in termino.split("+") if p.strip()]
        return all(_contiene_como_palabra(texto, parte) for parte in partes)
    return _contiene_como_palabra(texto, termino)


def debe_excluirse(nombre_crudo: str, componente) -> str | None:
    """
    Devuelve la palabra que lo excluye, o None si no matchea ninguna palabra
    excluida del componente. `componente` es una instancia de ComponenteCanasta.
    """
    texto = _normalizar(nombre_crudo)
    for excluida in componente.palabras_excluidas.all():
        if _contiene_como_palabra(texto, excluida.palabra):
            return excluida.palabra
    return None


# Marcas que además son palabras comunes (una fruta, una flor, una frase): solo se reconocen si no hay otra
# marca en el nombre y si la palabra no está usada como ingrediente o sabor ("geleia DE damasco", "óleo DE girassol").
MARCAS_AMBIGUAS = {"damasco", "girassol", "da fazenda", "holanda", "santana", "carolina", "bob"}
_ANTES_DE_INGREDIENTE = r"(?:de|do|da|com|c|sabor|tipo|ao|ou|em|sem)"


def _es_uso_generico(texto_normalizado: str, nombre_marca: str) -> bool:
    patron = rf"(?<!\w){_ANTES_DE_INGREDIENTE}\W+" + re.escape(_normalizar(nombre_marca)) + r"s?(?!\w)"
    return re.search(patron, texto_normalizado) is not None


# Unidades reconocidas justo después de un número, para distinguir una marca puramente numérica
# (ej. "120" es una marca real de vino chileno) de una cantidad ("ACEITE ... X 120 GR").
_UNIDAD_JUNTO_A_NUMERO = r"(?:kgs?|kilos?|gs?|grs?|gramos|lts?|litros?|ml|cc|us?|un|unid|unidad|unidades)"


def _numero_es_marca(texto_normalizado: str, numero: str) -> bool:
    """
    Para una marca puramente numérica: False si el número, en este texto, es en realidad la
    cantidad del producto — pegado a una unidad de medida ("120 gr", con o sin una "x" antes) o
    parte de un decimal más largo ("51.6" contiene "51") — y no la marca.
    """
    for coincidencia in re.finditer(r"(?<!\d)" + re.escape(numero) + r"(?!\d)", texto_normalizado):
        inicio, fin = coincidencia.start(), coincidencia.end()
        pegado_a_decimal = (
            (inicio > 0 and texto_normalizado[inicio - 1] in ".,")
            or (fin < len(texto_normalizado) and texto_normalizado[fin] in ".,")
        )
        if pegado_a_decimal:
            continue
        resto = texto_normalizado[fin:]
        if re.match(r"\s*" + _UNIDAD_JUNTO_A_NUMERO + r"\b", resto):
            continue
        return True
    return False


def detectar_marca(nombre_crudo: str, pais=None, marcas_candidatas=None):
    """
    Devuelve la Marca reconocida en el texto, o None si ninguna marca conocida
    aparece. Si se pasa `pais` (instancia de catalogo.models.Pais), solo se
    prueban las marcas globales (sin país asignado) más las exclusivas de ese
    país — así una marca local paraguaya no se prueba contra un candidato
    argentino, y viceversa.

    `marcas_candidatas`: lista ya traída de la base (con sus alias ya
    prefetcheados) para evitar volver a consultar/iterar el catálogo entero en
    cada llamada — lo usa CandidatoListView para no re-consultar ~1200 marcas
    por cada una de las 25 filas de la página (sin esto, la lista de Candidatos
    tardaba ~11 segundos en cargar). Si no se pasa, se consulta acá como antes.
    """
    from catalogo.models import Marca

    texto = _normalizar(nombre_crudo)
    if marcas_candidatas is not None:
        marcas = [m for m in marcas_candidatas if pais is None or m.pais_id is None or m.pais_id == pais.id]
    else:
        from django.db.models import Q

        consulta = Marca.objects.filter(Q(pais__isnull=True) | Q(pais=pais)) if pais else Marca.objects.all()
        marcas = consulta.prefetch_related("alias")
    primera_ambigua = None
    for marca in marcas:
        nombres = [marca.nombre] + [alias.texto for alias in marca.alias.all()]
        coincide = False
        for nombre in nombres:
            if not _contiene_como_palabra(texto, nombre):
                continue
            if nombre.strip().isdigit() and not _numero_es_marca(texto, nombre.strip()):
                continue
            coincide = True
            break
        if not coincide:
            continue
        if _normalizar(marca.nombre) not in MARCAS_AMBIGUAS:
            return marca
        if primera_ambigua is None and not _es_uso_generico(texto, marca.nombre):
            primera_ambigua = marca
    return primera_ambigua


def detectar_tipo(nombre_crudo: str, componente):
    """
    Devuelve el TipoConocido reconocido en el texto. Si matchean varios tipos
    a la vez (ej: un arroz que es "largo fino" Y "000" al mismo tiempo), los
    combina automáticamente en un único TipoConocido nuevo (creado la primera
    vez que aparece esa combinación, reutilizado después) en vez de quedarse
    con uno solo y perder el resto. Los tipos ya combinados no participan
    como candidatos individuales, para no volver a combinarlos entre sí.
    """
    texto = _normalizar(nombre_crudo)
    tipos = list(
        componente.tipos_conocidos.filter(generado_automaticamente=False).prefetch_related("sinonimos")
    )

    coincidencias = []
    for tipo in tipos:
        candidatos = [sinonimo.texto for sinonimo in tipo.sinonimos.all()] + [tipo.valor]
        if any(_contiene_como_palabra(texto, candidato) for candidato in candidatos):
            coincidencias.append(tipo)

    if not coincidencias:
        return None
    if len(coincidencias) == 1:
        return coincidencias[0]

    from catalogo.models import TipoConocido

    valores_ordenados = sorted(tipo.valor for tipo in coincidencias)
    valor_combinado = " ".join(valores_ordenados)
    tipo_combinado, _ = TipoConocido.objects.get_or_create(
        componente=componente,
        valor=valor_combinado,
        defaults={"generado_automaticamente": True},
    )
    return tipo_combinado


# Unidades reconocidas -> abreviatura canónica que usa UnidadMedida en el catálogo.
_UNIDADES_EQUIVALENTES = {
    "kg": "kg", "kgs": "kg", "kilo": "kg", "kilos": "kg",
    "g": "g", "gr": "g", "grs": "g", "gramos": "g",
    "l": "l", "lt": "l", "lts": "l", "litro": "l", "litros": "l",
    "ml": "cc", "cc": "cc",  # "cc" es la abreviatura real cargada en UnidadMedida (1 cc = 1 ml)
    # productos que se cuentan por pieza, no por peso/volumen (té en saquitos,
    # café en sobres, etc.) — todos caen en la misma UnidadMedida "u".
    "u": "u", "un": "u", "unid": "u", "unidad": "u", "unidades": "u",
    "saq": "u", "saquito": "u", "saquitos": "u", "cubo": "u", "cubos": "u",
}
_PATRON_CANTIDAD = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*(kgs?|kilos?|gramos|gr|grs|g|lts?|litros?|l|ml|cc"
    r"|unidades|unidad|unid|un|u|saquitos|saquito|saq|cubos|cubo)\b",
    re.IGNORECASE,
)
# Cuando el nombre termina en "kg"/"kg."/"kilo" SIN número adelante (ej:
# "Asado de Bife Angosto kg.", "Arroz a granel por kilo") — convención de
# venta "por kilo" (carnicería, a granel), no un paquete de peso fijo.
# Se interpreta como cantidad=1, unidad=kg.
_PATRON_KG_SUELTO = re.compile(r"(?<!\d)\b(?:kgs?|kilos?)\.?\s*$", re.IGNORECASE)
# "X" pegado a la unidad, sin número en el medio (ej: "...EN BARRA XKG.", "...HORMA
# XGR") — misma idea que _PATRON_KG_SUELTO (venta por peso/volumen, sin paquete fijo)
# pero con la "x" pegada justo adelante, que le rompe el \b a _PATRON_KG_SUELTO y
# tampoco tiene el número que pide _PATRON_CANTIDAD. Antes de este patrón, ese "Xkg"
# quedaba colado en _palabras_restantes (ej. sugería "Muzzarella Verona Xkg" como
# marca en vez de "Muzzarella Verona").
_PATRON_X_UNIDAD_SUELTA = re.compile(
    r"\bx(kgs?|kilos?|gramos|gr|grs|g|lts?|litros?|l|ml|cc)\b", re.IGNORECASE,
)
# Formato "x36" / "x 12" al final del nombre (ej: "Café La Virginia Torr.x36")
# — la cantidad de unidades del paquete, sin la palabra "unidades" al lado.
_PATRON_X_CANTIDAD = re.compile(r"\bx\s*(\d+)\s*$", re.IGNORECASE)


def es_venta_a_granel(nombre_crudo: str) -> bool:
    """True si el nombre termina en "kg" suelto — venta por kilo/a granel, sin
    empaque de fábrica (carnicería, fiambrería, panadería, etc.), sin importar
    la categoría del componente."""
    return _PATRON_KG_SUELTO.search((nombre_crudo or "").strip()) is not None


def extraer_cantidad_y_unidad(nombre_crudo: str) -> tuple[Decimal, str] | None:
    """
    Busca un patrón "número + unidad" en el nombre (ej: "1kg", "500 gr", "900 cc")
    y lo devuelve normalizado a (cantidad, abreviatura de UnidadMedida: kg/g/l/ml).
    Si hay más de una coincidencia, se queda con la ÚLTIMA — en la convención
    argentina el contenido neto casi siempre va al final del nombre. Si no hay
    ningún número pero el nombre termina en "kg" suelto (precio por kilo),
    se toma como 1kg. Si termina en "x36" (formato de paquete sin la palabra
    "unidades"), se toma como 36 unidades.
    """
    coincidencias = list(_PATRON_CANTIDAD.finditer(nombre_crudo or ""))
    if not coincidencias:
        if es_venta_a_granel(nombre_crudo):
            return Decimal("1"), "kg"
        match_x = _PATRON_X_CANTIDAD.search((nombre_crudo or "").strip())
        if match_x:
            return Decimal(match_x.group(1)), "u"
        return None

    match = coincidencias[-1]
    valor_texto = match.group(1).replace(",", ".")
    unidad_texto = match.group(2).lower()

    try:
        cantidad = Decimal(valor_texto)
    except Exception:
        return None

    unidad = _UNIDADES_EQUIVALENTES.get(unidad_texto)
    if unidad is None:
        return None

    # Normalizar a la unidad "grande" cuando el número es alto, prolijidad simple.
    if unidad == "g" and cantidad >= 1000:
        cantidad = cantidad / 1000
        unidad = "kg"
    elif unidad == "cc" and cantidad >= 1000:
        cantidad = cantidad / 1000
        unidad = "l"

    return cantidad, unidad


# Palabras que no aportan nada como marca aunque queden "sueltas" (conectores,
# abreviaturas de envase, etc.) — se descartan al armar la sugerencia.
_PALABRAS_RUIDO = {
    "de", "del", "la", "el", "los", "las", "con", "sin", "y", "en", "para",
    "x", "c", "s", "n", "rec", "part", "tradic", "vit", "und", "unid",
}
# Artículos — están en _PALABRAS_RUIDO de arriba porque para TIPO son ruido de
# verdad, pero muchas marcas argentinas los llevan como parte del nombre (La
# Verona, La Campagnola, La Anónima, La Serenísima...). _palabras_restantes
# los conserva cuando se llama para sugerir MARCA (conservar_articulos=True,
# ver sugerir_marca_por_eliminacion) y los sigue sacando para sugerir TIPO,
# que auto-crea un TipoConocido sin revisión humana (sugerir_tipo_por_eliminacion)
# y no conviene arriesgar con "el"/"la" colándose ahí.
_ARTICULOS = {"la", "el", "los", "las"}


def _con_variante_plural(palabras: set[str]) -> set[str]:
    """
    Suma a cada palabra su variante de plural/singular (una "s" de más o de menos al
    final) — mismo criterio de tolerancia que ya usa _contiene_como_palabra (ver su
    docstring), pero acá hace falta aplicarlo a mano porque el filtro de
    _palabras_restantes compara por pertenencia a un set, no con esa función.
    Sin esto, un componente registrado como "Fideos" no reconocía "fideo" (singular)
    en el nombre crudo y lo dejaba colado en la marca sugerida (ej. "Fideo Campag" en
    vez de "Campag").
    """
    resultado = set(palabras)
    for palabra in palabras:
        resultado.add(palabra[:-1] if palabra.endswith("s") else f"{palabra}s")
    return resultado


def _palabras_restantes(
    nombre_crudo: str, componente, marca=None, tipo=None, conservar_articulos: bool = False,
) -> list[str]:
    """
    Lo que sobra del nombre crudo tras sacar ruido, componente (nombre + términos
    de búsqueda), marca y tipo (si se pasan, con sus sinónimos) y la cantidad+unidad.
    Compartida por `sugerir_marca_por_eliminacion` y `sugerir_tipo_por_eliminacion` —
    es el mismo "qué queda" para las dos, solo cambia qué se les pasa ya resuelto
    (marca y/o tipo) antes de llamarla.

    `conservar_articulos`: ver _ARTICULOS más arriba — True para la sugerencia de
    marca (así no se pierde el "La" de "La Verona"/"La Campagnola"), False (default)
    para la de tipo, que auto-crea catálogo sin revisión humana.
    """
    texto = _normalizar(nombre_crudo)
    texto_sin_cantidad = _PATRON_CANTIDAD.sub(" ", texto)
    texto_sin_cantidad = _PATRON_X_UNIDAD_SUELTA.sub(" ", texto_sin_cantidad)

    palabras_a_quitar = set(_PALABRAS_RUIDO)
    if conservar_articulos:
        palabras_a_quitar -= _ARTICULOS
    palabras_a_quitar.update(_normalizar(componente.nombre).split())
    for termino in componente.terminos_busqueda.values_list("termino", flat=True):
        palabras_a_quitar.update(_normalizar(termino).replace("+", " ").split())
    if marca is not None:
        palabras_a_quitar.update(_normalizar(marca.nombre).split())
    if tipo is not None:
        palabras_a_quitar.update(_normalizar(tipo.valor).split())
        for sinonimo in tipo.sinonimos.all():
            palabras_a_quitar.update(_normalizar(sinonimo.texto).split())

    palabras_a_quitar = _con_variante_plural(palabras_a_quitar)

    return [
        palabra for palabra in re.findall(r"[a-z0-9]+", texto_sin_cantidad)
        if palabra not in palabras_a_quitar and len(palabra) > 1
    ]


def sugerir_marca_por_eliminacion(nombre_crudo: str, componente, tipo) -> str:
    """
    Heurística de "lo que sobra": saca del nombre las palabras del componente
    (su nombre y sus términos de búsqueda), las del tipo ya detectado (si lo
    hay) y el número+unidad de cantidad — lo que queda es, probablemente, la
    marca, aunque no esté en el catálogo `Marca` todavía. Se devuelve como
    sugerencia (texto suelto): nunca se auto-confirma como Marca del catálogo,
    porque puede traer ruido (abreviaturas pegadas) — un humano la revisa y
    la confirma (limpia si hace falta) desde el admin.
    """
    palabras_restantes = _palabras_restantes(nombre_crudo, componente, tipo=tipo, conservar_articulos=True)
    return " ".join(palabras_restantes).title()


def sugerir_tipo_por_eliminacion(nombre_crudo: str, componente, marca):
    """
    Cuando `detectar_tipo` no matcheó ningún tipo conocido: arma uno nuevo con
    lo que sobra del nombre tras sacar componente, marca (si se detectó) y la
    cantidad+unidad — y lo crea (o reutiliza si ya existe con ese mismo texto)
    como TipoConocido con generado_automaticamente=True.

    A diferencia de `sugerir_marca_por_eliminacion` (que solo sugiere, nunca
    confirma sola una marca nueva), acá SÍ se crea directo: el objetivo es
    justamente no bloquear la promoción del candidato por falta de tipo,
    conservando igual la distinción entre variantes reales (ej: "3/0" vs
    "integral" del mismo componente/marca/peso no deben terminar mezcladas
    en un solo Producto). Si no queda nada tras sacar el ruido (el nombre no
    tiene ninguna variante para describir, solo marca+peso), se usa el
    tipo placeholder "S/D" del componente — mismo criterio que "Sin marca"
    para carnes: no bloquear por algo que legítimamente no está.
    """
    palabras_restantes = _palabras_restantes(nombre_crudo, componente, marca=marca)
    if not palabras_restantes:
        from catalogo.models import TipoConocido

        tipo_sd, _ = TipoConocido.objects.get_or_create(
            componente=componente, valor="S/D", defaults={"generado_automaticamente": True},
        )
        return tipo_sd

    from catalogo.models import TipoConocido

    # el leftover puede ser largo (nombres de producto verbosos, ej. en
    # sitios de Brasil) — se trunca a lo que entra en TipoConocido.valor
    # (max_length=60): el objetivo es distinguir variantes, no describir
    # el producto completo.
    max_len = TipoConocido._meta.get_field("valor").max_length
    valor = " ".join(palabras_restantes)
    if len(valor) > max_len:
        valor = valor[:max_len].rsplit(" ", 1)[0] or valor[:max_len]

    tipo, _ = TipoConocido.objects.get_or_create(
        componente=componente, valor=valor, defaults={"generado_automaticamente": True},
    )
    return tipo
