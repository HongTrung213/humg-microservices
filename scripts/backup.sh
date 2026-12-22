#!/bin/bash
# Sao lưu 8 CSDL + thư mục media. Giữ lại BACKUP_KEEP bản gần nhất (mặc định 14).
#   Docker :  ./scripts/backup.sh               (chạy pg_dump trong container db)
#   Máy chủ:  PGHOST=localhost PGUSER=postgres PGPASSWORD=... ./scripts/backup.sh --local
# Đặt lịch: crontab -e  ->  30 1 * * * cd /opt/humg-microservices && ./scripts/backup.sh >> backups/backup.log 2>&1
set -euo pipefail
cd "$(dirname "$0")/.."
DBS="humg_gateway humg_student humg_training humg_exam humg_certificate humg_notification humg_cms humg_report"
STAMP=$(date +%Y%m%d_%H%M%S)
DIR="backups/$STAMP"
KEEP="${BACKUP_KEEP:-14}"
mkdir -p "$DIR"
for db in $DBS; do
  echo "pg_dump $db"
  if [ "${1:-}" = "--local" ]; then
    pg_dump -Fc -d "$db" -f "$DIR/$db.dump"
  else
    docker compose exec -T db pg_dump -U "${POSTGRES_USER:-postgres}" -Fc "$db" > "$DIR/$db.dump"
  fi
done
if [ "${1:-}" = "--local" ]; then
  tar -czf "$DIR/media.tar.gz" -C . _media 2>/dev/null || true
else
  docker compose exec -T api-gateway tar -czf - -C /app _media > "$DIR/media.tar.gz" || true
fi
( cd "$DIR" && sha256sum * > SHA256SUMS )
echo "Đã sao lưu vào $DIR"
ls -1d backups/2* 2>/dev/null | sort | head -n -"$KEEP" | xargs -r rm -rf
