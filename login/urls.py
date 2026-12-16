from django.urls import path

from . import views

urlpatterns = [
    path("", views.Ingresar.as_view(), name="ingresar"),
    path("salir/", views.salir, name="salir"),
]
