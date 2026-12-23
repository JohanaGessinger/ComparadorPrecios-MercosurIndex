from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django import forms
from django.contrib import messages
from django.contrib.auth import login, views as auth_views
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User
from django.core.paginator import Paginator
from django.db.models import Avg, Count, DecimalField, ExpressionWrapper, F, Max, Min, Q
from django.db.models.functions import ExtractWeekDay, TruncDate
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from catalogo.models import Categoria, Comercio, ComponenteCanasta, Marca, Pais, Producto, TipoConocido
from precios.comparador import FAMILIAS, anotar_comparables
from precios.cotizaciones import obtener_tasas
from precios.models import Cotizacion, Precio

from .busqueda import TAMANO_PAGINA, buscar, filtros_desde_parametros
from .canasta import precio_por_base_por_comercio, promedio_por_componente
from .models import BusquedaRegistrada


def landing(request):
    """
    Portada pública (sin login): presenta la herramienta antes de pedir cuenta. El gráfico de
    muestra usa datos reales ya cargados (no inventados), para que lo que se ve acá sea
    exactamente lo que después se encuentra adentro.
    """
    comercios_reales = Comercio.objects.filter(activo=True).exclude(nombre__icontains="demo")
    tasas = obtener_tasas()

    # Gráfico de muestra: evolución de un producto real con historial largo en más de un país.
    producto_demo = Producto.objects.filter(slug="aceite-cocinero-girasol-900ml").first()
    series_demo = {}
    if producto_demo:
        # Convertido a ARS: comercios de países distintos no se pueden comparar en su moneda
        # cruda (Stock vende en guaraníes, el resto en pesos) — mismo criterio que el resto del sitio.
        precios_demo = anotar_comparables(
            Precio.objects.filter(producto=producto_demo).select_related("comercio", "comercio__region__pais"),
            "ARS", tasas,
        ).order_by("fecha_relevamiento")
        for precio in precios_demo:
            etiqueta = f"{precio.comercio.nombre} ({precio.comercio.region.pais.codigo_iso})"
            series_demo.setdefault(etiqueta, []).append(
                {"x": precio.fecha_relevamiento.date().isoformat(), "y": round(float(precio.precio_convertido), 2)},
            )

    return render(request, "dashboard/landing.html", {
        "cantidad_productos": Producto.objects.filter(activo=True).count(),
        "cantidad_comercios": comercios_reales.count(),
        "cantidad_paises": Pais.objects.filter(regiones__comercios__in=comercios_reales).distinct().count(),
        "nombre_producto_demo": producto_demo.nombre if producto_demo else "",
        "series_demo": series_demo,
    })


@login_required
def index(request):
    """
    Comparador: arranca solo con los filtros; los resultados se piden a
    `api_buscar` a medida que el usuario filtra (ver static/js/comparador.js).
    """
    tasas = obtener_tasas()
    return render(request, "dashboard/index.html", {
        "componentes": ComponenteCanasta.objects.order_by("nombre"),
        "categorias": Categoria.objects.order_by("nombre"),
        # Uruguay todavía no tiene ningún comercio cargado — se saca del filtro para no
        # ofrecer una opción que siempre da 0 resultados.
        "paises": Pais.objects.exclude(codigo_iso="URY").order_by("nombre"),
        "comercios": Comercio.objects.filter(activo=True).select_related("region__pais").order_by("nombre"),
        "monedas": sorted(tasas),
        # {moneda: unidades por 1 USD} — el carrito lateral convierte con esto cuando el
        # usuario cambia de moneda (ver static/js/carrito_comparador.js).
        "tasas": {moneda: float(tasa) for moneda, tasa in tasas.items()},
    })


