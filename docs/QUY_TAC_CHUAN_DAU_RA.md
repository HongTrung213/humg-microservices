# Quy tắc rà soát chuẩn đầu ra đang cài đặt

Nguồn duy nhất: `student-service/students/cdr_engine.py` – dùng chung cho trang SV, trang quản trị,
báo cáo, xuất Excel, cảnh báo. Căn cứ QĐ 1164/QĐ-MĐC (02/12/2021), QĐ 2323/QĐ-MĐC (09/10/2025) và
QĐ 1763/QĐ-MĐC (2026, thu hồi QĐ 1761 và sửa đổi Điều 5, Điều 8, Phụ lục 1a, Phụ lục 2).

## Bậc ngoại ngữ yêu cầu (trang *Tiêu chí CĐR*, sửa được)
Mỗi SV nhận tiêu chí khớp nhất: **ngành** > **loại ngành** > **chương trình**, có thể giới hạn theo khoảng khóa.

| Đối tượng | Yêu cầu | Căn cứ |
|---|---|---|
| Đại trà | Bậc 3 | QĐ 2323 (sửa Đ2.1) |
| Chất lượng cao | **Bậc 3 khi nhận ĐA/KL** (K69 trở đi), **bậc 4 khi công nhận tốt nghiệp** (mọi khóa) – ô *Bậc tại mốc nhận ĐA/KL* | QĐ 2323 (Đ2.1, Đ2 khoản 3); khảo sát A1, E1 |
| Tiên tiến | Bậc 4. Chỉ nhận chứng chỉ **trong danh sách tương đương** (cờ *Dùng cho CT tiên tiến* ở danh mục: IELTS, LanguageCert Academic, OTE, VEPT, TOEIC 4 kỹ năng, TOEFL ITP / iBT, APTIS, PEIC, PTE Academic, VSTEP, Cambridge); IELTS 5.5 / TOEIC L&R 660 / TOEFL ITP 550 / iBT 65 so theo **điểm chứng chỉ**; loại khác phải đạt bậc 4 (VEPT tối đa bậc 3 nên không đủ). **Không tính kỳ kiểm tra của Trung tâm** | QĐ 2323 (Đ2, khoản 3); khảo sát A2 |
| Ngôn ngữ Anh / Ngôn ngữ Trung Quốc | Bậc 5 **ngoại ngữ của ngành** (`ngon_ngu_yeu_cau` = Anh / Trung) | QĐ 2323 (bổ sung Đ2.4) |
| CNTT (mọi ngành) | Chuẩn kỹ năng CNTT cơ bản (TT 03/2014) | QĐ 2323 (sửa CNTT Đ2.1) |

Ngành thông thường: chứng chỉ tiếng Nhật, Hàn, Trung… đạt bậc cũng được công nhận (QĐ 1164 Đ5.2, Phụ lục 2, 3).

## Xét theo mốc (khảo sát A1, E1, E2 – đã hỏi ý kiến chuyên môn)
- **Mốc**: K69 trở đi có 2 mốc – *nhận ĐA/KL* và *công nhận tốt nghiệp*; K68 trở về trước chỉ có mốc *công nhận tốt nghiệp*
  (QĐ 2323 Điều 2; QĐ 1164 Đ2.2). Rà soát thường ngày dùng **mốc kế tiếp** của từng SV: K69 chưa được công nhận đạt
  tại mốc ĐA/KL → mốc ĐA/KL; đã công nhận → mốc tốt nghiệp. Màn *Rà soát nhanh* và *Danh sách gửi Phòng ĐT* chọn được mốc + ngày xét.
- **Hiệu lực xét tại ngày xét** của mốc (không phải hôm nay) – kết quả, chứng chỉ phải còn hạn tại ngày đó.
- **Giữ kết quả tại mốc**: SV đạt trong một *danh sách mốc nhận ĐA/KL* **đã chốt gửi** (giữ riêng chuẩn của danh sách đó) Phòng ĐT được giữ kết quả đến khi công nhận
  tốt nghiệp, kể cả khi đã quá 60 tháng (hình thức đạt ghi "Giữ kết quả tại mốc ĐA/KL"). Ngoại ngữ chỉ giữ khi mốc tốt
  nghiệp không đòi bậc cao hơn – CLC phải có bậc 4 còn hiệu lực khi xét tốt nghiệp. Mở khóa danh sách thì tạm thôi giữ.
- **Danh sách gửi Phòng ĐT** (Phòng ĐT quyết định giao ĐA/KL, tốt nghiệp; Trung tâm cung cấp danh sách): cán bộ Trung tâm lập
  theo đề nghị, rà soát trực tiếp → **chốt & gửi** = lưu bản chụp từng SV, sau đó chỉ xem; Phòng ĐT chỉ thấy bản đã gửi;
  mở khóa chỉ Quản trị, bắt buộc lý do + người duyệt; lịch sử lưu người, thời điểm, số đạt. File theo mẫu phần mềm
  của Phòng ĐT: làm khi có mẫu.
- **Thiếu nguồn dữ liệu**: chốt danh sách tải dữ liệu ở chế độ nghiêm ngặt – Exam / Certificate Service không phản hồi thì
  không chốt (không lưu danh sách thiếu). Kết quả rà soát (`bulk-cdr-status`, danh sách đang lập) kèm `canh_bao_nguon`;
  Gateway và lệnh gửi cảnh báo tự động không gửi khi có cảnh báo này.
