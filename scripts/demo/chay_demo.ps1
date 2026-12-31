# Chạy DEMO phần mềm quản lý chuẩn đầu ra trên máy Windows, với CSDL riêng (SQLite trong thư mục demo_db),
# KHÔNG đụng CSDL PostgreSQL thật. Dữ liệu và màn hình giống bộ ảnh trong báo cáo.
#
#   powershell -ExecutionPolicy Bypass -File scripts\demo\chay_demo.ps1            # chạy demo (lần đầu tự tạo dữ liệu)
#   powershell -ExecutionPolicy Bypass -File scripts\demo\chay_demo.ps1 -LamMoi    # xoá demo cũ, tạo lại từ đầu
#   powershell -ExecutionPolicy Bypass -File scripts\demo\chay_demo.ps1 -Dung      # tắt 8 cửa sổ dịch vụ demo
#
# Trước khi chạy: tắt các dịch vụ đang chạy (cổng 8000–8007 phải trống). Nếu dùng môi trường ảo (venv),
# kích hoạt nó trước, hoặc truyền -Python "D:\duong\dan\python.exe".
param(
    [switch]$LamMoi,
    [switch]$Dung,
    [string]$Python = ""
)

$ErrorActionPreference = "Continue"   # lỗi của lệnh python được kiểm tra bằng mã thoát
$Root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$Demo = Join-Path $Root "demo_db"
$PidFile = Join-Path $Demo "pids.txt"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONIOENCODING = "utf-8"

$DichVu = @(
    @{ Ten = "student-service";      Cong = 8001 },
    @{ Ten = "training-service";     Cong = 8002 },
    @{ Ten = "exam-service";         Cong = 8003 },
    @{ Ten = "certificate-service";  Cong = 8004 },
    @{ Ten = "notification-service"; Cong = 8005 },
    @{ Ten = "cms-service";          Cong = 8006 },
    @{ Ten = "report-service";       Cong = 8007 },
    @{ Ten = "api-gateway";          Cong = 8000 }
)

function Cong-Mo([int]$Cong) {
    $c = New-Object System.Net.Sockets.TcpClient
    try { $c.Connect("127.0.0.1", $Cong); return $true } catch { return $false } finally { $c.Close() }
}

function Dung-Demo {
    if (Test-Path $PidFile) {
        foreach ($id in Get-Content $PidFile) {
            if ($id) { & taskkill /PID $id /T /F 2>$null | Out-Null }
        }
        Remove-Item $PidFile -Force
        Start-Sleep -Seconds 2
        Write-Host "Đã tắt các dịch vụ demo." -ForegroundColor Green
    } else {
        Write-Host "Không thấy dịch vụ demo nào đang chạy (chưa có $PidFile)."
    }
}

function Chay([string]$ThuMuc, [string[]]$ThamSo) {
    Push-Location (Join-Path $Root $ThuMuc)
    try {
        & $script:Py manage.py @ThamSo
        if ($LASTEXITCODE -ne 0) { throw "Lỗi khi chạy 'python manage.py $($ThamSo -join ' ')' ở $ThuMuc" }
    } finally { Pop-Location }
}

