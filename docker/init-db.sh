#!/bin/bash
# Tạo 8 CSDL (database-per-service) và tài khoản riêng cho từng service khi khởi tạo PostgreSQL lần đầu.
set -e
for pair in gateway:${PW_GATEWAY:-gateway_pwd_2026} student:${PW_STUDENT:-student_pwd_2026} \
            training:${PW_TRAINING:-training_pwd_2026} exam:${PW_EXAM:-exam_pwd_2026} \
            certificate:${PW_CERT:-cert_pwd_2026} notification:${PW_NOTI:-noti_pwd_2026} \
            cms:${PW_CMS:-cms_pwd_2026} report:${PW_REPORT:-report_pwd_2026}; do
  name="humg_${pair%%:*}"; pw="${pair#*:}"
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" <<-SQL
    CREATE USER $name WITH PASSWORD '$pw';
    CREATE DATABASE $name OWNER $name ENCODING 'UTF8';
SQL
done
