param(
    [switch]$Uninstall
)

$ErrorActionPreference = "Stop"

$AppName = "ClipSnap"
$AppVersion = "1.0.0"
$InstallDir = Join-Path $env:LOCALAPPDATA "Programs\$AppName"
$ExePath = Join-Path $InstallDir "ClipSnap.exe"
$StartMenuShortcut = Join-Path ([Environment]::GetFolderPath("Programs")) "$AppName.lnk"
$DesktopShortcut = Join-Path ([Environment]::GetFolderPath("Desktop")) "$AppName.lnk"
$UninstallRegPath = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\$AppName"

function Stop-RunningClipSnap {
    Get-Process -Name "ClipSnap" -ErrorAction SilentlyContinue | ForEach-Object {
        Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue
    }
    Start-Sleep -Milliseconds 300
}

if ($Uninstall) {
    Write-Host "Menghapus instalasi $AppName..." -ForegroundColor Yellow
    Stop-RunningClipSnap
    if (Test-Path $StartMenuShortcut) { Remove-Item -Force $StartMenuShortcut }
    if (Test-Path $DesktopShortcut) { Remove-Item -Force $DesktopShortcut }
    if (Test-Path $UninstallRegPath) { Remove-Item -Recurse -Force $UninstallRegPath }
    if (Test-Path $InstallDir) { Remove-Item -Recurse -Force $InstallDir }
    Write-Host "$AppName berhasil dihapus dari komputer." -ForegroundColor Green
    exit 0
}

$SourceDir = Join-Path $PSScriptRoot "dist\ClipSnap"
if (-not (Test-Path (Join-Path $SourceDir "ClipSnap.exe"))) {
    throw "Build tidak ditemukan di '$SourceDir'. Jalankan build.py terlebih dahulu."
}

Write-Host "Menginstal $AppName ke $InstallDir ..." -ForegroundColor Cyan
Stop-RunningClipSnap

if (Test-Path $InstallDir) {
    Remove-Item -Recurse -Force $InstallDir
}
New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null
Copy-Item -Path (Join-Path $SourceDir "*") -Destination $InstallDir -Recurse -Force

# Salin script uninstaller ke folder instalasi agar bisa di-uninstall dari Windows Settings
Copy-Item -Path $PSCommandPath -Destination (Join-Path $InstallDir "install_clipsnap.ps1") -Force

$WshShell = New-Object -ComObject WScript.Shell
foreach ($ShortcutPath in @($StartMenuShortcut, $DesktopShortcut)) {
    $Shortcut = $WshShell.CreateShortcut($ShortcutPath)
    $Shortcut.TargetPath = $ExePath
    $Shortcut.WorkingDirectory = $InstallDir
    $Shortcut.IconLocation = "$ExePath,0"
    $Shortcut.Description = "ClipSnap - Clipboard & Quick Snippet Manager"
    $Shortcut.Save()
}

# Daftarkan ke Windows Installed Apps (Add/Remove Programs per-user)
New-Item -Path $UninstallRegPath -Force | Out-Null
Set-ItemProperty -Path $UninstallRegPath -Name "DisplayName" -Value $AppName
Set-ItemProperty -Path $UninstallRegPath -Name "DisplayVersion" -Value $AppVersion
Set-ItemProperty -Path $UninstallRegPath -Name "Publisher" -Value "ClipSnap"
Set-ItemProperty -Path $UninstallRegPath -Name "DisplayIcon" -Value "$ExePath,0"
Set-ItemProperty -Path $UninstallRegPath -Name "InstallLocation" -Value $InstallDir
Set-ItemProperty -Path $UninstallRegPath -Name "UninstallString" -Value "powershell.exe -ExecutionPolicy Bypass -File `"$InstallDir\install_clipsnap.ps1`" -Uninstall"
Set-ItemProperty -Path $UninstallRegPath -Name "NoModify" -Value 1 -Type DWord
Set-ItemProperty -Path $UninstallRegPath -Name "NoRepair" -Value 1 -Type DWord

Write-Host ""
Write-Host "$AppName berhasil diinstal!" -ForegroundColor Green
Write-Host "Lokasi instalasi : $InstallDir"
Write-Host "Shortcut dibuat  : Start Menu & Desktop"
Write-Host "Terdaftar di     : Windows Installed Apps"