@login_required
def api_buscar(request):
    """Resultados paginados del comparador, ya convertidos a la moneda pedida y ordenados."""
    tasas = obtener_tasas()
    filtros = filtros_desde_parametros(request.GET, tasas)
    if not filtros.hay_filtro:
        return JsonResponse({"hay_filtro": False, "resultados": [], "total": 0, "pagina": 1, "paginas": 0})

    resultados_busqueda = buscar(filtros, tasas)
    pagina = Paginator(resultados_busqueda, TAMANO_PAGINA).get_page(filtros.pagina)
    decimales = 3 if filtros.moneda == "USD" else 2

    if filtros.pagina == 1:  # solo la primera página de cada búsqueda, ver BusquedaRegistrada
        BusquedaRegistrada.objects.create(
            usuario=request.user,
            componente_id=filtros.componente,
            categoria_id=filtros.categoria,
            marca_id=filtros.marca,
            pais_id=filtros.pais,
            comercio_id=filtros.comercio,
            texto=filtros.texto,
            moneda=filtros.moneda,
            cantidad_resultados=pagina.paginator.count,
        )
    resultados = []
    for precio in pagina.object_list:
        producto = precio.producto
        cantidad = producto.cantidad_referencia.normalize()
        resultados.append({
            "producto": producto.nombre,
            "slug": producto.slug,
            "componente": producto.componente.nombre,
            "marca": producto.marca.nombre if producto.marca_id else "",
            "tipo": producto.tipo.valor if producto.tipo_id else "",
            "cantidad": f"{cantidad:f} {producto.unidad_medida.abreviatura}",
            "comercio": precio.comercio.nombre,
            "comercio_id": precio.comercio_id,
            "pais": precio.comercio.region.pais.codigo_iso,
            "precio": float(precio.precio),
            "moneda": precio.moneda,
            "precio_convertido": round(float(precio.precio_convertido), decimales),
            "precio_por_base": round(float(precio.precio_por_base), decimales),
            "familia": precio.familia,
            "disponible": precio.disponible,
            "en_oferta": precio.en_oferta,
            "url": precio.url_origen,
            "imagen_url": precio.imagen_url,
            "fecha": precio.fecha_relevamiento.date().isoformat(),
        })

    # El más barato de TODOS los resultados (no solo de esta página), según el criterio de
    # orden elegido, para que el comparador pinte de verde esa tarjeta esté en la página que
    # esté. Por kilo/litro hay un mínimo por familia (kg, l, u): no tiene sentido comparar
    # un precio por kilo contra uno por litro. Redondeado igual que cada resultado, así la
    # pantalla los compara directo.
    sin_orden = resultados_busqueda.order_by()
    if filtros.orden.startswith("base"):
        minimos = {
            fila["familia"]: round(float(fila["minimo"]), decimales)
            for fila in sin_orden.values("familia").annotate(minimo=Min("precio_por_base"))
        }
        mas_barato = {"criterio": "base", "minimos": minimos}
    else:
        minimo = sin_orden.aggregate(minimo=Min("precio_convertido"))["minimo"]
        mas_barato = {"criterio": "precio", "minimo": round(float(minimo), decimales) if minimo is not None else None}

    fecha_cotizacion = Cotizacion.objects.aggregate(ultima=Max("fecha"))["ultima"]
    return JsonResponse({
        "hay_filtro": True,
        "resultados": resultados,
        "total": pagina.paginator.count,
        "pagina": pagina.number,
        "paginas": pagina.paginator.num_pages,
        "moneda": filtros.moneda,
        "mas_barato": mas_barato,
        "fecha_cotizacion": fecha_cotizacion.isoformat() if fecha_cotizacion else None,
    })


@login_required
def api_marcas(request):
    """Autocompletado de marcas por texto (hay miles, no se listan todas)."""
    texto = (request.GET.get("q") or "").strip()
    if len(texto) < 2:
        return JsonResponse({"marcas": []})
    marcas = (
        Marca.objects.filter(productos__activo=True, nombre__icontains=texto)
        .annotate(n=Count("productos")).order_by("-n", "nombre")[:15]
    )
    return JsonResponse({"marcas": [{"id": m.id, "nombre": m.nombre} for m in marcas]})


# En plural, para la frase "Los viernes son los días con más ofertas" (weekday(): 0=lunes).
DIAS_SEMANA_PLURAL = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábados", "domingos"]
# Etiquetas del gráfico "Día con más ofertas" (weekday(): 0=lunes).
NOMBRES_DIA = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]


