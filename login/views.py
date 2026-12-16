from django.contrib.auth.signals import user_logged_in
from django.contrib.auth.views import LoginView
from django.http import Http404, HttpResponseRedirect
from django.middleware.csrf import rotate_token
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.http import require_POST
from rest_framework_simplejwt.tokens import RefreshToken

from .forms import IngresoForm
from .tokens import ACCESO, REFRESCO, guardar_cookie, usuario_de


class Ingresar(LoginView):
    template_name = "login/ingresar.html"
    form_class = IngresoForm
    redirect_authenticated_user = True

    def get_default_redirect_url(self):
        # El administrador no tiene socios propios: va directo a su panel.
        if self.request.user.is_staff:
            return reverse("admin:index")
        return super().get_default_redirect_url()

    def form_valid(self, form):
        usuario = self.request.user = form.get_user()
        self.request.session.flush()
        rotate_token(self.request)
        user_logged_in.send(sender=type(usuario), request=self.request, user=usuario)
        refresco = RefreshToken.for_user(usuario)
        respuesta = HttpResponseRedirect(self.get_success_url())
        guardar_cookie(respuesta, REFRESCO, refresco)
        guardar_cookie(respuesta, ACCESO, refresco.access_token)
        return respuesta


@require_POST
def salir(request):
    _, refresco = usuario_de(RefreshToken, request.COOKIES.get(REFRESCO))
    if refresco:
        refresco.blacklist()
    request.session.flush()
    respuesta = redirect("ingresar")
    respuesta.delete_cookie(ACCESO, samesite="Lax")
    respuesta.delete_cookie(REFRESCO, samesite="Lax")
    return respuesta


def login_del_admin(request):
    """Reemplaza al login propio del admin, que no usa JWT."""
    if request.user.is_staff:
        return redirect("admin:index")
    raise Http404
