# Guía para desarrollar y publicar

Django + PostgreSQL. Para correrlo en la compu:

Hace falta tener `git`, `docker` y [`uv`](https://docs.astral.sh/uv/).

1. Copiar `.env.example` a `.env` y completarlo (solo la primera vez):
   - `SECRET_KEY` y `POSTGRES_PASSWORD`: un valor distinto para cada uno, generado con `openssl rand -hex 32`.
   - `DATABASE_URL`: reemplazar `CLAVE` por el valor de `POSTGRES_PASSWORD`.
   - `HTTPS=0` solo para usarlo en la compu. En internet no va.
   - `DEBUG=1` muestra el detalle de los errores al programar, pero también la lista de direcciones.
2. `docker compose up -d --wait`
3. `uv run python manage.py migrate`
4. `uv run python manage.py createsuperuser` (solo la primera vez)
5. `uv run python manage.py runserver 8002` y abrir http://localhost:8002/api/ (panel de Django en /api/admin/)

Tests: `uv run python manage.py test`

El `.env` y los Excel de socios no se suben al repositorio: tienen claves y datos personales.

## Publicarlo (Vercel + Neon)

Vercel publica cada push a `main` y aplica las migraciones (`build.py`). Variables a cargar en Vercel, solo para Production:

- `SECRET_KEY`: una nueva, distinta de la local (`openssl rand -hex 32`).
- `DATABASE_URL`: la de Neon, con *connection pooling* activado.

`DEBUG` y `HTTPS` no se cargan: sin ellas queda la opción segura.
