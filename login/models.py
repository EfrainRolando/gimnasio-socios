from django.db import models
from django.utils import timezone

from .configuracion import ESPERA, MAX_INTENTOS


class IntentosFallidos(models.Model):
    """Contraseñas erradas seguidas de un nombre de usuario, exista o no."""

    usuario = models.CharField(max_length=150, unique=True)
    cantidad = models.PositiveSmallIntegerField(default=0)
    ultimo = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = verbose_name_plural = "intentos fallidos"

    def __str__(self):
        return self.usuario

    @property
    def bloqueado(self):
        return self.cantidad >= MAX_INTENTOS and timezone.now() < self.ultimo + ESPERA

    def sumar(self):
        ahora = timezone.now()
        # Pasada la espera se empieza a contar de nuevo.
        self.cantidad = 1 if ahora >= self.ultimo + ESPERA else self.cantidad + 1
        self.ultimo = ahora
        self.save()
