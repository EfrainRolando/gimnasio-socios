from django.contrib import admin

from .models import IntentosFallidos


@admin.register(IntentosFallidos)
class IntentosFallidosAdmin(admin.ModelAdmin):
    """Borrar una fila desbloquea a ese usuario."""

    list_display = ["usuario", "cantidad", "ultimo", "esta_bloqueado"]
    readonly_fields = ["usuario", "cantidad", "ultimo"]

    def has_add_permission(self, request):
        return False

    @admin.display(boolean=True, description="bloqueado")
    def esta_bloqueado(self, obj):
        return obj.bloqueado
