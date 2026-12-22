# Windows PowerShell 5.1; no administrator rights or machine policy changes.
Set-StrictMode -Version Latest

function Test-LocalIPv4([string]$Address) {
    if ($Address -notmatch '^(0|[1-9][0-9]{0,2})\.(0|[1-9][0-9]{0,2})\.(0|[1-9][0-9]{0,2})\.(0|[1-9][0-9]{0,2})$') { return $false }
    $parts = @($Address.Split('.') | ForEach-Object { [int]$_ })
    if (@($parts | Where-Object { $_ -gt 255 }).Count) { return $false }
    return ($parts[0] -eq 10 -or ($parts[0] -eq 192 -and $parts[1] -eq 168) -or
        ($parts[0] -eq 172 -and $parts[1] -ge 16 -and $parts[1] -le 31))
}

function Write-Report([string]$Message) {
    Add-Content -LiteralPath $script:Report -Value $Message -Encoding UTF8
}

function Get-FileSha256([string]$Path) {
    $algorithm = [System.Security.Cryptography.SHA256]::Create()
    $stream = [System.IO.File]::OpenRead($Path)
    try { return ([System.BitConverter]::ToString($algorithm.ComputeHash($stream))).Replace('-', '') }
    finally { $stream.Dispose(); $algorithm.Dispose() }
}

function Invoke-Adb {
    param([string[]]$Arguments, [int]$TimeoutSeconds = 20)
    $info = New-Object System.Diagnostics.ProcessStartInfo
    $info.FileName = $script:Adb
    # Arguments come from fixed commands, a validated IP, and local file paths.
    $info.Arguments = ((@('-P', '5041') + $Arguments | ForEach-Object { '"' + $_.Replace('"', '\"') + '"' }) -join ' ')
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $process = New-Object System.Diagnostics.Process
    $process.StartInfo = $info
    try {
        [void]$process.Start()
        $stdout = $process.StandardOutput.ReadToEndAsync()
        $stderr = $process.StandardError.ReadToEndAsync()
        if (-not $process.WaitForExit($TimeoutSeconds * 1000)) {
            $process.Kill()
            $process.WaitForExit()
            throw "Il comando ADB non ha risposto entro $TimeoutSeconds secondi."
        }
        $output = ($stdout.GetAwaiter().GetResult() + "`r`n" + $stderr.GetAwaiter().GetResult()).Trim()
        Write-Report $output
        return [pscustomobject]@{ Code = $process.ExitCode; Output = $output }
    } finally { $process.Dispose() }
}

function Get-InstallExplanation([string]$Output) {
    switch -Regex ($Output) {
        'INSTALL_FAILED_UPDATE_INCOMPATIBLE|INSTALL_PARSE_FAILED_INCONSISTENT_CERTIFICATES' {
            return 'Esiste una app con lo stesso nome tecnico ma una firma diversa. Non e stata disinstallata: inviare il report a Mattia.'
        }
        'INSTALL_FAILED_VERSION_DOWNGRADE' {
            return 'Sulla TV risulta una versione piu recente. Non e stato forzato alcun downgrade: inviare il report a Mattia.'
        }
        'INSTALL_FAILED_OLDER_SDK' {
            return 'Il sistema della TV e troppo vecchio per questo APK. Inviare il report a Mattia.'
        }
        'INSTALL_FAILED_USER_RESTRICTED|INSTALL_FAILED_VERIFICATION_FAILURE|blocked|not allowed' {
            return 'La TV ha rifiutato la installazione. Controllare le autorizzazioni nelle opzioni sviluppatore e i messaggi sulla TV; inviare il report.'
        }
        'INSTALL_FAILED_INSUFFICIENT_STORAGE' {
            return 'Spazio insufficiente sulla TV. Liberare spazio dalle impostazioni e riprovare.'
        }
        'INSTALL_PARSE_FAILED|INSTALL_FAILED_INVALID_APK|INSTALL_FAILED_NO_MATCHING_ABIS' {
            return 'La TV non riesce a interpretare questo APK. Il codice preciso e nel report: inviarlo a Mattia.'
        }
        default { return 'Installazione non riuscita. Il report contiene il messaggio originale da inviare a Mattia.' }
    }
}