- **File xuất** (khảo sát E3): chương trình, tiêu chí, quy định áp dụng, mốc, ngày xét, bậc yêu cầu, hình thức đạt,
  nguồn, số / ngày QĐ công nhận, hạn, phần bảo lưu còn hạn, trạng thái hồ sơ (chứng chỉ chờ xác thực).
  Chưa có cột *khóa gốc* (khảo sát A5 – làm ở đợt sau).

## Đạt ngoại ngữ / CNTT khi có một trong
- **Kỳ kiểm tra CĐR của Trung tâm**: điểm tổng ≥ điểm đạt. Điểm đạt do **Hội đồng kiểm tra quyết định mỗi kỳ**
  (QĐ 1164 Đ6.5, QĐ 2323 Đ6.5) – nhập ở ô *Điểm đạt* của đợt; bỏ trống dùng mặc định NN 90, CNTT 50.
  Kỳ kiểm tra NN được công nhận **bậc 3**, trừ khi cột Xếp loại ghi "Bậc 4/5…". Chỉ tính cho ngành yêu cầu tiếng Anh
  và khi tiêu chí bật *Tính kỳ kiểm tra CĐR ngoại ngữ của Trung tâm* (CT tiên tiến: tắt).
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

## Chưa cài đặt (theo thứ tự đợt làm trong file đối chiếu khảo sát lần 1)
- Bảo lưu phần thi đạt tự động (NN ≤ 24 tháng, CNTT ≤ 12 tháng, tính từ **ngày thi** phần đó, không bị điểm liệt) –
  hiện file xuất mới hiển thị bảo lưu nhập tay còn hạn.
- Điểm liệt từng phần bài thi CNTT (Hội đồng quyết định – QĐ 1164 CNTT Đ5.5).
- Miễn học và chuyển điểm học phần (Phụ lục 1a, 1b, phụ lục tin học – QĐ 1763 mục I.1, II.1).
- Số / ngày QĐ Hiệu trưởng công nhận chứng chỉ (QĐ 1763 Đ8.1c).
- Ngày dừng 31/12/2027 cho chứng chỉ theo TT 23/2021, TT 18/2021 (QĐ 1763 Đ8.2b).
- Quy định cho khóa tuyển sinh 2026 trở đi (TT 56/2026, Khung năng lực số TT 02/2025) – hiện áp dụng như K69–K70.
- Xét theo khóa tuyển sinh gốc, trạng thái học (thôi học / xóa tên) – khảo sát A5, A6.

## Hai chuẩn xét riêng
**CĐR Ngoại ngữ** và **CĐR Tin học** là hai chuẩn độc lập: phần mềm không có chỉ số "đạt cả hai" / "đạt CĐR chung".
- Engine trả kết quả riêng cho từng chuẩn: `dat_nn` / `dat_th`, `nhom_nn` / `nhom_th`, `nguy_co_nn` / `nguy_co_th`,
  `muc_do_nn` / `muc_do_th`, `ly_do_nn` / `ly_do_th` (các trường gộp cũ chỉ giữ cho tương thích API, không hiển thị).
- Mọi màn hình chọn một chuẩn (tab *CĐR Ngoại ngữ* / *CĐR Tin học*, tham số `?mon=nn|th`): Tổng quan, Báo cáo CĐR,
  Phân loại SV, Cảnh báo sớm, Gửi cảnh báo, Rà soát nhanh. Danh sách SV và hồ sơ SV hiện hai cột / hai nhãn.
- **Danh sách gửi Phòng ĐT**: mỗi danh sách xét **một chuẩn** (`mon` = NN hoặc TH, chọn khi lập, không đổi). Cần cả hai thì
  lập hai danh sách. Kết luận "Đạt" của danh sách chỉ theo chuẩn đó; giữ kết quả tại mốc ĐA/KL tính riêng từng chuẩn.
  Danh sách cũ lập trước khi tách (không có chuẩn) hiện "Cả hai chuẩn (đợt cũ)".
- Cảnh báo gửi theo chuẩn đang chọn: biến `{ly_do}` chỉ chứa lý do của chuẩn đó, tiêu đề thêm tên chuẩn.
- Xuất Excel: danh sách chưa đạt tách hai sheet (Ngoại ngữ, Tin học); thống kê có cột riêng từng chuẩn.

## Nhóm sinh viên (theo từng chuẩn)
Đã đạt · Đã thi, chưa đạt (có lượt trượt hoặc hết hạn) · Chưa thi / chưa có kết quả.

## Nguy cơ chậm tiến độ (trang *Cảnh báo sớm → Tiêu chí*, sửa được)
| Mức | Điều kiện mặc định |
|---|---|
| Cao | Năm cuối (theo thời gian đào tạo của ngành, mặc định 4 năm) chưa đạt chuẩn đó; kết quả đã hết hạn |
| Trung bình | Trượt ≥ 2 lần một môn; kết quả sắp hết hạn trong ≤ 6 tháng |
| Thấp | Từ năm thứ 3 chưa thi môn nào |

Năm học bắt đầu tháng 8. Cảnh báo không gửi lại cho cùng SV trong 7 ngày (sửa được).
