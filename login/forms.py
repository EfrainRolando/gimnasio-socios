from math import ceil

from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .configuracion import ESPERA, MAX_INTENTOS
from .models import IntentosFallidos


class IngresoForm(AuthenticationForm):
    """Login que se bloquea tras varias contraseñas erradas seguidas."""

    def clean(self):
        usuario = self.cleaned_data.get("username")
        if not usuario or not self.cleaned_data.get("password"):
            return super().clean()

        error = None
        with transaction.atomic():
            # El bloqueo de la fila impide probar varias claves a la vez.
            intentos, _ = IntentosFallidos.objects.select_for_update().get_or_create(
                usuario=usuario)
            if intentos.bloqueado:
                error = self.mensaje(intentos)
            else:
                try:
                    super().clean()
                except ValidationError:
                    intentos.sumar()
                    error = self.mensaje(intentos)
                else:
                    intentos.delete()
        # Fuera de la transacción: si no, se perdería la cuenta.
        if error:
            raise ValidationError(error)
        return self.cleaned_data

    def mensaje(self, intentos):
        if intentos.bloqueado:
            falta = intentos.ultimo + ESPERA - timezone.now()
            minutos = max(1, ceil(falta.total_seconds() / 60))
            return f"Demasiados intentos. Probá de nuevo en {minutos} min."
        quedan = MAX_INTENTOS - intentos.cantidad
        return f"Usuario o contraseña incorrectos. Intentos restantes: {quedan}."