function Install-FireTvApp {
    param([string]$Endpoint, [string]$ApkPath)
    Write-Host "`n1/4 - Collegamento alla TV..." -ForegroundColor Cyan
    $result = Invoke-Adb -Arguments @('connect', $Endpoint)
    Write-Host $result.Output
    $authorized = $false
    for ($attempt = 0; $attempt -le 3; $attempt++) {
        $state = Invoke-Adb -Arguments @('-s', $Endpoint, 'get-state')
        if ($state.Code -eq 0 -and $state.Output.Trim() -eq 'device') { $authorized = $true; break }
        if ($attempt -eq 3) { break }
        Write-Host 'Guardi la TV: se compare la richiesta di debug, prema Consenti con il telecomando.' -ForegroundColor Yellow
        [void](Read-Host 'Dopo aver autorizzato, prema Invio sul PC (oppure Ctrl+C per interrompere)')
        $result = Invoke-Adb -Arguments @('connect', $Endpoint)
    }
    if (-not $authorized) {
        throw 'La TV non e collegata o non ha autorizzato il PC. Verificare IP, stessa rete e Debug ADB attivo. Nessuna app e stata installata.'
    }
    Write-Host "`n2/4 - Controllo modello e versione della TV..." -ForegroundColor Cyan
    foreach ($property in @('ro.product.manufacturer', 'ro.product.model', 'ro.build.version.release', 'ro.build.version.sdk')) {
        Write-Report $property
        $value = Invoke-Adb -Arguments @('-s', $Endpoint, 'shell', 'getprop', $property)
        if ($value.Code -ne 0) { throw 'Impossibile leggere la versione della TV. Inviare il report a Mattia.' }
        if ($property -eq 'ro.build.version.sdk') {
            $sdk = 0
            if (-not [int]::TryParse($value.Output.Trim(), [ref]$sdk)) { throw 'Versione di sistema non riconosciuta. Inviare il report a Mattia.' }
            if ($sdk -lt 23) { throw 'Sistema troppo vecchio: serve API Android 23 o successiva. Nessuna installazione tentata.' }
        }
        Write-Host ($property + ': ' + $value.Output)
    }
    Write-Host ("`n3/4 - Installazione di " + [IO.Path]::GetFileNameWithoutExtension($ApkPath) + "...") -ForegroundColor Cyan
    Write-Report 'Installazione: aggiorna mantenendo i dati; nessuna disinstallazione o modifica allo standby.'
    $installed = Invoke-Adb -Arguments @('-s', $Endpoint, 'install', '-r', '--no-streaming', $ApkPath) -TimeoutSeconds 120
    if ($installed.Code -ne 0 -or $installed.Output -notmatch '(?m)^Success\s*$') {
        throw (Get-InstallExplanation $installed.Output)
    }
    # Permette alla app di aggiornarsi da sola dal menu (Controlla aggiornamenti), senza ADB in futuro.
    $permission = Invoke-Adb -Arguments @('-s', $Endpoint, 'shell', 'appops', 'set', 'it.gestioneturni.tv', 'REQUEST_INSTALL_PACKAGES', 'allow')
    if ($permission.Code -ne 0) {
        Write-Host 'Permesso di aggiornamento non impostato: la app lo chiedera al primo aggiornamento.' -ForegroundColor Yellow
    }
    Write-Host "`n4/4 - Apertura della app sulla TV..." -ForegroundColor Cyan
    $launched = Invoke-Adb -Arguments @('-s', $Endpoint, 'shell', 'am', 'start', '-W', '-n', 'it.gestioneturni.tv/.MainActivity')
    if ($launched.Code -ne 0 -or $launched.Output -match '(?i)error:|exception|unable to resolve') {
        throw 'APK installato, ma apertura automatica non riuscita. Aprire Gestione Turni TV da Impostazioni > Applicazioni > Gestisci applicazioni installate. Inviare il report se non parte.'
    }
    Write-Report 'ESITO: APK installato e comando di apertura accettato. Connessione al PC e standby richiedono la prova sulla TV.'
}
