"""Configuración del login. La toma config/settings.py."""

from datetime import timedelta

LOGIN_URL = 'ingresar'
LOGIN_REDIRECT_URL = 'principal'

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=10),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=7),
    # Cambiar la contraseña cierra las sesiones abiertas.
    'CHECK_REVOKE_TOKEN': True,
}

# Contraseñas erradas seguidas antes de bloquear el ingreso, y por cuánto.
MAX_INTENTOS = 5
ESPERA = timedelta(minutes=15)
