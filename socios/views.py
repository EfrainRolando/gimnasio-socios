from datetime import date

from django.contrib import messages
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET

from . import excel
from .forms import PagoForm, SocioForm
from .models import Configuracion, Pago, Socio, normalizar_dni, primer_dia_del_mes

FILTROS = {
    "activos": ("Activos", lambda s: s.activo),
    "deben": ("Deben", lambda s: s.activo and not s.pagado),
    "pagaron": ("Pagaron", lambda s: s.activo and s.pagado),
    "bajas": ("Bajas", lambda s: not s.activo),
}


def coincide(socio, busqueda):
    """Busca por nombre, DNI o teléfono, sin importar acentos ni puntos."""
    if excel.simplificar(busqueda) in excel.simplificar(socio.nombre):
        return True
    numero = normalizar_dni(busqueda)
    return bool(numero) and (
        numero in (socio.dni or "") or numero in (normalizar_dni(socio.telefono) or "")
    )


@require_GET
def lista(request):
    # Son pocas decenas de socios: se filtran en memoria.
    socios = list(request.user.socios.all())
    config = Configuracion.objects.first()
    hoy, mes = timezone.localdate(), primer_dia_del_mes()
    for socio in socios:
        limite = socio.limite_de_pago(mes, config)
        socio.vencido = not socio.pagado and limite is not None and hoy > limite

    filtro = request.GET.get("ver")
    if filtro not in FILTROS:
        filtro = "activos"
    busqueda = request.GET.get("q", "").strip()
    return render(request, "socios/lista.html", {
        "socios": [
            s for s in socios
            if FILTROS[filtro][1](s) and (not busqueda or coincide(s, busqueda))
        ],
        "filtros": [
            (clave, titulo, sum(map(condicion, socios)))
            for clave, (titulo, condicion) in FILTROS.items()
        ],
        "filtro": filtro, "busqueda": busqueda, "mes": mes, "config": config,
    })


def agregar_socio(request):
    form = SocioForm(request.POST or None, instance=Socio(usuario=request.user))
    if form.is_valid():
        socio = form.save()
        messages.success(request, f"{socio} ya está en la lista.")
        return redirect("socios")
    return render(request, "socios/formulario.html", {
        "form": form, "titulo": "Agregar socio", "boton": "Guardar socio",
    })


@transaction.atomic
def registrar_pago(request, pk):
    # El bloqueo evita que un doble toque registre dos veces el mismo pago.
    socio = get_object_or_404(request.user.socios.select_for_update(), pk=pk, activo=True)
    form = PagoForm(request.POST or None, instance=Pago(socio=socio))
    if form.is_valid():
        form.save()
        messages.success(request, f"Pago de {socio} registrado.")
        return redirect("socios")
    return render(request, "socios/formulario.html", {
        "form": form, "titulo": "Registrar pago", "subtitulo": socio.nombre,
        "boton": "Registrar pago",
    })


def cambiar_estado(request, pk):
    """Da de baja o reactiva, siempre con una pantalla de confirmación."""
    socio = get_object_or_404(request.user.socios, pk=pk)
    if request.method == "POST":
        activo = request.POST.get("activo") == "1"
        request.user.socios.filter(pk=pk).update(activo=activo)
        messages.success(request, f"{socio} {'está activo de nuevo' if activo else 'fue dado de baja'}.")
        return redirect("socios")
    return render(request, "socios/cambiar_estado.html", {"socio": socio})


def descargar(contenido, nombre):
    return HttpResponse(contenido, headers={
        "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "Content-Disposition": f'attachment; filename="{nombre}"',
        "Cache-Control": "no-store",
    })


@require_GET
def exportar(request):
    return descargar(excel.exportar(request.user), f"socios-{timezone.localdate()}.xlsx")


@require_GET
def plantilla(request):
    return descargar(excel.plantilla(), "plantilla-socios.xlsx")


def importar(request):
    contexto = {}
    if request.method == "POST":
        # La vista previa queda en la sesión hasta que se confirma.
        filas = request.session.pop("importacion", None)
        if "confirmar" in request.POST:
            if not filas:
                messages.error(request, "La vista previa venció. Subí el archivo de nuevo.")
                return redirect("importar")
            for fila in filas:
                fila["fecha_alta"] = date.fromisoformat(fila["fecha_alta"])
            messages.success(request, f"Socios importados: {excel.importar(filas, request.user)}.")
            return redirect("socios")
        contexto = vista_previa(request)
    return render(request, "socios/importar.html", contexto)


def vista_previa(request):
    archivo = request.FILES.get("archivo")
    if archivo is None:
        return {"error": "Elegí un archivo."}
    if archivo.size > 2 * 1024 * 1024:
        return {"error": "El archivo pesa más de 2 MB."}
    try:
        filas, ignoradas = excel.leer(archivo)
    except excel.ArchivoInvalido as error:
        return {"error": str(error)}
    estados = [f["estado"] for f in excel.clasificar(filas, request.user)]
    if "error" not in estados:
        request.session["importacion"] = [
            {**f, "fecha_alta": f["fecha_alta"].isoformat()} for f in filas
        ]
    return {
        "filas": filas, "ignoradas": ignoradas,
        "nuevos": estados.count("nuevo"),
        "pagos": sum(len(f["pagos"]) for f in filas if f["estado"] == "nuevo"),
        "repetidos": estados.count("repetido"),
        "con_error": estados.count("error"),
    }