function Mo-DichVu($dv) {
    $tieuDe = "HUMG demo - $($dv.Ten) :$($dv.Cong)"
    $lenh = "`$host.UI.RawUI.WindowTitle = '$tieuDe'; & '$script:Py' manage.py runserver 127.0.0.1:$($dv.Cong) --noreload"
    $p = Start-Process powershell.exe -ArgumentList "-NoExit", "-Command", $lenh `
        -WorkingDirectory (Join-Path $Root $dv.Ten) -PassThru
    Add-Content -Path $PidFile -Value $p.Id
}

function Cho-Cong([int]$Cong, [string]$Ten) {
    for ($i = 0; $i -lt 120; $i++) {
        if (Cong-Mo $Cong) { return }
        Start-Sleep -Seconds 1
    }
    throw "$Ten (cổng $Cong) chưa chạy được sau 2 phút - xem lỗi trong cửa sổ '$Ten'."
}

# ---------------------------------------------------------------- tắt / làm mới
if ($Dung) { Dung-Demo; exit 0 }
if ($LamMoi) {
    Dung-Demo
    if (Test-Path $Demo) { Remove-Item $Demo -Recurse -Force -ErrorAction Stop; Write-Host "Đã xoá dữ liệu demo cũ." }
}

# ---------------------------------------------------------------- Python
if ($Python) { $script:Py = $Python }
elseif (Test-Path (Join-Path $Root "venv\Scripts\python.exe")) { $script:Py = Join-Path $Root "venv\Scripts\python.exe" }
elseif (Test-Path (Join-Path $Root ".venv\Scripts\python.exe")) { $script:Py = Join-Path $Root ".venv\Scripts\python.exe" }
else { $script:Py = "python" }
Write-Host "Python: $script:Py" -ForegroundColor Cyan

# ---------------------------------------------------------------- cổng phải trống
$dangDung = @($DichVu | Where-Object { Cong-Mo $_.Cong } | ForEach-Object { "$($_.Ten) (cổng $($_.Cong))" })
if ($dangDung.Count -gt 0) {
    Write-Host "Các cổng sau đang có chương trình chạy, hãy tắt trước (Ctrl+C ở cửa sổ đó) rồi chạy lại:" -ForegroundColor Red
    $dangDung | ForEach-Object { Write-Host "  - $_" }
    Write-Host "Nếu là demo đang chạy: thêm -Dung để tắt."
    exit 1
}

# ---------------------------------------------------------------- môi trường demo (chỉ trong phiên này)
New-Item -ItemType Directory -Force -Path $Demo | Out-Null
if (Test-Path $PidFile) { Remove-Item $PidFile -Force }
$env:DEMO_DB_DIR = $Demo                       # 8 dịch vụ dùng SQLite trong demo_db thay cho PostgreSQL
$env:MEDIA_ROOT = Join-Path $Demo "media"      # ảnh tin tức, file tải lên của demo
$env:DEBUG = "True"
$env:ALLOWED_HOSTS = "localhost,127.0.0.1"

Write-Host "`n[1/4] Tạo / cập nhật CSDL demo cho 8 dịch vụ..." -ForegroundColor Cyan
foreach ($dv in $DichVu) {
    Write-Host "  - $($dv.Ten)"
    Chay $dv.Ten @("migrate", "--noinput", "-v", "0")
}
Chay "student-service" @("seed_khoa_nganh_humg")

Write-Host "`n[2/4] Mở 7 dịch vụ (mỗi dịch vụ một cửa sổ, đừng đóng)..." -ForegroundColor Cyan
foreach ($dv in $DichVu | Where-Object { $_.Ten -ne "api-gateway" }) { Mo-DichVu $dv }
foreach ($dv in $DichVu | Where-Object { $_.Ten -ne "api-gateway" }) { Cho-Cong $dv.Cong $dv.Ten }

Write-Host "`n[3/4] Nạp dữ liệu demo (lần đầu khoảng 20 giây)..." -ForegroundColor Cyan
Chay "api-gateway" @("du_lieu_demo")

Write-Host "`n[4/4] Mở cổng web api-gateway..." -ForegroundColor Cyan
Mo-DichVu ($DichVu | Where-Object { $_.Ten -eq "api-gateway" })
Cho-Cong 8000 "api-gateway"

Write-Host "`nDEMO ĐÃ SẴN SÀNG: http://localhost:8000" -ForegroundColor Green
Write-Host "Mật khẩu chung: Cfi#Humg2026"
Write-Host "  demo_canbo   Cán bộ Trung tâm          demo_quantri  Quản trị hệ thống"
Write-Host "  demo_phongdt Phòng Đào tạo             demo_khoa     Cán bộ khoa CNTT"
Write-Host "  demo_cvht    Cố vấn học tập DCCNTT68A  demo_ctsv     Phòng CTCT-SV"
Write-Host "  2391040012   SV Trần Đức Huy (nhập kết quả trực tiếp)   2391050001  SV Nguyễn Minh Anh"
Write-Host "  2694010007   SV Lê Thu Trang (TATC)                     2591060021  SV Phạm Quang Khải (chọn nhóm)"
Write-Host "File nhập trực tiếp khi demo: scripts\demo\file_mau\0_NHAP_TRUC_TIEP_KQ_CDR_NN_Dot_I_2026-2027.xlsx"
Write-Host "Tắt demo: powershell -ExecutionPolicy Bypass -File scripts\demo\chay_demo.ps1 -Dung"
Start-Process "http://localhost:8000"
