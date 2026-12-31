# Hướng dẫn cài đặt, triển khai và vận hành

Hệ thống gồm 8 service Django (mỗi service một CSDL PostgreSQL riêng):

| Service | Cổng | Vai trò |
|---|---|---|
| api-gateway | 8000 | Giao diện web (cổng SV + quản trị), đăng nhập, phân quyền, nhật ký |
| student-service | 8001 | Hồ sơ SV, khoa/ngành, **bộ máy rà soát CĐR**, tiêu chí CĐR, cấu hình cảnh báo, ý kiến tư vấn |
| training-service | 8002 | Lớp bồi dưỡng, đăng ký lớp |
| exam-service | 8003 | Đợt thi (mỗi đợt một môn), lịch thi, điểm, bảo lưu |
| certificate-service | 8004 | Danh mục chứng chỉ (Phụ lục 2 – QĐ 2323), chứng chỉ SV nộp |
| notification-service | 8005 | Thông báo, cảnh báo sớm (email nền), yêu cầu hỗ trợ |
| cms-service | 8006 | Bài viết, văn bản, slider |
| report-service | 8007 | Báo cáo, thống kê, xuất Excel |

Chỉ Gateway mở ra ngoài. Các service gọi nhau bằng **token dịch vụ** (JWT, vai trò `service`), nên
mọi service phải dùng **cùng một `JWT_SIGNING_KEY`**.

## 1. Chạy trên máy Windows (PostgreSQL cài sẵn)

```powershell
cd D:\CODE\humg-microservices
git pull
# Nếu dùng môi trường ảo thì kích hoạt trước (vd .\venv\Scripts\activate); không có thì dùng Python của máy
python --version                         # cần Python 3.10 – 3.13
python -m pip install -r requirements.txt   # một file chung cho cả 8 service
# Tạo CSDL + .env lần đầu: chạy các script trong _migration\ như trước
foreach ($s in "api-gateway","student-service","training-service","exam-service","certificate-service","notification-service","cms-service","report-service") {
    Push-Location $s; python manage.py migrate; Pop-Location
}
```
Sau đó chạy 8 service như cũ (`python manage.py runserver 127.0.0.1:800x` trong từng thư mục).
Migration mới tự nạp: 5 tiêu chí CĐR mặc định (QĐ 2323) và danh mục chứng chỉ quy đổi Phụ lục 2.

## 2. Triển khai bằng Docker Compose (máy chủ)

```bash
cp .env.example .env        # đổi mật khẩu, SECRET_KEY, JWT_SIGNING_KEY, email, MS_CLIENT_ID...
docker compose up -d --build
docker compose exec api-gateway python manage.py createsuperuser
```
- `db`: PostgreSQL 16, tự tạo 8 CSDL + 8 tài khoản (`docker/init-db.sh`).
- Mỗi service chạy gunicorn, tự `migrate` khi khởi động; Gateway tự `collectstatic`.
- `scheduler`: chạy cảnh báo sớm + kiểm tra hạn bảo lưu mỗi ngày lúc `SCHEDULE_HOUR` giờ.
- Ảnh, tệp đính kèm lưu trong volume `media`; đặt Nginx/HTTPS phía trước cổng 8000.

## 3. Đăng nhập Microsoft 365

1. Azure Portal → App registrations → New registration (Single tenant – HUMG).
2. Redirect URI (Web): `https://<tên miền>/oauth/complete/microsoft-graph/`
3. Certificates & secrets → tạo client secret. API permissions: `User.Read` (delegated).
4. Điền `MS_CLIENT_ID`, `MS_CLIENT_SECRET`, `MS_TENANT_ID` vào `.env` → nút "Đăng nhập bằng email trường" tự hiện.

Quy tắc: `MSSV@student.humg.edu.vn` → tài khoản SV (tạo tự động, gắn hồ sơ theo MSSV; chưa có hồ sơ thì tạo
hồ sơ tối thiểu "chưa xác minh"). Email cán bộ `@humg.edu.vn` chỉ đăng nhập được khi quản trị đã tạo tài khoản
trước với đúng email đó và gán vai trò.

