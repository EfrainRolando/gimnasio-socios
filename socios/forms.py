from django import forms
from django.utils.formats import date_format

from .models import Pago, Socio, normalizar_dni, primer_dia_del_mes


class FechaInput(forms.DateInput):
    input_type = "date"

    def __init__(self):
        super().__init__(format="%Y-%m-%d")


class EstiloBootstrap:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            es_lista = isinstance(campo.widget, forms.Select)
            campo.widget.attrs["class"] = "form-select" if es_lista else "form-control"


class SocioForm(EstiloBootstrap, forms.ModelForm):
    """Socio de un usuario ya definido: se pasa en instance."""

    class Meta:
        model = Socio
        fields = ["nombre", "dni", "telefono", "fecha_alta"]
        widgets = {
            "fecha_alta": FechaInput(),
            "telefono": forms.TextInput(attrs={"type": "tel"}),
            "dni": forms.TextInput(attrs={"inputmode": "numeric"}),
        }

    def clean_dni(self):
        dni = normalizar_dni(self.cleaned_data["dni"])
        if dni and self.instance.usuario.socios.filter(dni=dni).exclude(
            pk=self.instance.pk,
        ).exists():
            raise forms.ValidationError("Ya hay un socio con ese DNI.")
        return dni


def sumar_meses(mes, cantidad):
    total = mes.year * 12 + mes.month - 1 + cantidad
    return mes.replace(year=total // 12, month=total % 12 + 1)


class PagoForm(EstiloBootstrap, forms.ModelForm):
    """Pago de un socio ya elegido: se pasa en instance."""

    mes = forms.ChoiceField(label="Mes que paga")

    class Meta:
        model = Pago
        fields = ["mes", "monto", "fecha"]
        widgets = {"fecha": FechaInput()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Del mes que viene (adelantado) a un año atrás.
        self.meses = {
            str(mes): mes
            for mes in (sumar_meses(primer_dia_del_mes(), -i) for i in range(-1, 13))
        }
        self.fields["mes"].choices = [
            (clave, date_format(mes, "F Y").capitalize()) for clave, mes in self.meses.items()
        ]

    def clean_mes(self):
        mes = self.meses[self.cleaned_data["mes"]]
        if Pago.objects.filter(socio=self.instance.socio, mes=mes).exists():
            raise forms.ValidationError("Ese mes ya está pago.")
        return mes
