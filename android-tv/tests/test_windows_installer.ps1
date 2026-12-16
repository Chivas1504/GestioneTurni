$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '../windows-installer/FireTV-Helpers.ps1')
function Assert-True($Value, [string]$Message) { if (-not $Value) { throw $Message } }
foreach ($ip in @('192.168.1.50', '10.0.0.3', '172.16.1.2', '172.31.255.254')) {
    Assert-True (Test-LocalIPv4 $ip) "Indirizzo valido rifiutato: $ip"
}
foreach ($ip in @('', '8.8.8.8', '127.0.0.1', '192.168.1.999', '192.168.01.2', '192.168.1.2:5555', '192.168.1.2 & calc', 'http://192.168.1.2')) {
    Assert-True (-not (Test-LocalIPv4 $ip)) "Indirizzo non valido accettato: $ip"
}
function Write-Report([string]$Message) { }
function Read-Host([string]$Prompt) { return '' }
function Invoke-Adb {
    param([string[]]$Arguments, [int]$TimeoutSeconds = 20)
    $script:Calls += ,$Arguments
    $code = 0
    $text = 'OK'
    if ($Arguments -contains 'get-state') {
        if ($script:Scenario -eq 'unauthorized') { $code = 1; $text = 'error: device unauthorized' }
        else { $text = 'device' }
    } elseif ($Arguments -contains 'getprop') {
        if ($Arguments[-1] -eq 'ro.build.version.sdk') {
            $text = if ($script:Scenario -eq 'old-sdk') { '22' } else { '28' }
        } else { $text = 'Xiaomi Fire TV' }
    } elseif ($Arguments -contains 'install') {
        if ($script:Scenario -eq 'signature') { $code = 1; $text = 'Failure [INSTALL_FAILED_UPDATE_INCOMPATIBLE]' }
        elseif ($script:Scenario -eq 'blocked') { $code = 1; $text = 'Failure [INSTALL_FAILED_USER_RESTRICTED]' }
        else { $text = 'Success' }
    } elseif ($Arguments -contains 'am') {
        if ($script:Scenario -eq 'launch-failed') { $text = 'Error: Activity class does not exist.' }
        else { $text = 'Status: ok' }
    }
    return [pscustomobject]@{Code=$code; Output=$text}
}
foreach ($scenario in @('success', 'unauthorized', 'old-sdk', 'signature', 'blocked', 'launch-failed')) {
    $script:Scenario = $scenario
    $script:Calls = @()
    $caught = ''
    try { Install-FireTvApp -Endpoint '192.168.1.50:5555' -ApkPath 'C:\cartella con spazi\GestioneTurniTV-1.1.1.apk' }
    catch { $caught = $_.Exception.Message }
    Assert-True (($scenario -eq 'success') -eq ($caught -eq '')) "Esito imprevisto: $scenario / $caught"
    $installs = @($script:Calls | Where-Object { $_ -contains 'install' })
    if ($scenario -in @('unauthorized', 'old-sdk')) { Assert-True ($installs.Count -eq 0) 'Installazione tentata senza autorizzazione o SDK compatibile' }
    else { Assert-True ($installs.Count -eq 1) 'Installazione mancante o ripetuta' }
    foreach ($call in $script:Calls) {
        Assert-True (-not ($call -contains 'uninstall')) 'Non deve disinstallare applicazioni'
        Assert-True (-not ($call -contains 'settings')) 'Non deve modificare impostazioni del sistema'
        if ($call[0] -ne 'connect') { Assert-True ($call[0] -eq '-s' -and $call[1] -eq '192.168.1.50:5555') 'Comando senza TV esplicitamente selezionata' }
    }
}
Write-Output 'OK: IP validati e 6 scenari guidati verificati, nessuna TV reale contattata.'
