# Compila il programma PC e crea l'installer in Installer\Setup_GestioneTurni_vX.Y.Z.exe
# La versione si cambia SOLO in app\version.py.
#   .\scripts\build_windows.ps1            (test + exe + prova di avvio + installer)
#   .\scripts\build_windows.ps1 -SaltaTest
#   .\scripts\build_windows.ps1 -CartellaInstaller build\prova   (non tocca Installer\)
param([switch]$SaltaTest, [string]$CartellaInstaller)
# 'Continue': i messaggi su stderr dei programmi esterni non sono errori; conta il codice di uscita.
$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot
# Ambiente Python: fuori da OneDrive (%USERPROFILE%\.venvs\GestioneTurni), altrimenti .venv nel progetto.
$python = @((Join-Path $env:USERPROFILE '.venvs\GestioneTurni\Scripts\python.exe'), (Join-Path $root '.venv\Scripts\python.exe')) |
    Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $python) { throw 'Ambiente Python non trovato: creare con  python -m venv "%USERPROFILE%\.venvs\GestioneTurni"  e installare  pip install -r requirements.txt' }
$iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe", "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") |
    Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $iscc) { throw 'Inno Setup 6 non trovato.' }

$version = ([regex]::Match((Get-Content -LiteralPath (Join-Path $root 'app\version.py') -Raw), 'APP_VERSION\s*=\s*"([0-9]+\.[0-9]+\.[0-9]+)"')).Groups[1].Value
if (-not $version) { throw 'APP_VERSION non trovato in app\version.py.' }
Write-Host "Gestione Turni $version" -ForegroundColor Cyan

if (-not $SaltaTest) { & (Join-Path $PSScriptRoot 'test_tutto.ps1') }

Write-Host '== PyInstaller' -ForegroundColor Cyan
# File intermedi fuori da OneDrive: occupano spazio nel cloud e OneDrive puo' bloccarne la cancellazione (--clean).
$dist = Join-Path $env:TEMP 'GestioneTurni-dist'
$work = Join-Path $env:TEMP 'GestioneTurni-pyinstaller'
& $python -m PyInstaller --noconfirm --clean --distpath $dist --workpath $work (Join-Path $root 'packaging\GestioneTurni.spec')
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller non riuscito.' }
$exe = Join-Path $dist 'GestioneTurni\GestioneTurni.exe'

Write-Host '== Prova di avvio dell''eseguibile' -ForegroundColor Cyan
& (Join-Path $PSScriptRoot 'smoke_windows.ps1') -Exe $exe -Versione $version

Write-Host '== Inno Setup' -ForegroundColor Cyan
if (-not $CartellaInstaller) { $CartellaInstaller = Join-Path $root 'Installer' }
if (-not [IO.Path]::IsPathRooted($CartellaInstaller)) { $CartellaInstaller = Join-Path $root $CartellaInstaller }
$CartellaInstaller = [IO.Path]::GetFullPath($CartellaInstaller)
& $iscc "/O$CartellaInstaller" "/DMyAppVersion=$version" "/DMySourceDir=$(Split-Path -Parent $exe)" (Join-Path $root 'packaging\Installer.iss')
if ($LASTEXITCODE -ne 0) { throw 'Inno Setup non riuscito.' }
$setup = Join-Path $CartellaInstaller "Setup_GestioneTurni_v$version.exe"
$hash = (Get-FileHash -LiteralPath $setup -Algorithm SHA256).Hash
Write-Host "`nInstaller pronto: $setup" -ForegroundColor Green
Write-Host "SHA-256: $hash"
