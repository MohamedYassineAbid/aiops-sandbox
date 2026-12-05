# Base provisioning for win-integration-01: network profile, admin + task accounts,
# WinRM over HTTPS for Ansible, optional Grafana Alloy install. Idempotent.
$ErrorActionPreference = "Stop"
if (-not $env:LAB_WIN_ADMIN_PASSWORD) { throw "LAB_WIN_ADMIN_PASSWORD is empty - set it in vagrant/lab.env" }
if (-not $env:LAB_ORDERSYNC_PASSWORD) { throw "LAB_ORDERSYNC_PASSWORD is empty - set it in vagrant/lab.env" }
$MonIp = if ($env:LAB_MONITORING_IP) { $env:LAB_MONITORING_IP } else { "192.168.56.1" }
$VmIp  = if ($env:LAB_WINDOWS_IP)    { $env:LAB_WINDOWS_IP }    else { "192.168.56.30" }

Write-Host "==> Network profiles -> Private (firewall rules target Private/Domain)"
Get-NetConnectionProfile | Where-Object NetworkCategory -ne "DomainAuthenticated" |
  Set-NetConnectionProfile -NetworkCategory Private

# Windows complexity rule: a password may not contain the account name, nor any part of it
# (split on - _ . , space, # and tab) that is 3+ characters long. Fail early with a clear message.
function Assert-LabPassword([string]$Name, [string]$Password, [string]$EnvVar) {
  if ($Password.Length -lt 8) { throw "$EnvVar must be at least 8 characters (vagrant/lab.env)" }
  $classes = @('[A-Z]', '[a-z]', '[0-9]', '[^A-Za-z0-9]') | Where-Object { $Password -cmatch $_ }
  if ($classes.Count -lt 3) { throw "$EnvVar needs 3 of: uppercase, lowercase, digit, symbol (vagrant/lab.env)" }
  $parts = @($Name) + ($Name -split '[-_.,\s#]') | Where-Object { $_.Length -ge 3 } | Select-Object -Unique
  foreach ($p in $parts) {
    if ($Password.ToLower().Contains($p.ToLower())) {
      throw "$EnvVar contains '$p' (part of the account name '$Name'); Windows rejects that - pick another password in vagrant/lab.env"
    }
  }
}

function Set-LabUser([string]$Name, [string]$Password, [bool]$Admin) {
  $sec = ConvertTo-SecureString $Password -AsPlainText -Force
  if (Get-LocalUser -Name $Name -ErrorAction SilentlyContinue) {
    Set-LocalUser -Name $Name -Password $sec
  } else {
    New-LocalUser -Name $Name -Password $sec -PasswordNeverExpires -AccountNeverExpires | Out-Null
  }
  if ($Admin) {
    if (-not (Get-LocalGroupMember -Group Administrators -Member $Name -ErrorAction SilentlyContinue)) {
      Add-LocalGroupMember -Group Administrators -Member $Name
    }
  }
}

function Grant-BatchLogon([string]$User) {
  $sid = (New-Object Security.Principal.NTAccount($User)).Translate([Security.Principal.SecurityIdentifier]).Value
  $inf = Join-Path $env:TEMP "aiops-secpol.inf"
  $db  = Join-Path $env:TEMP "aiops-secpol.sdb"
  secedit /export /cfg $inf /areas USER_RIGHTS | Out-Null
  $line = Get-Content $inf | Where-Object { $_ -like "SeBatchLogonRight*" } | Select-Object -First 1
  if ($line -and $line.Contains("*$sid")) { return }
  $new = if ($line) { "$line,*$sid" } else { "SeBatchLogonRight = *$sid" }
  $content = @("[Unicode]", "Unicode=yes", "[Version]", 'signature="$CHICAGO$"', "Revision=1",
               "[Privilege Rights]", $new)
  Set-Content -Path $inf -Value $content -Encoding Unicode
  secedit /configure /db $db /cfg $inf /areas USER_RIGHTS | Out-Null
  Remove-Item $inf, $db -Force -ErrorAction SilentlyContinue
}

