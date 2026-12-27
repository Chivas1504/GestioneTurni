# Esegue tutti i test automatici del progetto. Nessun dispositivo reale viene contattato.
#   .\scripts\test_tutto.ps1
# 'Continue': i messaggi su stderr dei programmi esterni non sono errori; conta il codice di uscita.
$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot
# Ambiente Python: fuori da OneDrive (%USERPROFILE%\.venvs\GestioneTurni), altrimenti .venv nel progetto.
$python = @((Join-Path $env:USERPROFILE '.venvs\GestioneTurni\Scripts\python.exe'), (Join-Path $root '.venv\Scripts\python.exe')) |
    Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $python) { $python = 'python' }

Write-Host '== Controllo del codice (ruff)' -ForegroundColor Cyan
& $python -m ruff --version *> $null
if ($LASTEXITCODE -eq 0) {
    & $python -m ruff check (Join-Path $root 'main.py') (Join-Path $root 'app') (Join-Path $root 'tests')
    if ($LASTEXITCODE -ne 0) { throw 'Il controllo del codice ha trovato errori.' }
} else { Write-Warning 'ruff non installato (pip install ruff nell''ambiente Python): controllo saltato.' }

Write-Host '== Test programma PC (Python)' -ForegroundColor Cyan
& $python -B -m unittest discover -s (Join-Path $root 'tests') -p 'test_*.py'
if ($LASTEXITCODE -ne 0) { throw 'Test Python non superati.' }

Write-Host '== Test display sala d''attesa (Node)' -ForegroundColor Cyan
if (Get-Command node -ErrorAction SilentlyContinue) {
    & node (Join-Path $root 'tests\test_display.cjs')
    if ($LASTEXITCODE -ne 0) { throw 'Test display non superati.' }
} else { Write-Warning 'Node.js non installato: test display saltato.' }

Write-Host '== Test installer TV (PowerShell)' -ForegroundColor Cyan
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'android-tv\tests\test_windows_installer.ps1')
if ($LASTEXITCODE -ne 0) { throw 'Test installer TV non superati.' }

Write-Host "`nTutti i test superati." -ForegroundColor Green
