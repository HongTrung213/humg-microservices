# Khôi phục:  powershell -ExecutionPolicy Bypass -File scripts\restore.ps1 -Dir backups\20261130_013000
param([Parameter(Mandatory=$true)][string]$Dir, [string]$PgUser = "postgres", [string]$PgPassword = $env:PGPASSWORD)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$PgRestore = (Get-ChildItem "C:\Program Files\PostgreSQL\*\bin\pg_restore.exe" -ErrorAction SilentlyContinue | Select-Object -Last 1).FullName
if ($PgPassword) { $env:PGPASSWORD = $PgPassword }
$ok = Read-Host "Ghi đè toàn bộ dữ liệu bằng bản $Dir ? Gõ YES để tiếp tục"
if ($ok -ne "YES") { Write-Host "Đã hủy"; exit 1 }
Get-ChildItem $Dir -Filter "humg_*.dump" | ForEach-Object {
    $db = $_.BaseName
    Write-Host "pg_restore $db"
    & $PgRestore -U $PgUser -h localhost --clean --if-exists --no-owner --role=$db -d $db $_.FullName
}
$zip = Join-Path $Dir "media.zip"
if (Test-Path $zip) { Expand-Archive -Path $zip -DestinationPath $Root -Force }
Write-Host "Khôi phục xong – khởi động lại các service." -ForegroundColor Green
