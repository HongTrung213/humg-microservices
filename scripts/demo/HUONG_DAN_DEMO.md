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
| `2294010066` | SV Vũ Hồng Giang (K67, Kế toán) | Chưa đạt CĐR Tin học – tự đăng ký kiểm tra CĐR, nộp lệ phí bằng mã QR |

## 3. Có gì trong dữ liệu

- 335 sinh viên, 6 khóa (K66–K71), 9 khoa, tên ngành đúng danh mục của Trường.
- 8 đợt thi nạp bằng chính chức năng nhập file, file giống mẫu của Trung tâm:
  TĐNN đợt I 2026-2027, kết quả học TATC 11/2026, CĐR CNTT đợt III 2025-2026 và đợt II 2026-2027 (có QĐ công nhận),
  CĐR CNTT đợt III 2026-2027 (sắp thi), CĐR Ngoại ngữ đợt IV 2025-2026 (có QĐ), đợt I 2026-2027 (đã thi, **chưa nhập kết quả**),
  đợt II 2026-2027 (sắp thi).
- 2 đợt **đang mở đăng ký kiểm tra CĐR** (giống form MS Forms Trung tâm đang dùng): CĐR CNTT đợt IV và CĐR Ngoại ngữ đợt III
  năm học 2026-2027, hạn 17:00 26/02/2027, lệ phí 250.000 đồng, tài khoản nhận lệ phí demo (BIDV, số 1234567890 –
  không phải tài khoản thật). 20 đăng ký do cán bộ nhập hộ (không có số điện thoại): 9 đã nộp, 1 chờ hoàn lệ phí, còn lại chờ nộp.
- Đăng ký lớp bồi dưỡng CĐR (cán bộ nhập hộ, **không có số điện thoại**): CĐR Tin học 27 đăng ký – hình thức trực tiếp
  đã đủ sĩ số tối thiểu 20 (trang tổng quan hiện cảnh báo), có người đã đối soát, bảo lưu học phí, đã hủy;
  CĐR Ngoại ngữ 6 đăng ký; TATCPlus 7 đăng ký (1 bảo lưu từ Đợt 3). Học phí nộp vào tài khoản Trung tâm demo
  (BIDV, số 1234567891 – không phải tài khoản thật). Sinh viên `2694010007` (Trang) có đăng ký CĐR Tin học chờ nộp, có mã QR.
- 25 chứng chỉ ngoại ngữ đã công nhận, 4 lớp bồi dưỡng, 1 đợt đăng ký nhóm TATC đang mở (3 nhóm),
  4 thông báo, 25 cảnh báo khóa 68, 4 yêu cầu hỗ trợ, 6 ý kiến tư vấn.
- CĐR Ngoại ngữ và CĐR Tin học xét riêng, nên mỗi mốc có **hai danh sách**: rà soát "xét giao đồ án / khóa luận, khóa 68"
  (ngày xét 15/01/2027, đang rà soát, chưa chốt) – một danh sách Ngoại ngữ, một Tin học; và hai danh sách
  "xét công nhận tốt nghiệp khóa 67" đã chốt gửi Phòng Đào tạo (để demo tài khoản `demo_phongdt`).
  Danh sách đã chốt thì không xoá được (giữ lịch sử): `--xoa` để lại, lần nạp sau dùng lại.
  Ai đã nạp bản cũ (danh sách gộp hai chuẩn) thì chạy `chay_demo.ps1 -LamMoi` để làm lại dữ liệu sạch.
- 5 tin tức có ảnh bìa, 3 ảnh trang chủ (ảnh trong `scripts/demo/anh/`, tự vẽ), 3 văn bản ở trang Văn bản.
- 2 **ngày nghỉ** chung: Tết Dương lịch 01/01/2027 và Tết Nguyên đán 01/02 – 14/02/2027 (ngày **dự kiến** của bản demo,
  thay bằng thông báo chính thức). Tết rơi vào lịch 3 nhóm TATC: mỗi nhóm trừ 4 buổi.
- 3 **đề xuất bảo lưu** trong đợt TATC: 1 chờ duyệt, 1 đã duyệt (sinh viên rời nhóm), 1 bị từ chối có phản hồi.
- Danh mục **Khóa học** (K62–K71) và **Học kỳ** (3 năm học gần nhất, chưa điền ngày): đây là danh mục thật, `--xoa` không xoá.

## 4. Phần "nhập trực tiếp" khi demo

