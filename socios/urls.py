from django.urls import path

from . import views

urlpatterns = [
    path("", views.lista, name="socios"),
    path("nuevo/", views.agregar_socio, name="agregar_socio"),
    path("importar/", views.importar, name="importar"),
    path("exportar/", views.exportar, name="exportar"),
    path("plantilla/", views.plantilla, name="plantilla"),
    path("<int:pk>/pago/", views.registrar_pago, name="registrar_pago"),
    path("<int:pk>/estado/", views.cambiar_estado, name="cambiar_estado"),
]
