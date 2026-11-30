# Sao lưu 8 CSDL PostgreSQL + thư mục _media trên Windows (cài đặt không dùng Docker).
#   powershell -ExecutionPolicy Bypass -File scripts\backup.ps1
# Đặt lịch hằng ngày: Task Scheduler -> chạy lệnh trên lúc 1:30 sáng.
param([int]$Keep = 14, [string]$PgUser = "postgres", [string]$PgPassword = $env:PGPASSWORD)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$PgDump = (Get-ChildItem "C:\Program Files\PostgreSQL\*\bin\pg_dump.exe" -ErrorAction SilentlyContinue | Select-Object -Last 1).FullName
if (-not $PgDump) { throw "Không tìm thấy pg_dump.exe" }
if ($PgPassword) { $env:PGPASSWORD = $PgPassword }
$Stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$Dir = Join-Path $Root "backups\$Stamp"
New-Item -ItemType Directory -Force -Path $Dir | Out-Null
$Dbs = "humg_gateway","humg_student","humg_training","humg_exam","humg_certificate","humg_notification","humg_cms","humg_report"
foreach ($db in $Dbs) {
    Write-Host "pg_dump $db"
    & $PgDump -U $PgUser -h localhost -Fc -d $db -f (Join-Path $Dir "$db.dump")
    if ($LASTEXITCODE -ne 0) { throw "pg_dump $db lỗi" }
}
$Media = Join-Path $Root "_media"
if (Test-Path $Media) { Compress-Archive -Path $Media -DestinationPath (Join-Path $Dir "media.zip") -Force }
Get-ChildItem $Dir -File | Get-FileHash -Algorithm SHA256 | ForEach-Object { "$($_.Hash)  $(Split-Path $_.Path -Leaf)" } | Set-Content (Join-Path $Dir "SHA256SUMS")
Write-Host "Đã sao lưu vào $Dir" -ForegroundColor Green
Get-ChildItem (Join-Path $Root "backups") -Directory | Sort-Object Name -Descending | Select-Object -Skip $Keep | Remove-Item -Recurse -Force