File `scripts/demo/file_mau/0_NHAP_TRUC_TIEP_KQ_CDR_NN_Dot_I_2026-2027.xlsx` (tạo khi nạp dữ liệu) là kết quả CĐR Ngoại ngữ
đợt I năm học 2026-2027 chưa nạp. Khi demo:

1. Đăng nhập `2391040012` (Huy) ở một cửa sổ ẩn danh: Ngoại ngữ **Chưa đạt**, lịch thi "Đã thi · chờ kết quả".
2. Đăng nhập `demo_canbo` ở cửa sổ khác → Đợt thi → Đợt I năm học 2026-2027 – CĐR Ngoại ngữ → Nhập kết quả →
   chọn file trên → **Xem trước** → **Xác nhận import**.
3. Tải lại trang của Huy: Ngoại ngữ **Đạt** (93 điểm).
4. Danh sách "CĐR Ngoại ngữ – rà soát … khóa 68": số "Đạt" tăng ngay (danh sách Tin học không đổi).

## 4b. Demo đăng ký kiểm tra CĐR (thay form MS Forms)

Giống 2 bước của form "Đăng ký kiểm tra CĐR ngoại ngữ, CNTT": sinh viên đăng ký, rồi chuyển khoản lệ phí vào tài khoản
Nhà trường; Trung tâm đối chiếu sao kê, ai đã nộp mới có tên dự thi. File
`scripts/demo/file_mau/1_SAO_KE_LE_PHI_THI_DEMO.xlsx` (tạo khi nạp dữ liệu) là sao kê mẫu tài khoản Trường, 11 giao dịch.
Số tham chiếu đổi mỗi lần nạp lại dữ liệu, nên file mới không bị báo "đã ghi nhận".

Lệ phí và nội dung chuyển khoản theo đúng form: thi đủ 250.000 đồng (MS01 ngoại ngữ, MS02 CNTT), bảo lưu một phần
150.000 đồng (MS03, MS04), nội dung `MSSV.Hoten.SĐT.MS0x` (họ tên không dấu). Cú pháp sửa được ở **Tài khoản nhận lệ
phí** nếu form đổi.

1. Cửa sổ ẩn danh, đăng nhập `2294010066` (Giang) → **Đăng ký** → **Thi chuẩn đầu ra**: đợt CNTT IV đang mở
   (hạn, lệ phí 250.000 đồng, bảo lưu một phần 150.000 đồng, hướng dẫn); đợt Ngoại ngữ báo **Bạn đã đạt**.
2. Bấm **Bảo lưu một phần, thi phần còn lại**: hiện ô chọn đợt (như Câu 5 của form) và phần được bảo lưu (Câu 6),
   dòng "Lệ phí phải nộp" đổi thành **150.000 đồng · mã MS04**. Bấm lại **Thi đủ các phần** (250.000 đồng · MS02).
3. Nhập số điện thoại (bắt buộc; khi demo dùng số văn phòng Trung tâm) → **Đăng ký dự thi** → mã QR điền sẵn
   tài khoản, **250.000 đồng**, nội dung `2294010066.Vu Hong Giang.<SĐT>.MS02`; trạng thái **Chờ nộp lệ phí**.
4. `demo_canbo` → Đợt thi → **Đăng ký dự thi CĐR** → chọn đợt CNTT IV: thấy đăng ký của Giang, cột Lệ phí ghi
   "Phải nộp 250.000 đồng · MS02". Bấm **Sửa hình thức** (khi sinh viên chọn nhầm) → Bảo lưu → Lưu: tải lại trang của
   Giang, mã QR thành 150.000 đồng, nội dung đuôi MS04. Sửa lại **Thi đủ các phần** trước khi đối chiếu.
5. **Tải sao kê để đối chiếu** → chọn file sao kê mẫu → **Xem trước**: 7 khớp (3 quét QR – có 1 bảo lưu 150.000 đồng
   MS04; 1 chuyển tay cách bằng dấu cách như ví dụ trên form; 1 bảo lưu ngoại ngữ MS03; 1 nội dung kiểu cũ có mã DT;
   của Giang – khớp theo MSSV và MS02), 1 chuyển thiếu (đăng ký thi đủ mà chuyển 150.000 đồng), 1 đăng ký đã nộp
   trước đó, 2 giao dịch không liên quan (học phí, thu khác: chỉ đếm, không lưu) → **Xác nhận**.
6. Tải lại trang của Giang: **Đã nộp lệ phí**. Cán bộ **Xuất Excel → Danh sách dự thi (đã nộp lệ phí)**: có cột Hình
   thức, Phần dự thi (bảo lưu chỉ thi phần còn lại) để xếp phòng. Trang tổng quan: thẻ **Việc cần làm** cập nhật ngay.

