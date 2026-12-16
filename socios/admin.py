from django.contrib import admin

from .models import Configuracion, Pago, Socio


class SinBorrar(admin.ModelAdmin):
    """Los socios no se borran: se dan de baja y el historial queda."""

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Configuracion)
class ConfiguracionAdmin(SinBorrar):
    list_display = ["__str__", "precio", "dia_vencimiento"]

    def has_add_permission(self, request):
        return super().has_add_permission(request) and not Configuracion.objects.exists()


class PagoInline(admin.TabularInline):
    model = Pago
    extra = 0


@admin.register(Socio)
class SocioAdmin(SinBorrar):
    list_display = ["nombre", "usuario", "dni", "telefono", "fecha_alta", "activo", "pagado"]
    list_filter = ["activo", "pagado", "usuario"]
    list_select_related = ["usuario"]
    search_fields = ["nombre", "dni", "telefono"]
    readonly_fields = ["pagado"]
    inlines = [PagoInline]

    def get_changeform_initial_data(self, request):
        return {"usuario": request.user.pk, **super().get_changeform_initial_data(request)}


@admin.register(Pago)
class PagoAdmin(admin.ModelAdmin):
    list_display = ["socio", "mes", "monto", "fecha"]
    list_filter = ["mes"]
    search_fields = ["socio__nombre", "socio__dni"]
    autocomplete_fields = ["socio"]
    list_select_related = ["socio"]

    def get_readonly_fields(self, request, obj=None):
        # Un pago cargado al socio equivocado se borra y se carga de nuevo.
        return ["socio"] if obj else []
