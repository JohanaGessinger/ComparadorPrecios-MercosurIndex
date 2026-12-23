#!/bin/sh
set -e

echo "Esperando a MariaDB en ${DB_HOST:-db}:${DB_PORT:-3306}..."
python - <<'PYEOF'
import os
import socket
import time

host = os.environ.get("DB_HOST", "db")
port = int(os.environ.get("DB_PORT", "3306"))

for _ in range(60):
    try:
        with socket.create_connection((host, port), timeout=2):
            break
    except OSError:
        time.sleep(1)
else:
    raise SystemExit("No se pudo conectar a la base de datos, abortando.")
PYEOF

echo "Aplicando migraciones..."
python manage.py migrate --noinput

if [ "${SEED_DEMO_DATA:-1}" = "1" ]; then
  echo "Cargando datos de demostración..."
  python manage.py seed_demo
fi

echo "Iniciando servidor..."
exec python manage.py runserver 0.0.0.0:8000
