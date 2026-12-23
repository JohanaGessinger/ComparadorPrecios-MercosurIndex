"""
Sugerencia automática de marca para candidatos a producto, con ML "clásico" (no redes
neuronales): TF-IDF del nombre_crudo + un ensemble de clasificadores (VotingClassifier,
combina Regresión Logística y Random Forest) que vota por la marca más probable.

No reemplaza al gestor: solo sugiere, con un % de confianza, para que en "Modificar"
no tenga que escribir la marca a mano cuando el patrón ya se vio antes (ej. "Ilolay" en
el nombre crudo). El gestor siempre puede ignorar la sugerencia y escribir otra.

Entrena con los candidatos YA aprobados (CandidatoProducto.estado=APROBADO, con marca
cargada) — son los únicos con una marca confirmada por un humano, osea los únicos
ejemplos confiables para aprender de ellos. Por eso hay que reentrenar (manage.py
entrenar_sugerencias) cada vez que se aprueban/corrigen más candidatos: el modelo no
aprende solo, solo sabe lo que sabía en el momento del último entrenamiento.
"""

from pathlib import Path

from django.conf import settings

RUTA_MODELO = Path(settings.BASE_DIR) / "scraping" / "modelos_entrenados" / "modelo_marca.joblib"

# Si el modelo tiene menos confianza que esto en su mejor candidato, no se muestra
# sugerencia — para 1169+ marcas distintas (muchas con pocos ejemplos), es mejor no
# sugerir nada que sugerir cualquier cosa con 8% de confianza.
UMBRAL_CONFIANZA = 0.35

_modelo_cache = None
_intento_de_carga_hecho = False


def entrenar_modelo_marca(minimo_ejemplos_por_marca: int = 2) -> dict:
    """
    Arma el dataset con los candidatos ya aprobados, entrena el ensemble y lo guarda en
    RUTA_MODELO. Devuelve un resumen (cantidad de ejemplos, de marcas, accuracy
    estimada) para mostrar en la consola del comando de gestión.
    """
    import joblib
    from sklearn.ensemble import VotingClassifier
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import cross_val_score
    from sklearn.naive_bayes import MultinomialNB
    from sklearn.pipeline import Pipeline

    from scraping.models import CandidatoProducto

    candidatos = CandidatoProducto.objects.filter(
        estado=CandidatoProducto.Estado.APROBADO, marca__isnull=False,
    ).exclude(nombre_crudo="").exclude(marca__nombre="Sin marca").values_list(
        "nombre_crudo", "marca_id", "marca__nombre",
    )
    # "Sin marca" queda afuera del entrenamiento a propósito: es un placeholder para
    # "este producto no tiene marca puntual", no una marca real — al ser la más común
    # de las 785, el modelo la terminaba sugiriendo todo el tiempo por default en vez
    # de aprender a reconocer marcas de verdad (ver candidatos de prueba en la
    # consola: "Sin marca" ganaba con 45-59% de confianza en casi todos).

    conteo_por_marca: dict[int, int] = {}
    textos: list[str] = []
    etiquetas: list[int] = []
    nombres_por_id: dict[int, str] = {}
    for nombre_crudo, marca_id, marca_nombre in candidatos:
        conteo_por_marca[marca_id] = conteo_por_marca.get(marca_id, 0) + 1
        nombres_por_id[marca_id] = marca_nombre
        textos.append(nombre_crudo)
        etiquetas.append(marca_id)

    # Las marcas con un solo ejemplo no sirven para la validación cruzada (necesita al
    # menos 2 por clase) y tampoco le dan nada al modelo para generalizar — se
    # entrenan igual si superan el mínimo, las demás quedan afuera de este
    # entrenamiento (van a seguir sin sugerencia hasta que se aprueben más casos).
    textos_filtrados, etiquetas_filtradas = [], []
    for texto, etiqueta in zip(textos, etiquetas):
        if conteo_por_marca[etiqueta] >= minimo_ejemplos_por_marca:
            textos_filtrados.append(texto)
            etiquetas_filtradas.append(etiqueta)

    total_ejemplos = len(textos_filtrados)
    total_marcas = len(set(etiquetas_filtradas))
    if total_ejemplos < 20 or total_marcas < 2:
        return {
            "entrenado": False,
            "motivo": f"Hacen falta más candidatos aprobados con marca (hay {total_ejemplos} "
            f"usables de {total_marcas} marcas, hacen falta al menos 20 de 2 marcas distintas).",
        }

    # Random Forest quedó descartado: con miles de n-gramas de texto y 785 marcas
    # distintas, el modelo entrenado pesaba 4.2 GB (cada árbol copia reglas de split
    # sobre un espacio de miles de columnas disperso, no está pensado para esto).
    # Regresión Logística + Naive Bayes son el combo clásico para texto: lineales,
    # livianos, rápidos de entrenar/predecir, y ambos dan predict_proba de forma
    # nativa (hace falta para el % de confianza que se muestra en Candidatos).
    pipeline = Pipeline([
        # analyzer="char_wb": n-gramas de caracteres (no de palabras) — tolera errores
        # de tipeo y variantes de mayúsculas/espaciado del nombre crudo del scraper
        # mejor que un TF-IDF de palabras completas. max_features limita el
        # vocabulario (si no, con 7000+ nombres distintos el modelo también se
        # agranda de más).
        ("tfidf", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), min_df=2, max_features=20000)),
        ("ensemble", VotingClassifier(
            estimators=[
                ("logistica", LogisticRegression(max_iter=1000)),
                ("bayes", MultinomialNB()),
            ],
            voting="soft",
        )),
    ])

    # Accuracy estimada con 3-fold cross-validation (entrena 3 veces con 2/3 de los
    # datos y valida con el tercio restante) — solo para que el comando de gestión
    # muestre un número orientativo, no se usa para nada más.
    try:
        precision_estimada = cross_val_score(pipeline, textos_filtrados, etiquetas_filtradas, cv=3).mean()
    except ValueError:
        # alguna clase con menos de 3 ejemplos — cross-validation de 3 folds no se
        # puede hacer, se sigue igual sin la métrica orientativa.
        precision_estimada = None

    pipeline.fit(textos_filtrados, etiquetas_filtradas)

    RUTA_MODELO.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"pipeline": pipeline, "nombres_por_id": nombres_por_id}, RUTA_MODELO)

    global _modelo_cache, _intento_de_carga_hecho
    _modelo_cache = None
    _intento_de_carga_hecho = False

    return {
        "entrenado": True,
        "ejemplos": total_ejemplos,
        "marcas": total_marcas,
        "precision_estimada": precision_estimada,
    }


