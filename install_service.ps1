# Run from an elevated PowerShell session.
$ErrorActionPreference = 'Stop'

function Invoke-CheckedCommand {
    param(
        [string]$FilePath,
        [string[]]$Arguments,
        [string]$FailureMessage
    )
    & $FilePath @Arguments
    $exitCode = $LASTEXITCODE
    if ($exitCode -ne 0) {
        throw "$FailureMessage (exit code $exitCode)."
    }
}

$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Open PowerShell using Run as administrator.'
}
$dir = $PSScriptRoot
$service = 'PrintServer9100'
$nssm = Join-Path $dir 'nssm.exe'
if (-not (Test-Path $nssm)) {
    $nssm = (Get-ChildItem -Path (Join-Path $dir 'nssm') -Filter nssm.exe -Recurse -ErrorAction SilentlyContinue | Where-Object { $_.FullName -match 'win64' } | Select-Object -First 1 -ExpandProperty FullName)
}
if (-not $nssm -or -not (Test-Path $nssm)) { throw 'NSSM not found. Copy win64\nssm.exe to this folder and retry.' }
Write-Host 'Installed Windows printer queues:'
Get-Printer | Select-Object Name,PortName | Format-Table -AutoSize
$printer = Read-Host 'Enter the EXACT Windows printer name (including spaces)'
if ([string]::IsNullOrWhiteSpace($printer)) { throw 'Printer name is required.' }
if (-not (Get-Printer -Name $printer -ErrorAction SilentlyContinue)) { throw "Printer not found: $printer" }
$allowedInput = Read-Host 'Allowed client IPs or CIDRs, comma separated (blank allows all clients reachable through the firewall)'
$allowedClients = @()
if (-not [string]::IsNullOrWhiteSpace($allowedInput)) {
    $allowedClients = @($allowedInput.Split(',') | ForEach-Object { $_.Trim() } | Where-Object { $_ })
}
$pythonOutput = & py -c 'import sys; print(sys.executable)' 2>&1
if ($LASTEXITCODE -ne 0) { throw 'Could not locate Python using the py launcher.' }
$python = ($pythonOutput | Select-Object -Last 1).ToString().Trim()
if (-not (Test-Path $python)) { throw "Python executable was not found: $python" }
& $python -c 'import win32print' | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'pywin32 is missing for this Python. Run: py -m pip install pywin32' }
if ($allowedClients.Count -gt 0) {
    & $python -c 'import ipaddress, sys; [ipaddress.ip_network(value, strict=False) for value in sys.argv[1:]]' @allowedClients
    if ($LASTEXITCODE -ne 0) { throw 'One or more allowed client IPs or CIDRs are invalid.' }
}
$server = Join-Path $dir 'server.py'
$parameters = '"' + $server + '" --printer "' + $printer + '" --host 0.0.0.0 --port 9100'
foreach ($allowedClient in $allowedClients) {
    $parameters += ' --allow ' + $allowedClient
}
$existing = Get-Service -Name $service -ErrorAction SilentlyContinue
if ($existing) {
    Write-Host "Service $service already exists. Updating NSSM parameters..."
    if ($existing.Status -ne 'Stopped') { Stop-Service -Name $service -Force; Start-Sleep -Seconds 2 }
} else {
    Invoke-CheckedCommand $nssm @('install', $service, $python, $parameters) 'NSSM failed to install the Windows service'
}
Invoke-CheckedCommand $nssm @('set', $service, 'Application', $python) 'Could not set NSSM Application'
Invoke-CheckedCommand $nssm @('set', $service, 'AppDirectory', $dir) 'Could not set NSSM AppDirectory'
Invoke-CheckedCommand $nssm @('set', $service, 'AppParameters', $parameters) 'Could not set NSSM AppParameters'
Invoke-CheckedCommand $nssm @('set', $service, 'AppStdout', (Join-Path $dir 'stdout.log')) 'Could not set NSSM AppStdout'
Invoke-CheckedCommand $nssm @('set', $service, 'AppStderr', (Join-Path $dir 'stderr.log')) 'Could not set NSSM AppStderr'
Invoke-CheckedCommand $nssm @('set', $service, 'AppRotateFiles', '1') 'Could not set NSSM AppRotateFiles'
Invoke-CheckedCommand $nssm @('set', $service, 'AppRotateOnline', '1') 'Could not set NSSM AppRotateOnline'
Invoke-CheckedCommand $nssm @('set', $service, 'AppRotateBytes', '1048576') 'Could not set NSSM AppRotateBytes'
Invoke-CheckedCommand $nssm @('set', $service, 'Start', 'SERVICE_AUTO_START') 'Could not set automatic service startup'
Invoke-CheckedCommand $nssm @('set', $service, 'AppExit', 'Default', 'Restart') 'Could not configure service restart behavior'
Invoke-CheckedCommand 'sc.exe' @('config', $service, 'depend=', 'Spooler') 'Could not set the Spooler service dependency'
Invoke-CheckedCommand 'sc.exe' @('failure', $service, 'reset=', '86400', 'actions=', 'restart/5000/restart/5000/restart/5000') 'Could not set service failure actions'
Write-Host "Service configured for printer: $printer"
Write-Host "Python: $python"
if ($allowedClients.Count -gt 0) {
    Write-Host "Allowed clients: $($allowedClients -join ', ')"
} else {
    Write-Warning 'No client IP/CIDR allowlist configured. Access relies on the Windows firewall.'
}
Write-Host 'IMPORTANT: stop any manual server.py instance or scheduled startup task using TCP 9100 before starting the service.'
Write-Host "Start with: Start-Service $service"
Write-Host "Check with: Get-Service $service; Get-NetTCPConnection -LocalPort 9100 -State Listen"
Write-Host 'If it fails, check C:\impre\stderr.log (or the folder where this script is stored).'