def _resumen_menu_dashboard():
    """
    Los datos que muestran las tarjetas del menú del Dashboard (cada tarjeta dice ya el
    resultado, no solo el nombre de la sección). Mismo criterio que las APIs de ofertas:
    solo comercios cuyo scraper puede detectar ofertas.
    """
    ofertas = Precio.objects.filter(en_oferta=True, comercio__fuente_scraping__detecta_ofertas=True)

    # Ofertas por día (fecha local) — base de las dos primeras tarjetas.
    por_fecha = list(
        ofertas.annotate(dia=TruncDate("fecha_relevamiento"))
        .values("dia").annotate(cantidad=Count("id")).order_by("dia")
    )

    # Actualmente: el súper con más ofertas en la última actualización (el último día con
    # datos), mismo criterio que la opción "última actualización" de api_ofertas_comercio.
    lider_actual = None
    if por_fecha:
        lider_actual = (
            ofertas.filter(fecha_relevamiento__date=por_fecha[-1]["dia"])
            .values("comercio__nombre").annotate(cantidad=Count("id")).order_by("-cantidad").first()
        )

    # Día de la semana con más ofertas: PROMEDIO por día, no total — lunes/miércoles/
    # viernes se scrapean todas las semanas y martes/jueves solo a veces, así que sumando
    # el total esos días ganarían solo por tener más corridas.
    totales_dia_semana = {}
    for fila in por_fecha:
        acumulado = totales_dia_semana.setdefault(fila["dia"].weekday(), [0, 0])
        acumulado[0] += fila["cantidad"]
        acumulado[1] += 1
    mejor_dia_semana = max(
        totales_dia_semana.items(), key=lambda item: item[1][0] / item[1][1], default=None,
    )

    # Mayor descuento promedio: mismo cálculo que api_ofertas_porcentaje sin filtros.
    lider_descuento = (
        ofertas.filter(precio_original__isnull=False)
        .annotate(porcentaje_descuento=ExpressionWrapper(
            (F("precio_original") - F("precio")) * 100 / F("precio_original"),
            output_field=DecimalField(max_digits=6, decimal_places=2),
        ))
        .values("comercio__nombre").annotate(promedio=Avg("porcentaje_descuento")).order_by("-promedio").first()
    )

    return {
        "actual": {"comercio": lider_actual["comercio__nombre"], "cantidad": lider_actual["cantidad"]}
        if lider_actual else None,
        "dia_semana": {
            "dia": DIAS_SEMANA_PLURAL[mejor_dia_semana[0]],
            "promedio": round(mejor_dia_semana[1][0] / mejor_dia_semana[1][1]),
        } if mejor_dia_semana else None,
        "descuento": {
            "comercio": lider_descuento["comercio__nombre"],
            "porcentaje": round(float(lider_descuento["promedio"]), 1),
        } if lider_descuento else None,
    }


@login_required
def panel(request):
    """Dashboard: precio promedio de cada componente, filtrable por comercio y por componente."""
    return render(request, "dashboard/panel.html", {
        "resumen_menu": _resumen_menu_dashboard(),
        "comercios": Comercio.objects.filter(activo=True).select_related("region__pais").order_by("nombre"),
        # Para el filtro de "Día con más ofertas": solo comercios cuyo scraper puede
        # detectar ofertas (ver FuenteScraping.detecta_ofertas) — el resto siempre da
        # en_oferta=False porque no se puede ver, no porque no haya ofertas reales, y
        # ofrecerlos en el filtro llevaría a un gráfico vacío sin explicación.
        "comercios_con_ofertas": Comercio.objects.filter(
            activo=True, fuente_scraping__detecta_ofertas=True,
        ).select_related("region__pais").order_by("nombre"),
        "componentes": ComponenteCanasta.objects.order_by("nombre"),
        "categorias": Categoria.objects.order_by("nombre"),
        # Uruguay todavía no tiene ningún comercio cargado — se saca del filtro para no
        # ofrecer una opción que siempre da 0 resultados.
        "paises": Pais.objects.exclude(codigo_iso="URY").order_by("nombre"),
        "monedas": sorted(obtener_tasas()),
    })


