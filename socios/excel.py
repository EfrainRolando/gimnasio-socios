"""Importación y exportación de socios en Excel."""

import unicodedata
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO
from zipfile import BadZipFile

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from openpyxl.utils.exceptions import InvalidFileException

from .models import Pago, Socio, normalizar_dni

COLUMNAS = ["Nombre", "DNI", "Teléfono", "Fecha de alta", "Activo"]
COLUMNAS_PAGOS = ["Nombre", "DNI", "Mes", "Monto", "Fecha de pago"]
MAX_FILAS = 2000

# Títulos aceptados, sin acentos ni mayúsculas.
TITULOS = {
    "nombre": "nombre", "nombre y apellido": "nombre", "apellido y nombre": "nombre",
    "nombre completo": "nombre",
    "dni": "dni", "documento": "dni",
    "telefono": "telefono", "celular": "telefono", "tel": "telefono",
    "fecha de alta": "fecha_alta", "fecha alta": "fecha_alta", "alta": "fecha_alta",
    "activo": "activo",
}
# Las agrega la exportación: no se importan ni hace falta avisarlo.
SOLO_EXPORTACION = {"pago este mes"}


class ArchivoInvalido(Exception):
    pass


def simplificar(valor):
    texto = unicodedata.normalize("NFKD", str(valor or ""))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return " ".join(texto.lower().split())


def a_texto(valor):
    if valor is None:
        return ""
    # Excel guarda DNI y teléfonos como números: 30123456.0
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    return " ".join(str(valor).split())


def a_fecha(valor):
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    texto = a_texto(valor)
    if not texto:
        return None
    for formato in ("%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%Y-%m-%d"):
        try:
            return datetime.strptime(texto, formato).date()
        except ValueError:
            pass
    raise ValueError("la fecha de alta no se entiende (usar día/mes/año)")


def a_activo(valor):
    if isinstance(valor, bool):
        return valor
    texto = simplificar(a_texto(valor))
    if texto in ("", "si", "s", "x", "activo", "1"):
        return True
    if texto in ("no", "n", "baja", "inactivo", "0"):
        return False
    raise ValueError("Activo tiene que decir Sí o No")


def leer(archivo):
    """Devuelve (filas, columnas ignoradas). No toca la base."""
    try:
        libro = load_workbook(archivo, data_only=True)
    except (BadZipFile, InvalidFileException, KeyError, ValueError, OSError):
        raise ArchivoInvalido("No se pudo abrir. Tiene que ser un archivo .xlsx.")
    hojas = {simplificar(h.title): h for h in libro.worksheets}
    if not hojas:
        raise ArchivoInvalido("El archivo no tiene hojas con datos.")
    hoja = hojas.get("socios") or libro.worksheets[0]

    # El título puede no estar en la primera fila.
    for nro, celdas in enumerate(hoja.iter_rows(max_row=10, values_only=True), 1):
        campos = [TITULOS.get(simplificar(c)) for c in celdas]
        if "nombre" in campos:
            break
    else:
        raise ArchivoInvalido("No se encontró la columna Nombre.")
    usados = [c for c in campos if c]
    if len(usados) != len(set(usados)):
        raise ArchivoInvalido("Hay dos columnas para el mismo dato.")
    ignoradas = [
        str(c) for c, campo in zip(celdas, campos)
        if c is not None and not campo and simplificar(c) not in SOLO_EXPORTACION
    ]

    filas = []
    for nro, celdas in enumerate(hoja.iter_rows(min_row=nro + 1, values_only=True), nro + 1):
        datos = {campo: v for campo, v in zip(campos, celdas) if campo}
        if not any(a_texto(v) for v in datos.values()):
            continue
        if len(filas) == MAX_FILAS:
            raise ArchivoInvalido(f"El archivo tiene más de {MAX_FILAS} socios.")
        filas.append(interpretar(nro, datos))
    if not filas:
        raise ArchivoInvalido("El archivo no tiene socios cargados.")
    if "pagos" in hojas and hojas["pagos"] is not hoja:
        leer_pagos(hojas["pagos"], filas)
    return filas, ignoradas


def clave(nombre, dni):
    return dni or simplificar(nombre)


def a_mes(valor):
    if isinstance(valor, (date, datetime)):
        return date(valor.year, valor.month, 1)
    return datetime.strptime(a_texto(valor), "%m/%Y").date()


def leer_pagos(hoja, filas):
    """Suma a cada socio los pagos de la hoja que genera la exportación."""
    celdas = hoja.iter_rows(values_only=True)
    titulos = [simplificar(c) for c in next(celdas, [])]
    try:
        posiciones = [titulos.index(simplificar(c)) for c in COLUMNAS_PAGOS]
    except ValueError:
        raise ArchivoInvalido(
            f"La hoja Pagos tiene que tener las columnas: {', '.join(COLUMNAS_PAGOS)}.")
    socios = {}
    for fila in filas:
        socios.setdefault(clave(fila["nombre"], fila["dni"]), fila)
    vistos = set()
    for nro, valores in enumerate(celdas, 2):
        if not any(a_texto(v) for v in valores):
            continue
        nombre, dni, mes, monto, fecha = (valores[i] for i in posiciones)
        donde = f"Hoja Pagos, fila {nro}"
        quien = clave(a_texto(nombre), normalizar_dni(a_texto(dni)))
        if quien not in socios:
            raise ArchivoInvalido(f"{donde}: ese socio no está en la hoja Socios.")
        try:
            mes, fecha = a_mes(mes), a_fecha(fecha)
            monto = Decimal(str(monto)).quantize(Decimal("0.01"))
            if fecha is None or not 0 <= monto < 10**10:
                raise ValueError
        except (ValueError, InvalidOperation):
            raise ArchivoInvalido(f"{donde}: revisá el mes, el monto y la fecha de pago.")
        if (quien, mes) in vistos:
            raise ArchivoInvalido(f"{donde}: ese mes está repetido para el mismo socio.")
        vistos.add((quien, mes))
        socios[quien]["pagos"].append([mes.isoformat(), str(monto), fecha.isoformat()])