Một sinh viên có cả đăng ký CNTT và ngoại ngữ cùng chờ nộp: phần mềm phân biệt bằng mã MS0x, mất mã (app ngân hàng cắt
nội dung) thì phân biệt bằng số tiền; vẫn không rõ thì để cán bộ xem. Chưa có (chờ chốt): Câu 8 của form (hoãn / vắng
đợt trước – có chuyển lệ phí sang đợt này không) đang ghi ở ô Ghi chú; lọc đối tượng theo khóa / hệ / khoa. Sao kê chỉ
dùng được một lần: muốn chạy lại thì nạp lại dữ liệu demo.

## 4c. Demo ngày nghỉ, giờ học, đề xuất của sinh viên, file điểm danh (port bản V18 phần mềm TATC)

1. `demo_canbo` → Đào tạo → **Ngày nghỉ**: thấy Tết Nguyên đán "12 buổi · 3 nhóm". Bấm **Thêm ngày nghỉ**, chọn từ gợi ý
   (vd Giỗ Tổ Hùng Vương), chọn ngày, bấm **2 ngày** – ô "Đến hết ngày" tự điền.
2. Mở đợt TATC → tab **Theo nhóm**: mỗi nhóm hiện "24 buổi học thực tế · trừ 4 buổi nghỉ". Tab **Theo tuần** → bấm tới
   tuần 08/02/2027: các ngày ghi **Nghỉ – Tết Nguyên đán**, "1 buổi không học"; lịch gốc của nhóm không đổi.
3. **Sửa nhóm và lịch**: chọn giờ bắt đầu – kết thúc (lưu dạng 17h30 – 20h30), **Thời gian học chung** để đặt cùng ngày
   cho mọi buổi; dòng tóm tắt báo tổng buổi, buổi nghỉ, buổi học thực tế. Giờ kết thúc trước giờ bắt đầu thì không lưu.
4. Đăng nhập `2591060021` (Khải) → Chọn nhóm học → **Gửi đề xuất** → Bảo lưu sang đợt sau, ghi lý do. Nhóm giữ nguyên
   khi chờ; Khải có thể **Rút đề xuất**.
5. `demo_canbo` → nút **Đề xuất** (có số đang chờ): **Từ chối** phải ghi phản hồi; **Duyệt** trả lại chỗ ở nhóm cũ.
   Bộ lọc **Đang bảo lưu**, nút **Hủy bảo lưu**. Tab Danh sách sinh viên có lọc "Bảo lưu đợt sau", "Đề xuất chờ duyệt".
6. **Xuất Excel cả đợt** (mẫu DS điểm danh): sheet Tổng hợp, Chưa đăng ký (sinh viên bảo lưu xếp cuối, kèm lý do), mỗi
   nhóm một sheet 15 buổi, có SĐT, ô GV, tên xếp theo bảng chữ cái tiếng Việt. Mẫu cũ DanhsachTATC ở mũi tên cạnh nút.
7. Form **Sửa sinh viên** gọn (bỏ Phái, Mã lớp, HL, Ghi chú; dữ liệu cũ vẫn giữ). Sinh viên → **Các lớp đang mở**: lớp
   bồi dưỡng CĐR đang nhận đăng ký, nhóm học của đợt đang mở (lịch, phòng, số buổi thực tế, số chỗ còn), ngày nghỉ sắp tới.
8. Đào tạo → **Khóa học**, **Học kỳ**: thêm / sửa danh mục. Form tạo đợt có ô **Chọn học kỳ từ danh mục** (chọn sẵn học kỳ hiện tại).

Đổi hình thức học (trực tiếp ↔ trực tuyến) chỉ có ở đợt phân hình thức (TKB có cột Hình thức học, hoặc đợt phân lớp
bồi dưỡng CĐR); đợt TATC của bản demo là đợt cũ nên sinh viên chỉ có lựa chọn bảo lưu.

## 4c. Bảo lưu: lọc, đối chiếu điểm đợt cũ, điểm tối thiểu

**Thi bảo lưu một phần** (form Đăng ký thi CĐR). Sinh viên đăng ký vào đợt thi đang mở và khai đợt cũ + phần được bảo lưu.
Phần mềm tự đối chiếu với điểm từng phần đã nhập (Trắc nghiệm / Thực hành; Nghe + Đọc + Viết / Nói).

