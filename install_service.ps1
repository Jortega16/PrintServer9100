# Run from an elevated PowerShell session.
$ErrorActionPreference = 'Stop'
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
$python = (& py -c 'import sys; print(sys.executable)' 2>&1 | Select-Object -Last 1).ToString().Trim()
if (-not (Test-Path $python)) { throw "Python executable was not found: $python" }
& $python -c 'import win32print' | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'pywin32 is missing for this Python. Run: py -m pip install pywin32' }
$server = Join-Path $dir 'server.py'
$parameters = '"' + $server + '" --printer "' + $printer + '" --host 0.0.0.0 --port 9100'
$existing = Get-Service -Name $service -ErrorAction SilentlyContinue
if ($existing) {
    Write-Host "Service $service already exists. Updating NSSM parameters..."
    if ($existing.Status -ne 'Stopped') { Stop-Service -Name $service -Force; Start-Sleep -Seconds 2 }
} else {
    & $nssm install $service $python $parameters
    if ($LASTEXITCODE -ne 0) { throw 'NSSM failed to install the Windows service.' }
}
& $nssm set $service Application $python
& $nssm set $service AppDirectory $dir
& $nssm set $service AppParameters $parameters
& $nssm set $service AppStdout (Join-Path $dir 'stdout.log')
& $nssm set $service AppStderr (Join-Path $dir 'stderr.log')
& $nssm set $service AppRotateFiles 1
& $nssm set $service AppRotateOnline 1
& $nssm set $service AppRotateBytes 1048576
& $nssm set $service Start SERVICE_AUTO_START
& $nssm set $service AppExit Default Restart
& sc.exe config $service depend= Spooler | Out-Host
& sc.exe failure $service reset= 86400 actions= restart/5000/restart/5000/restart/5000 | Out-Host
Write-Host "Service configured for printer: $printer"
Write-Host "Python: $python"
Write-Host 'IMPORTANT: stop any manual server.py instance or scheduled startup task using TCP 9100 before starting the service.'
Write-Host "Start with: Start-Service $service"
Write-Host "Check with: Get-Service $service; Get-NetTCPConnection -LocalPort 9100 -State Listen"
Write-Host 'If it fails, check C:\impre\stderr.log (or the folder where this script is stored).'
