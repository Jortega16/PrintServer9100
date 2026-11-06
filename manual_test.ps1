$ErrorActionPreference = 'Stop'
Get-Printer | Select-Object Name,PortName | Format-Table -AutoSize
$printer = Read-Host 'Exact printer name'
if (-not (Get-Printer -Name $printer -ErrorAction SilentlyContinue)) { throw 'Printer not found' }
& py (Join-Path $PSScriptRoot 'server.py') --printer $printer --host 0.0.0.0 --port 9100
