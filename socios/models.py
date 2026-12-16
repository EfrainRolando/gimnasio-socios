from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.utils import timezone


class Configuracion(models.Model):
    """Valores generales. Hay una única fila."""

    precio = models.DecimalField(
        "precio mensual", max_digits=12, decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    dia_vencimiento = models.PositiveSmallIntegerField(
        "último día para pagar", default=11,
        validators=[MinValueValidator(1), MaxValueValidator(28)],
        help_text="Ese día todavía se puede pagar.",
    )

    class Meta:
        verbose_name = "configuración"
        verbose_name_plural = "configuración"
        constraints = [
            models.CheckConstraint(condition=models.Q(pk=1), name="configuracion_unica"),
        ]

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    def __str__(self):
        return "Configuración"


def normalizar_dni(dni):
    """30.123.456 y 30123456 son el mismo DNI. Vacío es None."""
    return "".join(c for c in dni or "" if c.isalnum()).upper() or None


class Socio(models.Model):
    # Cada usuario del sistema ve y maneja solo sus socios.
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="socios",
    )
    nombre = models.CharField(max_length=150)
    # Opcional, por si falta en la lista original. NULL permite varios sin DNI.
    dni = models.CharField("DNI", max_length=15, null=True, blank=True)
    telefono = models.CharField("teléfono", max_length=30, blank=True)
    fecha_alta = models.DateField("fecha de alta", default=timezone.localdate)
    activo = models.BooleanField(default=True)
    # Estado del mes en curso. Lo actualizan los pagos: no se edita a mano.
    pagado = models.BooleanField("pagó este mes", default=False, editable=False)

    class Meta:
        ordering = ["nombre"]
        constraints = [
            models.UniqueConstraint(
                fields=["usuario", "dni"], name="un_dni_por_usuario",
                violation_error_message="Ya hay un socio con ese DNI.",
            ),
        ]

    def __str__(self):
        return self.nombre

    def clean(self):
        self.dni = normalizar_dni(self.dni)

    def limite_de_pago(self, mes, config):
        """Último día para pagar ese mes, o None si no tiene límite."""
        # Quien entra a mitad de mes paga ese mes aunque ya haya vencido.
        if config is None or self.fecha_alta.replace(day=1) == mes:
            return None
        return mes.replace(day=config.dia_vencimiento)


def primer_dia_del_mes():
    return timezone.localdate().replace(day=1)


def precio_actual():
    return Configuracion.objects.values_list("precio", flat=True).first()


class Pago(models.Model):
    """Pago de un mes. Si un mes no tiene pago, el socio no lo pagó."""

    socio = models.ForeignKey(Socio, on_delete=models.PROTECT, related_name="pagos")
    mes = models.DateField(
        "mes que paga", default=primer_dia_del_mes,
        help_text="Siempre el día 1 del mes.",
    )
    monto = models.DecimalField(
        max_digits=12, decimal_places=2, default=precio_actual,
        validators=[MinValueValidator(0)],
    )
    fecha = models.DateField("fecha de pago", default=timezone.localdate)

    class Meta:
        ordering = ["-mes", "socio__nombre"]
        constraints = [
            models.UniqueConstraint(
                fields=["socio", "mes"], name="un_pago_por_socio_y_mes",
                violation_error_message="Ese socio ya tiene un pago para ese mes.",
            ),
            models.CheckConstraint(
                condition=models.Q(mes__day=1), name="pago_mes_es_dia_1",
                violation_error_message="El mes se carga con el día 1.",
            ),
        ]

    def __str__(self):
        return f"{self.socio} - {self.mes:%m/%Y}"

    def clean(self):
        """Rechaza los pagos hechos después del vencimiento del mes."""
        if not (self.mes and self.fecha and hasattr(self, "socio")):
            return  # Faltan datos: ya lo informa la validación de cada campo.
        # Si cambia el día de vencimiento, los pagos ya cargados siguen valiendo.
        if self.pk and Pago.objects.filter(
            pk=self.pk, mes=self.mes, fecha=self.fecha,
        ).exists():
            return
        if not self.socio.fecha_alta or self.mes.day != 1:
            return
        limite = self.socio.limite_de_pago(self.mes, Configuracion.objects.first())
        if limite and self.fecha > limite:
            raise ValidationError({
                "fecha": f"Ese mes se podía pagar hasta el {limite:%d/%m/%Y}.",
            })


def reiniciar_mes():
    """Deja como pagados solo a los que tienen el pago del mes en curso.

    Se puede ejecutar las veces que sea: si no cambió el mes, no hace nada.
    """
    pago_del_mes = models.Exists(
        Pago.objects.filter(socio=models.OuterRef("pk"), mes=primer_dia_del_mes())
    )
    Socio.objects.filter(pagado=True).filter(~pago_del_mes).update(pagado=False)
    # Los que pagaron por adelantado arrancan el mes al día.
    Socio.objects.filter(pagado=False).filter(pago_del_mes).update(pagado=True)


@receiver([post_save, post_delete], sender=Pago)
def actualizar_pagado(sender, instance, **kwargs):
    """Al cargar, corregir o borrar un pago, actualiza el estado del socio."""
    pagado = Pago.objects.filter(
        socio_id=instance.socio_id, mes=primer_dia_del_mes(),
    ).exists()
    Socio.objects.filter(pk=instance.socio_id).update(pagado=pagado)
