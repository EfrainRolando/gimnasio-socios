"""Vercel lo ejecuta en cada publicación: actualiza las tablas de la base."""

import os
import subprocess
import sys

if os.environ.get("VERCEL_ENV") == "production":
    # Neon recomienda migrar por la conexión directa, sin el pooler.
    directa = os.environ["DATABASE_URL"].replace("-pooler.", ".", 1)
    subprocess.run(
        [sys.executable, "manage.py", "migrate", "--noinput"],
        env={**os.environ, "DATABASE_URL": directa}, check=True,
    )
