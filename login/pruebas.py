"""Ayudas para los tests."""

from rest_framework_simplejwt.tokens import RefreshToken


def ingresar(cliente, usuario):
    """Como client.force_login, pero con los JWT del sistema."""
    refresco = RefreshToken.for_user(usuario)
    cliente.cookies["refresco"] = str(refresco)
    cliente.cookies["acceso"] = str(refresco.access_token)