def interpretar(nro, datos):
    errores = []
    fila = {
        "nro": nro,
        "nombre": a_texto(datos.get("nombre")),
        "dni": normalizar_dni(a_texto(datos.get("dni"))),
        "telefono": a_texto(datos.get("telefono")),
        "fecha_alta": None,
        "activo": True,
        "pagos": [],
    }
    for campo, convertir in (("fecha_alta", a_fecha), ("activo", a_activo)):
        try:
            fila[campo] = convertir(datos.get(campo))
        except ValueError as error:
            errores.append(str(error))
    fila["fecha_alta"] = fila["fecha_alta"] or timezone.localdate()
    try:
        crear_socio(fila).clean_fields(exclude=["usuario"])
    except ValidationError as error:
        for campo, mensajes in error.message_dict.items():
            errores.append(f"{campo}: {' '.join(mensajes)}")
    fila["errores"] = errores
    return fila


def crear_socio(fila, usuario=None):
    return Socio(usuario=usuario, **{
        c: fila[c] for c in ("nombre", "dni", "telefono", "fecha_alta", "activo")
    })


def clasificar(filas, usuario):
    """Marca cada fila como nuevo, repetido o error."""
    dnis = set()
    nombres = {}  # nombre -> DNIs con los que aparece

    def registrar(nombre, dni):
        if dni:
            dnis.add(dni)
        nombres.setdefault(simplificar(nombre), set()).add(dni)

    for nombre, dni in usuario.socios.values_list("nombre", "dni"):
        registrar(nombre, normalizar_dni(dni))
    for fila in filas:
        mismos = nombres.get(simplificar(fila["nombre"]), set())
        if fila["errores"]:
            fila["estado"] = "error"
            continue
        # Con el mismo nombre solo son dos personas si ambas tienen DNI y difieren.
        if fila["dni"] in dnis or (mismos and (not fila["dni"] or None in mismos)):
            fila["estado"] = "repetido"
            continue
        fila["estado"] = "nuevo"
        registrar(fila["nombre"], fila["dni"])
    return filas


@transaction.atomic
def importar(filas, usuario):
    """Crea los socios nuevos con sus pagos. Nunca modifica los que ya existen."""
    nuevos = [f for f in clasificar(filas, usuario) if f["estado"] == "nuevo"]
    for fila in nuevos:
        socio = crear_socio(fila, usuario)
        socio.save()
        for mes, monto, fecha in fila["pagos"]:
            Pago.objects.create(
                socio=socio, mes=date.fromisoformat(mes), monto=Decimal(monto),
                fecha=date.fromisoformat(fecha),
            )
    return len(nuevos)


def agregar_hoja(libro, titulo, columnas, filas):
    hoja = libro.create_sheet(titulo)
    hoja.append(columnas)
    for celda in hoja[1]:
        celda.font = Font(bold=True)
    for fila in filas:
        hoja.append(fila)
    for celdas in hoja.iter_rows(min_row=2):
        for celda in celdas:
            if isinstance(celda.value, str):
                # Un texto que empieza con "=" no debe ejecutarse como fórmula.
                celda.data_type = "s"
                celda.number_format = "@"
            elif isinstance(celda.value, date):
                celda.number_format = "DD/MM/YYYY"
    hoja.freeze_panes = "A2"
    for i, columna in enumerate(hoja.columns, 1):
        ancho = max(len(str(c.value or "")) for c in columna) + 3
        hoja.column_dimensions[get_column_letter(i)].width = min(max(ancho, 14), 60)
    return hoja


def a_bytes(libro):
    salida = BytesIO()
    libro.save(salida)
    return salida.getvalue()


def si_no(valor):
    return "Sí" if valor else "No"


def exportar(usuario):
    libro = Workbook()
    libro.remove(libro.active)
    agregar_hoja(libro, "Socios", COLUMNAS + ["Pagó este mes"], [
        [s.nombre, s.dni, s.telefono, s.fecha_alta, si_no(s.activo), si_no(s.pagado)]
        for s in usuario.socios.all()
    ])
    agregar_hoja(libro, "Pagos", COLUMNAS_PAGOS, [
        [p.socio.nombre, p.socio.dni, f"{p.mes:%m/%Y}", p.monto, p.fecha]
        for p in Pago.objects.filter(socio__usuario=usuario).select_related("socio")
    ])
    return a_bytes(libro)


def plantilla():
    libro = Workbook()
    libro.remove(libro.active)
    hoja = agregar_hoja(libro, "Socios", COLUMNAS, [])
    for nro in range(2, 202):
        hoja.cell(nro, 2).number_format = "@"
        hoja.cell(nro, 3).number_format = "@"
        hoja.cell(nro, 4).number_format = "DD/MM/YYYY"
    agregar_hoja(libro, "Instrucciones", ["Columna", "¿Obligatoria?", "Cómo completarla", "Ejemplo"], [
        ["Nombre", "Sí", "Nombre y apellido juntos", "Ana Gómez"],
        ["DNI", "No", "Con o sin puntos. No se puede repetir", "30123456"],
        ["Teléfono", "No", "Como lo tengas anotado", "351 555-1234"],
        ["Fecha de alta", "No", "Día/mes/año. Vacía: el día de la importación", "05/03/2026"],
        ["Activo", "No", "Sí o No. Vacía: Sí", "Sí"],
    ])
    return a_bytes(libro)
