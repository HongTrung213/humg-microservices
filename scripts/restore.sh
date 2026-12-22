#!/bin/bash
# Khôi phục từ một bản sao lưu:  ./scripts/restore.sh backups/20261130_013000 [--local]
# CẢNH BÁO: ghi đè dữ liệu hiện tại của 8 CSDL.
set -euo pipefail
cd "$(dirname "$0")/.."
DIR="${1:?Cần đường dẫn thư mục sao lưu}"
( cd "$DIR" && sha256sum -c SHA256SUMS )
read -r -p "Ghi đè toàn bộ dữ liệu bằng bản $DIR? Gõ YES để tiếp tục: " ok
[ "$ok" = "YES" ] || { echo "Đã hủy"; exit 1; }
for f in "$DIR"/humg_*.dump; do
  db=$(basename "$f" .dump)
  echo "pg_restore $db"
  if [ "${2:-}" = "--local" ]; then
    pg_restore --clean --if-exists --no-owner -d "$db" "$f"
  else
    docker compose exec -T db pg_restore -U "${POSTGRES_USER:-postgres}" --clean --if-exists --no-owner --role="$db" -d "$db" < "$f"
  fi
done
if [ -f "$DIR/media.tar.gz" ]; then
  if [ "${2:-}" = "--local" ]; then tar -xzf "$DIR/media.tar.gz" -C .
  else docker compose exec -T api-gateway tar -xzf - -C /app < "$DIR/media.tar.gz"; fi
fi
echo "Khôi phục xong. Khởi động lại: docker compose restart"
