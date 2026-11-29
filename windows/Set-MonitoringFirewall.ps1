#Requires -RunAsAdministrator
param([string]$MonitoringSource = "192.168.56.1")
Get-NetFirewallRule | Where-Object DisplayName -like "*windows_exporter*" |
  Format-Table DisplayName, Enabled, Profile, Direction
Write-Host "Review the rules above; remove any broad rule the installer created (Remove-NetFirewallRule -DisplayName ...)."

foreach ($r in @(@{Name="AIOps windows_exporter from monitoring"; Port=9182},
                 @{Name="AIOps Alloy metrics from monitoring";    Port=12345})) {
  if (-not (Get-NetFirewallRule -DisplayName $r.Name -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -DisplayName $r.Name -Direction Inbound -Protocol TCP -LocalPort $r.Port `
      -RemoteAddress $MonitoringSource -Action Allow -Profile Private,Domain | Out-Null
  }
}
Write-Host "Inbound 9182/12345 allowed only from $MonitoringSource."