## 4. Vai trò

| Vai trò | Được làm |
|---|---|
| Quản trị hệ thống | Toàn quyền, tài khoản & vai trò, nhật ký hệ thống |
| Cán bộ Trung tâm | Vận hành: SV, đợt thi, điểm, chứng chỉ, lớp, CMS, tiêu chí, gửi cảnh báo, trả lời yêu cầu |
| Cố vấn học tập | Xem SV các lớp phụ trách, báo cáo, ghi ý kiến tư vấn |
| Cán bộ khoa | Xem SV + báo cáo của khoa, ghi ý kiến tư vấn |
| Phòng Đào tạo / CTCT-SV | Xem toàn trường, báo cáo, rà soát xét tốt nghiệp, theo dõi cảnh báo |
| Sinh viên | Cổng SV: CĐR của mình, lịch thi, kết quả, nộp chứng chỉ, yêu cầu hỗ trợ |

Phạm vi khoa/lớp nằm trong JWT; Student Service và Report Service tự lọc dữ liệu theo phạm vi.

## 4a. Bảo mật đăng nhập

- **Quy tắc mật khẩu**: tối thiểu 8 ký tự, có chữ và số, không phổ biến, không chứa tên đăng nhập / MSSV,
  không phải mật khẩu mặc định cũ (`Humg@123456`, `123456`, `admin`...).
- **Bắt đổi mật khẩu**: ai đăng nhập bằng mật khẩu không đạt quy tắc (kể cả tài khoản cũ) hoặc bằng mật khẩu tạm
  đều bị chuyển tới `/doi-mat-khau/` và không vào được trang nào khác cho tới khi đổi xong.
- **Tạo tài khoản / quên mật khẩu**: hệ thống cấp **mật khẩu tạm ngẫu nhiên** (hiện một lần trên màn hình).
  Quên mật khẩu: Hệ thống → Tài khoản → Sửa → *Đặt lại mật khẩu*. Bằng lệnh:
  `python manage.py changepassword <tên đăng nhập>` (trong thư mục `api-gateway`).
- **Tạm khoá**: sai 5 lần trong 15 phút → tài khoản bị khoá 15 phút (20 lần / IP); áp dụng cả `/api/token/`.
  Mọi lần đăng nhập sai / bị khoá / đặt lại mật khẩu được ghi ở *Nhật ký hệ thống*.
- **Quyền**: sinh viên chỉ thao tác dữ liệu của mình qua các trang Gateway (xoá chứng chỉ: chỉ chứng chỉ của mình,
  đang chờ duyệt). API chuyển tiếp `/api/<service>/...` chỉ dành cho cán bộ. Cán bộ khoa / CVHT chỉ thấy sinh viên
  trong phạm vi ở mọi service. Chi tiết và bảng vai trò: `docs/PHAN_QUYEN_VA_BAO_MAT.md`.
- **Khoá bí mật**: `SECRET_KEY`, `JWT_SIGNING_KEY` còn là giá trị mặc định thì `runserver` cảnh báo `humg.W001`,
  `python manage.py check --deploy` báo lỗi `humg.E001` và Docker không khởi động Gateway.
- **Microsoft 365**: bắt buộc `MS_TENANT_ID`; thiếu thì nút đăng nhập M365 tự ẩn.

## 4b. CMS – tin tức, văn bản, tệp trên máy chủ

