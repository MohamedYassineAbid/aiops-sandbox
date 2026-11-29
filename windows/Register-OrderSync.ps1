#Requires -RunAsAdministrator
# One-time setup of the OrderSync scheduled task. Run from the windows\ folder.
param(
  [string]$TaskUser = "$env:COMPUTERNAME\svc-ordersync"   # low-privilege account with "Log on as a batch job"
)
New-Item -ItemType Directory -Force C:\OrderSync | Out-Null
New-Item -ItemType Directory -Force C:\ProgramData\windows_exporter\textfile | Out-Null
Copy-Item "$PSScriptRoot\Invoke-OrderSync.ps1" C:\OrderSync\ -Force

if (-not [System.Diagnostics.EventLog]::SourceExists("OrderSync")) {
  New-EventLog -LogName Application -Source OrderSync
}

# The job account needs write access to the textfile dir and C:\OrderSync only.
foreach ($p in "C:\OrderSync", "C:\ProgramData\windows_exporter\textfile") {
  $acl = Get-Acl $p
  $rule = New-Object Security.AccessControl.FileSystemAccessRule($TaskUser, "Modify", "ContainerInherit,ObjectInherit", "None", "Allow")
  $acl.AddAccessRule($rule); Set-Acl $p $acl
}

$action  = New-ScheduledTaskAction -Execute "powershell.exe" `
           -Argument "-NoProfile -ExecutionPolicy Bypass -File C:\OrderSync\Invoke-OrderSync.ps1"
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5)
$cred = Get-Credential -UserName $TaskUser -Message "Password for the OrderSync task account"
Register-ScheduledTask -TaskName "OrderSync" -Action $action -Trigger $trigger -Force `
  -User $cred.UserName -Password $cred.GetNetworkCredential().Password -RunLevel Limited
Start-ScheduledTask -TaskName OrderSync
Write-Host "OrderSync registered. Fault tests: chaos/faults/win-*.yaml (make chaos-list)."
