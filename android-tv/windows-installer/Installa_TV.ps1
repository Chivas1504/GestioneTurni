param([switch]$VerifyOnly)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'FireTV-Helpers.ps1')
$script:Adb = Join-Path $PSScriptRoot 'strumenti\adb.exe'
$apkFiles = @(Get-ChildItem -LiteralPath $PSScriptRoot -Filter 'GestioneTurniTV-*.apk' -File)
$apk = if ($apkFiles.Count -eq 1) { $apkFiles[0].FullName } else { $null }
$script:Report = Join-Path $PSScriptRoot 'Esito_installazione_TV.txt'
$endpoint = $null
$exitCode = 0
$serverStarted = $false
try {
    Set-Content -LiteralPath $script:Report -Value ('Gestione Turni TV - ' + $(if ($apk) { [IO.Path]::GetFileName($apk) } else { 'APK non trovato' }) + ' - ' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss')) -Encoding UTF8
    Write-Host 'GESTIONE TURNI TV - INSTALLAZIONE GUIDATA' -ForegroundColor Cyan
    Write-Host 'Non servono Java, Android Studio o diritti amministratore.'
    $manifest = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'SHA256SUMS.json') -Raw | ConvertFrom-Json
    foreach ($entry in $manifest) {
        if ($entry.path -match '\.\.|^[/\\]|:') { throw 'Manifest del pacchetto non valido.' }
        $path = Join-Path $PSScriptRoot $entry.path
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw ('File mancante: ' + $entry.path + '. Estrarre tutto lo ZIP prima di avviare.') }
        if ((Get-FileSha256 $path) -ne $entry.sha256) { throw ('File incompleto o modificato: ' + $entry.path + '. Scaricare ed estrarre nuovamente lo ZIP.') }
    }
    if (-not $apk) { throw 'Nella cartella deve esserci un solo file GestioneTurniTV-*.apk. Estrarre di nuovo lo ZIP.' }
    if ($VerifyOnly) {
        $version = Invoke-Adb -Arguments @('version')
        if ($version.Code -ne 0) { throw 'ADB non si avvia su questo PC.' }
        Write-Host 'Pacchetto integro e ADB avviabile. Nessun collegamento alla TV eseguito.' -ForegroundColor Green
    } else {
        Write-Host "`nPrima: leggere LEGGIMI.txt e attivare Debug ADB sulla TV. PC e TV devono essere sulla stessa rete."
        $address = (Read-Host 'Inserisca indirizzo IP DELLA TV (esempio 192.168.1.50)').Trim()
        if (-not (Test-LocalIPv4 $address)) { throw 'Inserire solo un IPv4 privato della TV: 192.168.x.x, 10.x.x.x o 172.16-31.x.x. Senza http, porta o spazi.' }
        $endpoint = $address + ':5555'
        Write-Report ('TV: ' + $endpoint)
        $serverStarted = $true
        $server = Invoke-Adb -Arguments @('start-server')
        if ($server.Code -ne 0) { throw 'ADB non si e avviato. Inviare il report a Mattia.' }
        Install-FireTvApp -Endpoint $endpoint -ApkPath $apk
        Write-Host "`nINSTALLAZIONE COMPLETATA." -ForegroundColor Green
        Write-Host 'Sulla TV dovrebbe aprirsi Gestione Turni TV. Avvii Gestione Turni sul PC e controlli il display.'
        Write-Host 'Ora puo disattivare Debug ADB sulla TV: la app continuera a funzionare.'
        Write-Host 'Lasci TV e PC accesi per almeno due ore per verificare lo standby.'
    }
} catch {
    $exitCode = 1
    Write-Host ("`nOPERAZIONE NON COMPLETATA: " + $_.Exception.Message) -ForegroundColor Red
    if (Test-Path -LiteralPath $script:Report) { Write-Report ('ERRORE: ' + $_.Exception.Message) }
    Write-Host 'Invii a Mattia il file Esito_installazione_TV.txt e una foto di eventuali messaggi sulla TV.'
} finally {
    if ($serverStarted) {
        try {
            if ($endpoint) { $null = Invoke-Adb -Arguments @('disconnect', $endpoint) -TimeoutSeconds 5 }
            $null = Invoke-Adb -Arguments @('kill-server') -TimeoutSeconds 5
        } catch { }
    }
}
exit $exitCode