1. `demo_canbo` → **Đăng ký dự thi CĐR** → đợt CNTT IV → ô lọc **Bảo lưu một phần** (hoặc bấm "… cần kiểm tra điểm đợt cũ").
   Ba ca demo: **Hợp lệ** (Trắc nghiệm 23, tối thiểu 20), **Phần bảo lưu dưới điểm tối thiểu** (Thực hành 14),
   **Chưa có điểm đợt đó** (khai Đợt I năm học 2026-2027 – đợt chưa có trong phần mềm, cán bộ kiểm tra hồ sơ lưu).
2. **Cấu hình đợt** → "Điểm tối thiểu để bảo lưu Phần 1 / Phần 2" (demo đặt 20/20 – **số thật do Trung tâm quyết định**).
   Bỏ trống thì danh sách chỉ hiện điểm phần bảo lưu để cán bộ xem.
3. Đợt NN III: ca bảo lưu khai Đợt I năm học 2026-2027 báo "chưa nhập điểm". Nhập file `0_NHAP_TRUC_TIEP_KQ_CDR_NN_Dot_I_2026-2027.xlsx`
   vào đợt NN I rồi mở lại: kết quả đối chiếu tự cập nhật.
4. File **Xuất danh sách** (đối soát) có thêm cột Phần bảo lưu, Đợt bảo lưu, Đối chiếu bảo lưu; file dự thi có cột Đối chiếu bảo lưu.
5. Sinh viên `2294010066` (đã thi CNTT đợt II, chưa đạt): chọn **Bảo lưu một phần** → form hiện "Kết quả của bạn trong
   24 tháng: Trắc nghiệm 28 · Thực hành 14" để chọn đúng đợt, đúng phần. Sinh viên không thấy kết quả đối chiếu.

**Bảo lưu học phí lớp** (TATCPlus, lớp bồi dưỡng): trang **Đăng ký lớp bồi dưỡng** → ô lọc **Bảo lưu từ đợt trước**;
dòng tóm tắt báo số đăng ký chờ Trung tâm xác nhận. Danh sách đã nộp ở Đợt 3, 4 năm 2026 nằm ngoài phần mềm (MS Forms cũ)
nên cán bộ đối chiếu rồi bấm **Đánh dấu Đã đối soát**.

## 4d. Câu hỏi của đợt trên form đăng ký (thay câu hỏi riêng của MS Forms / Google Forms)

Mỗi form đăng ký (thi CĐR, lớp bồi dưỡng / TATCPlus, chứng nhận) có mục cố định (lấy hồ sơ, SĐT, hình thức, bảo lưu…)
và **câu hỏi của đợt** do cán bộ tự sửa: nút **Câu hỏi của đợt** (trang Đăng ký thi) hoặc **Câu hỏi form** (trang lớp
bồi dưỡng, chứng nhận). Dữ liệu demo đã nạp sẵn mẫu theo form cũ.

1. `demo_canbo` → Đợt thi → **Đăng ký dự thi CĐR** → chọn đợt CNTT IV → **Câu hỏi của đợt**: đã có câu "xin hoãn / vắng
   thi Đợt III" (tên đợt trước tự điền). Bấm **Thêm câu hỏi**, gõ thử "Họ và tên" → phần mềm nhắc thông tin đã có trong
   hồ sơ. Đổi thành "Lý do vắng thi đợt trước", kiểu **Đoạn văn**, **Bắt buộc**, **Hiện câu này khi** Câu 1 chọn
   "Vắng thi (bỏ thi)" → **Lưu câu hỏi**.
2. Cửa sổ ẩn danh, `2294010066` → **Đăng ký thi CĐR**: câu lý do chỉ hiện khi chọn "Vắng thi". Đăng ký xong, thẻ đăng ký có
   mục **Câu trả lời trên form**.
3. Quay lại cán bộ: dòng của sinh viên có **Câu trả lời trên form**; file Excel xuất có thêm cột cho từng câu hỏi.
4. Đợt sau: **Chép từ đợt khác** rồi sửa tên đợt, hoặc **Dùng mẫu form cũ**. Câu trả lời cũ giữ nguyên dù câu hỏi đã sửa.
5. Tương tự: TATCPlus (câu nhóm Zalo – dán link nhóm của đợt vào gợi ý), lớp ôn CĐR (kênh biết thông tin, email thường
   dùng), chứng nhận (cách nhận; "Họ tên người nhận hộ" chỉ hỏi khi nhờ nhận hộ).

## 5. Demo đăng ký lớp bồi dưỡng CĐR, TATCPlus (mã QR học phí, đối soát sao kê, phân lớp, bảo lưu)

