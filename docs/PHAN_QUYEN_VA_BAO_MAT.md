# Phân quyền và bảo mật

Tài liệu mô tả mô hình phân quyền đang cài đặt và kết quả rà soát bảo mật (12/2026).

## 1. Vai trò

| Vai trò | Ai | Trang quản trị | Ghi dữ liệu | Phạm vi dữ liệu |
|---|---|---|---|---|
| `admin` | Quản trị hệ thống | Toàn bộ, kể cả Tài khoản, Nhật ký | Có | Toàn trường |
| `staff` | Cán bộ CFI HUMG | Toàn bộ trừ Tài khoản, Nhật ký | Có | Toàn trường |
| `phong_dt` | Phòng Đào tạo | Xem, báo cáo, xét điều kiện CĐR | Chỉ ghi ý kiến tư vấn | Toàn trường |
| `ctsv` | Phòng CTCT-SV | Xem, báo cáo, cảnh báo | Chỉ ghi ý kiến tư vấn | Toàn trường |
| `khoa` | Cán bộ khoa | Xem, báo cáo | Chỉ ghi ý kiến tư vấn | Sinh viên của khoa (`khoa_id`) |
| `teacher` | Cố vấn học tập | Xem, báo cáo | Chỉ ghi ý kiến tư vấn | Các lớp phụ trách (`lop_phu_trach`) |
| `student` | Sinh viên | Không | Dữ liệu của chính mình qua cổng SV | Bản thân |

## 2. Ba lớp kiểm tra

1. **Gateway – trang web** (`gateway/access.py`): `superadmin_required` (admin), `admin_required` (admin, staff),
   `backoffice_required` (mọi cán bộ). Trang cổng SV kiểm tra **chủ sở hữu** (chứng chỉ, yêu cầu hỗ trợ, file).
2. **Gateway → service**: cán bộ gọi service bằng JWT của chính họ (có `role`, `khoa_id`, `lops`).
   Sinh viên / khách: Gateway dùng **token dịch vụ toàn quyền** ⇒ mọi trang cổng SV phải tự kiểm tra chủ sở hữu.
3. **Service** (`*/authentication.py`, giống nhau ở 7 service): `HumgAccessPolicy` (đọc: cán bộ + service;
   ghi: admin, staff, service) và lọc phạm vi:
   - student-service lọc trực tiếp theo khoa / lớp;
   - exam, certificate, notification, training lọc qua `loc_theo_pham_vi()` – hỏi
     `student-service /api/sinhvien/pham-vi-ids/` bằng token của người gọi (cache 5 phút; lỗi kết nối ⇒ không trả dữ liệu).

## 3. Đăng nhập

- Mật khẩu: ≥ 8 ký tự, có chữ và số, không phổ biến, không chứa tên đăng nhập / MSSV. Mật khẩu yếu ⇒ bắt đổi.
- Tạo tài khoản / quên mật khẩu: mật khẩu tạm ngẫu nhiên, bắt đổi ở lần đăng nhập đầu.
- Sai 5 lần / 15 phút ⇒ khoá 15 phút (cả trang đăng nhập và `/api/token/`). Không dùng HTTP Basic.
- Refresh token: kiểm tra lại tài khoản còn hoạt động, lấy vai trò mới nhất từ cơ sở dữ liệu.
- Microsoft 365: **bắt buộc `MS_TENANT_ID`**; nhận diện bằng `userPrincipalName` (không dùng thuộc tính `mail`);
  chặn tài khoản khách (`#EXT#`); cán bộ chỉ vào được khi quản trị đã tạo tài khoản đúng email.

## 4. Kết quả rà soát 12/2026 (đã sửa)

