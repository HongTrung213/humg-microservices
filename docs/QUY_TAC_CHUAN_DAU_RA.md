# Quy tắc rà soát chuẩn đầu ra đang cài đặt

Nguồn duy nhất: `student-service/students/cdr_engine.py` – dùng chung cho trang SV, trang quản trị,
báo cáo, xuất Excel, cảnh báo. Căn cứ QĐ 1164/QĐ-MĐC (02/12/2021), QĐ 2323/QĐ-MĐC (09/10/2025) và
QĐ 1763/QĐ-MĐC (2026, thu hồi QĐ 1761 và sửa đổi Điều 5, Điều 8, Phụ lục 1a, Phụ lục 2).

## Bậc ngoại ngữ yêu cầu (trang *Tiêu chí CĐR*, sửa được)
Mỗi SV nhận tiêu chí khớp nhất: **ngành** > **loại ngành** > **chương trình**, có thể giới hạn theo khoảng khóa.

| Đối tượng | Yêu cầu | Căn cứ |
|---|---|---|
| Đại trà | Bậc 3 | QĐ 2323 (sửa Đ2.1) |
| Chất lượng cao | Bậc 4 | QĐ 2323 (Đ2, khoản 3) |
| Tiên tiến | Bậc 4; IELTS 5.5 / TOEIC L&R 660 / TOEFL ITP 550 / iBT 65 so theo **điểm chứng chỉ** (`nguong_chung_chi`); chứng chỉ khác nhận nếu bậc quy đổi ≥ 4; kỳ kiểm tra của Trung tâm chỉ tính khi Xếp loại ghi bậc ≥ 4 (đang hỏi bên nghiệp vụ – câu A2) | QĐ 2323 (Đ2, khoản 3) |
| Ngôn ngữ Anh / Ngôn ngữ Trung Quốc | Bậc 5 **ngoại ngữ của ngành** (`ngon_ngu_yeu_cau` = Anh / Trung) | QĐ 2323 (bổ sung Đ2.4) |
| CNTT (mọi ngành) | Chuẩn kỹ năng CNTT cơ bản (TT 03/2014) | QĐ 2323 (sửa CNTT Đ2.1) |

Ngành thông thường: chứng chỉ tiếng Nhật, Hàn, Trung… đạt bậc cũng được công nhận (QĐ 1164 Đ5.2, Phụ lục 2, 3).

**Mốc phải đạt** (`moc_cdr`): từ K69 – trước khi nhận Đồ án/Khóa luận; K68 trở về trước – trước khi công nhận
tốt nghiệp (QĐ 2323 Điều 2; QĐ 1164 Đ2.2). Hiển thị ở màn *Xét điều kiện CĐR* và file xuất.

## Đạt ngoại ngữ / CNTT khi có một trong
- **Kỳ kiểm tra CĐR của Trung tâm**: điểm tổng ≥ điểm đạt. Điểm đạt do **Hội đồng kiểm tra quyết định mỗi kỳ**
  (QĐ 1164 Đ6.5, QĐ 2323 Đ6.5) – nhập ở ô *Điểm đạt* của đợt; bỏ trống dùng mặc định NN 90, CNTT 50.
  Kỳ kiểm tra NN được công nhận **bậc 3**, trừ khi cột Xếp loại ghi "Bậc 4/5…". Chỉ tính cho ngành yêu cầu tiếng Anh.
  Đợt **thi thử** và thi **TĐNN đầu vào** không tính. Vắng thi không tính lượt.
- **Chứng chỉ** đã được Trung tâm **xác thực** và công nhận (xem dưới), đúng ngôn ngữ, bậc / điểm ≥ yêu cầu.
- **Miễn** (miễn NN / CNTT / cả hai, ghi lý do + số QĐ trên hồ sơ SV). Lý do theo quy định: bằng ĐH/CĐ Ngôn ngữ Anh,
  SV nước ngoài (QĐ 1164 Đ5.2); VB2 VLVH đã tốt nghiệp VB1 (QĐ 2323 Đ5.2b); bằng TC/CĐ/ĐH ngành CNTT (QĐ 1164 CNTT Đ4.1);
  trường hợp khác do Hiệu trưởng quyết định.

