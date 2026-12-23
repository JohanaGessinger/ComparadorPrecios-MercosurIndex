"""
CRUDL de gestión del catálogo (componentes de la canasta), aparte del admin de Django:
pantallas propias, con sus templates, para el rol "Gestor de catálogo" (ver Perfil en
dashboard/models.py). El admin de Django sigue existiendo para tareas de carga masiva, pero
esto es lo que pidió la cátedra: un CRUDL hecho por el equipo, no el que trae Django de fábrica.
"""

import re
from datetime import date

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib.auth.models import User
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Avg, Count, DurationField, ExpressionWrapper, F, ProtectedError
from django.forms import inlineformset_factory
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView, DeleteView, TemplateView, UpdateView

from catalogo.models import AliasMarca, Categoria, ComponenteCanasta, Marca, PalabraExcluida, TipoConocido, TerminoBusqueda, UnidadMedida
from scraping.ml_sugerencias import sugerir_marca_para_candidato
from scraping.models import CandidatoProducto, EjecucionScraping, FuenteScraping
from scraping.promocion import promover_candidato

from .models import BusquedaRegistrada, Perfil, RegistroAcceso, RegistroAuditoria, registrar_auditoria

ETIQUETAS_ROL = dict(Perfil.Rol.choices)


def _es_gestor(user):
    perfil = getattr(user, "perfil", None)
    return perfil is not None and perfil.rol == Perfil.Rol.GESTOR


_PATRON_MSJ_EXCEPCION = re.compile(r"^Error leyendo (?P<nombre>.+?) \(https?://[^)]+\): (?P<exc>.+)$")
_PATRON_MSJ_SIN_PRECIO = re.compile(r"^No se pudo leer el precio de (?P<nombre>.+?) \(https?://[^)]+\)$")
_PATRON_MSJ_PRECIO_INVALIDO = re.compile(r"^Precio inválido para (?P<nombre>.+?):")


def _mensajes_legibles(mensaje: str) -> list[str]:
    """Traduce las líneas técnicas que guarda EjecucionScraping.mensaje (pensadas para
    debuggear, con URL y texto crudo de excepción tipo "404 Client Error: Not Found for
    url: ...") a algo que un Gestor pueda leer sin saber qué es un HTTP 404. Una línea que
    no matchea ningún patrón conocido se deja tal cual (mejor mostrarla cruda que perderla)."""
    legibles = []
    for linea in mensaje.splitlines():
        m = _PATRON_MSJ_EXCEPCION.match(linea)
        if m:
            if "404" in m.group("exc"):
                legibles.append(f"{m.group('nombre')} — ya no está en el sitio del comercio (la página no existe más)")
            else:
                legibles.append(f"{m.group('nombre')} — no se pudo abrir la página del producto")
            continue
        m = _PATRON_MSJ_SIN_PRECIO.match(linea)
        if m:
            legibles.append(f"{m.group('nombre')} — la página sigue pero ya no muestra precio ni opción de compra (sin stock)")
            continue
        m = _PATRON_MSJ_PRECIO_INVALIDO.match(linea)
        if m:
            legibles.append(f"{m.group('nombre')} — el precio que mostraba la página no se pudo interpretar")
            continue
        if linea.strip():
            legibles.append(linea)
    return legibles


def _diferencias(antes: dict, despues: dict, etiquetas: dict) -> str:
    """Arma el 'detalle' de RegistroAuditoria para una edición: 'Campo: antes → después' por
    cada campo que cambió (los que quedaron iguales no aparecen), separados por '; '.
    `antes`/`despues` son dicts {clave: valor_legible} con las mismas claves que `etiquetas`
    (clave -> nombre para mostrar); "—" para vacío/None, para no dejar un lado en blanco."""
    partes = []
    for clave, etiqueta in etiquetas.items():
        valor_antes, valor_despues = antes.get(clave), despues.get(clave)
        if valor_antes != valor_despues:
            partes.append(f"{etiqueta}: {valor_antes or '—'} → {valor_despues or '—'}")
    return "; ".join(partes)


