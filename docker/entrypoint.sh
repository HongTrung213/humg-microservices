#!/bin/sh
# entrypoint.sh <thư mục service> <module wsgi> [lệnh tùy chọn...]
# Chờ PostgreSQL, migrate, (gateway: collectstatic), rồi chạy gunicorn hoặc lệnh truyền vào.
set -e
SERVICE_DIR="$1"; WSGI="$2"; shift 2 || true
cd "/app/$SERVICE_DIR"

echo "[$SERVICE_DIR] chờ PostgreSQL $DB_HOST:${DB_PORT:-5432}..."
for i in $(seq 1 60); do
  pg_isready -h "$DB_HOST" -p "${DB_PORT:-5432}" -q && break
  sleep 2
done

if [ "${RUN_MIGRATE:-1}" = "1" ]; then
  python manage.py migrate --noinput
fi
if [ "$SERVICE_DIR" = "api-gateway" ]; then
  # Không khởi động khi SECRET_KEY / JWT_SIGNING_KEY còn là giá trị mặc định / mẫu (xem users/checks.py)
  python manage.py check --deploy --fail-level ERROR
  python manage.py collectstatic --noinput -v 0
fi

if [ "$#" -gt 0 ]; then
  exec "$@"
fi
exec gunicorn "$WSGI" --bind 0.0.0.0:${PORT:-8000} --workers ${GUNICORN_WORKERS:-3} --threads 4 \
     --timeout ${GUNICORN_TIMEOUT:-300} --access-logfile - --error-logfile -