def _id_valido(texto):
    return int(texto) if texto and texto.isdigit() else None


@login_required
def api_promedio(request):
    return JsonResponse(promedio_por_componente(
        request.GET.get("moneda", "ARS").upper(),
        _id_valido(request.GET.get("comercio")),
        _id_valido(request.GET.get("componente")),
        _id_valido(request.GET.get("tipo")),
    ))


@login_required
def api_tipos(request):
    """
    Autocompletado de tipos conocidos de un componente (hay decenas por componente, no se listan
    todos): requiere texto y devuelve solo los que tienen algún producto activo.
    """
    componente_id = _id_valido(request.GET.get("componente"))
    texto = (request.GET.get("q") or "").strip()
    if not componente_id or len(texto) < 2:
        return JsonResponse({"tipos": []})
    tipos = (
        TipoConocido.objects.filter(componente_id=componente_id, valor__icontains=texto, productos__activo=True)
        .distinct().order_by("valor")[:15]
    )
    return JsonResponse({"tipos": [{"id": t.id, "valor": t.valor} for t in tipos]})


@login_required
def api_presentaciones(request):
    """
    Presentaciones reales (cantidad + unidad) que existen entre los productos activos de un
    componente — ej. Arroz: "500 g", "1 kg", "5 kg". Para que el carrito ofrezca solo tamaños
    que de verdad se venden, en vez de un número libre en una unidad genérica.
    """
    componente_id = _id_valido(request.GET.get("componente"))
    if not componente_id:
        return JsonResponse({"presentaciones": []})

    filas = (
        Producto.objects.filter(componente_id=componente_id, activo=True)
        .order_by()  # sin esto, el "distinct" arrastra el orden por defecto de Producto (nombre) y no agrupa bien
        .values_list("cantidad_referencia", "unidad_medida__abreviatura")
        .distinct()
    )
    presentaciones = []
    for cantidad, abreviatura in filas:
        if abreviatura not in FAMILIAS:
            continue
        _, factor = FAMILIAS[abreviatura]
        cantidad = cantidad.normalize()
        presentaciones.append({
            "etiqueta": f"{cantidad:f} {abreviatura}",
            "cantidad_base": float(cantidad * factor),
        })
    presentaciones.sort(key=lambda p: p["cantidad_base"])
    return JsonResponse({"presentaciones": presentaciones})


@login_required
def producto_detalle(request, slug):
    producto = get_object_or_404(Producto, slug=slug, activo=True)
    precios = (
        Precio.objects.filter(producto=producto)
        .select_related("comercio", "comercio__region__pais")
        .order_by("fecha_relevamiento")
    )
    comercios = sorted({p.comercio for p in precios}, key=lambda c: c.nombre)
    return render(request, "dashboard/producto_detalle.html", {
        "producto": producto,
        "comercios": comercios,
    })


@login_required
def api_historial_precios(request, slug):
    """Serie temporal de precios de un producto, agrupada por comercio, para el gráfico (Chart.js)."""
    producto = get_object_or_404(Producto, slug=slug)
    precios = (
        Precio.objects.filter(producto=producto)
        .select_related("comercio")
        .order_by("fecha_relevamiento")
    )

    series = {}
    for precio in precios:
        serie = series.setdefault(precio.comercio.nombre, [])
        serie.append({
            "fecha": precio.fecha_relevamiento.isoformat(),
            "precio": float(precio.precio),
            "en_oferta": precio.en_oferta,
        })

    return JsonResponse({"producto": producto.nombre, "series": series})


LIMITE_PRODUCTOS_EVOLUCION = 5


def _pares_producto_comercio(texto: str) -> list[tuple[str, int]]:
    """Parsea "slug1:3,slug2:7" -> [("slug1", 3), ("slug2", 7)], hasta el límite permitido."""
    pares = []
    for item in (texto or "").split(","):
        slug, _, comercio = item.partition(":")
        comercio_id = _id_valido(comercio)
        if slug and comercio_id:
            pares.append((slug, comercio_id))
    return pares[:LIMITE_PRODUCTOS_EVOLUCION]