def _cargar_modelo():
    global _modelo_cache, _intento_de_carga_hecho
    if _intento_de_carga_hecho:
        return _modelo_cache
    _intento_de_carga_hecho = True
    if not RUTA_MODELO.exists():
        return None
    import joblib

    _modelo_cache = joblib.load(RUTA_MODELO)
    return _modelo_cache


def sugerir_marca(nombre_crudo: str) -> dict | None:
    """
    Devuelve {"marca_id", "marca_nombre", "confianza"} con la mejor sugerencia, o None
    si no hay modelo entrenado todavía o ninguna marca supera UMBRAL_CONFIANZA.
    """
    if not nombre_crudo:
        return None
    modelo = _cargar_modelo()
    if modelo is None:
        return None

    pipeline = modelo["pipeline"]
    nombres_por_id = modelo["nombres_por_id"]

    probabilidades = pipeline.predict_proba([nombre_crudo])[0]
    indice_mejor = probabilidades.argmax()
    confianza = float(probabilidades[indice_mejor])
    if confianza < UMBRAL_CONFIANZA:
        return None

    marca_id = int(pipeline.classes_[indice_mejor])
    return {
        "marca_id": marca_id,
        "marca_nombre": nombres_por_id.get(marca_id, ""),
        "confianza": confianza,
    }


UMBRAL_FUZZY = 0.72
# Cuando la heurística de "lo que sobra" deja tantas palabras que las combinaciones
# contiguas (_combinaciones_contiguas) pasan de este número, la pila de chips deja de
# ser útil (demasiadas opciones para elegir) — ahí se prueba el ML sobre el nombre
# completo antes de mostrarlos, en vez de nunca consultarlo. Con 4 chips entran hasta
# palabras sobrantes de a 2 (1+2+1=4); con 3 o más palabras sobrantes (6+ chips) ya
# pasa el umbral.
MAXIMO_CHIPS_HEURISTICA = 4
# Además del ratio, el bloque en común tiene que tener al menos esta cantidad de
# letras — si no, una marca corta (ej. "Hero", "Lays") puede "matchear" por una
# coincidencia de 3 letras sueltas en medio de un texto largo (pasó de verdad: "Hero"
# le ganó a "Verona" en "muzzarella VEROna xkg" por compartir "ero") y da un ratio
# alto sin que tenga sentido real.
MINIMO_LETRAS_COMUNES = 6


