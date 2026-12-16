from django.contrib.auth.middleware import AuthenticationMiddleware
from django.contrib.auth.models import AnonymousUser
from django.contrib.auth.views import redirect_to_login
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.cache import add_never_cache_headers
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from .tokens import ACCESO, REFRESCO, guardar_cookie, usuario_de


class JWTMiddleware(AuthenticationMiddleware):
    """Identifica al usuario por su JWT y manda al login a quien no tenga uno."""

    def __call__(self, request):
        nuevo_acceso = None
        usuario, _ = usuario_de(AccessToken, request.COOKIES.get(ACCESO))
        if usuario is None:
            usuario, refresco = usuario_de(RefreshToken, request.COOKIES.get(REFRESCO))
            if usuario:
                nuevo_acceso = refresco.access_token

        request.user = usuario or AnonymousUser()

        async def auser():
            return request.user

        request.auser = auser

        login = reverse("ingresar")
        if usuario is None and request.path != login:
            # También para direcciones inexistentes: no revela cuáles existen.
            if request.method == "GET":
                return redirect_to_login(request.get_full_path(), login)
            return redirect(login)

        respuesta = self.get_response(request)
        # Que "atrás" no muestre datos después de salir.
        add_never_cache_headers(respuesta)
        # Si la vista ya tocó la cookie (al salir), se respeta.
        if nuevo_acceso and ACCESO not in respuesta.cookies:
            guardar_cookie(respuesta, ACCESO, nuevo_acceso)
        return respuesta
