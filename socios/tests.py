from datetime import date
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import TestCase
from django.urls import reverse

from login.pruebas import ingresar

from .models import Configuracion, Pago, Socio, primer_dia_del_mes


class ModelosTests(TestCase):
    def setUp(self):
        self.usuario = get_user_model().objects.create_user("prueba")
        self.socio = Socio.objects.create(usuario=self.usuario, nombre="Socio de prueba")

    def crear_pago(self, mes=None, **extra):
        return Pago.objects.create(
            socio=self.socio, mes=mes or primer_dia_del_mes(), monto=1000, **extra)

    def assertPagado(self, esperado):
        self.socio.refresh_from_db()
        self.assertEqual(self.socio.pagado, esperado)

    def test_empieza_sin_pagar(self):
        self.assertPagado(False)

    def test_el_pago_del_mes_lo_marca_pagado_y_borrarlo_lo_revierte(self):
        self.crear_pago()
        self.assertPagado(True)
        Pago.objects.all().delete()
        self.assertPagado(False)

    def test_pagar_un_mes_viejo_no_lo_marca_pagado(self):
        self.crear_pago(date(2020, 1, 1))
        self.assertPagado(False)

    def test_no_hay_dos_pagos_del_mismo_mes(self):
        self.crear_pago()
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.crear_pago()

    def test_el_mes_debe_ser_dia_1(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.crear_pago(date(2027, 1, 15))

    def test_no_se_puede_borrar_un_socio_con_historial(self):
        self.crear_pago()
        with self.assertRaises(ProtectedError):
            self.socio.delete()

    def test_configuracion_es_unica(self):
        Configuracion(precio=1000).save()
        Configuracion(precio=2000).save()
        self.assertEqual(Configuracion.objects.get().precio, 2000)


class AdminTests(TestCase):
    def setUp(self):
        self.usuario = get_user_model().objects.create_superuser("prueba")

    def test_pide_login(self):
        url = reverse("admin:socios_socio_changelist")
        self.assertEqual(self.client.get(url).status_code, 302)

    def test_dos_socios_sin_dni_desde_el_formulario(self):
        ingresar(self.client, self.usuario)
        for nombre in ["Uno", "Dos"]:
            respuesta = self.client.post(reverse("admin:socios_socio_add"), {
                "usuario": self.usuario.pk, "nombre": nombre, "dni": "", "telefono": "",
                "fecha_alta": "2026-12-15", "activo": "on",
                "pagos-TOTAL_FORMS": "0", "pagos-INITIAL_FORMS": "0",
            })
            self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(Socio.objects.filter(dni=None).count(), 2)

    def test_abren_todas_las_listas(self):
        ingresar(self.client, self.usuario)
        for modelo in ["socio", "pago", "configuracion"]:
            url = reverse(f"admin:socios_{modelo}_changelist")
            self.assertEqual(self.client.get(url).status_code, 200)

    def test_cargar_un_pago_desde_la_ficha_del_socio(self):
        ingresar(self.client, self.usuario)
        socio = Socio.objects.create(usuario=self.usuario, nombre="Uno")
        respuesta = self.client.post(
            reverse("admin:socios_socio_change", args=[socio.pk]), {
                "usuario": self.usuario.pk, "nombre": "Uno", "dni": "", "telefono": "",
                "fecha_alta": "2026-12-15", "activo": "on",
                "pagos-TOTAL_FORMS": "1", "pagos-INITIAL_FORMS": "0",
                "pagos-0-id": "", "pagos-0-socio": socio.pk,
                "pagos-0-mes": primer_dia_del_mes().isoformat(),
                "pagos-0-monto": "1000",
                "pagos-0-fecha": primer_dia_del_mes().isoformat(),
            })
        self.assertEqual(respuesta.status_code, 302)
        socio.refresh_from_db()
        self.assertTrue(socio.pagado)


class MesTests(TestCase):
    def setUp(self):
        self.config = Configuracion.objects.create(precio=1000, dia_vencimiento=11)
        self.usuario = get_user_model().objects.create_superuser("prueba")
        self.socio = Socio.objects.create(usuario=self.usuario, nombre="Uno", fecha_alta=date(2026, 1, 1))
        ingresar(self.client, self.usuario)

    def abrir(self, hoy):
        with patch("socios.models.timezone.localdate", return_value=hoy):
            url = reverse("admin:socios_socio_changelist")
            self.assertEqual(self.client.get(url).status_code, 200)
        self.socio.refresh_from_db()
        return self.socio.pagado

    def pago(self, mes, fecha, socio=None):
        return Pago(socio=socio or self.socio, mes=mes, fecha=fecha, monto=1000)

    def test_se_reinicia_el_dia_1_y_conserva_el_historial(self):
        self.pago(date(2026, 12, 1), date(2026, 12, 5)).save()
        self.assertTrue(self.abrir(date(2026, 12, 31)))
        self.assertFalse(self.abrir(date(2027, 1, 1)))
        self.assertEqual(self.socio.pagos.count(), 1)

    def test_se_reinicia_aunque_nadie_entre_el_dia_1(self):
        self.pago(date(2026, 12, 1), date(2026, 12, 5)).save()
        self.assertTrue(self.abrir(date(2026, 12, 20)))
        self.assertFalse(self.abrir(date(2027, 1, 9)))

    def test_el_pago_adelantado_cuenta_al_empezar_el_mes(self):
        self.pago(date(2027, 1, 1), date(2026, 12, 28)).save()
        self.assertFalse(self.abrir(date(2026, 12, 28)))
        self.assertTrue(self.abrir(date(2027, 1, 1)))

    def test_el_11_se_puede_pagar_y_el_12_no(self):
        self.pago(date(2027, 1, 1), date(2027, 1, 11)).full_clean()
        with self.assertRaises(ValidationError):
            self.pago(date(2027, 1, 1), date(2027, 1, 12)).full_clean()

    def test_el_que_entra_a_mitad_de_mes_puede_pagar_ese_mes(self):
        nuevo = Socio.objects.create(usuario=self.usuario, nombre="Nuevo", fecha_alta=date(2027, 1, 20))
        self.pago(date(2027, 1, 1), date(2027, 1, 20), nuevo).full_clean()
        with self.assertRaises(ValidationError):
            self.pago(date(2027, 2, 1), date(2027, 2, 12), nuevo).full_clean()

    def test_cambiar_el_vencimiento_no_invalida_pagos_viejos(self):
        pago = self.pago(date(2027, 1, 1), date(2027, 1, 11))
        pago.save()
        self.config.dia_vencimiento = 5
        self.config.save()
        pago.full_clean()

    def test_el_formulario_muestra_el_error_de_vencido(self):
        respuesta = self.client.post(reverse("admin:socios_pago_add"), {
            "socio": self.socio.pk, "mes": "2027-01-01",
            "monto": "1000", "fecha": "2027-01-12",
        })
        self.assertContains(respuesta, "hasta el 11/01/2027")
        self.assertFalse(Pago.objects.exists())

    def test_el_formulario_sin_socio_no_rompe(self):
        respuesta = self.client.post(reverse("admin:socios_pago_add"), {
            "socio": "", "mes": "2027-01-01", "monto": "1000", "fecha": "2027-01-12",
        })
        self.assertEqual(respuesta.status_code, 200)

    def test_alta_con_pago_despues_del_vencimiento(self):
        respuesta = self.client.post(reverse("admin:socios_socio_add"), {
            "usuario": self.usuario.pk, "nombre": "Nuevo", "dni": "", "telefono": "",
            "fecha_alta": "2027-01-20", "activo": "on",
            "pagos-TOTAL_FORMS": "1", "pagos-INITIAL_FORMS": "0",
            "pagos-0-id": "", "pagos-0-socio": "", "pagos-0-mes": "2027-01-01",
            "pagos-0-monto": "1000", "pagos-0-fecha": "2027-01-20",
        })
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(Pago.objects.get().socio.nombre, "Nuevo")