def _ratio_parecido(a: str, b: str) -> float:
    """
    SequenceMatcher.ratio() normal compara las dos cadenas ENTERAS — con textos de
    largo muy distinto (ej. "la campa" contra "la campagnola") castiga la diferencia
    de longitud y puede puntuar más alto una coincidencia corta e incorrecta ("la
    copa") que un prefijo largo correcto. Acá en cambio se mide qué porcentaje de la
    cadena más CORTA aparece como bloque contiguo dentro de la más larga — así una
    abreviatura que es literalmente el principio del nombre real da 1.0. Ver
    MINIMO_LETRAS_COMUNES para el otro lado del problema (coincidencias cortas).
    """
    from difflib import SequenceMatcher

    corto, largo = (a, b) if len(a) <= len(b) else (b, a)
    if not corto:
        return 0.0
    bloque = SequenceMatcher(None, corto, largo).find_longest_match(0, len(corto), 0, len(largo))
    if bloque.size < MINIMO_LETRAS_COMUNES:
        return 0.0
    return bloque.size / len(corto)


def _marca_parecida(texto_sugerido: str, pais=None, marcas_candidatas=None):
    """
    Compara `texto_sugerido` (la heurística de "lo que sobra del nombre") contra el
    nombre y los alias de cada Marca YA CARGADA, por parecido de texto (no por
    coincidencia exacta como detectar_marca) — para el caso de una abreviatura o typo
    de una marca que ya existe pero escrita distinto (ej. "La Campa" vs "La
    Campagnola"), sin que haga falta cargar ese alias puntual de antemano.

    `marcas_candidatas`: mismo criterio que en detectar_marca() — lista ya traída
    (con alias prefetcheados) para no volver a consultar/iterar ~1200 marcas por cada
    llamada (lo usa CandidatoListView para no repetirlo 25 veces por página).

    Devuelve (Marca, ratio 0-1) del mejor match si supera UMBRAL_FUZZY, si no None.
    """
    from catalogo.models import Marca

    if not texto_sugerido:
        return None
    texto = texto_sugerido.strip().lower()

    if marcas_candidatas is not None:
        marcas = [m for m in marcas_candidatas if pais is None or m.pais_id is None or m.pais_id == pais.id]
    else:
        from django.db.models import Q

        consulta = Marca.objects.filter(Q(pais__isnull=True) | Q(pais=pais)) if pais else Marca.objects.all()
        marcas = consulta.prefetch_related("alias")
    mejor_marca, mejor_ratio = None, 0.0
    for marca in marcas:
        for nombre in [marca.nombre] + [alias.texto for alias in marca.alias.all()]:
            ratio = _ratio_parecido(texto, nombre.strip().lower())
            if ratio > mejor_ratio:
                mejor_marca, mejor_ratio = marca, ratio

    if mejor_marca and mejor_ratio >= UMBRAL_FUZZY:
        return mejor_marca, mejor_ratio
    return None


def _combinaciones_contiguas(palabras: list[str]) -> list[str]:
    """
    Todas las combinaciones de palabras CONSECUTIVAS del texto sobrante, de más corta
    a más larga — la heurística no tiene forma de saber cuál tramo es la marca real
    ("Don Yeyo Doble": la marca es "Don Yeyo", "Doble" es la variante), así que en vez
    de adivinar se ofrecen TODAS las combinaciones posibles como chips y el gestor
    elige. Para ["Don", "Yeyo", "Doble"]: "Don", "Yeyo", "Doble", "Don Yeyo",
    "Yeyo Doble", "Don Yeyo Doble". Se excluye una palabra sola cuando es un artículo
    ("La" sola no sirve de nada como marca).
    """
    from scraping.limpieza import _ARTICULOS

    combinaciones = []
    total = len(palabras)
    for largo in range(1, total + 1):
        for inicio in range(0, total - largo + 1):
            tramo = palabras[inicio:inicio + largo]
            if largo == 1 and tramo[0].lower() in _ARTICULOS:
                continue
            combinaciones.append(" ".join(tramo))
    return combinaciones