Học phí lớp nộp vào **tài khoản Trung tâm** (khác lệ phí thi nộp tài khoản Trường). Dữ liệu demo dùng tài khoản giả
BIDV 1234567891. Ba loại lớp theo 2 form Trung tâm đang dùng:

| Loại lớp | Học phí | Cú pháp nội dung chuyển khoản (theo form) |
|---|---|---|
| CĐR Tin học (CNTTplus01) | 868.200 đồng | `MSSV.Ho Ten.SĐT.CNTTplus01` |
| CĐR Ngoại ngữ (cdrTA02) | 1.740.200 đồng | `MSSV.Ho Ten.SĐT.cdrTA02` |
| TATCPlus | 1.635.300 đồng | `MSSV HoTen SĐT TATCPlus K71` – bảo lưu từ Đợt 3 / Đợt 4 năm 2026 thì không nộp |

Sửa học phí, cú pháp, các đợt bảo lưu ở **Cấu hình**; số tài khoản ở **Tài khoản nhận học phí**.

**Mã QR và đối soát sao kê**

1. Đăng nhập `2694010007` (Lê Thu Trang) → **Đăng ký lớp bồi dưỡng**: đăng ký CĐR Tin học đã có **mã QR** 868.200 đồng,
   nội dung `2694010007.Le Thu Trang.CNTTplus01` (cán bộ nhập hộ nên không có SĐT). Quét thử bằng app ngân hàng: số tiền,
   nội dung điền sẵn (không bấm chuyển).
2. Đăng nhập `demo_canbo` → Đào tạo → **Đăng ký lớp bồi dưỡng** → tab **Lớp TATCPlus**: 7 đăng ký, 1 bạn
   **Bảo lưu từ Đợt 3** (không phải nộp).
3. **Tải sao kê để đối chiếu** → chọn `scripts/demo/file_mau/2_SAO_KE_HOC_PHI_DEMO.xlsx` (tạo khi nạp dữ liệu,
   11 giao dịch). Bảng xem trước: **5 khớp**, **1 chuyển thiếu** (1.000.000 / 1.635.300), **1 đã nộp trước đó**
   (chuyển lần hai – cần hoàn), **4 không khớp** (lệ phí HSK, ƯDCNTT, cấp lại chứng chỉ… không phải học phí lớp).
4. **Xác nhận** → 5 đăng ký thành **Đã đối soát**. Tải lại cùng file → cả 7 giao dịch báo **đã ghi nhận**, không cộng hai lần.
5. Dòng chuyển thiếu: liên hệ sinh viên nộp bù rồi bấm **Đánh dấu Đã đối soát** trên bảng (đối soát thủ công).

File sao kê thật: tải từ ngân hàng / Phòng TC-KT gửi định kỳ (.xlsx, .xls, .csv). Phần mềm tự tìm cột Nội dung,
Số tiền, Mã giao dịch, Ngày theo dòng tiêu đề.

**Phân lớp**

1. Trang tổng quan của `demo_canbo` báo **Đủ sĩ số mở lớp bồi dưỡng: CĐR Tin học – trực tiếp**.
2. **Tạo đợt phân lớp** → phần mềm tạo đợt Nháp, chia nhóm dự phòng theo hình thức (trực tiếp / trực tuyến).
3. Ở từng nhóm bấm **Sửa nhóm và lịch** → **Thêm buổi** (thứ, tiết, khung giờ, phòng, ngày) → Trạng thái **Hoạt động** → Lưu.
   Rồi bấm **Mở đăng ký**.
4. Sinh viên đã đối soát đăng nhập → **Đăng ký lớp bồi dưỡng** → **Xem lịch, chọn nhóm học** → chọn nhóm.
   (Chỉ thấy nhóm cùng hình thức; nhóm đầy không chọn được.)
5. Quay lại `demo_canbo` → **Đóng đăng ký** → tab **Danh sách sinh viên**, lọc **Chưa có nhóm** → **Xếp** vài người.
6. **Kết thúc phân lớp**: người có nhóm thành **Đã xếp lớp**; người chưa có nhóm thành **Bảo lưu học phí** và trở lại
   danh sách chờ (lần phân lớp sau vào thẳng, không phải nộp lại tiền).

Vẫn đối soát bằng file Excel được: **Đối soát thủ công** → tải danh sách, ghi `x` cột **Đã đối soát**, tải lên.

Các file Excel khác trong `file_mau/` (tên bắt đầu `da_nap_`) là file đã nạp, để xem mẫu.
`file_mau/` không đưa lên git.
