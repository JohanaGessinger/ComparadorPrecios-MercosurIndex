from django.urls import path

from . import gestion, views

app_name = "dashboard"

urlpatterns = [
    path("", views.landing, name="landing"),
    path("comparador/", views.index, name="index"),
    path("dashboard/", views.panel, name="panel"),
    # Componentes y Marcas viven juntos en una sola pantalla (ComponenteMarcaListView,
    # igual criterio que Accesos+Búsquedas más abajo) — "gestion_marcas" apunta a la
    # misma vista que "gestion_componentes", nomás para tener un nombre de URL propio
    # para linkear directo a esta pantalla desde el lado de las marcas.
    path("gestion/componentes/", gestion.ComponenteMarcaListView.as_view(), name="gestion_componentes"),
    path("gestion/marcas/", gestion.ComponenteMarcaListView.as_view(), name="gestion_marcas"),
    path("gestion/componentes/nuevo/", gestion.ComponenteCreateView.as_view(), name="gestion_componente_nuevo"),
    path("gestion/componentes/<int:pk>/editar/", gestion.ComponenteUpdateView.as_view(), name="gestion_componente_editar"),
    path("gestion/componentes/<int:pk>/borrar/", gestion.ComponenteDeleteView.as_view(), name="gestion_componente_borrar"),
    path("gestion/marcas/nuevo/", gestion.MarcaCreateView.as_view(), name="gestion_marca_nuevo"),
    path("gestion/marcas/<int:pk>/editar/", gestion.MarcaUpdateView.as_view(), name="gestion_marca_editar"),
    path("gestion/marcas/<int:pk>/borrar/", gestion.MarcaDeleteView.as_view(), name="gestion_marca_borrar"),
    # Cola de revisión de candidatos a producto (lo que trae el scraper antes de ser un
    # Producto real) — aprobar/modificar/descartar a mano los que la limpieza automática
    # no pudo resolver sola.
    path("gestion/candidatos/", gestion.CandidatoListView.as_view(), name="gestion_candidatos"),
    path("gestion/candidatos/<int:pk>/editar/", gestion.CandidatoUpdateView.as_view(), name="gestion_candidato_editar"),
    path("gestion/candidatos/<int:pk>/aprobar/", gestion.CandidatoAprobarView.as_view(), name="gestion_candidato_aprobar"),
    path("gestion/candidatos/<int:pk>/descartar/", gestion.CandidatoDescartarView.as_view(), name="gestion_candidato_descartar"),
    path("gestion/api/marcas/", gestion.api_gestion_marcas, name="api_gestion_marcas"),
    path("gestion/api/tipos/", gestion.api_gestion_tipos, name="api_gestion_tipos"),
    # Accesos y Búsquedas viven juntos en una sola pantalla (ActividadListView) — los 2
    # nombres de URL se mantienen (son los que usa el nav en base.html) apuntando a la
    # misma vista, así entrando por cualquiera de los dos se ve todo junto.
    path("gestion/accesos/", gestion.ActividadListView.as_view(), name="gestion_accesos"),
    path("gestion/busquedas/", gestion.ActividadListView.as_view(), name="gestion_busquedas"),
    path("api/promedio/", views.api_promedio, name="api_promedio"),
    path("api/tipos/", views.api_tipos, name="api_tipos"),
    path("api/presentaciones/", views.api_presentaciones, name="api_presentaciones"),
    path("api/buscar/", views.api_buscar, name="api_buscar"),
    path("api/marcas/", views.api_marcas, name="api_marcas"),
    path("producto/<slug:slug>/", views.producto_detalle, name="producto_detalle"),
    path("api/producto/<slug:slug>/historial/", views.api_historial_precios, name="api_historial_precios"),
    path("api/historial-multiple/", views.api_historial_multiple, name="api_historial_multiple"),
    path("api/carrito-total/", views.api_carrito_total, name="api_carrito_total"),
    path("api/ofertas-comercio/", views.api_ofertas_comercio, name="api_ofertas_comercio"),
    path("api/ofertas-dia/", views.api_ofertas_dia, name="api_ofertas_dia"),
    path("api/ofertas-porcentaje/", views.api_ofertas_porcentaje, name="api_ofertas_porcentaje"),
    path("login/", views.LoginView.as_view(), name="login"),
    path("logout/", views.LogoutView.as_view(), name="logout"),
    path("registro/", views.registro, name="registro"),
]