@login_required
def api_historial_multiple(request):
    """
    Serie temporal de hasta LIMITE_PRODUCTOS_EVOLUCION productos, cada uno en el comercio
    donde se lo eligió (pueden ser comercios distintos): se convierten todos a la moneda
    pedida con la cotización más reciente, igual que el resto del comparador. Para el
    gráfico de "comparar evolución" del Dashboard.
    """
    tasas = obtener_tasas()
    moneda = (request.GET.get("moneda") or "ARS").upper()
    if moneda not in tasas:
        moneda = "ARS"
    pares = _pares_producto_comercio(request.GET.get("items"))
    if not pares:
        return JsonResponse({"series": {}, "moneda": moneda})

    condicion = Q()
    for slug, comercio_id in pares:
        condicion |= Q(producto__slug=slug, comercio_id=comercio_id)

    precios = anotar_comparables(
        Precio.objects.filter(condicion).select_related("producto", "comercio").order_by("fecha_relevamiento"),
        moneda, tasas,
    )
    series = {}
    for precio in precios:
        etiqueta = f"{precio.producto.nombre} ({precio.comercio.nombre})"
        serie = series.setdefault(etiqueta, [])
        serie.append({
            "fecha": precio.fecha_relevamiento.isoformat(),
            "precio": round(float(precio.precio_convertido), 3),
            "en_oferta": precio.en_oferta,
        })

    return JsonResponse({"series": series, "moneda": moneda})


LIMITE_ITEMS_CARRITO = 45  # generoso: la canasta completa del proyecto tiene 45 componentes


def _items_carrito(texto: str) -> list[dict]:
    """Parsea "componente:cantidad:marca,..." (marca puede venir vacía) hasta el límite permitido."""
    items = []
    for parte in (texto or "").split(","):
        if not parte:
            continue
        campos = parte.split(":")
        if len(campos) != 3:
            continue
        componente_id = _id_valido(campos[0])
        try:
            cantidad = Decimal(campos[1])
        except InvalidOperation:
            cantidad = None
        if componente_id and cantidad and cantidad > 0:
            items.append({"componente_id": componente_id, "cantidad": cantidad, "marca_id": _id_valido(campos[2])})
    return items[:LIMITE_ITEMS_CARRITO]


@login_required
def api_carrito_total(request):
    """
    Total a pagar en cada comercio por un carrito armado como cantidades de componentes (ej:
    "2 kg de Arroz", opcionalmente de una marca puntual). Un comercio solo entra en la
    comparación si tiene productos con stock de TODOS los componentes elegidos — así el total
    de cada comercio corresponde siempre al mismo carrito, no a uno recortado.
    """
    tasas = obtener_tasas()
    moneda = (request.GET.get("moneda") or "ARS").upper()
    if moneda not in tasas:
        moneda = "ARS"
    items = _items_carrito(request.GET.get("items"))
    if not items:
        return JsonResponse({"comercios": [], "moneda": moneda, "cantidad_items": 0})

    totales: dict[int, dict] = {}
    comercios_validos = None
    for item in items:
        precios_comercio = precio_por_base_por_comercio(item["componente_id"], moneda, tasas, item["marca_id"])
        ids_este_item = set(precios_comercio)
        comercios_validos = ids_este_item if comercios_validos is None else comercios_validos & ids_este_item
        for comercio_id, datos in precios_comercio.items():
            fila = totales.setdefault(comercio_id, {"comercio": datos["comercio"], "pais": datos["pais"], "total": Decimal(0)})
            fila["total"] += datos["precio_por_base"] * item["cantidad"]

    resultados = [
        {"comercio": totales[cid]["comercio"], "pais": totales[cid]["pais"], "total": round(float(totales[cid]["total"]), 2)}
        for cid in (comercios_validos or set())
    ]
    resultados.sort(key=lambda r: r["total"])
    return JsonResponse({"comercios": resultados, "moneda": moneda, "cantidad_items": len(items)})


