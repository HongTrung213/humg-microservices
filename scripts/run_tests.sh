#!/bin/bash
# Chạy toàn bộ kiểm thử đơn vị / API của 8 service (SQLite trong bộ nhớ – không cần PostgreSQL).
set -u
cd "$(dirname "$0")/.."
export DJANGO_TEST_SQLITE=1 SECRET_KEY=${SECRET_KEY:-test} MEDIA_ROOT=${MEDIA_ROOT:-/tmp/humg_test_media}
loi=0
# Module dùng chung được chép vào từng service: các bản phải giống hệt nhau
for f in training-service/dangky/cau_hoi.py certificate-service/certificates/cau_hoi.py; do
  cmp -s exam-service/exams/cau_hoi.py "$f" || { echo "LỖI: $f khác exam-service/exams/cau_hoi.py"; loi=1; }
done
for pair in api-gateway:users student-service:students training-service:training,dangky exam-service:exams certificate-service:certificates notification-service:notifications cms-service:cms report-service:reports; do
  s=${pair%%:*}; app=${pair#*:}
  echo "===== $s"
  (cd "$s" && ${PYTHON:-python} manage.py test ${app//,/ } --noinput -v 1) || loi=1
done
[ $loi -eq 0 ] && echo "TẤT CẢ KIỂM THỬ ĐẠT" || { echo "CÓ KIỂM THỬ LỖI"; exit 1; }