class TerminoBusquedaForm(forms.ModelForm):
    """
    El nombre del componente ya está en español; lo que falta al cargar uno nuevo es el término
    en portugués (para que lo encuentren los scrapers de Ítalo / Super Muffato) — así que toda
    fila en "pt" (nueva o ya guardada) trae el idioma fijo, no editable: no tiene sentido pasar
    un término de portugués a otro idioma desde acá. Los términos que ya existían en OTRO idioma
    (los 51 en español, usados para el scraping "por término" en comercios argentinos/paraguayos)
    siguen mostrando el idioma editable, por si hace falta corregir alguno.
    """

    class Meta:
        model = TerminoBusqueda
        fields = ["idioma", "termino"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance.pk:
            self.initial["idioma"] = "pt"
            # Por defecto, Django deja pasar en blanco una fila nueva de formset si no se
            # tocó ningún campo (empty_permitted) — acá no: el término en portugués es
            # obligatorio igual que nombre/categoría, no se puede guardar el componente
            # sin cargarlo.
            self.empty_permitted = False
        self.idioma_fijo = not self.instance.pk or self.instance.idioma == "pt"
        if self.idioma_fijo:
            self.fields["idioma"].widget = forms.HiddenInput()
            self.fields["idioma"].disabled = True  # ignora lo que venga en el POST, siempre guarda "pt"


TerminoBusquedaFormSet = inlineformset_factory(
    ComponenteCanasta, TerminoBusqueda,
    form=TerminoBusquedaForm, extra=1, can_delete=False,
)

# Para editar un componente que ya tiene algún término cargado: sin fila extra en blanco (ya
# está la de "pt" para completar/corregir) — el gestor dijo que le aparecía una fila nueva de
# más cada vez que entraba a "Editar" y no entendía para qué era.
TerminoBusquedaFormSetSinExtra = inlineformset_factory(
    ComponenteCanasta, TerminoBusqueda,
    form=TerminoBusquedaForm, extra=0, can_delete=False,
)

# A diferencia de TerminoBusqueda, AliasMarca no tiene idioma que fijar al crear una fila
# nueva — un alias es simplemente "otra forma de escribir esta marca", sin más campos que
# el texto — así que alcanza con el form genérico que arma inlineformset_factory solo.
AliasMarcaFormSet = inlineformset_factory(
    Marca, AliasMarca,
    fields=["texto"], extra=1, can_delete=True,
)


class SoloGestorMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Solo deja pasar a usuarios logueados con Perfil.rol == GESTOR."""

    def test_func(self):
        perfil = getattr(self.request.user, "perfil", None)
        return perfil is not None and perfil.rol == Perfil.Rol.GESTOR


class ComponenteForm(forms.ModelForm):
    """Nombre/Categoría obligatorios, Descripción opcional (se aclara en el label, mismo
    criterio que "Palabra a excluir (opcional)" en candidatos) y nombre sin duplicados
    ignorando mayúsculas/minúsculas (evita cargar "Arroz" si ya existe "arroz")."""

    class Meta:
        model = ComponenteCanasta
        fields = ["nombre", "categoria", "descripcion"]
        labels = {
            "nombre": "Nombre (obligatorio)",
            "categoria": "Categoría (obligatoria)",
            "descripcion": "Descripción (opcional)",
        }

    def clean_nombre(self):
        nombre = self.cleaned_data["nombre"].strip()
        existentes = ComponenteCanasta.objects.filter(nombre__iexact=nombre)
        if self.instance.pk:
            existentes = existentes.exclude(pk=self.instance.pk)
        if existentes.exists():
            raise forms.ValidationError(f"Ya existe un componente llamado «{nombre}» — no se puede repetir.")
        return nombre


class ComponenteMarcaListView(SoloGestorMixin, TemplateView):
    """
    Pensada para mostrar Componentes y Marcas juntos (mismo criterio que
    ActividadListView con Accesos+Búsquedas), pero la tarjeta de Marcas se sacó del
    template por ahora: los datos de Marca tienen entradas basura (ej. una marca
    llamada ".") que hay que limpiar antes de exponer su CRUDL. El CRUDL de
    Marca/AliasMarca (MarcaCreateView/UpdateView/DeleteView, marca_form.html,
    marca_confirm_delete.html) sigue armado y anda — solo no se linkea desde acá
    todavía. Queda como TemplateView (no ListView) para no tener que volver a
    reestructurar la vista cuando se vuelva a sumar la tarjeta de Marcas.
    """

    template_name = "dashboard/gestion/componente_list.html"

    def get_template_names(self):
        # Buscador en vivo (componente_list.js): a cada letra tipeada o cambio de categoría
        # le pide a esta misma vista solo el pedacito de tabla+paginación, no la página
        # entera — se distingue por el header, mismo criterio que CandidatoUpdateView.
        if self.request.headers.get("X-Requested-With") == "fetch":
            return ["dashboard/gestion/_componente_resultados.html"]
        return [self.template_name]

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        texto_busqueda = (self.request.GET.get("q") or "").strip()
        categoria_id = self.request.GET.get("categoria") or ""
        componentes = ComponenteCanasta.objects.select_related("categoria").order_by("nombre")
        if texto_busqueda:
            componentes = componentes.filter(nombre__icontains=texto_busqueda)
        if categoria_id.isdigit():
            componentes = componentes.filter(categoria_id=categoria_id)
        contexto["pagina_componentes"] = Paginator(componentes, 25).get_page(self.request.GET.get("pagina_componentes"))
        contexto["texto_busqueda"] = texto_busqueda
        contexto["categoria_id"] = categoria_id
        contexto["categorias"] = Categoria.objects.order_by("nombre")
        return contexto


class ComponenteCreateView(SoloGestorMixin, CreateView):
    model = ComponenteCanasta
    form_class = ComponenteForm
    template_name = "dashboard/gestion/componente_form.html"
    success_url = reverse_lazy("dashboard:gestion_componentes")

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto.setdefault(
            "formset_terminos",
            TerminoBusquedaFormSet(self.request.POST or None, instance=self.object or ComponenteCanasta()),
        )
        return contexto

    def form_valid(self, form):
        # Se valida el formset ANTES de guardar nada, para no dejar un componente a medias
        # (creado pero con términos de búsqueda inválidos).
        formset = TerminoBusquedaFormSet(self.request.POST, instance=ComponenteCanasta())
        if not formset.is_valid():
            return self.render_to_response(self.get_context_data(form=form, formset_terminos=formset))
        with transaction.atomic():
            respuesta = super().form_valid(form)  # guarda self.object (el componente)
            formset.instance = self.object
            formset.save()
        registrar_auditoria(self.request, RegistroAuditoria.Accion.CREAR, "Componente", form.instance.nombre)
        messages.success(self.request, f"Se creó el componente «{form.instance.nombre}».")
        return respuesta


class ComponenteUpdateView(SoloGestorMixin, UpdateView):
    model = ComponenteCanasta
    form_class = ComponenteForm
    template_name = "dashboard/gestion/componente_form.html"
    success_url = reverse_lazy("dashboard:gestion_componentes")

    def _clase_formset(self):
        # Si ya tiene algún término cargado, sin fila extra en blanco (ver docstring de
        # TerminoBusquedaFormSetSinExtra) — recién sin ninguno (caso raro, poco probable
        # una vez creado el componente) vuelve a aparecer la fila para cargar el de "pt".
        if self.object.terminos_busqueda.exists():
            return TerminoBusquedaFormSetSinExtra
        return TerminoBusquedaFormSet

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto.setdefault(
            "formset_terminos",
            self._clase_formset()(self.request.POST or None, instance=self.object),
        )
        return contexto

    _ETIQUETAS_AUDITORIA = {"nombre": "Nombre", "categoria__nombre": "Categoría", "descripcion": "Descripción"}

    def form_valid(self, form):
        # ANTES de que form.is_valid() (ya corrido para llegar acá) pise self.object con los
        # valores nuevos en memoria — se relee de la base, todavía sin guardar nada.
        antes = ComponenteCanasta.objects.values(*self._ETIQUETAS_AUDITORIA).get(pk=self.object.pk)
        formset = self._clase_formset()(self.request.POST, instance=self.object)
        if not formset.is_valid():
            return self.render_to_response(self.get_context_data(form=form, formset_terminos=formset))
        with transaction.atomic():
            respuesta = super().form_valid(form)
            formset.save()
        despues = {
            "nombre": form.instance.nombre,
            "categoria__nombre": form.instance.categoria.nombre,
            "descripcion": form.instance.descripcion,
        }
        detalle = _diferencias(antes, despues, self._ETIQUETAS_AUDITORIA)
        registrar_auditoria(self.request, RegistroAuditoria.Accion.EDITAR, "Componente", form.instance.nombre, detalle)
        messages.success(self.request, f"Se guardaron los cambios de «{form.instance.nombre}».")
        return respuesta


class ComponenteDeleteView(SoloGestorMixin, DeleteView):
    model = ComponenteCanasta
    template_name = "dashboard/gestion/componente_confirm_delete.html"
    success_url = reverse_lazy("dashboard:gestion_componentes")

    def form_valid(self, form):
        """
        Componente.productos usa on_delete=PROTECT: si tiene productos cargados, Django no deja
        borrarlo. En vez de un error 500, se avisa y se vuelve a la lista.
        """
        nombre = self.object.nombre
        try:
            respuesta = super().form_valid(form)
        except ProtectedError:
            messages.error(
                self.request,
                f"No se puede borrar «{self.object.nombre}»: todavía tiene productos cargados "
                "(y/o palabras excluidas, tipos, términos de búsqueda). Borrá o reasigná esos "
                "productos primero.",
            )
            return self.render_to_response(self.get_context_data())
        registrar_auditoria(self.request, RegistroAuditoria.Accion.BORRAR, "Componente", nombre)
        return respuesta


class MarcaCreateView(SoloGestorMixin, CreateView):
    model = Marca
    fields = ["nombre", "pais"]
    template_name = "dashboard/gestion/marca_form.html"
    success_url = reverse_lazy("dashboard:gestion_marcas")

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto.setdefault(
            "formset_alias",
            AliasMarcaFormSet(self.request.POST or None, instance=self.object or Marca()),
        )
        return contexto

    def form_valid(self, form):
        # Mismo criterio que ComponenteCreateView: el formset se valida ANTES de guardar
        # nada, para no dejar una marca a medias (creada pero con alias inválidos).
        formset = AliasMarcaFormSet(self.request.POST, instance=Marca())
        if not formset.is_valid():
            return self.render_to_response(self.get_context_data(form=form, formset_alias=formset))
        with transaction.atomic():
            respuesta = super().form_valid(form)  # guarda self.object (la marca)
            formset.instance = self.object
            formset.save()
        registrar_auditoria(self.request, RegistroAuditoria.Accion.CREAR, "Marca", form.instance.nombre)
        messages.success(self.request, f"Se creó la marca «{form.instance.nombre}».")
        return respuesta


class MarcaUpdateView(SoloGestorMixin, UpdateView):
    model = Marca
    fields = ["nombre", "pais"]
    template_name = "dashboard/gestion/marca_form.html"
    success_url = reverse_lazy("dashboard:gestion_marcas")

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto.setdefault(
            "formset_alias",
            AliasMarcaFormSet(self.request.POST or None, instance=self.object),
        )
        return contexto

    _ETIQUETAS_AUDITORIA = {"nombre": "Nombre", "pais__nombre": "País"}

    def form_valid(self, form):
        antes = Marca.objects.values(*self._ETIQUETAS_AUDITORIA).get(pk=self.object.pk)
        formset = AliasMarcaFormSet(self.request.POST, instance=self.object)
        if not formset.is_valid():
            return self.render_to_response(self.get_context_data(form=form, formset_alias=formset))
        with transaction.atomic():
            respuesta = super().form_valid(form)
            formset.save()
        despues = {"nombre": form.instance.nombre, "pais__nombre": form.instance.pais.nombre}
        detalle = _diferencias(antes, despues, self._ETIQUETAS_AUDITORIA)
        registrar_auditoria(self.request, RegistroAuditoria.Accion.EDITAR, "Marca", form.instance.nombre, detalle)
        messages.success(self.request, f"Se guardaron los cambios de «{form.instance.nombre}».")
        return respuesta


class MarcaDeleteView(SoloGestorMixin, DeleteView):
    model = Marca
    template_name = "dashboard/gestion/marca_confirm_delete.html"
    success_url = reverse_lazy("dashboard:gestion_marcas")

    def form_valid(self, form):
        """
        Marca.productos usa on_delete=PROTECT: si tiene productos cargados, Django no deja
        borrarla. En vez de un error 500, se avisa y se vuelve a la lista.
        """
        nombre = self.object.nombre
        try:
            respuesta = super().form_valid(form)
        except ProtectedError:
            messages.error(
                self.request,
                f"No se puede borrar «{self.object.nombre}»: todavía tiene productos cargados. "
                "Borrá o reasigná esos productos primero.",
            )
            return self.render_to_response(self.get_context_data())
        registrar_auditoria(self.request, RegistroAuditoria.Accion.BORRAR, "Marca", nombre)
        return respuesta


class CandidatoProductoForm(forms.ModelForm):
    """
    "marca" queda oculto (lo llena el autocomplete de abajo, mismo patrón que ya usan
    evolución/carrito/panel-promedio: texto + id oculto + sugerencias). Si el gestor
    escribe un nombre que no matchea ninguna sugerencia, se crea una Marca nueva sola
    (get_or_create) — no hace falta que exista de antes.

    "palabra_excluir" no es un campo del modelo: si el gestor cambia el componente, acá
    puede anotar qué palabra hizo que el scraper matcheara mal — CandidatoAprobarView/
    CandidatoUpdateView.form_valid la usa para crear una PalabraExcluida en el componente
    VIEJO (el que estaba mal), no en el nuevo.
    """

    marca_texto = forms.CharField(required=False, label="Marca")
    # Tipo escrito a mano en la fila de Candidatos (elegido de la lista o uno nuevo). Si
    # viene en el POST, manda sobre "tipo": se usa el TipoConocido de ese componente con
    # ese texto, o se crea si no existe (ver clean). Si no viene, se usa "tipo" como antes.
    tipo_texto = forms.CharField(required=False, max_length=60, label="Tipo")
    palabra_excluir = forms.CharField(
        required=False, label="Palabra a excluir (opcional)",
        help_text="Si cambiaste el componente porque el candidato matcheó por una palabra que no "
                   "corresponde, escribila acá — se agrega a las palabras excluidas del componente anterior.",
    )

    class Meta:
        model = CandidatoProducto
        fields = ["componente_buscado", "marca", "tipo", "cantidad_referencia", "unidad_medida", "disponible", "en_oferta"]
        widgets = {"marca": forms.HiddenInput()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.marca_id:
            self.fields["marca_texto"].initial = self.instance.marca.nombre
        # Se repuebla por JS (api_gestion_tipos) si el gestor cambia el componente en el
        # <select> sin recargar la página — acá solo el estado inicial al abrir el form.
        componente_id = self.instance.componente_buscado_id if self.instance else None
        if componente_id:
            self.fields["tipo"].queryset = TipoConocido.objects.filter(componente_id=componente_id)

    def clean(self):
        limpios = super().clean()
        marca_texto = (limpios.get("marca_texto") or "").strip()
        if not limpios.get("marca") and marca_texto:
            marca, _creada = Marca.objects.get_or_create(nombre=marca_texto)
            limpios["marca"] = marca
        elif not marca_texto:
            limpios["marca"] = None

        if "tipo_texto" in self.data:
            tipo_texto = " ".join((limpios.get("tipo_texto") or "").split())
            componente = limpios.get("componente_buscado")
            if not tipo_texto:
                limpios["tipo"] = None
            elif componente is not None:
                # Mismo texto sin importar mayúsculas -> el tipo que ya existe; si no, uno nuevo
                # (cargado por una persona, no generado_automaticamente).
                tipo = TipoConocido.objects.filter(componente=componente, valor__iexact=tipo_texto).first()
                if tipo is None:
                    tipo = TipoConocido.objects.create(componente=componente, valor=tipo_texto)
                limpios["tipo"] = tipo
        return limpios


class CandidatoListView(SoloGestorMixin, TemplateView):
    """
    Cola de revisión: candidatos PENDIENTE (los que la limpieza automática no pudo
    resolver sola) — desde acá el gestor aprueba, modifica o descarta cada uno.
    """

    template_name = "dashboard/gestion/candidato_list.html"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        candidatos = (
            CandidatoProducto.objects.filter(estado=CandidatoProducto.Estado.PENDIENTE)
            .select_related("comercio", "componente_buscado", "marca", "tipo", "unidad_medida")
            .order_by("-fecha_scrapeo")
        )
        pagina_candidatos = Paginator(candidatos, 25).get_page(self.request.GET.get("pagina"))

        # Editable todo directo en la fila (Componente/Marca/Tipo/Cantidad/Unidad) —
        # antes había que entrar a "Modificar" para cada uno. Antes de armar cada fila
        # hace falta: los tipos conocidos de CADA componente que aparece en esta
        # página (agrupados en una sola consulta por componente, no una por fila) y la
        # sugerencia de marca de cada candidato sin marca (mismo criterio que
        # "Modificar", ver sugerir_marca_para_candidato).
        componentes_en_pagina = {c.componente_buscado_id for c in pagina_candidatos}
        tipos_por_componente = {}
        for tipo in TipoConocido.objects.filter(componente_id__in=componentes_en_pagina).order_by("valor"):
            tipos_por_componente.setdefault(tipo.componente_id, []).append(tipo)

        # Traído UNA sola vez para las 25 filas (no una consulta+iteración del catálogo
        # entero de marcas por fila) — sin esto, la página tardaba ~11 segundos en
        # cargar (cada sugerencia recorre las ~1200 marcas dos veces: catálogo exacto
        # y parecido).
        marcas_candidatas = list(Marca.objects.all().prefetch_related("alias"))

        for candidato in pagina_candidatos:
            candidato.tipos_del_componente = tipos_por_componente.get(candidato.componente_buscado_id, [])
            # Texto ya armado para el <input type="number"> de la fila: con es-AR, Django
            # escribiría el Decimal con coma ("500,000") y el navegador rechaza ese valor,
            # dejando el campo vacío — y al tocar "Guardar" se borraba la cantidad.
            candidato.cantidad_texto = (
                f"{candidato.cantidad_referencia.normalize():f}" if candidato.cantidad_referencia is not None else ""
            )
            candidato.sugerencia_marca = (
                None if candidato.marca_id
                else sugerir_marca_para_candidato(candidato, marcas_candidatas=marcas_candidatas)
            )

        contexto["pagina_candidatos"] = pagina_candidatos
        contexto["total_pendientes"] = candidatos.count()
        contexto["componentes"] = ComponenteCanasta.objects.order_by("nombre")
        contexto["unidades"] = UnidadMedida.objects.order_by("nombre")
        return contexto


class CandidatoUpdateView(SoloGestorMixin, UpdateView):
    model = CandidatoProducto
    form_class = CandidatoProductoForm
    template_name = "dashboard/gestion/candidato_form.html"
    success_url = reverse_lazy("dashboard:gestion_candidatos")

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        # Solo tiene sentido sugerir si todavía no hay marca cargada — si ya la
        # cargó el scraper o un gestor antes, no hay nada que recomendar.
        if not self.object.marca_id:
            contexto["sugerencia_marca"] = sugerir_marca_para_candidato(self.object)
        return contexto

    def _es_fetch(self):
        # Edición directo en la fila de la lista (candidato_list.js) — manda este
        # header para pedir JSON en vez de la redirección de página completa que
        # espera el form de "Modificar" cuando se lo llena a mano en su propia página.
        return self.request.headers.get("X-Requested-With") == "fetch"

    _ETIQUETAS_AUDITORIA = {
        "componente_buscado__nombre": "Componente",
        "marca__nombre": "Marca",
        "tipo__valor": "Tipo",
        "cantidad_referencia": "Cantidad",
        "unidad_medida__abreviatura": "Unidad",
        "disponible": "Disponible",
        "en_oferta": "En oferta",
    }

    def form_valid(self, form):
        # Antes de guardar: cómo estaba el candidato ANTES del cambio (form.instance ya
        # viene mutado con los valores nuevos para este punto, por eso se relee de la base).
        antes = CandidatoProducto.objects.values(
            "componente_buscado_id", *self._ETIQUETAS_AUDITORIA,
        ).get(pk=self.object.pk)
        componente_anterior_id = antes["componente_buscado_id"]
        respuesta = super().form_valid(form)

        palabra = (form.cleaned_data.get("palabra_excluir") or "").strip()
        componente_nuevo_id = form.instance.componente_buscado_id
        if palabra and componente_anterior_id and componente_anterior_id != componente_nuevo_id:
            PalabraExcluida.objects.get_or_create(componente_id=componente_anterior_id, palabra=palabra)
            mensaje = f'Se guardaron los cambios y se agregó "{palabra}" a las palabras excluidas del componente anterior.'
        else:
            mensaje = "Se guardaron los cambios del candidato."

        despues = {
            "componente_buscado__nombre": form.instance.componente_buscado.nombre,
            "marca__nombre": form.instance.marca.nombre if form.instance.marca_id else None,
            "tipo__valor": form.instance.tipo.valor if form.instance.tipo_id else None,
            "cantidad_referencia": form.instance.cantidad_referencia,
            "unidad_medida__abreviatura": form.instance.unidad_medida.abreviatura if form.instance.unidad_medida_id else None,
            "disponible": form.instance.disponible,
            "en_oferta": form.instance.en_oferta,
        }
        detalle = _diferencias(antes, despues, self._ETIQUETAS_AUDITORIA)
        registrar_auditoria(self.request, RegistroAuditoria.Accion.EDITAR, "Candidato", form.instance.nombre_crudo, detalle)

        if self._es_fetch():
            return JsonResponse({"ok": True, "mensaje": mensaje})
        messages.success(self.request, mensaje)
        return respuesta

    def form_invalid(self, form):
        if self._es_fetch():
            return JsonResponse({"ok": False, "errores": form.errors.get_json_data()}, status=400)
        return super().form_invalid(form)


class CandidatoAprobarView(SoloGestorMixin, View):
    """Solo POST: promueve el candidato a Producto/Precio (reusa promover_candidato, la
    misma función que usa el job de scraping) y vuelve a la lista."""

    def post(self, request, pk):
        candidato = get_object_or_404(CandidatoProducto, pk=pk)
        if promover_candidato(candidato):
            registrar_auditoria(request, RegistroAuditoria.Accion.APROBAR, "Candidato", candidato.nombre_crudo)
            messages.success(request, f"Se aprobó «{candidato.nombre_crudo}».")
        else:
            candidato.refresh_from_db()
            motivo = candidato.motivo_descarte or "faltan datos (marca, tipo, cantidad o unidad)."
            messages.error(request, f"No se pudo aprobar «{candidato.nombre_crudo}»: {motivo}")
        return redirect("dashboard:gestion_candidatos")


class CandidatoDescartarView(SoloGestorMixin, View):
    """
    GET: confirmación con el campo opcional de palabra a excluir (la "ventanita" de
    abajo, no un modal). POST: rechaza el candidato y, si vino una palabra, la agrega a
    las palabras excluidas de SU componente actual antes de descartarlo.
    """

    def get(self, request, pk):
        candidato = get_object_or_404(CandidatoProducto, pk=pk)
        return render(request, "dashboard/gestion/candidato_confirm_descartar.html", {"candidato": candidato})

    def post(self, request, pk):
        candidato = get_object_or_404(CandidatoProducto, pk=pk)
        palabra = (request.POST.get("palabra_excluir") or "").strip()
        if palabra:
            PalabraExcluida.objects.get_or_create(componente=candidato.componente_buscado, palabra=palabra)
        candidato.estado = CandidatoProducto.Estado.RECHAZADO
        candidato.motivo_descarte = (
            f"Rechazado a mano ({request.user.username})" + (f" — palabra excluida: {palabra}" if palabra else "")
        )[:100]
        candidato.save(update_fields=["estado", "motivo_descarte"])
        registrar_auditoria(request, RegistroAuditoria.Accion.DESCARTAR, "Candidato", candidato.nombre_crudo)
        if palabra:
            messages.success(request, f'Se descartó «{candidato.nombre_crudo}» y se agregó "{palabra}" a las palabras excluidas.')
        else:
            messages.success(request, f"Se descartó «{candidato.nombre_crudo}».")
        return redirect("dashboard:gestion_candidatos")


@login_required
def api_gestion_marcas(request):
    """Autocompletado de marca para el form de candidatos — a diferencia de api_marcas
    (pública), no filtra por "tiene productos activos": acá se busca entre TODAS las
    marcas del catálogo, porque el gestor puede estar asignando una marca que todavía no
    tiene ningún producto cargado."""
    if not _es_gestor(request.user):
        return JsonResponse({"marcas": []}, status=403)
    texto = (request.GET.get("q") or "").strip()
    if len(texto) < 2:
        return JsonResponse({"marcas": []})
    marcas = Marca.objects.filter(nombre__icontains=texto).order_by("nombre")[:15]
    return JsonResponse({"marcas": [{"id": m.id, "nombre": m.nombre} for m in marcas]})


@login_required
def api_gestion_tipos(request):
    """Tipos conocidos de un componente para el <select> del form de candidatos — se
    recarga por JS cada vez que el gestor cambia el componente, sin filtrar por
    "productos activos" (mismo motivo que api_gestion_marcas)."""
    if not _es_gestor(request.user):
        return JsonResponse({"tipos": []}, status=403)
    componente_id = request.GET.get("componente")
    if not componente_id or not componente_id.isdigit():
        return JsonResponse({"tipos": []})
    tipos = TipoConocido.objects.filter(componente_id=componente_id).order_by("valor")
    return JsonResponse({"tipos": [{"id": t.id, "valor": t.valor} for t in tipos]})


class ActividadListView(SoloGestorMixin, TemplateView):
    """
    Accesos y Búsquedas juntos en una sola pantalla (antes eran 2 vistas/páginas
    separadas) — cada uno con su resumen en gráficos y su propia tabla cruda paginada.
    No se puede usar ListView acá (trae UN solo queryset/paginador de fábrica) porque
    son 2 listados independientes en la misma página, cada uno con su propia página
    (?pagina_accesos=/?pagina_busquedas=) para no pisarse entre sí.
    """

    template_name = "dashboard/gestion/actividad.html"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)

        # --- Accesos ---
        usuarios_por_rol = (
            RegistroAcceso.objects.values("usuario__perfil__rol")
            .annotate(cantidad=Count("usuario_id", distinct=True))
            .order_by("-cantidad")
        )
        contexto["usuarios_por_rol"] = [
            {"rol": ETIQUETAS_ROL.get(fila["usuario__perfil__rol"], "Sin rol"), "cantidad": fila["cantidad"]}
            for fila in usuarios_por_rol
        ]

        duracion_por_rol = (
            RegistroAcceso.objects.exclude(fecha_hora_salida__isnull=True)
            .annotate(duracion=ExpressionWrapper(F("fecha_hora_salida") - F("fecha_hora"), output_field=DurationField()))
            .values("usuario__perfil__rol")
            .annotate(promedio=Avg("duracion"))
        )
        contexto["duracion_por_rol"] = [
            {
                "rol": ETIQUETAS_ROL.get(fila["usuario__perfil__rol"], "Sin rol"),
                "minutos": round(fila["promedio"].total_seconds() / 60, 1),
            }
            for fila in duracion_por_rol if fila["promedio"] is not None
        ]

        con_salida = RegistroAcceso.objects.exclude(fecha_hora_salida__isnull=True).count()
        sin_salida = RegistroAcceso.objects.filter(fecha_hora_salida__isnull=True).count()
        contexto["cierre_sesion"] = [
            {"nombre": "Cerraron sesión", "cantidad": con_salida},
            {"nombre": "Quedaron abiertas", "cantidad": sin_salida},
        ]

        accesos = RegistroAcceso.objects.select_related("usuario", "usuario__perfil")
        contexto["pagina_accesos"] = Paginator(accesos, 30).get_page(self.request.GET.get("pagina_accesos"))

        # --- Búsquedas ---
        total_busquedas = BusquedaRegistrada.objects.count()

        contexto["top_comercios"] = list(
            BusquedaRegistrada.objects.exclude(comercio__isnull=True)
            .values("comercio__nombre").annotate(cantidad=Count("id")).order_by("-cantidad")[:10]
        )
        contexto["top_marcas"] = list(
            BusquedaRegistrada.objects.exclude(marca__isnull=True)
            .values("marca__nombre").annotate(cantidad=Count("id")).order_by("-cantidad")[:10]
        )

        campos_filtro = [
            ("Componente", BusquedaRegistrada.objects.exclude(componente__isnull=True).count()),
            ("Categoría", BusquedaRegistrada.objects.exclude(categoria__isnull=True).count()),
            ("Marca", BusquedaRegistrada.objects.exclude(marca__isnull=True).count()),
            ("País", BusquedaRegistrada.objects.exclude(pais__isnull=True).count()),
            ("Comercio", BusquedaRegistrada.objects.exclude(comercio__isnull=True).count()),
            ("Texto libre", BusquedaRegistrada.objects.exclude(texto="").count()),
        ]
        contexto["uso_filtros"] = [
            {"nombre": nombre, "porcentaje": round(100 * cantidad / total_busquedas, 1) if total_busquedas else 0}
            for nombre, cantidad in campos_filtro
        ]
        contexto["total_busquedas"] = total_busquedas

        busquedas = BusquedaRegistrada.objects.select_related(
            "usuario", "componente", "categoria", "marca", "pais", "comercio",
        )
        contexto["pagina_busquedas"] = Paginator(busquedas, 30).get_page(self.request.GET.get("pagina_busquedas"))

        # --- Auditoría (qué hizo cada Gestor) ---
        # El total de la frase ("687 acciones...") es SIEMPRE sin filtrar, para que diga
        # cuánto hay en total — lo que cambia con el filtro es la tabla de abajo nomás.
        contexto["total_auditoria"] = RegistroAuditoria.objects.count()

        auditoria = RegistroAuditoria.objects.select_related("usuario")

        usuario_id = self.request.GET.get("usuario_auditoria", "")
        if usuario_id.isdigit():
            auditoria = auditoria.filter(usuario_id=usuario_id)

        accion = self.request.GET.get("accion_auditoria", "")
        if accion in RegistroAuditoria.Accion.values:
            auditoria = auditoria.filter(accion=accion)

        # Fechas tal cual las manda un <input type="date"> (YYYY-MM-DD) — si vienen
        # rotas (alguien tocó la URL a mano) se ignoran en vez de romper la página.
        desde = self.request.GET.get("desde_auditoria", "")
        try:
            auditoria = auditoria.filter(fecha_hora__date__gte=date.fromisoformat(desde)) if desde else auditoria
        except ValueError:
            desde = ""
        hasta = self.request.GET.get("hasta_auditoria", "")
        try:
            auditoria = auditoria.filter(fecha_hora__date__lte=date.fromisoformat(hasta)) if hasta else auditoria
        except ValueError:
            hasta = ""

        contexto["pagina_auditoria"] = Paginator(auditoria, 30).get_page(self.request.GET.get("pagina_auditoria"))
        # Solo los usuarios que alguna vez hicieron algo auditado (no toda la tabla de
        # usuarios) — así el filtro no ofrece nombres que siempre van a dar 0 resultados.
        contexto["usuarios_auditoria"] = (
            User.objects.filter(auditorias__isnull=False).distinct().order_by("username")
        )
        contexto["acciones_auditoria"] = RegistroAuditoria.Accion.choices
        contexto["filtro_usuario_auditoria"] = usuario_id
        contexto["filtro_accion_auditoria"] = accion
        contexto["filtro_desde_auditoria"] = desde
        contexto["filtro_hasta_auditoria"] = hasta

        # --- Scraping (un comercio = una FuenteScraping = un spider; EjecucionScraping es
        # cada corrida de esa fuente, con cuántos productos/precios trajo y si falló). ---
        fuentes_scraping = list(
            FuenteScraping.objects.select_related("comercio").order_by("comercio__nombre")
        )
        for fuente in fuentes_scraping:
            # se calcula acá (no con {{ fuente.ejecuciones.first }} en el template) para poder
            # colgarle mensajes_legibles sin pedirle al template que llame funciones de Python.
            fuente.ultima_ejecucion_obj = fuente.ejecuciones.first()
            if fuente.ultima_ejecucion_obj and fuente.ultima_ejecucion_obj.errores_detectados:
                fuente.ultima_ejecucion_obj.mensajes_legibles = _mensajes_legibles(fuente.ultima_ejecucion_obj.mensaje)
        contexto["fuentes_scraping"] = fuentes_scraping
        contexto["total_ejecuciones"] = EjecucionScraping.objects.count()

        return contexto
