# Run in an elevated PowerShell window. Allow only private LAN clients.
$ErrorActionPreference = 'Stop'
$ruleName = 'USB TCP 9100 Print Server'
Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue | Remove-NetFirewallRule
New-NetFirewallRule -DisplayName $ruleName -Direction Inbound -Action Allow -Protocol TCP -LocalPort 9100 -RemoteAddress LocalSubnet -Profile Private | Out-Null
Write-Host 'Firewall enabled: TCP 9100, Private profile, LocalSubnet only.'