## Chứng chỉ
- **Danh mục**: Phụ lục 2 QĐ 1763 (migration `certificates/0006_dong_bo_qd1763`). Mỗi mức có: nhóm, ngôn ngữ, bậc,
  ngưỡng điểm, *công nhận từ ngày*, *áp dụng từ / đến khóa*, *vô thời hạn*, căn cứ.
  - LANGUAGECERT, Oxford Test of English: cấp từ 29/05/2026. VEPT: từ 15/01/2026, tối đa bậc 3.
  - TOEIC 4 kỹ năng bắt buộc từ K69; TOEIC Nghe–Đọc chỉ cho khóa ≤ K68 (QĐ 2323 Điều 2).
  - Bằng cử nhân ngoại ngữ = bậc 5, không thời hạn (Đ5.1).
  - CNTT: MOS (3/5), IC3, ICDL, FE, IT Passport, UDCNTT cơ bản do Trường cấp, bằng ngành CNTT (QĐ 1164 CNTT Đ4.1).
- **Không công nhận**: thi tại nhà – Home Edition (QĐ 2323 Đ5.4a); chứng chỉ cấp trước ngày được công nhận;
  khóa SV ngoài phạm vi áp dụng; mục danh mục đã ngừng.
- **Xác thực bắt buộc trước khi công nhận** (QĐ 1763 Đ8.1 NN, Đ7.1 CNTT). API từ chối `trang_thai=DAT` nếu thiếu
  `hinh_thuc_xac_thuc`: `TRA_CUU` (CSDL tổ chức cấp) · `MA_QR` (mã xác thực / QR / chữ ký số) · `CSDL_NN`
  (CSDL cơ quan nhà nước) · `VAN_BAN` (văn bản xác nhận của tổ chức cấp). Lưu mã tra cứu, người và ngày xác thực.
- **Quy trình**: SV nộp tại *Nộp chứng chỉ* (bắt buộc ảnh / bản scan) → *Duyệt chứng chỉ* (cảnh báo tự động:
  Home Edition, trước ngày công nhận, ngoài khóa, quá 60 tháng) → Công nhận (chọn hình thức xác thực) hoặc
  Từ chối (bắt buộc lý do, SV xem được). Cán bộ có thể nhập hộ chứng chỉ bản giấy ở hồ sơ SV.

## Thời hạn hiệu lực
- Kết quả kỳ kiểm tra: 60 tháng từ **ngày QĐ công nhận kết quả** của đợt (QĐ 2323 sửa Đ6.6 / CNTT Đ5.6);
  chưa nhập thì tạm tính từ ngày kết thúc đợt.
- Chứng chỉ có ghi hạn: theo hạn ghi trên chứng chỉ; không ghi hạn: 60 tháng từ ngày cấp (QĐ 2323 Đ5.2a);
  văn bằng: không thời hạn.
- Quá hạn → trạng thái "Đạt nhưng đã hết hạn" (không tính đạt).

## Chưa cài đặt (chờ xác nhận nghiệp vụ)
- Bảo lưu phần thi đạt (NN ≤ 24 tháng, CNTT ≤ 12 tháng, không bị điểm liệt).
- Điểm liệt từng phần bài thi CNTT (Hội đồng quyết định – QĐ 1164 CNTT Đ5.5).
- Miễn học và chuyển điểm học phần (Phụ lục 1a, 1b, phụ lục tin học – QĐ 1763 mục I.1, II.1).
- Số / ngày QĐ Hiệu trưởng công nhận chứng chỉ (QĐ 1763 Đ8.1c).
- Ngày dừng 31/12/2027 cho chứng chỉ theo TT 23/2021, TT 18/2021 (QĐ 1763 Đ8.2b).
- Quy định cho khóa tuyển sinh 2026 trở đi (TT 56/2026, Khung năng lực số TT 02/2025) – hiện áp dụng như K69–K70.

## Nhóm sinh viên
Đã đạt (cả hai) · Đã thi, chưa đạt (có lượt trượt hoặc hết hạn) · Chưa thi.

## Nguy cơ chậm tiến độ (trang *Cảnh báo sớm → Tiêu chí*, sửa được)
| Mức | Điều kiện mặc định |
|---|---|
| Cao | Năm cuối (theo thời gian đào tạo của ngành, mặc định 4 năm) chưa đạt; kết quả đã hết hạn |
| Trung bình | Trượt ≥ 2 lần một môn; kết quả sắp hết hạn trong ≤ 6 tháng |
| Thấp | Từ năm thứ 3 chưa thi môn nào |

Năm học bắt đầu tháng 8. Cảnh báo không gửi lại cho cùng SV trong 7 ngày (sửa được).
