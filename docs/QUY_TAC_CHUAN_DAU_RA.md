# Quy tắc rà soát chuẩn đầu ra đang cài đặt

Nguồn duy nhất: `student-service/students/cdr_engine.py` – dùng chung cho trang SV, trang quản trị,
báo cáo, xuất Excel, cảnh báo. Căn cứ QĐ 1164/QĐ-MĐC và QĐ 2323/QĐ-MĐC (09/10/2025).

## Bậc ngoại ngữ yêu cầu (trang *Tiêu chí CĐR*, sửa được)
Mỗi SV nhận tiêu chí khớp nhất: **ngành** > **loại ngành** > **chương trình**, có thể giới hạn theo khoảng khóa.
Mặc định: Đại trà bậc 3 · CLC bậc 4 · Tiên tiến bậc 4 (IELTS 5.5 / TOEIC 660 / ITP 550 / iBT 65) ·
Ngôn ngữ Anh, Ngôn ngữ Trung bậc 5. Mỗi tiêu chí còn có: có yêu cầu CNTT hay không, thời hạn hiệu lực (tháng).

## Đạt ngoại ngữ / CNTT khi có một trong
- **Kỳ kiểm tra CĐR của Trung tâm**: đạt điểm (NN ≥ 90, CNTT ≥ 50). Kỳ kiểm tra NN được công nhận **bậc 3**,
  trừ khi cột Xếp loại ghi "Bậc 4/5…". Đợt **thi thử** và thi **TĐNN đầu vào** không tính. Vắng thi không tính lượt.
- **Chứng chỉ** đã được Trung tâm duyệt, bậc ≥ bậc yêu cầu (danh mục quy đổi Phụ lục 2).
  Không công nhận hình thức thi tại nhà (Home Edition).
- **Miễn** theo quyết định (miễn NN / CNTT / cả hai, ghi lý do + số QĐ trên hồ sơ SV).

## Thời hạn hiệu lực
- Kết quả kỳ kiểm tra: 60 tháng từ **ngày QĐ công nhận kết quả** của đợt (chưa nhập thì tính từ ngày kết thúc đợt).
- Chứng chỉ có ghi hạn: theo hạn ghi trên chứng chỉ; không ghi hạn: 60 tháng từ ngày cấp.
- Quá hạn → trạng thái "Đạt nhưng đã hết hạn" (không tính đạt).

## Nhóm sinh viên
Đã đạt (cả hai) · Đã thi, chưa đạt (có lượt trượt hoặc hết hạn) · Chưa thi.

## Nguy cơ chậm tiến độ (trang *Cảnh báo sớm → Tiêu chí*, sửa được)
| Mức | Điều kiện mặc định |
|---|---|
| Cao | Năm cuối (theo thời gian đào tạo của ngành, mặc định 4 năm) chưa đạt; kết quả đã hết hạn |
| Trung bình | Trượt ≥ 2 lần một môn; kết quả sắp hết hạn trong ≤ 6 tháng |
| Thấp | Từ năm thứ 3 chưa thi môn nào |

Năm học bắt đầu tháng 8. Cảnh báo không gửi lại cho cùng SV trong 7 ngày (sửa được).
