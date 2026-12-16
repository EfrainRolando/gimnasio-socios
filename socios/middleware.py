from .models import reiniciar_mes


class ReinicioMensualMiddleware:
    """Pone el estado al día antes de mostrar cualquier pantalla.

    Así el reinicio del día 1 no depende de una tarea programada.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            reiniciar_mes()
        return self.get_response(request)
