from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView, TemplateView

from login import views as login

# Módulo principal: todo el sistema cuelga de acá.
principal = [
    path('', TemplateView.as_view(template_name='principal.html'), name='principal'),
    path('inicio/', include('login.urls')),
    path('socios/', include('socios.urls')),
    # El admin usa el mismo login y la misma salida que el resto.
    path('admin/login/', login.login_del_admin),
    path('admin/logout/', login.salir),
    path('admin/', admin.site.urls),
]

urlpatterns = [
    path('', RedirectView.as_view(pattern_name='principal')),
    path('api/', include(principal)),
]