def sugerir_marca_para_candidato(candidato, marcas_candidatas=None) -> dict | None:
    """
    La sugerencia que se muestra en "Modificar" (Gestión > Candidatos), en orden de
    confianza — la primera que encuentra algo, gana:

    1. detectar_marca() contra el catálogo de Marca/AliasMarca ACTUAL (la misma
       función que usa el scraper al descubrir productos) — se repite acá por si se
       cargó una Marca nueva después de que este candidato quedó pendiente; si
       matchea EXACTO (nombre o alias tal cual), es una marca que YA existe.
    2. _marca_parecida(): el texto que sobra del nombre comparado por PARECIDO (no
       exacto) contra las marcas ya cargadas — agarra abreviaturas/typos de una marca
       conocida sin que ese alias puntual esté guardado.
    3. La heurística de "lo que sobra" cruda, cuando ni el match exacto ni el parecido
       encontraron nada en el catálogo (puede ser una marca nueva que todavía no está
       cargada). Se RECALCULA acá (sugerir_marca_por_eliminacion), no se usa
       candidato.marca_sugerida tal cual — ese campo lo calculó el scraper en el
       momento del descubrimiento y puede haber quedado desactualizado si
       _palabras_restantes se corrigió después (pasó justo con el caso real
       "Fideo Campag": el campo guardado tenía el bug viejo, recalculado da "Campag").
       Si quedan MUCHAS palabras sobrantes (más de MAXIMO_CHIPS_HEURISTICA chips de
       combinaciones), la pila de chips deja de ser útil — ahí se prueba el ML sobre
       el nombre completo antes de mostrarlos (ver 4).
    4. El modelo de ML (ensemble) — entra cuando no hay texto sobrante para probar las
       otras tres, O cuando el sobrante dejó demasiadas combinaciones (ver 3).

    `marcas_candidatas`: ver detectar_marca()/_marca_parecida() — pasarlo evita que
    cada llamada vuelva a consultar el catálogo entero de marcas; CandidatoListView lo
    trae UNA vez para las 25 filas de la página en vez de 25 veces.

    Devuelve {"opciones", "origen", "confianza"} (confianza es None si no aplica, como
    en el catálogo exacto/heurística cruda) o None si no hay nada para sugerir.
    "opciones" es siempre una lista (casi siempre de 1 solo texto) — la excepción es
    "heuristica" con más de una palabra sobrante: ahí la heurística no tiene forma de
    saber CUÁL de esas palabras es la marca de verdad (ej. "Verona Horma" — "Horma" es
    el molde del queso, no parte de la marca), así que en vez de devolver las dos
    pegadas se devuelve una opción por palabra MÁS una última opción con todas juntas,
    y el gestor elige cuál usar.
    """
    from scraping.limpieza import detectar_marca, sugerir_marca_por_eliminacion

    nombre_crudo = candidato.nombre_crudo
    if not nombre_crudo:
        return None

    pais = candidato.comercio.pais if candidato.comercio_id else None
    marca_catalogo = detectar_marca(nombre_crudo, pais=pais, marcas_candidatas=marcas_candidatas)
    if marca_catalogo:
        return {"opciones": [marca_catalogo.nombre], "origen": "catalogo", "confianza": None}

    texto_sobrante = sugerir_marca_por_eliminacion(nombre_crudo, candidato.componente_buscado, candidato.tipo)
    if texto_sobrante:
        parecida = _marca_parecida(texto_sobrante, pais=pais, marcas_candidatas=marcas_candidatas)
        if parecida:
            marca, ratio = parecida
            return {"opciones": [marca.nombre], "origen": "parecido", "confianza": ratio}

        opciones = _combinaciones_contiguas(texto_sobrante.split())
        if len(opciones) > MAXIMO_CHIPS_HEURISTICA:
            # Demasiadas palabras sobrantes como para que la pila de chips sea útil —
            # mejor probar el ML sobre el nombre completo antes de mostrarlos.
            sugerencia_ml = sugerir_marca(nombre_crudo)
            if sugerencia_ml:
                return {
                    "opciones": [sugerencia_ml["marca_nombre"]], "origen": "ml",
                    "confianza": sugerencia_ml["confianza"],
                }
        return {"opciones": opciones, "origen": "heuristica", "confianza": None}

    sugerencia_ml = sugerir_marca(nombre_crudo)
    if sugerencia_ml:
        return {"opciones": [sugerencia_ml["marca_nombre"]], "origen": "ml", "confianza": sugerencia_ml["confianza"]}

    return None