| Chức năng | Ở đâu | Ai dùng |
|---|---|---|
| Thống kê nội dung: số bài (đã đăng / nháp / hẹn giờ / bài mới trong kỳ), lượt xem, lượt chia sẻ, lượt tải tệp. Chọn nhanh **7 ngày, 14 ngày, 1 tháng, 1 quý, 6 tháng, 1 năm** hoặc **tự chọn Từ ngày – Đến ngày** (tối đa ~3 năm, không quá hôm nay); biểu đồ tự nhóm theo ngày (≤ 3 tháng) / tuần (≤ 6 tháng) / tháng, có thể đổi ở ô *Nhóm*; tuần/tháng chưa đủ ngày ở hai đầu vẽ nét đứt. So sánh với kỳ trước cùng độ dài; bài xem nhiều trong kỳ, theo danh mục và theo người đăng (số trong kỳ + tổng), kênh chia sẻ, tệp tải nhiều | CMS → Thống kê nội dung (`/admin/cms/`) | Quản trị, cán bộ Trung tâm |
| Bài viết: người đăng (tài khoản ghi tự động + tên hiển thị, đơn vị), người sửa cuối, ảnh bìa tải lên hoặc chọn thư viện, ghim, hẹn giờ đăng, nhân bản, đăng / gỡ nhanh, lọc theo danh mục / trạng thái / người đăng, tìm không dấu | CMS → Bài viết | Quản trị, cán bộ Trung tâm |
| Nhiều tệp đính kèm (kéo-thả, ≤ 20 tệp/lần, mỗi tệp ≤ 20 MB): PDF, Word, Excel, PowerPoint, ảnh, ZIP/RAR, TXT/CSV, MP3/MP4. Đổi tên hiển thị, bật / tắt "hiện nội dung PDF", xoá | Form soạn bài / văn bản | Quản trị, cán bộ Trung tâm |
| Ảnh trong nội dung: nút Ảnh → thẻ *Tải lên*, hoặc kéo-thả / dán ảnh vào trình soạn thảo | Form soạn bài / văn bản | Quản trị, cán bộ Trung tâm |
| Văn bản – Quy chế – Biểu mẫu: số hiệu, ngày ban hành, nhiều tệp, ẩn / hiện | CMS → Văn bản – Quy chế | Quản trị, cán bộ Trung tâm |
| Slider đầu trang chủ sinh viên (kiểu humg.edu.vn): ảnh tràn ngang tỉ lệ 4:1 (nên 1920×480), tải ảnh lên hoặc dán URL; chữ trên ảnh gồm dòng nhỏ, tiêu đề lớn, dòng nổi bật, mô tả, nhãn, 2 nút bấm; tắt *Hiện chữ trên ảnh* khi ảnh đã có sẵn chữ (bấm cả ảnh để mở đường dẫn). Ảnh tự chuyển sau 6 giây, mờ dần, có chấm chọn ảnh | CMS → Slider | Quản trị, cán bộ Trung tâm |
| Dữ liệu tệp trên máy chủ: dung lượng theo nguồn / loại, ổ đĩa còn trống, tệp mồ côi, bản ghi mất tệp, thùng rác (khôi phục được) | Hệ thống → Dữ liệu tệp trên máy chủ | Chỉ quản trị hệ thống |

Trên cổng thông tin: bài viết hiện người đăng, ngày đăng / cập nhật, lượt xem, tệp đính kèm, **nội dung PDF xem ngay
trong bài** (cả trên điện thoại, không cần cài gì), nút chia sẻ Facebook / ứng dụng của điện thoại (Zalo, Messenger…) /
email / sao chép liên kết; danh sách tin có tìm kiếm không dấu, phân trang, “Xem nhiều”.

- Lượt xem tính 1 lần / phiên trình duyệt / bài, bỏ qua bot; lượt chia sẻ ghi khi bấm nút chia sẻ; lượt tải tính khi
  bấm *Tải về* (1 lần / phiên / tệp).
- Tệp lưu trong thư mục `_media` dùng chung (`cms/tep/`, `cms/anh/`, `cms/anh_bia/`). Xoá bài / tệp thì tệp trên đĩa
  cũng được xoá.
- Giới hạn có thể đổi trong `.env` của cms-service: `CMS_MAX_FILE_MB=20`, `CMS_MAX_IMAGE_MB=5`.
  Nếu đặt Nginx phía trước Gateway: `client_max_body_size 200m;`.
