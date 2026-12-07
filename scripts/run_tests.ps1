# Chạy toàn bộ kiểm thử đơn vị / API (Windows):  powershell -ExecutionPolicy Bypass -File scripts\run_tests.ps1
$Root = Split-Path -Parent $PSScriptRoot
$env:PYTHONIOENCODING = "utf-8"; [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:DJANGO_TEST_SQLITE = "1"; if (-not $env:SECRET_KEY) { $env:SECRET_KEY = "test" }
$env:MEDIA_ROOT = Join-Path $env:TEMP "humg_test_media"
$loi = $false
foreach ($pair in "api-gateway:users","student-service:students","training-service:training,dangky","exam-service:exams","certificate-service:certificates","notification-service:notifications","cms-service:cms","report-service:reports") {
    $s, $app = $pair.Split(":")
    Write-Host "===== $s" -ForegroundColor Cyan
    Push-Location (Join-Path $Root $s)
    $apps = $app.Split(",")
    python manage.py test @apps --noinput -v 1
    if ($LASTEXITCODE -ne 0) { $loi = $true }
    Pop-Location
}
if ($loi) { Write-Host "CÓ KIỂM THỬ LỖI" -ForegroundColor Red; exit 1 } else { Write-Host "TẤT CẢ KIỂM THỬ ĐẠT" -ForegroundColor Green }