Write-Host "==> Accounts: labadmin (admin, for Ansible), svc-ordersync (task account, not admin)"
Assert-LabPassword "labadmin" $env:LAB_WIN_ADMIN_PASSWORD "LAB_WIN_ADMIN_PASSWORD"
Assert-LabPassword "svc-ordersync" $env:LAB_ORDERSYNC_PASSWORD "LAB_ORDERSYNC_PASSWORD"
Set-LabUser -Name "labadmin" -Password $env:LAB_WIN_ADMIN_PASSWORD -Admin $true
Set-LabUser -Name "svc-ordersync" -Password $env:LAB_ORDERSYNC_PASSWORD -Admin $false
Grant-BatchLogon "svc-ordersync"

# Local (non-builtin) admin accounts over WinRM need this, or UAC filters their token.
New-ItemProperty -Path "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System" `
  -Name LocalAccountTokenFilterPolicy -Value 1 -PropertyType DWord -Force | Out-Null

Write-Host "==> WinRM HTTPS listener (self-signed, lab only)"
$cert = Get-ChildItem Cert:\LocalMachine\My | Where-Object Subject -eq "CN=win-integration-01" | Select-Object -First 1
if (-not $cert) {
  $cert = New-SelfSignedCertificate -DnsName "win-integration-01", $VmIp `
            -CertStoreLocation Cert:\LocalMachine\My -NotAfter (Get-Date).AddYears(2)
}
$https = Get-ChildItem WSMan:\localhost\Listener | Where-Object { $_.Keys -contains "Transport=HTTPS" }
if (-not $https) {
  New-Item -Path WSMan:\localhost\Listener -Transport HTTPS -Address * `
    -CertificateThumbPrint $cert.Thumbprint -Force | Out-Null
}
if (-not (Get-NetFirewallRule -DisplayName "AIOps WinRM HTTPS from admin" -ErrorAction SilentlyContinue)) {
  New-NetFirewallRule -DisplayName "AIOps WinRM HTTPS from admin" -Direction Inbound -Protocol TCP `
    -LocalPort 5986 -RemoteAddress $MonIp -Action Allow -Profile Any | Out-Null
}
# Vagrant itself keeps using WinRM HTTP (5985) through the NAT adapter; that is not changed here.

# ICMP from the workstation, so `ping 192.168.56.30` works for checks
if (-not (Get-NetFirewallRule -DisplayName "AIOps ICMP from admin" -ErrorAction SilentlyContinue)) {
  New-NetFirewallRule -DisplayName "AIOps ICMP from admin" -Direction Inbound -Protocol ICMPv4 `
    -IcmpType 8 -RemoteAddress $MonIp -Action Allow -Profile Any | Out-Null
}

if ($env:LAB_INSTALL_ALLOY -eq "true") {
  try {
    if (-not (Get-Service -Name Alloy -ErrorAction SilentlyContinue)) {
      $v = $env:LAB_ALLOY_VERSION
      Write-Host "==> Installing Grafana Alloy $v"
      [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
      $zip = Join-Path $env:TEMP "alloy-installer.zip"
      Invoke-WebRequest "https://github.com/grafana/alloy/releases/download/v$v/alloy-installer-windows-amd64.exe.zip" `
        -OutFile $zip -UseBasicParsing
      Expand-Archive $zip -DestinationPath (Join-Path $env:TEMP "alloy-installer") -Force
      $exe = Get-ChildItem (Join-Path $env:TEMP "alloy-installer") -Filter "*.exe" | Select-Object -First 1
      Start-Process -FilePath $exe.FullName -ArgumentList "/S" -Wait
    }
    # Self-metrics on the lab IP, so Prometheus job "alloy-hosts" can scrape :12345
    $key = "HKLM:\SOFTWARE\GrafanaLabs\Alloy"
    $alloyArgs = @((Get-ItemProperty -Path $key -Name Arguments -ErrorAction Stop).Arguments)
    $listen = "--server.http.listen-addr=$($VmIp):12345"
    if (-not ($alloyArgs -like "--server.http.listen-addr=*")) {
      Set-ItemProperty -Path $key -Name Arguments -Value ([string[]]($alloyArgs + $listen)) -Type MultiString
      Restart-Service Alloy
    }
    Write-Host "    Alloy service: $((Get-Service Alloy).Status); arguments: $((Get-ItemProperty $key).Arguments -join ' ')"
  } catch {
    Write-Warning "Alloy install/config failed: $($_.Exception.Message). Install it manually: https://grafana.com/docs/alloy/latest/set-up/install/windows/"
  }
}

Write-Host "==> done: WinRM HTTPS on ${VmIp}:5986 (from $MonIp), accounts labadmin + svc-ordersync"
