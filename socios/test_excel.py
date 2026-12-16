from datetime import date, datetime
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse, reverse_lazy
from openpyxl import Workbook, load_workbook

from login.pruebas import ingresar

from .models import Pago, Socio, primer_dia_del_mes

IMPORTAR = reverse_lazy("importar")


def archivo(*filas):
    libro = Workbook()
    for fila in filas:
        libro.active.append(fila)
    salida = BytesIO()
    libro.save(salida)
    return SimpleUploadedFile("socios.xlsx", salida.getvalue())


class ExcelTests(TestCase):
    def setUp(self):
        self.usuario = get_user_model().objects.create_superuser("prueba")
        ingresar(self.client, self.usuario)

    def subir(self, *filas):
        return self.client.post(IMPORTAR, {"archivo": archivo(*filas)})

    def confirmar(self):
        return self.client.post(IMPORTAR, {"confirmar": "1"}, follow=True)

    def test_vista_previa_no_guarda_y_confirmar_si(self):
        r = self.subir(
            ["LISTA DEL GIMNASIO"],
            ["Teléfono", "nombre y apellido", "Documento", "ALTA", "Notas"],
            [3515551234.0, "Ana Gómez", "30.123.456", datetime(2026, 3, 5), "x"],
            [None, "Juan Pérez", 28111222, "07/04/2026", None],
            [None, None, None, None, None],
        )
        self.assertContains(r, "Notas")
        self.assertEqual(Socio.objects.count(), 0)
        self.confirmar()
        ana = Socio.objects.get(dni="30123456")
        self.assertEqual(
            (ana.nombre, ana.telefono, ana.fecha_alta, ana.activo),
            ("Ana Gómez", "3515551234", date(2026, 3, 5), True))
        self.assertEqual(Socio.objects.get(dni="28111222").fecha_alta, date(2026, 4, 7))

    def test_repetidos_se_saltean_sin_modificar(self):
        Socio.objects.create(usuario=self.usuario, nombre="Ana", dni="1", telefono="original")
        Socio.objects.create(usuario=self.usuario, nombre="Sin Dni")
        r = self.subir(
            ["Nombre", "DNI", "Teléfono"],
            ["Ana", "1", "otro"], ["sin dni", "9", ""], ["Ana", "2", ""], ["Leo", "", ""], ["Leo", "", ""],
        )
        self.assertEqual((r.context["nuevos"], r.context["repetidos"]), (2, 3))
        self.confirmar()
        self.confirmar()
        self.assertEqual(Socio.objects.count(), 4)
        self.assertEqual(Socio.objects.get(dni="1").telefono, "original")

    def test_con_errores_no_deja_importar(self):
        r = self.subir(
            ["Nombre", "DNI", "Fecha de alta", "Activo"],
            ["Bien", "1", "", ""], ["", "2", "", ""], ["Mal", "3", "ayer", "quizás"],
        )
        self.assertEqual(r.context["con_error"], 2)
        self.confirmar()
        self.assertEqual(Socio.objects.count(), 0)

    def test_archivos_invalidos(self):
        r = self.client.post(IMPORTAR, {"archivo": SimpleUploadedFile("a.xlsx", b"nada")})
        self.assertContains(r, "No se pudo abrir")
        self.assertContains(self.subir(["Cliente"], ["Ana"]), "No se encontró la columna")
        self.assertContains(self.subir(["Nombre"]), "no tiene socios")

    def test_lo_exportado_se_puede_volver_a_importar(self):
        socio = Socio.objects.create(
            usuario=self.usuario,
            nombre="=1+1", dni="30123456", telefono="0351", fecha_alta=date(2026, 3, 5), activo=False)
        Pago.objects.create(socio=socio, mes=primer_dia_del_mes(), monto=50000)
        contenido = self.client.get(reverse("exportar")).content
        libro = load_workbook(BytesIO(contenido))
        self.assertEqual(libro["Socios"]["A2"].data_type, "s")
        self.assertEqual(libro["Socios"]["F2"].value, "Sí")
        self.assertEqual(libro["Pagos"]["D2"].value, 50000)
        Pago.objects.all().delete()
        socio.delete()
        r = self.client.post(IMPORTAR, {"archivo": SimpleUploadedFile("s.xlsx", contenido)})
        self.assertEqual(r.context["ignoradas"], [])
        self.assertEqual(r.context["pagos"], 1)
        self.confirmar()
        nuevo = Socio.objects.get()
        self.assertEqual(
            (nuevo.nombre, nuevo.dni, nuevo.telefono, nuevo.fecha_alta, nuevo.activo),
            ("=1+1", "30123456", "0351", date(2026, 3, 5), False))
        pago = nuevo.pagos.get()
        self.assertEqual((pago.mes, pago.monto), (primer_dia_del_mes(), 50000))
        self.assertTrue(nuevo.pagado)
        # Volver a importarlo no duplica nada.
        self.client.post(IMPORTAR, {"archivo": SimpleUploadedFile("s.xlsx", contenido)})
        self.confirmar()
        self.assertEqual((Socio.objects.count(), Pago.objects.count()), (1, 1))

    def test_hoja_de_pagos_con_errores_no_importa_nada(self):
        titulos = ["Nombre", "DNI", "Mes", "Monto", "Fecha de pago"]
        bien = ["Ana", "1", "01/2027", 1000, "05/01/2027"]
        for filas, mensaje in [
            ([["Otro", "9", "01/2027", 1000, "05/01/2027"]], "no está en la hoja Socios"),
            ([["Ana", "1", "enero", 1000, "05/01/2027"]], "revisá el mes"),
            ([["Ana", "1", "01/2027", "mil", "05/01/2027"]], "revisá el mes"),
            ([["Ana", "1", "01/2027", 1000, None]], "revisá el mes"),
            ([bien, bien], "repetido"),
        ]:
            libro = Workbook()
            libro.active.title = "Socios"
            libro.active.append(["Nombre", "DNI"])
            libro.active.append(["Ana", "1"])
            hoja = libro.create_sheet("Pagos")
            for fila in [titulos, *filas]:
                hoja.append(fila)
            salida = BytesIO()
            libro.save(salida)
            r = self.client.post(IMPORTAR, {"archivo": SimpleUploadedFile("p.xlsx", salida.getvalue())})
            self.assertContains(r, mensaje)
            self.confirmar()
        self.assertEqual(Socio.objects.count(), 0)

    def test_la_plantilla_completada_se_importa(self):
        libro = load_workbook(BytesIO(self.client.get(reverse("plantilla")).content))
        libro["Socios"]["A2"] = "Ana"
        salida = BytesIO()
        libro.save(salida)
        r = self.client.post(IMPORTAR, {"archivo": SimpleUploadedFile("p.xlsx", salida.getvalue())})
        self.assertEqual(r.context["nuevos"], 1)

    def test_botones_y_login(self):
        lista = self.client.get(reverse("admin:socios_socio_changelist"))
        self.assertContains(lista, "Importar Excel")
        self.assertContains(lista, "Exportar Excel")
        self.client.cookies.clear()
        for nombre in ["importar", "exportar", "plantilla"]:
            url = reverse(nombre)
            self.assertEqual(self.client.get(url).status_code, 302)
