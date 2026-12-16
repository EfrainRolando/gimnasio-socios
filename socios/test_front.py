from datetime import date
from io import BytesIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from openpyxl import load_workbook

from login.pruebas import ingresar

from .models import Configuracion, Pago, Socio


class FrontTests(TestCase):
    def setUp(self):
        self.usuario = get_user_model().objects.create_user("prueba")
        ingresar(self.client, self.usuario)
        Configuracion.objects.create(precio=50000, dia_vencimiento=11)
        self.ana = Socio.objects.create(
            usuario=self.usuario,
            nombre="Ana Gómez", dni="30123456", telefono="351 555-1234", fecha_alta=date(2026, 1, 1))
        self.leo = Socio.objects.create(usuario=self.usuario, nombre="Leo", fecha_alta=date(2026, 1, 1))
        self.poner_fecha(date(2027, 1, 5))

    def poner_fecha(self, hoy):
        parche = patch("django.utils.timezone.localdate", return_value=hoy)
        parche.start()
        self.addCleanup(parche.stop)

    def nombres(self, **params):
        return [s.nombre for s in self.client.get(reverse("socios"), params).context["socios"]]

    def pagar(self, fecha="2027-01-05", mes="2027-01-01", socio=None):
        return self.client.post(
            reverse("registrar_pago", args=[(socio or self.ana).pk]),
            {"mes": mes, "monto": "50000", "fecha": fecha})

    def test_todo_pide_login(self):
        self.client.cookies.clear()
        for url in [reverse("socios"), reverse("agregar_socio"),
                    reverse("registrar_pago", args=[self.ana.pk]),
                    reverse("cambiar_estado", args=[self.ana.pk])]:
            self.assertRedirects(self.client.get(url), f"/api/inicio/?next={url}")
        self.assertEqual(self.client.get("/api/inicio/").status_code, 200)

    def test_busca_sin_acentos_ni_puntos(self):
        for q in ["gomez", "30.123.456", "3515551234"]:
            self.assertEqual(self.nombres(q=q), ["Ana Gómez"])
        self.assertEqual(self.nombres(q="..."), [])

    def test_pagar_cambia_el_estado(self):
        formulario = self.client.get(reverse("registrar_pago", args=[self.ana.pk]))
        self.assertContains(formulario, '<option value="2027-01-01" selected>Enero 2027')
        self.assertContains(formulario, 'value="50000.00"')
        self.assertRedirects(self.pagar(), reverse("socios"))
        self.assertEqual(self.nombres(ver="pagaron"), ["Ana Gómez"])
        self.assertEqual(self.nombres(ver="deben"), ["Leo"])

    def test_no_se_paga_dos_veces_ni_vencido(self):
        self.pagar()
        self.assertContains(self.pagar(), "Ese mes ya está pago")
        self.assertContains(self.pagar("2027-01-12", socio=self.leo), "hasta el 11/01/2027")
        self.assertEqual(Pago.objects.count(), 1)

    def test_vencido_se_muestra_desde_el_12(self):
        self.poner_fecha(date(2027, 1, 11))
        self.assertNotContains(self.client.get(reverse("socios")), "Vencido")
        self.poner_fecha(date(2027, 1, 12))
        self.assertContains(self.client.get(reverse("socios")), "Vencido", count=2)

    def test_baja_pide_confirmacion_y_se_puede_revertir(self):
        url = reverse("cambiar_estado", args=[self.ana.pk])
        self.client.get(url)
        self.assertEqual(self.nombres(), ["Ana Gómez", "Leo"])
        self.client.post(url, {"activo": "0"})
        self.assertEqual(self.nombres(ver="bajas"), ["Ana Gómez"])
        self.assertEqual(self.nombres(), ["Leo"])
        self.assertEqual(self.pagar().status_code, 404)
        self.client.post(url, {"activo": "1"})
        self.assertEqual(self.nombres(), ["Ana Gómez", "Leo"])

    def test_agregar_socio(self):
        url = reverse("agregar_socio")
        datos = {"nombre": "Eva", "dni": "30.123.456", "telefono": "", "fecha_alta": "2027-01-05"}
        self.assertEqual(self.client.post(url, datos).status_code, 200)
        self.client.post(url, {**datos, "dni": "40.000.000"})
        self.assertEqual(Socio.objects.get(nombre="Eva").dni, "40000000")

    def test_todo_cuelga_del_modulo_principal(self):
        self.assertRedirects(self.client.get("/"), "/api/")
        inicio = self.client.get("/api/")
        for url in ["/api/socios/", "/api/socios/nuevo/", "/api/socios/importar/"]:
            self.assertContains(inicio, f'href="{url}"')
            self.assertEqual(self.client.get(url).status_code, 200)
        ingresar(self.client, get_user_model().objects.create_superuser("jefe"))
        self.assertNotContains(self.client.get("/api/"), "/api/admin/")
        self.assertEqual(self.client.get("/api/admin/").status_code, 200)
        self.client.cookies.clear()
        self.assertRedirects(self.client.get("/api/"), "/api/inicio/?next=/api/")

    def test_cada_usuario_maneja_solo_sus_socios(self):
        self.pagar()
        ingresar(self.client, get_user_model().objects.create_superuser("otro"))
        self.assertEqual(self.nombres(), [])
        self.assertEqual(self.pagar(socio=self.leo).status_code, 404)
        url = reverse("cambiar_estado", args=[self.leo.pk])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url, {"activo": "0"}).status_code, 404)
        self.leo.refresh_from_db()
        self.assertTrue(self.leo.activo)
        libro = load_workbook(BytesIO(self.client.get(reverse("exportar")).content))
        self.assertEqual([h.max_row for h in libro], [1, 1])
        # El mismo DNI puede estar en la lista de los dos.
        self.client.post(reverse("agregar_socio"), {
            "nombre": "Ana Gómez", "dni": "30123456", "telefono": "", "fecha_alta": "2027-01-05"})
        self.assertEqual(self.nombres(), ["Ana Gómez"])
        self.assertEqual(Socio.objects.filter(dni="30123456").count(), 2)