| Mức | Vấn đề | Sửa |
|---|---|---|
| Nghiêm trọng | Đăng nhập M365 không giới hạn tổ chức + tin thuộc tính `mail` ⇒ người ngoài giả danh SV / cán bộ ("nOAuth") | Bắt buộc tenant, dùng UPN, chặn khách, không gắn vào tài khoản cán bộ trùng MSSV |
| Nghiêm trọng | SV xoá được chứng chỉ của người khác (`/cert/<id>/delete/`) | Kiểm tra chủ sở hữu, chỉ xoá chứng chỉ chờ duyệt |
| Cao | CVHT / cán bộ khoa xem được điểm thi, chứng chỉ, bảo lưu, cảnh báo, đăng ký lớp **toàn trường** (trang Bảo lưu, API chuyển tiếp) | Lọc phạm vi ở exam, certificate, notification, training |
| Cao | Trang Tra cứu: CVHT / cán bộ khoa tra được mọi MSSV | Kiểm tra phạm vi trước khi tra |
| Cao | File minh chứng không kiểm tra định dạng, hiển thị trực tiếp ⇒ tải HTML / SVG lên chạy script trên trình duyệt cán bộ | Chỉ nhận JPG/PNG/WEBP/PDF ≤ 10 MB (kiểm tra cả nội dung); chỉ hiển thị trực tiếp ảnh / PDF, `nosniff` |
| Cao | Chạy với `SECRET_KEY` / `JWT_SIGNING_KEY` mặc định ⇒ ai có mã nguồn đều ký được token quản trị | Cảnh báo khi chạy; `check --deploy` báo lỗi; Docker không khởi động |
| Cao | Mật khẩu yếu (`admin`, `123456`) vẫn dùng được; mật khẩu mặc định chung | Bắt đổi mật khẩu, mật khẩu tạm ngẫu nhiên, khoá tạm |
| Trung bình | HTTP Basic của DRF né được khoá tạm | Tắt Basic |
| Trung bình | Refresh token giữ vai trò cũ, vẫn dùng được khi tài khoản bị khoá | Kiểm tra lại người dùng khi làm mới |
| Trung bình | CVHT sửa / xoá ý kiến tư vấn của người khác; giả tên người ghi | Chỉ sửa / xoá của mình; tài khoản ghi lấy từ token |
| Trung bình | Bài viết chưa xuất bản, văn bản đã ẩn vẫn xem được trên cổng thông tin | Chỉ cán bộ thấy |
| Cao | Khi `DEBUG=True`, `/media/` phục vụ cả thư mục `_media` (Gateway và student-service) ⇒ ai biết đường dẫn tải được minh chứng chứng chỉ, tệp yêu cầu hỗ trợ; khi `DEBUG=False` thì ảnh đại diện lại không hiện | Gateway phục vụ `/media/` qua view kiểm tra: chỉ `cms/anh_bia/`, `cms/anh/`, `announcements/` (công khai) và `avatars/` (phải đăng nhập); service không phục vụ `/media/` |
| Trung bình | API CMS công khai trả tài khoản người đăng; đếm bài nháp trong số bài của danh mục | Ẩn tài khoản / đường dẫn lưu trữ với khách; chỉ đếm bài công khai |
| Thấp | Chuyển hướng `next` ra ngoài hệ thống (`/\evil.com`) | `url_has_allowed_host_and_scheme` |
| Thấp | JSON nhúng trong `<script>` không thoát ký tự | Thoát `< > &` |
| Thấp | API gán vai trò cũ không ghi nhật ký, vai trò giới hạn | Ghi nhật ký, đủ vai trò |

### CMS và tệp (12/2026)

- Tệp đính kèm, ảnh bìa, ảnh trong bài: kiểm tra đuôi + nội dung đầu tệp (chặn `.html`, `.svg`, `.exe` đổi tên),
  ảnh kiểm tra bằng Pillow; một tệp sai thì cả lượt tải lên bị từ chối. Chỉ PDF / ảnh được hiển thị trực tiếp,
  loại khác luôn tải về (`nosniff`). `<iframe>` trong nội dung chỉ nhận YouTube / Vimeo / Facebook.