# Días en que corre el scraper de "actualizar precios" (lunes/miércoles/viernes) — los
# únicos que tiene sentido ofrecer como filtro. Números según ExtractWeekDay/__week_day
# de Django: 1=domingo, 2=lunes, 3=martes, 4=miércoles, 5=jueves, 6=viernes, 7=sábado.
DIAS_SCRAPEO = {"lunes": 2, "miercoles": 4, "viernes": 6}
ETIQUETAS_DIA = {"lunes": "Lunes", "miercoles": "Miércoles", "viernes": "Viernes"}


@login_required
def api_ofertas_comercio(request):
    """
    Cantidad de precios relevados como oferta, agrupados por comercio — filtrable por
    componente/marca/tipo (para acotar a un producto puntual), por día de scrapeo
    (lunes/miércoles/viernes) y, si se pide, restringido a la última actualización (la
    fecha más reciente dentro de ese recorte) en vez de todo el historial acumulado.
    """
    componente_id = _id_valido(request.GET.get("componente"))
    categoria_id = _id_valido(request.GET.get("categoria"))
    marca_id = _id_valido(request.GET.get("marca"))
    tipo_id = _id_valido(request.GET.get("tipo"))
    # Uno o varios días: ?dia=lunes o ?dia=lunes,viernes (en el Dashboard se marcan como chips).
    dias = [d for d in (request.GET.get("dia") or "").strip().lower().split(",") if d in DIAS_SCRAPEO]
    solo_ultima = request.GET.get("ultima_actualizacion") == "1"

    # Excluye comercios cuyo scraper no tiene cómo detectar ofertas en el sitio (no hay
    # precio tachado/de lista para comparar) — ahí "en_oferta" siempre da False porque no
    # se puede ver, no porque no haya ofertas reales. Mostrarlos en 0 sería engañoso.
    precios = Precio.objects.filter(en_oferta=True, comercio__fuente_scraping__detecta_ofertas=True)
    if componente_id:
        precios = precios.filter(producto__componente_id=componente_id)
    if categoria_id:
        precios = precios.filter(producto__componente__categoria_id=categoria_id)
    if marca_id:
        precios = precios.filter(producto__marca_id=marca_id)
    if tipo_id:
        precios = precios.filter(producto__tipo_id=tipo_id)
    if dias:
        precios = precios.annotate(dia_semana=ExtractWeekDay("fecha_relevamiento")).filter(
            dia_semana__in=[DIAS_SCRAPEO[d] for d in dias],
        )

    if solo_ultima:
        # ultima_fecha viene en UTC (fecha_relevamiento se guarda así) — hay que pasarlo
        # a hora local ANTES de sacarle .date(), porque el lookup "__date" de abajo
        # convierte a TIME_ZONE (Argentina) antes de comparar. Sin esto, una medianoche
        # UTC que cae del otro lado de la medianoche local nunca matcheaba con nada.
        ultima_fecha = precios.aggregate(ultima=Max("fecha_relevamiento"))["ultima"]
        precios = (
            precios.filter(fecha_relevamiento__date=timezone.localtime(ultima_fecha).date())
            if ultima_fecha else precios.none()
        )

    filas = (
        precios.values("comercio__nombre", "comercio__region__pais__codigo_iso")
        .annotate(cantidad=Count("id"))
        .order_by("-cantidad")
    )
    comercios = [
        {"comercio": f["comercio__nombre"], "pais": f["comercio__region__pais__codigo_iso"], "cantidad": f["cantidad"]}
        for f in filas
    ]
    return JsonResponse({"comercios": comercios})


