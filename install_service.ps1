#requires -RunAsAdministrator
[CmdletBinding()]
param([string]$PrinterName, [string]$ServiceName = 'PrintServer9100', [int]$Port = 9100)
$ErrorActionPreference = 'Stop'
$dir = $PSScriptRoot
$nssm = Join-Path $dir 'nssm.exe'
$server = Join-Path $dir 'server.py'
if (-not (Test-Path $nssm)) { throw 'Falta nssm.exe en la carpeta del proyecto.' }
if (-not (Test-Path $server)) { throw 'Falta server.py en la carpeta del proyecto.' }
if ($Port -lt 1 -or $Port -gt 65535) { throw 'Puerto fuera de rango.' }
$printers = @(Get-Printer)
if (-not $PrinterName) {
    $printers | Select-Object Name,PortName | Format-Table -AutoSize
    $PrinterName = Read-Host 'Nombre exacto de la impresora USB'
}
if (-not ($printers | Where-Object { $_.Name -eq $PrinterName })) { throw "Impresora no encontrada: $PrinterName" }
$python = (& py -c 'import sys; print(sys.executable)' | Select-Object -First 1)
if ($LASTEXITCODE -ne 0 -or -not $python -or -not (Test-Path $python)) { throw 'No se encontro Python (py -0p).' }
& $python -c 'import win32print'
if ($LASTEXITCODE -ne 0) { throw 'Falta pywin32. Ejecute: py -m pip install pywin32' }

$existing = Get-Service $ServiceName -ErrorAction SilentlyContinue
if ($existing) {
    $path = (Get-CimInstance Win32_Service -Filter "Name='$ServiceName'").PathName
    if ($path -notmatch 'nssm(\.exe)?') { throw "El servicio existe pero no usa NSSM: $path" }
    if ($existing.Status -ne 'Stopped') {
        Stop-Service $ServiceName -ErrorAction Stop
        (Get-Service $ServiceName).WaitForStatus('Stopped',[TimeSpan]::FromSeconds(20))
    }
} else {
    & $nssm install $ServiceName $python
    if ($LASTEXITCODE -ne 0) { throw 'Error al instalar NSSM.' }
}
$arguments = '"' + $server + '" --printer "' + $PrinterName + '" --host 0.0.0.0 --port ' + $Port
function Set-Nssm([string]$Setting,[string[]]$Values) {
    & $nssm set $ServiceName $Setting @Values
    if ($LASTEXITCODE -ne 0) { throw "Error configurando NSSM: $Setting" }
}
Set-Nssm 'Application' @($python)
Set-Nssm 'AppDirectory' @($dir)
Set-Nssm 'AppParameters' @($arguments)
Set-Nssm 'AppStdout' @((Join-Path $dir 'stdout.log'))
Set-Nssm 'AppStderr' @((Join-Path $dir 'stderr.log'))
Set-Nssm 'AppRotateFiles' @('1')
Set-Nssm 'AppRotateOnline' @('1')
Set-Nssm 'AppRotateBytes' @('1048576')
Set-Nssm 'Start' @('SERVICE_AUTO_START')
Set-Nssm 'AppExit' @('Default','Restart')
& sc.exe config $ServiceName depend= Spooler
if ($LASTEXITCODE -ne 0) { throw 'Error configurando dependencia Spooler.' }
& sc.exe failure $ServiceName reset= 86400 actions= restart/5000/restart/5000/restart/5000
if ($LASTEXITCODE -ne 0) { throw 'Error configurando recuperacion.' }
Write-Host "Configurado: $ServiceName -> $PrinterName, TCP $Port"
Write-Host "Cierre cualquier servidor manual en puerto $Port antes de Start-Service $ServiceName"
