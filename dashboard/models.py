from django.conf import settings
from django.contrib.auth.signals import user_logged_in, user_logged_out
from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone


class Perfil(models.Model):
    """
    Rol de cada usuario del sitio: define qué puede ver y hacer además de lo público
    (comparador y dashboard). Se crea solo, con rol "Usuario común", apenas se crea el User
    (ver señal más abajo); el rol "Gestor de catálogo" se asigna a mano desde el admin.
    """

    class Rol(models.TextChoices):
        COMUN = "comun", "Usuario común"
        GESTOR = "gestor", "Gestor de catálogo"

    usuario = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="perfil")
    rol = models.CharField(max_length=20, choices=Rol.choices, default=Rol.COMUN)

    def __str__(self):
        return f"{self.usuario.username} ({self.get_rol_display()})"


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def crear_perfil(sender, instance, created, **kwargs):
    if created:
        Perfil.objects.create(usuario=instance)


class RegistroAcceso(models.Model):
    """
    Bitácora de ingresos al sitio: queda una fila cada vez que alguien hace login exitoso (ver
    la señal más abajo, enganchada a user_logged_in). Pensado para que un Gestor pueda ver
    quién entró y cuándo — mismo espíritu que EjecucionScraping (scraping/models.py), pero
    para accesos de usuarios en vez de corridas de scraper.
    """

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="accesos")
    fecha_hora = models.DateTimeField(auto_now_add=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    #: se completa en el logout (señal registrar_salida, más abajo). Null mientras la sesión
    #: sigue abierta — o si el usuario nunca llegó a desloguearse (cerró la pestaña, se
    #: le venció la sesión sola, etc.), caso en el que queda null para siempre.
    fecha_hora_salida = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-fecha_hora"]

    def __str__(self):
        return f"{self.usuario.username} - {self.fecha_hora:%d/%m/%Y %H:%M}"

    @property
    def duracion_legible(self) -> str | None:
        if self.fecha_hora_salida is None:
            return None
        segundos = int((self.fecha_hora_salida - self.fecha_hora).total_seconds())
        horas, resto = divmod(segundos, 3600)
        minutos, _ = divmod(resto, 60)
        return f"{horas}h {minutos}min" if horas else f"{minutos}min"


class BusquedaRegistrada(models.Model):
    """
    Bitácora de búsquedas reales en el comparador (api_buscar, dashboard/views.py) — para ver
    qué filtra la gente (marca, país, componente, texto libre). Solo se guarda cuando hay al
    menos un filtro puesto (Filtros.hay_filtro) y es la PRIMERA página de esa búsqueda
    (pagina == 1): así un click en "página siguiente" de la misma búsqueda no crea una fila
    nueva, solo cuenta como búsqueda cuando cambian los filtros.

    Las referencias al catálogo son SET_NULL (no PROTECT/CASCADE): borrar una marca o un
    componente no debe romper ni arrastrar el historial de búsquedas, solo deja ese dato en
    null en las filas viejas.
    """

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="busquedas")
    fecha_hora = models.DateTimeField(auto_now_add=True)
    componente = models.ForeignKey("catalogo.ComponenteCanasta", on_delete=models.SET_NULL, null=True, blank=True)
    categoria = models.ForeignKey("catalogo.Categoria", on_delete=models.SET_NULL, null=True, blank=True)
    marca = models.ForeignKey("catalogo.Marca", on_delete=models.SET_NULL, null=True, blank=True)
    pais = models.ForeignKey("catalogo.Pais", on_delete=models.SET_NULL, null=True, blank=True)
    comercio = models.ForeignKey("catalogo.Comercio", on_delete=models.SET_NULL, null=True, blank=True)
    texto = models.CharField(max_length=80, blank=True)
    moneda = models.CharField(max_length=5, blank=True)
    cantidad_resultados = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-fecha_hora"]

    def __str__(self):
        return f"{self.usuario} - {self.fecha_hora:%d/%m/%Y %H:%M}"