- Trình xem PDF dùng pdf.js đặt sẵn trong `api-gateway/static/vendor/pdfjs/` (không cần Internet). Trình soạn thảo
  (CKEditor) và biểu đồ (Chart.js) vẫn tải từ CDN – máy cán bộ cần có Internet.
- `/media/` chỉ phục vụ ảnh công khai (ảnh bìa, ảnh trong bài, thông báo đợt thi) và ảnh đại diện (phải đăng nhập).
  Minh chứng chứng chỉ, tệp yêu cầu hỗ trợ, tệp đính kèm đi qua đường dẫn riêng có kiểm tra quyền.

## 4c. Đăng ký lớp TĐNN theo đợt

Ghép từ ứng dụng *class-registration-standalone* (v11). Dữ liệu ở **training-service** (app `dangky`, API `/api/dangky/`),
giao diện ở Gateway. Phần *Lớp bồi dưỡng* cũ vẫn giữ nguyên, chạy song song.

**Cán bộ Trung tâm** (Đào tạo → *Đăng ký lớp TĐNN theo đợt*, chỉ admin / cán bộ Trung tâm):
1. *Tạo đợt mới*: tên, học kỳ, năm học, giờ mở / đóng (để trống = mở / đóng bằng nút) + file TKB
   (`TKBtiengAnhtangcuong….xls`: NH = Nhóm, Số SV = sĩ số kế hoạch, Thứ, Tiết BĐ, Số tiết, Phòng, Thời gian học).
2. *Bước 2*: file danh sách đã đóng tiền `DanhsachTATC….xls` – mỗi phần có “Môn học: … (mã)” và “Nhóm: 01”; hệ thống tạo
   danh sách sinh viên của đợt và xếp nhóm ban đầu theo file.
3. Kiểm tra 3 tab *Theo nhóm / Theo tuần / Sinh viên đủ điều kiện* rồi bấm **Mở đăng ký** (có giờ mở trong tương lai thì
   đợt ở trạng thái *Chờ mở* và tự mở đúng giờ; quá giờ đóng thì tự đóng).
4. Trong lúc mở: theo dõi sĩ số (tự cập nhật 5 giây/lần), đổi lớp hộ sinh viên trong cửa sổ từng nhóm.
5. Đóng đợt → sửa sĩ số kế hoạch / thêm, sửa, xoá buổi học nếu cần → **Xuất Excel** (cả đợt hoặc từng nhóm) theo mẫu
   DanhsachTATC (STT | Mã SV | Họ đệm | Tên | Ngày sinh | Phái | Mã lớp | HL | Ghi chú).
- Import lại TKB khi đã đóng: cập nhật lịch + sĩ số theo mã nhóm, giữ nguyên sinh viên; bị chặn nếu file mới bỏ mất nhóm
  đang có sinh viên. Import lại danh sách: cập nhật hồ sơ, **không** đặt lại nhóm sinh viên đã chọn.
- Sĩ số là **kế hoạch**: sinh viên vẫn đổi được sang nhóm đã đủ, giao diện báo “Vượt kế hoạch +n”.

**Sinh viên**: bắt buộc đăng nhập cổng → menu tài khoản *Đăng ký lớp TĐNN* (hoặc banner ở trang Lớp bồi dưỡng). Chỉ thấy
đợt có **MSSV = tên đăng nhập** trong danh sách đã đóng tiền; xem nhóm được xếp, so sánh lịch các nhóm, lịch tuần của mình,
đổi nhóm khi đợt đang mở.

## 4d. Danh sách CĐR cung cấp cho Phòng Đào tạo (mốc ĐA/KL, tốt nghiệp)

**Phòng Đào tạo quyết định** giao ĐA/KL và công nhận tốt nghiệp trên hệ thống của họ; **Trung tâm chỉ cung cấp danh sách**
tình trạng chuẩn đầu ra theo đề nghị. Quy tắc xét: `docs/QUY_TAC_CHUAN_DAU_RA.md` mục *Xét theo mốc* (khảo sát A1, A2, E1, E3).

