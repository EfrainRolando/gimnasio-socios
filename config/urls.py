from django.contrib import admin
from django.contrib.auth.views import LoginView, LogoutView
from django.urls import include, path
from django.views.generic import RedirectView, TemplateView

# Módulo principal: todo el sistema cuelga de acá.
principal = [
    path('', TemplateView.as_view(template_name='principal.html'), name='inicio'),
    path('admin/', admin.site.urls),
    path('socios/', include('socios.urls')),
    path('ingresar/', LoginView.as_view(
        template_name='socios/ingresar.html', redirect_authenticated_user=True,
    ), name='ingresar'),
    path('salir/', LogoutView.as_view(), name='salir'),
]

urlpatterns = [
    path('', RedirectView.as_view(pattern_name='inicio')),
    path('api/', include(principal)),
]