@login_required
def api_ofertas_dia(request):
    """
    Cantidad de precios en oferta por día de scrapeo, filtrable por uno o varios comercios
    (?comercio=1,4,7 — sin filtro = todos). Por defecto cuenta todo el histórico (solo
    lunes/miércoles/viernes, los días del job); con ?ultima_semana=1 cuenta solo los
    últimos 7 días, día por día — ahí entran todos los días que tengan datos.
    """
    ids_comercio = [i for i in (_id_valido(t.strip()) for t in (request.GET.get("comercio") or "").split(",")) if i]
    # mismo criterio que api_ofertas_comercio: afuera los comercios que no tienen cómo
    # detectar ofertas en el sitio.
    precios = Precio.objects.filter(en_oferta=True, comercio__fuente_scraping__detecta_ofertas=True)
    if ids_comercio:
        precios = precios.filter(comercio_id__in=ids_comercio)

    if request.GET.get("ultima_semana") == "1":
        # La última semana CON DATOS: la semana (lunes a domingo) del último día con ofertas
        # relevadas — no los 7 días hasta hoy: si hace días que no se scrapea, eso venía vacío.
        ultima = precios.aggregate(ultima=Max("fecha_relevamiento"))["ultima"]
        if ultima is None:
            return JsonResponse({"dias": [], "desde": None, "hasta": None})
        ultimo_dia = timezone.localtime(ultima).date()
        desde = ultimo_dia - timedelta(days=ultimo_dia.weekday())
        hasta = desde + timedelta(days=6)
        conteos = dict(
            precios.filter(fecha_relevamiento__date__gte=desde, fecha_relevamiento__date__lte=hasta)
            .annotate(dia=TruncDate("fecha_relevamiento"))
            .values("dia").annotate(cantidad=Count("id"))
            .values_list("dia", "cantidad")
        )
        # En orden de lunes a domingo (no cronológico), igual que el gráfico histórico;
        # sábado y domingo solo si tienen datos (casi nunca se scrapea el fin de semana).
        por_dia_semana = {fecha.weekday(): cantidad for fecha, cantidad in conteos.items()}
        dias = [
            {"dia": NOMBRES_DIA[i], "cantidad": por_dia_semana.get(i, 0)}
            for i in range(7) if i < 5 or por_dia_semana.get(i)
        ]
        return JsonResponse({"dias": dias, "desde": desde.isoformat(), "hasta": hasta.isoformat()})

    conteos = dict(
        precios.annotate(dia_semana=ExtractWeekDay("fecha_relevamiento"))
        .filter(dia_semana__in=DIAS_SCRAPEO.values())
        .values("dia_semana")
        .annotate(cantidad=Count("id"))
        .values_list("dia_semana", "cantidad")
    )
    dias = [
        {"dia": ETIQUETAS_DIA[clave], "cantidad": conteos.get(numero, 0)}
        for clave, numero in DIAS_SCRAPEO.items()
    ]
    return JsonResponse({"dias": dias})


@login_required
def api_ofertas_porcentaje(request):
    """
    Porcentaje de descuento PROMEDIO de las ofertas de cada comercio: por cada precio en
    oferta, (precio_original - precio) / precio_original — y se promedia por comercio.
    Mismos filtros que api_ofertas_comercio (producto puntual, día de scrapeo, última
    actualización) y mismo criterio de exclusión (solo comercios que pueden detectar
    ofertas: necesitan precio_original cargado, no solo el flag en_oferta).
    """
    componente_id = _id_valido(request.GET.get("componente"))
    marca_id = _id_valido(request.GET.get("marca"))
    tipo_id = _id_valido(request.GET.get("tipo"))
    # Uno o varios días (?dia=lunes,viernes), igual que api_ofertas_comercio.
    dias = [d for d in (request.GET.get("dia") or "").strip().lower().split(",") if d in DIAS_SCRAPEO]
    solo_ultima = request.GET.get("ultima_actualizacion") == "1"

    precios = Precio.objects.filter(
        en_oferta=True, precio_original__isnull=False, comercio__fuente_scraping__detecta_ofertas=True,
    )
    if componente_id:
        precios = precios.filter(producto__componente_id=componente_id)
    if marca_id:
        precios = precios.filter(producto__marca_id=marca_id)
    if tipo_id:
        precios = precios.filter(producto__tipo_id=tipo_id)
    if dias:
        precios = precios.annotate(dia_semana=ExtractWeekDay("fecha_relevamiento")).filter(
            dia_semana__in=[DIAS_SCRAPEO[d] for d in dias],
        )

    if solo_ultima:
        ultima_fecha = precios.aggregate(ultima=Max("fecha_relevamiento"))["ultima"]
        precios = (
            precios.filter(fecha_relevamiento__date=timezone.localtime(ultima_fecha).date())
            if ultima_fecha else precios.none()
        )

    precios = precios.annotate(
        porcentaje_descuento=ExpressionWrapper(
            (F("precio_original") - F("precio")) * 100 / F("precio_original"),
            output_field=DecimalField(max_digits=6, decimal_places=2),
        ),
    )
    filas = (
        precios.values("comercio__nombre", "comercio__region__pais__codigo_iso")
        .annotate(promedio=Avg("porcentaje_descuento"))
        .order_by("-promedio")
    )
    comercios = [
        {
            "comercio": f["comercio__nombre"],
            "pais": f["comercio__region__pais__codigo_iso"],
            "porcentaje": round(float(f["promedio"]), 1),
        }
        for f in filas
    ]
    return JsonResponse({"comercios": comercios})