class RegistroAuditoria(models.Model):
    """
    Auditoría de lo que hace cada Gestor de catálogo con sus permisos — a pedido de la
    cátedra, para poder ver quién hizo qué y cuándo. Una fila por cada vez que un Gestor
    crea/edita/borra un Componente o una Marca, o aprueba/descarta/edita un Candidato
    (ver dashboard/gestion.py, cada vista llama a registrar_auditoria() en su form_valid/post
    luego de guardar). Distinto de RegistroAcceso (que es solo login/logout).

    "usuario" es SET_NULL (no PROTECT/CASCADE), mismo criterio que BusquedaRegistrada:
    borrar la cuenta de un Gestor no debe arrastrar ni romper el historial de auditoría.
    """

    class Accion(models.TextChoices):
        CREAR = "CREAR", "Creó"
        EDITAR = "EDITAR", "Editó"
        BORRAR = "BORRAR", "Borró"
        APROBAR = "APROBAR", "Aprobó"
        DESCARTAR = "DESCARTAR", "Descartó"

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="auditorias")
    fecha_hora = models.DateTimeField(auto_now_add=True)
    accion = models.CharField(max_length=10, choices=Accion.choices)
    modelo = models.CharField(max_length=20, help_text='Ej: "Componente", "Marca", "Candidato"')
    descripcion = models.CharField(max_length=255, help_text="Qué se tocó, en texto legible (ej: el nombre del componente).")
    #: solo se completa en EDITAR — "Campo: antes → después" por cada campo que cambió,
    #: separado por "; " (ver _diferencias en dashboard/gestion.py). Vacío en el resto de
    #: las acciones (CREAR/BORRAR/APROBAR/DESCARTAR no tienen un "antes" que comparar).
    detalle = models.TextField(blank=True)

    class Meta:
        verbose_name = "Registro de auditoría"
        verbose_name_plural = "Registros de auditoría"
        ordering = ["-fecha_hora"]

    def __str__(self):
        return f"{self.usuario} {self.get_accion_display()} {self.modelo}: {self.descripcion} ({self.fecha_hora:%d/%m/%Y %H:%M})"


def registrar_auditoria(request, accion, modelo, descripcion, detalle=""):
    """Atajo para las vistas de dashboard/gestion.py: arma la fila de auditoría con el
    usuario logueado que está haciendo la acción."""
    RegistroAuditoria.objects.create(usuario=request.user, accion=accion, modelo=modelo, descripcion=descripcion, detalle=detalle)


def _obtener_ip(request):
    """
    Si el sitio corre detrás de un proxy/balanceador, la IP real del visitante viene en
    X-Forwarded-For (primer valor de la lista) en vez de REMOTE_ADDR (que sería la del proxy).
    En desarrollo local no hay proxy, así que esto cae directo a REMOTE_ADDR.
    """
    adelante = request.META.get("HTTP_X_FORWARDED_FOR")
    if adelante:
        return adelante.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


@receiver(user_logged_in)
def registrar_acceso(sender, request, user, **kwargs):
    RegistroAcceso.objects.create(usuario=user, ip=_obtener_ip(request))


@receiver(user_logged_out)
def registrar_salida(sender, request, user, **kwargs):
    """
    user_logged_out puede mandar user=None (ej. si la sesión ya estaba vencida/corrupta
    al momento del logout) — ahí no hay nada que cerrar. Se busca el RegistroAcceso abierto
    más reciente de ese usuario (fecha_hora_salida null) en vez de guardar el id de la fila
    en la sesión: más simple, y el caso de dos sesiones abiertas a la vez del mismo usuario
    es raro en este proyecto (sin "recordarme" ni multi-dispositivo pensado).
    """
    if user is None:
        return
    ultimo = RegistroAcceso.objects.filter(usuario=user, fecha_hora_salida__isnull=True).order_by("-fecha_hora").first()
    if ultimo:
        ultimo.fecha_hora_salida = timezone.now()
        ultimo.save(update_fields=["fecha_hora_salida"])
