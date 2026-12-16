from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.utils import timezone
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

LOGIN = "/api/inicio/"


class LoginTests(TestCase):
    def setUp(self):
        self.usuario = get_user_model().objects.create_user("eva", password="clave-de-prueba")

    def entrar(self, usuario="eva", clave="clave-de-prueba", **extra):
        return self.client.post(LOGIN, {"username": usuario, "password": clave, **extra})

    def vencer_acceso(self):
        token = AccessToken.for_user(self.usuario)
        token.set_exp(lifetime=-timedelta(minutes=1))
        self.client.cookies["acceso"] = str(token)

    def assertPideLogin(self, url="/api/"):
        self.assertRedirects(self.client.get(url), f"{LOGIN}?next={url}", fetch_redirect_response=False)

    def test_sin_login_todo_responde_igual_exista_o_no(self):
        for url in ["/", "/api/", "/api/socios/", "/api/socios/exportar/", "/api/admin/",
                    "/api/admin/login/", "/no-existe/", "/api/socios/999/pago/"]:
            self.assertPideLogin(url)
        self.assertRedirects(self.client.post("/api/socios/nuevo/"), LOGIN)

    def test_entra_con_jwt_en_cookies_protegidas(self):
        r = self.entrar()
        self.assertRedirects(r, "/api/")
        for nombre in ["acceso", "refresco"]:
            self.assertTrue(r.cookies[nombre]["httponly"])
            self.assertEqual(r.cookies[nombre]["samesite"], "Lax")
        self.assertIn("no-store", self.client.get("/api/")["Cache-Control"])

    def test_clave_incorrecta(self):
        r = self.entrar(clave="otra")
        self.assertContains(r, "incorrectos")
        self.assertNotIn("acceso", r.cookies)
        self.assertPideLogin()

    def test_vuelve_a_donde_iba_pero_no_a_otro_sitio(self):
        self.assertRedirects(self.entrar(next="/api/socios/"), "/api/socios/")
        self.client.cookies.clear()
        self.assertRedirects(self.entrar(next="https://malo.example/"), "/api/")

    def test_el_acceso_vencido_se_renueva_solo(self):
        self.entrar()
        self.vencer_acceso()
        r = self.client.get("/api/")
        self.assertEqual(r.status_code, 200)
        AccessToken(r.cookies["acceso"].value)

    def test_un_token_no_sirve_en_lugar_del_otro_ni_alterado(self):
        refresco = RefreshToken.for_user(self.usuario)
        self.client.cookies["acceso"] = str(refresco)
        self.assertPideLogin()
        self.client.cookies["acceso"] = str(refresco.access_token)[:-4] + "AAAA"
        self.assertPideLogin()
        self.client.cookies.clear()
        self.client.cookies["refresco"] = str(refresco.access_token)
        self.assertPideLogin()

    def test_salir_anula_el_refresco(self):
        self.entrar()
        refresco = self.client.cookies["refresco"].value
        self.vencer_acceso()
        self.assertRedirects(self.client.post("/api/inicio/salir/"), LOGIN)
        self.assertPideLogin()
        self.client.cookies["refresco"] = refresco
        self.assertPideLogin()

    def test_desactivar_o_cambiar_la_clave_cierra_la_sesion(self):
        self.entrar()
        self.usuario.set_password("otra-clave")
        self.usuario.save()
        self.assertPideLogin()
        self.entrar(clave="otra-clave")
        self.usuario.is_active = False
        self.usuario.save()
        self.assertPideLogin()

    def test_admin_usa_el_mismo_login(self):
        self.entrar()
        self.assertEqual(self.client.get("/api/admin/", follow=True).status_code, 404)
        get_user_model().objects.create_superuser("jefe", password="clave-de-prueba")
        self.client.cookies.clear()
        self.assertRedirects(self.entrar("jefe"), "/api/admin/")
        self.assertRedirects(self.client.get(LOGIN), "/api/admin/")
        self.assertRedirects(self.client.post("/api/admin/logout/"), LOGIN)
        self.assertPideLogin("/api/admin/")

    def test_csrf_sigue_activo(self):
        cliente = Client(enforce_csrf_checks=True)
        cliente.cookies["refresco"] = str(RefreshToken.for_user(self.usuario))
        self.assertEqual(cliente.post("/api/socios/nuevo/", {"nombre": "X"}).status_code, 403)

    def test_se_bloquea_15_minutos_tras_5_errores(self):
        for quedan in [4, 3, 2, 1]:
            self.assertContains(self.entrar(clave="mal"), f"restantes: {quedan}")
        self.assertContains(self.entrar(clave="mal"), "en 15 min")
        # Ni con la clave correcta, ni escribiendo el usuario de otra forma.
        for usuario in ["eva", " eva ", "ｅｖａ"]:
            self.assertContains(self.entrar(usuario), "Demasiados intentos")
        self.assertPideLogin()

        ahora = timezone.now()
        with patch("django.utils.timezone.now", return_value=ahora + timedelta(minutes=14)):
            self.assertContains(self.entrar(), "Demasiados intentos")
        with patch("login.models.timezone.now", return_value=ahora + timedelta(minutes=15)):
            self.assertContains(self.entrar(clave="mal"), "restantes: 4")
            self.assertRedirects(self.entrar(), "/api/")

    def test_entrar_bien_reinicia_la_cuenta(self):
        for _ in range(4):
            self.entrar(clave="mal")
        self.entrar()
        self.client.cookies.clear()
        self.assertContains(self.entrar(clave="mal"), "restantes: 4")

    def test_el_bloqueo_no_afecta_a_otros_ni_revela_si_el_usuario_existe(self):
        for _ in range(5):
            r = self.entrar("no-existe", "mal")
        self.assertContains(r, "Demasiados intentos")
        self.assertRedirects(self.entrar(), "/api/")

    def test_el_bloqueo_no_cierra_una_sesion_abierta(self):
        self.entrar()
        otro = Client()
        for _ in range(5):
            otro.post(LOGIN, {"username": "eva", "password": "mal"})
        self.assertEqual(self.client.get("/api/").status_code, 200)
