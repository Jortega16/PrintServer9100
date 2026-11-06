$ErrorActionPreference = 'Stop'
Write-Host '=== PRINTER QUEUES ==='
Get-Printer | Select-Object Name,PortName | Format-Table -AutoSize
Write-Host '=== SERVICE ==='
Get-Service PrintServer9100 -ErrorAction SilentlyContinue | Format-Table Status,Name,DisplayName
Write-Host '=== PORT 9100 ==='
Get-NetTCPConnection -LocalPort 9100 -State Listen -ErrorAction SilentlyContinue | Select-Object LocalAddress,LocalPort,State,OwningProcess | Format-Table
Write-Host '=== CONFIGURATION ==='
$nssm = Join-Path $PSScriptRoot 'nssm.exe'
if (Test-Path $nssm) {
    & $nssm get PrintServer9100 Application
    & $nssm get PrintServer9100 AppDirectory
    & $nssm get PrintServer9100 AppParameters
}
Write-Host '=== STDERR LOG (last 30 lines) ==='
$log = Join-Path $PSScriptRoot 'stderr.log'
if (Test-Path $log) { Get-Content $log -Tail 30 }
