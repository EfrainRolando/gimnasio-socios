import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def asignar_al_primer_usuario(apps, schema_editor):
    """Los socios cargados antes de este cambio quedan para el primer usuario."""
    Socio = apps.get_model("socios", "Socio")
    if Socio.objects.exists():
        Usuario = apps.get_model(settings.AUTH_USER_MODEL)
        Socio.objects.update(usuario=Usuario.objects.order_by("pk").first())


class Migration(migrations.Migration):
    # PostgreSQL no permite cambiar datos y estructura en la misma transacción.
    atomic = False

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("socios", "0002_pagos"),
    ]

    operations = [
        migrations.AddField(
            model_name="socio",
            name="usuario",
            field=models.ForeignKey(
                null=True, on_delete=django.db.models.deletion.PROTECT,
                related_name="socios", to=settings.AUTH_USER_MODEL),
        ),
        migrations.RunPython(asignar_al_primer_usuario, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="socio",
            name="usuario",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="socios", to=settings.AUTH_USER_MODEL),
        ),
        migrations.AlterField(
            model_name="socio",
            name="dni",
            field=models.CharField(blank=True, max_length=15, null=True, verbose_name="DNI"),
        ),
        migrations.AddConstraint(
            model_name="socio",
            constraint=models.UniqueConstraint(
                fields=["usuario", "dni"], name="un_dni_por_usuario",
                violation_error_message="Ya hay un socio con ese DNI."),
        ),
    ]
