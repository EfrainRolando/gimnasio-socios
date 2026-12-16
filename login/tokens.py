"""JWT guardados en cookies que JavaScript no puede leer.

El token de acceso dura poco. Cuando vence, el middleware lo renueva solo con
el de refresco. Al salir, el de refresco queda anulado en la base.
"""

from django.conf import settings
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import TokenError

ACCESO = "acceso"
REFRESCO = "refresco"


def guardar_cookie(respuesta, nombre, token):
    respuesta.set_cookie(
        nombre, str(token), max_age=token.lifetime,
        httponly=True, secure=settings.SESSION_COOKIE_SECURE, samesite="Lax",
    )


def usuario_de(clase, valor):
    """Devuelve (usuario, token), o (None, None) si el token no sirve."""
    if valor:
        try:
            token = clase(valor)
            # Rechaza usuarios desactivados o que cambiaron la contraseña.
            return JWTAuthentication().get_user(token), token
        except (TokenError, AuthenticationFailed):
            pass
    return None, None