class LoginForm(AuthenticationForm):
    """AuthenticationForm con placeholders y clases propias (para el diseño de la pantalla de login)."""

    username = forms.CharField(
        label="Usuario",
        widget=forms.TextInput(attrs={"placeholder": "Ingresá tu usuario", "class": "auth-input", "autofocus": True}),
    )
    password = forms.CharField(
        label="Contraseña",
        widget=forms.PasswordInput(attrs={"placeholder": "Ingresá tu contraseña", "class": "auth-input"}),
    )


class LoginView(auth_views.LoginView):
    template_name = "dashboard/login.html"
    authentication_form = LoginForm


class LogoutView(auth_views.LogoutView):
    pass


class RegistroForm(UserCreationForm):
    """UserCreationForm, pero con los textos de ayuda recortados, el usuario tope en 12 caracteres
    y correo electrónico (no viene en el UserCreationForm por defecto)."""

    first_name = forms.CharField(
        max_length=30,
        label="Nombre",
        widget=forms.TextInput(attrs={"placeholder": "Tu nombre", "class": "auth-input"}),
    )
    username = forms.CharField(
        max_length=12,
        label="Nombre de usuario",
        help_text="",
        widget=forms.TextInput(attrs={"placeholder": "Elegí un nombre de usuario", "class": "auth-input"}),
    )
    email = forms.EmailField(
        required=True,
        label="Correo electrónico",
        widget=forms.EmailInput(attrs={"placeholder": "nombre@ejemplo.com", "class": "auth-input"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password1"].help_text = "Usá al menos 8 caracteres, con letras y números."
        self.fields["password1"].widget.attrs.update({"placeholder": "Creá una contraseña", "class": "auth-input"})
        self.fields["password2"].label = "Confirmar contraseña"
        self.fields["password2"].help_text = ""
        self.fields["password2"].widget.attrs.update({"placeholder": "Volvé a escribir tu contraseña", "class": "auth-input"})

    def clean_email(self):
        email = self.cleaned_data["email"]
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Ya hay una cuenta registrada con ese correo.")
        return email


def registro(request):
    """
    Alta de usuario común: pública, sin login. El rol "Usuario común" se asigna solo (ver la
    señal en dashboard/models.py) — acá no se puede elegir el rol "Gestor", eso se asigna a
    mano desde el admin.
    """
    if request.method == "POST":
        form = RegistroForm(request.POST)
        if form.is_valid():
            usuario = form.save(commit=False)
            usuario.email = form.cleaned_data["email"]
            usuario.first_name = form.cleaned_data["first_name"]
            usuario.save()
            login(request, usuario)
            messages.success(request, f"¡Bienvenido, {usuario.username}! Ya podés usar el comparador y el dashboard.")
            return redirect("dashboard:index")
    else:
        form = RegistroForm()
    return render(request, "dashboard/registro.html", {"form": form})