- Tệp của bài nháp / hẹn giờ / văn bản ẩn không tải được qua cổng thông tin. API `/api/tep/`, `/api/anh-tai-len/`,
  `/api/thong-ke/` của cms-service không công khai.
- Trang *Dữ liệu tệp trên máy chủ* chỉ dành cho quản trị hệ thống; đối chiếu CSDL của 5 service qua
  `/api/he-thong/tep-tham-chieu/` (chỉ role admin / token dịch vụ). Service nào không trả lời thì **không cho dọn**.
  Dọn tệp mồ côi = chuyển vào `_media/.thung_rac/<lô>/` (khôi phục được); mọi thao tác ghi *Nhật ký hệ thống*.

### Đăng ký lớp TĐNN theo đợt (12/2026)

- Trang quản trị đợt (tạo, import, mở / đóng, đổi nhóm hộ, sửa lịch, xuất Excel): chỉ `admin`, `staff`.
  API `/api/dangky/` của training-service chỉ nhận token role `admin`, `staff` hoặc token dịch vụ – CVHT, cán bộ
  khoa, phòng ban **không** gọi trực tiếp được.
- Sinh viên bắt buộc đăng nhập cổng. MSSV luôn lấy từ tài khoản đăng nhập (không nhận MSSV từ form / URL), nên
  không xem hay đổi nhóm hộ người khác được; chỉ thấy đợt có tên mình trong danh sách đã đóng tiền, lịch tuần chỉ
  hiện nhóm của mình. Sĩ số tự cập nhật chỉ trả về cho đợt sinh viên đang xem.
- Chỉ đổi nhóm khi đợt *Đang mở*; khi mở thì khoá sửa sĩ số / lịch / import để danh sách không đổi giữa chừng.
- File import chỉ nhận `.xls` / `.xlsx` ≤ 10 MB. Mỗi lần sinh viên đổi nhóm ghi *Nhật ký hệ thống* và lưu nguồn
  thay đổi (SV / cán bộ / import) cùng tài khoản thực hiện.

### Danh sách CĐR gửi Phòng Đào tạo (12/2026)

- Phòng Đào tạo quyết định giao ĐA/KL, công nhận tốt nghiệp; Trung tâm chỉ cung cấp danh sách.
- Lập, sửa, **chốt & gửi**: `admin`, `staff` (cán bộ Trung tâm). Không ai sửa được dữ liệu CĐR qua danh sách – chỉ rà soát và chốt.
- `phong_dt`, `khoa`, `teacher`, `ctsv`: chỉ xem / tải danh sách **đã chốt gửi**; bản đang lập trả 404 ở Student Service
  (khoa / CVHT chỉ thấy SV trong phạm vi).
- **Mở khóa** danh sách đã gửi: chỉ `admin`; API bắt buộc `ly_do` + `nguoi_duyet`, ghi `LichSuDotXet` (người, vai trò, thời
  điểm, số đạt / tổng). Gateway ghi thêm *Nhật ký hệ thống* cho mọi POST trang quản trị.
- Sau chốt: bản chụp (`KetQuaXetCDR`) không tính lại; danh sách đã từng chốt không xoá được.

## 5. Việc cần làm khi triển khai

1. `.env`: `SECRET_KEY`, `JWT_SIGNING_KEY` (giống nhau ở 8 service) là chuỗi ngẫu nhiên dài:
   `python -c "import secrets; print(secrets.token_urlsafe(50))"`.
2. `python manage.py check --deploy` trong `api-gateway` không còn lỗi `humg.E001`.
3. Microsoft 365: điền `MS_TENANT_ID` (Directory ID của HUMG), nếu không nút đăng nhập M365 tự ẩn.
4. Docker: đổi `ALLOWED_HOSTS: "*"` trong `docker-compose.yml` thành tên miền thật; chạy HTTPS.
5. Đổi mật khẩu tài khoản quản trị ngay lần đăng nhập đầu (hệ thống sẽ bắt đổi nếu mật khẩu yếu).
