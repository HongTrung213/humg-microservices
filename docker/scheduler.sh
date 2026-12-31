#!/bin/sh
# Tác vụ định kỳ: cảnh báo sớm CĐR (chỉ gửi khi cấu hình bật "Tự động gửi"), kiểm tra hạn bảo lưu.
# Chạy mỗi ngày lúc SCHEDULE_HOUR (mặc định 7h sáng, giờ Việt Nam).
cd /app/notification-service
HOUR="${SCHEDULE_HOUR:-7}"
while true; do
  now_h=$(date +%H | sed 's/^0//'); now_m=$(date +%M | sed 's/^0//')
  [ -z "$now_h" ] && now_h=0; [ -z "$now_m" ] && now_m=0
  wait_min=$(( (HOUR * 60 - now_h * 60 - now_m + 1440) % 1440 ))
  [ "$wait_min" -eq 0 ] && wait_min=1440
  echo "[scheduler] lần chạy tiếp theo sau ${wait_min} phút"
  sleep $(( wait_min * 60 ))
  echo "[scheduler] $(date) send_warnings"
  python manage.py send_warnings || true
  python manage.py check_bao_luu_expiry || true
done
