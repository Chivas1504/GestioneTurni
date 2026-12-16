# Avvia l'eseguibile compilato con dati temporanei e Qt senza finestra, poi controlla il log.
param([Parameter(Mandatory)][string]$Exe, [Parameter(Mandatory)][string]$Versione)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$work = Join-Path $root ('build\smoke-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force -Path $work | Out-Null
$env:GESTIONE_TURNI_DATA_DIR = $work
$env:QT_QPA_PLATFORM = 'offscreen'
$process = Start-Process -FilePath $Exe -WindowStyle Hidden -PassThru -RedirectStandardError (Join-Path $work 'stderr.txt') -RedirectStandardOutput (Join-Path $work 'stdout.txt')
try {
    if ($process.WaitForExit(15000)) { throw "L'eseguibile si e chiuso all'avvio con codice $($process.ExitCode)" }
    $log = Join-Path $work 'logs\app.log'
    if (-not (Test-Path -LiteralPath $log)) { throw 'Log di avvio non trovato.' }
    $content = Get-Content -LiteralPath $log -Raw
    if ($content -notmatch [regex]::Escape("Avvio Gestione Turni $Versione")) { throw 'Versione errata nel log di avvio.' }
    if ($content -match 'CRITICAL|Eccezione non gestita') { throw 'Errore nel log di avvio.' }
    Write-Host "Avvio $Versione riuscito con dati isolati." -ForegroundColor Green
} finally {
    if (-not $process.HasExited) { $process.Kill(); $process.WaitForExit() }
    Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue
}