1. **Chuẩn đầu ra → Danh sách CĐR gửi Phòng Đào tạo** → *Lập danh sách*: tên, **mốc xét** (nhận ĐA/KL / công nhận tốt nghiệp)
   theo đề nghị của Phòng ĐT, **ngày xét**, khóa (vd `K69` hoặc `K69, K70`), khoa / ngành / chương trình / lớp nếu cần, căn cứ.
2. Trang danh sách **đang lập** (nền vàng, chỉ Trung tâm thấy): tính trực tiếp – bậc yêu cầu theo mốc (CLC: bậc 3 khi nhận
   ĐA/KL, bậc 4 khi tốt nghiệp), hình thức đạt, số / ngày QĐ, hạn, phần bảo lưu, chứng chỉ chờ xác thực. Lọc *Đủ / Chưa đủ*,
   tìm SV, *Xuất Excel* (đủ cột, dùng nội bộ).
3. **Chốt & gửi Phòng ĐT**: lưu đúng bản đã gửi (nền xanh), sau đó chỉ xem, không tính lại. Phòng ĐT (và khoa, CVHT trong phạm
   vi) xem, tải trên hệ thống. SV đủ điều kiện trong danh sách mốc nhận ĐA/KL đã gửi được giữ kết quả đến khi tốt nghiệp.
4. **Mở khóa** (chỉ Quản trị hệ thống): bắt buộc lý do + người duyệt; Phòng ĐT tạm không thấy cho tới khi chốt gửi lại.
- **Chống thiếu dữ liệu**: nếu Exam Service hoặc Certificate Service không phản hồi, trang hiện cảnh báo đỏ *Thiếu dữ liệu*,
  nút chốt bị khóa và máy chủ từ chối chốt; *Gửi cảnh báo* (thủ công) và lệnh `send_warnings` (tự động) cũng dừng, tránh
  gửi nhầm cho SV đã đạt nhưng bị coi là "chưa thi".
- **File theo mẫu phần mềm của Phòng ĐT**: chưa có – bổ sung nút *Xuất theo mẫu Phòng ĐT* khi nhận được file mẫu đã nhập
  thành công (tên cột, thứ tự, loại file, cách ghi kết quả).
- *Rà soát nhanh điều kiện CĐR* (không lưu) có thêm ô **mốc xét** và **ngày xét**.
- *Tiêu chí CĐR*: thêm *Bậc tại mốc nhận ĐA/KL*, *Tính kỳ kiểm tra CĐR ngoại ngữ của Trung tâm*, *Chỉ nhận chứng chỉ NN
  đánh dấu "Dùng cho CT tiên tiến"*. *Danh mục chứng chỉ*: thêm ô *Dùng cho CT tiên tiến* (đã đánh dấu sẵn 12 loại).
- Quyền: lập, sửa, chốt = Quản trị, Cán bộ Trung tâm; mở khóa = Quản trị; Phòng ĐT, khoa, CVHT, CTCT-SV chỉ xem danh sách
  đã gửi. Cập nhật: `migrate` ở **student-service** (0010, 0011) và **certificate-service** (0008, 0009).

## 4e. Cổng sinh viên: dữ liệu từ kqt, nội dung chuẩn đầu ra theo cấu hình

