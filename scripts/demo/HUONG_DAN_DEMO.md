# Bộ dữ liệu demo – Phần mềm quản lý chuẩn đầu ra tin học, ngoại ngữ

Toàn bộ là **dữ liệu giả** (không có thông tin sinh viên thật, không có số điện thoại).
Nhận diện: MSSV có chữ số thứ 3 là **9** (MSSV thật là 2), mã đợt / mã lớp / số hiệu chứng chỉ bắt đầu bằng `DEMO`.

## 1. Chạy demo trên Windows (cách nhanh, khuyên dùng)

Demo chạy bằng **CSDL riêng** (SQLite trong thư mục `demo_db`), **không đụng CSDL PostgreSQL thật**.
Dữ liệu và màn hình giống bộ ảnh trong báo cáo.

1. Lấy code mới:
   ```powershell
   cd D:\CODE\humg-microservices
   git fetch origin
   git checkout feat/hoan-thien-chuc-nang
   git pull origin feat/hoan-thien-chuc-nang
   ```
2. Tắt các dịch vụ đang chạy (cổng 8000–8007 phải trống). Nếu dùng môi trường ảo (venv) thì kích hoạt trước.
3. Chạy:
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\demo\chay_demo.ps1
   ```
   Script tự tạo CSDL demo, mở 8 cửa sổ dịch vụ (đừng đóng), nạp dữ liệu và mở http://localhost:8000.
   Lần đầu mất khoảng 2–3 phút, các lần sau nhanh hơn.
4. Tắt demo: `powershell -ExecutionPolicy Bypass -File scripts\demo\chay_demo.ps1 -Dung`
5. Demo lại từ đầu (đưa về đúng như ảnh, kể cả sau khi đã nhập kết quả trực tiếp):
   `powershell -ExecutionPolicy Bypass -File scripts\demo\chay_demo.ps1 -LamMoi`

Python khác `python` trong PATH: thêm `-Python "D:\duong\dan\python.exe"`. Script tự dùng `venv\` hoặc `.venv\`
ở thư mục gốc nếu có.

## 1b. Nạp vào CSDL đang dùng (không khuyên dùng khi demo)

Nạp thẳng vào CSDL đang chạy thì số liệu sẽ cộng thêm dữ liệu sẵn có, màn hình không giống ảnh.

1. Chạy đủ 8 dịch vụ như mọi khi. Lần đầu, ở `student-service`: `python manage.py seed_khoa_nganh_humg`.
2. Ở `api-gateway`: `python manage.py du_lieu_demo`, rồi tắt và chạy lại api-gateway.
3. Xoá: `python manage.py du_lieu_demo --xoa` (dữ liệu thật không bị đụng tới).

## 2. Tài khoản demo (mật khẩu chung `Cfi#Humg2026`)

| Tài khoản | Vai trò | Dùng để demo |
|---|---|---|
| `demo_quantri` | Quản trị hệ thống | Mọi chức năng, kể cả mở khóa danh sách đã chốt |
| `demo_canbo` | Cán bộ Trung tâm | Đợt thi, nhập kết quả, rà soát, cảnh báo, báo cáo |
| `demo_phongdt` | Phòng Đào tạo | Nhận danh sách CĐR đã chốt |
| `demo_ctsv` | Phòng CTCT-SV | Xem tình trạng CĐR |
| `demo_khoa` | Cán bộ khoa CNTT | Chỉ thấy sinh viên khoa mình |
| `demo_cvht` | Cố vấn học tập lớp DCCNTT68A | Chỉ thấy lớp mình |
| `2391050001` | SV Nguyễn Minh Anh (K68, CNTT) | Đã đạt cả 2 chuẩn |
| `2391040012` | SV Trần Đức Huy (K68, Mỏ) | Ngoại ngữ 78 điểm – chưa đạt, đang chờ kết quả đợt I |
| `2694010007` | SV Lê Thu Trang (K71, Kế toán) | TĐNN 38 → học TATC đạt → đủ điều kiện học TA chính khóa |
| `2591060021` | SV Phạm Quang Khải (K70, Điện) | Đang mở đăng ký nhóm học TATC |

## 3. Có gì trong dữ liệu

- 335 sinh viên, 6 khóa (K66–K71), 9 khoa, tên ngành đúng danh mục của Trường.
- 8 đợt thi nạp bằng chính chức năng nhập file, file giống mẫu của Trung tâm:
  TĐNN đợt I 2026-2027, kết quả học TATC 11/2026, CĐR CNTT đợt III 2025-2026 và đợt II 2026-2027 (có QĐ công nhận),
  CĐR CNTT đợt III 2026-2027 (sắp thi), CĐR Ngoại ngữ đợt IV 2025-2026 (có QĐ), đợt I 2026-2027 (đã thi, **chưa nhập kết quả**),
  đợt II 2026-2027 (sắp thi).
- 25 chứng chỉ ngoại ngữ đã công nhận, 4 lớp bồi dưỡng, 1 đợt đăng ký nhóm TATC đang mở (3 nhóm),
  4 thông báo, 25 cảnh báo khóa 68, 4 yêu cầu hỗ trợ, 6 ý kiến tư vấn.
- CĐR Ngoại ngữ và CĐR Tin học xét riêng, nên mỗi mốc có **hai danh sách**: rà soát "xét giao đồ án / khóa luận, khóa 68"
  (ngày xét 15/01/2027, đang rà soát, chưa chốt) – một danh sách Ngoại ngữ, một Tin học; và hai danh sách
  "xét công nhận tốt nghiệp khóa 67" đã chốt gửi Phòng Đào tạo (để demo tài khoản `demo_phongdt`).
  Danh sách đã chốt thì không xoá được (giữ lịch sử): `--xoa` để lại, lần nạp sau dùng lại.
  Ai đã nạp bản cũ (danh sách gộp hai chuẩn) thì chạy `chay_demo.ps1 -LamMoi` để làm lại dữ liệu sạch.
- 5 tin tức có ảnh bìa, 3 ảnh trang chủ (ảnh trong `scripts/demo/anh/`, tự vẽ), 3 văn bản ở trang Văn bản.

## 4. Phần "nhập trực tiếp" khi demo

File `scripts/demo/file_mau/0_NHAP_TRUC_TIEP_KQ_CDR_NN_Dot_I_2026-2027.xlsx` (tạo khi nạp dữ liệu) là kết quả CĐR Ngoại ngữ
đợt I năm học 2026-2027 chưa nạp. Khi demo:

1. Đăng nhập `2391040012` (Huy) ở một cửa sổ ẩn danh: Ngoại ngữ **Chưa đạt**, lịch thi "Đã thi · chờ kết quả".
2. Đăng nhập `demo_canbo` ở cửa sổ khác → Đợt thi → Đợt I năm học 2026-2027 – CĐR Ngoại ngữ → Nhập kết quả →
   chọn file trên → **Xem trước** → **Xác nhận import**.
3. Tải lại trang của Huy: Ngoại ngữ **Đạt** (93 điểm).
4. Danh sách "CĐR Ngoại ngữ – rà soát … khóa 68": số "Đạt" tăng ngay (danh sách Tin học không đổi).

Các file Excel khác trong `file_mau/` (tên bắt đầu `da_nap_`) là file đã nạp, để xem mẫu.
`file_mau/` không đưa lên git.