- **Tra cứu:** sinh viên và khách bấm *Tra cứu* (menu, trang chủ, trang Tổng quan, trang Lịch thi) sẽ mở trang
  `KQT_URL` (mặc định https://kqt.cfi.humg.edu.vn). Cán bộ vẫn dùng trang tra cứu nội bộ (tra được mọi MSSV trong phạm vi).
- **Lịch thi, đợt thi:** sinh viên và khách bấm *Lịch thi* (menu, trang chủ, trang Tổng quan) cũng mở trang `KQT_URL`;
  vào thẳng `/lich-thi/` cũng được chuyển sang kqt. Trang lịch thi nội bộ chỉ còn cho cán bộ.
- **Lịch thi, kết quả trong hồ sơ sinh viên** (trang Tổng quan, mục *Lịch thi của tôi*): khi có `KQT_API_URL` và
  `KQT_API_KEY` thì lấy từ kqt theo MSSV (`GET {KQT_API_URL}/sinh-vien/{mssv}`, header `X-Api-Key`), lưu tạm
  `KQT_CACHE_GIAY` giây. Chưa cấu hình, hoặc kqt lỗi / quá `KQT_TIMEOUT` giây: dùng dữ liệu nhập trên phần mềm như cũ.
  Tên trường bên kqt khi chốt thì chỉ sửa `api-gateway/gateway/kqt.py`.
- **Xét CĐR** (tình trạng đạt/chưa đạt, danh sách gửi Phòng ĐT, cảnh báo) vẫn dùng dữ liệu thi trong exam-service, nên
  vẫn phải nhập file kết quả, cho đến khi kqt có API lấy kết quả theo đợt.
- **Nội dung chuẩn đầu ra** trên trang Tổng quan của sinh viên lấy theo *Quản trị > Tiêu chí CĐR* (bậc ngoại ngữ, bậc tại
  mốc ĐA/KL, có yêu cầu CNTT không, thời hạn hiệu lực) và điểm đạt (riêng từng đợt nếu Hội đồng quy định). Không còn số gõ cứng.
- **Liên hệ** (địa chỉ, văn phòng, điện thoại, email) đặt trong `.env`: `TT_DIA_CHI`, `TT_VAN_PHONG`, `TT_DIEN_THOAI`, `TT_EMAIL`.
- Cập nhật: thêm các biến `KQT_*` vào `.env` (xem `.env.example`); chạy `migrate` ở **cms-service** (0005: chữ trên slider)
  rồi khởi động lại cms-service và api-gateway. Chưa có slider nào có ảnh thì trang chủ giữ khối giới thiệu nền xanh như cũ.

## 4f. Kết quả học TATC, đủ điều kiện học tiếng Anh chính khóa, chứng chỉ nộp tại Trung tâm

**Kết quả học Tiếng Anh tăng cường (TATC)**
1. *Đợt thi > Tạo đợt thi mới*, chọn môn **Kết quả học Tiếng Anh tăng cường (TATC)** (đợt số, năm học như các đợt khác).
2. Trong đợt, bấm **Import kết quả học**, chọn đúng file kết quả của Trung tâm (vd. *KQ học TATC đợt 2026.04*:
   Mã SV, Họ và Tên, Khóa, Chuyên cần, Kết quả kiểm tra, Nhóm, Ghi chú, GV). Đợt TATC không có lịch thi.
3. Phần mềm tự xét: **đủ điều kiện học tiếng Anh chính khóa khi chuyên cần Đạt và điểm kiểm tra từ 50** (điểm đạt đổi
   được theo đợt). Màn hình xem trước báo các dòng có kết luận trong cột Ghi chú khác với quy tắc; khi lưu, phần mềm ghi
   theo quy tắc và chép nội dung file vào ghi chú. Cột *Check HP* (học phí) không được nhập.
4. Kết quả TATC hiện trong đợt, trong hồ sơ sinh viên và trang Tổng quan; **không tính chuẩn đầu ra**.

**Danh sách đủ điều kiện học tiếng Anh chính khóa** (*Chuẩn đầu ra > Đủ điều kiện học TA chính khóa*)
- Đủ điều kiện khi có một trong hai: bài kiểm tra **TĐNN** đạt (từ 50) hoặc **TATC** đạt (như trên). Không tính đợt thi thử.
- Lọc theo khóa, căn cứ (TĐNN / TATC), kết luận; **Xuất Excel** 2 sheet *Đủ điều kiện* / *Chưa đủ điều kiện* để gửi
  Phòng Đào tạo. Quyền xem: các vai trò vào được trang quản trị (khoa, CVHT chỉ thấy sinh viên trong phạm vi).

**Chứng chỉ: nộp tại Trung tâm, nhập danh sách đã duyệt**
- Quy trình hiện hành: sinh viên nộp **đơn + bản gốc chứng chỉ** tại Trung tâm → Trung tâm tổng hợp, trình Hiệu trưởng
  duyệt → danh sách đã duyệt được nhập vào phần mềm, chứng chỉ thành *Đã công nhận* và được tính chuẩn đầu ra.
- Cổng sinh viên **không còn biểu mẫu nộp chứng chỉ online**: mục *Chứng chỉ của tôi* hướng dẫn cách nộp tại Trung tâm
  (địa chỉ, điện thoại lấy từ `TT_*` trong `.env`) và liệt kê chứng chỉ đã được ghi nhận. Muốn mở lại biểu mẫu online:
  đặt `SV_NOP_CHUNG_CHI_ONLINE=True` trong `.env` của api-gateway.
- Trường hợp lẻ: cán bộ thêm chứng chỉ cho từng sinh viên ở trang hồ sơ sinh viên (*Thêm chứng chỉ*).
- Chức năng nhập file danh sách chứng chỉ đã duyệt sẽ làm khi có file mẫu thật của Trung tâm.

Cập nhật: chạy `migrate` ở **exam-service** (0006: môn TATC, chuyên cần, nhóm, giảng viên) rồi khởi động lại exam-service
và api-gateway.

## 4f2. Đăng ký thi CĐR (lệ phí, mã VietQR, hoàn lệ phí) và đăng ký chứng nhận

Thay các form Google Forms. Sau khi cập nhật mã: `pip install -r requirements.txt` (thêm thư viện `segno` tạo mã QR),
rồi `python manage.py migrate` trong `exam-service` và `certificate-service`.

**Đăng ký thi CĐR** (quản trị: Đợt thi > Đăng ký dự thi CĐR; Cổng: Đăng ký thi CĐR):
1. Nhập **Tài khoản nhận lệ phí** của Nhà trường (ngân hàng, số tài khoản, tên chủ tài khoản) – một lần. Lấy đúng thông
   tin từ Phòng Tài chính – Kế toán, quét thử một mã QR bằng app ngân hàng trước khi mở đăng ký.
2. Mỗi đợt CĐR: **Cấu hình đợt** – mở đăng ký, hạn đăng ký, lệ phí, hạn hủy được hoàn lệ phí.
3. Sinh viên **chưa đạt** môn của đợt đăng ký trên Cổng, nhận mã `DTxxxxx` và mã VietQR (đúng tài khoản, số tiền, nội
   dung `DTxxxxx MSSV`). Sinh viên đã đạt / được miễn không đăng ký được.
4. **Tải sao kê để đối chiếu** (.xlsx / .xls / .csv, có hoặc không có dòng tiêu đề): phần mềm tìm mã đăng ký (hoặc MSSV)
   trong nội dung, so số tiền, cho xem trước rồi xác nhận "Đã nộp lệ phí". Giao dịch đã ghi nhận không tính lại, chuyển
   thiếu được tách riêng; giao dịch không liên quan (học phí, thu khác) không hiện và không lưu. Không có sao kê thì dùng
   file đánh x như lớp bồi dưỡng.
5. Hủy sau khi đã nộp (trong hạn) -> **Chờ hoàn lệ phí** -> Xuất Excel "Đề nghị hoàn lệ phí" gửi Phòng TC-KT (hoàn về
   tài khoản đã chuyển, phần mềm không thu số tài khoản sinh viên) -> chọn dòng > **Đã hoàn lệ phí** (sửa được số tiền).
6. Xuất **Danh sách dự thi** (đã nộp lệ phí) để xếp ca, phòng thi.

**Báo có tự động từ ngân hàng** (khi Nhà trường ký API với ngân hàng): đặt `BAO_CO_SECRET` (chuỗi ngẫu nhiên dài) trong
`.env` của exam-service và mở đường cho ngân hàng gọi `POST /api/dangkythi/bao-co/` (header `X-Bao-Co-Key`, JSON
`ma_giao_dich, so_tien, noi_dung, thoi_gian`). Chưa đặt biến này thì đường dẫn tắt (404). Mỗi ngân hàng có định dạng
riêng – khi có tài liệu chỉ cần sửa phần đọc dữ liệu trong `exams/dangkythi_api.py::bao_co`.

**Đăng ký chứng nhận Tin học, Ngoại ngữ** (quản trị: Đào tạo > Đăng ký chứng nhận CĐR; Cổng: Đăng ký chứng nhận):
sinh viên đã đạt đăng ký, đăng ký trong tháng nhận tuần đầu tháng sau; cán bộ lọc theo tháng, xuất Excel có cột Ký nhận,
chuyển Đang làm -> Đã có -> Đã nhận (ghi người nhận hộ).

## 4g. Bộ dữ liệu demo (chỉ dùng trên máy dev / máy demo)

- Chạy demo trên Windows với CSDL riêng: `powershell -ExecutionPolicy Bypass -File scripts\demo\chay_demo.ps1` (`-Dung` để tắt, `-LamMoi` để làm lại từ đầu).
- Hoặc nạp vào CSDL đang dùng: ở `api-gateway` chạy `python manage.py du_lieu_demo` (cần đủ 8 service, đã chạy `seed_khoa_nganh_humg`),
  sau đó chạy lại api-gateway. Xoá: `python manage.py du_lieu_demo --xoa`.
- Tài khoản, nội dung và phần nhập trực tiếp khi demo: xem `scripts/demo/HUONG_DAN_DEMO.md`.
- **Không chạy trên máy chủ thật.** Dữ liệu demo nhận diện bằng MSSV có chữ số thứ 3 là 9 và mã bắt đầu `DEMO`.
- Sau khi nhập file kết quả, phần mềm làm mới dữ liệu lưu tạm ngay (Tổng quan sinh viên, phân loại, đợt rà soát
  thấy kết quả mới luôn); trang Báo cáo phân tích có thêm biểu đồ Đạt / Chưa đạt theo đợt.

## 5. Sao lưu – khôi phục

- Docker: `./scripts/backup.sh` (đặt cron 1h30 hằng ngày), khôi phục `./scripts/restore.sh backups/<thời điểm>`.
- Windows: `scripts\backup.ps1` (Task Scheduler), khôi phục `scripts\restore.ps1 -Dir backups\<thời điểm>`.
- Mỗi bản gồm 8 file `pg_dump` + media + `SHA256SUMS`; giữ 14 bản gần nhất.

## 6. Kiểm thử

```bash
./scripts/run_tests.sh            # Windows: powershell -ExecutionPolicy Bypass -File scripts\run_tests.ps1 – 245 kiểm thử, SQLite trong bộ nhớ
python tests/integration_test.py --admin admin:MATKHAU --sv MSSV:MATKHAU     # tích hợp trên hệ thống đang chạy
python tests/perf_test.py --admin admin:MATKHAU --users 20 --rounds 3         # hiệu năng (p50/p95)
```

## 7. Lệnh vận hành hữu ích

| Lệnh (thư mục service) | Tác dụng |
|---|---|
| `notification-service: python manage.py send_warnings --dry-run` | Xem SV sẽ bị cảnh báo |
| `notification-service: python manage.py send_warnings --force --muc-do HIGH` | Gửi ngay cho mức cao |
| `student-service: python manage.py tao_du_lieu_mau --so-luong 200` | Tạo SV mẫu (MSSV đầu 99) để thử |
| `student-service: python manage.py tao_du_lieu_mau --xoa` | Xoá toàn bộ SV mẫu |
