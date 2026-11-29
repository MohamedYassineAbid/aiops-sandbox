#Requires -Version 5.1
# OrderSync: Windows integration job for the order-placement flow.
# No built-in fault switch: failures are injected from outside (chaos/faults/win-*.yaml).
# Evidence produced: Application Event Log (source OrderSync, IDs 1000/1001) + Prometheus textfile.
$ErrorActionPreference = "Stop"
$Source   = "OrderSync"
$PromDir  = "C:\ProgramData\windows_exporter\textfile"
$PromFile = Join-Path $PromDir "order_sync.prom"

function Write-Prom([hashtable]$m) {
  $lines = @(
    "# HELP order_sync_last_run_timestamp_seconds Last OrderSync run (any outcome).",
    "# TYPE order_sync_last_run_timestamp_seconds gauge",
    "order_sync_last_run_timestamp_seconds $($m.last_run)",
    "# HELP order_sync_last_success_timestamp_seconds Last successful OrderSync run.",
    "# TYPE order_sync_last_success_timestamp_seconds gauge",
    "order_sync_last_success_timestamp_seconds $($m.last_success)",
    "# HELP order_sync_last_run_success 1 if the last run succeeded.",
    "# TYPE order_sync_last_run_success gauge",
    "order_sync_last_run_success $($m.ok)",
    "# HELP order_sync_orders_processed Orders processed in the last run.",
    "# TYPE order_sync_orders_processed gauge",
    "order_sync_orders_processed $($m.count)"
  )
  # Atomic write, UTF-8 without BOM (a BOM breaks the textfile parser)
  $tmp = "$PromFile.tmp"
  [IO.File]::WriteAllText($tmp, (($lines -join "`n") + "`n"), (New-Object Text.UTF8Encoding($false)))
  Move-Item -Force $tmp $PromFile
}

$prevSuccess = 0
if (Test-Path $PromFile) {
  $l = Select-String -Path $PromFile -Pattern '^order_sync_last_success_timestamp_seconds (\d+)' | Select-Object -First 1
  if ($l) { $prevSuccess = [int64]$l.Matches[0].Groups[1].Value }
}
$now = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
$runId = [guid]::NewGuid().ToString("N").Substring(0, 8)

try {
  $count = Get-Random -Minimum 5 -Maximum 40
  Start-Sleep -Seconds 2
  Write-EventLog -LogName Application -Source $Source -EventId 1000 -EntryType Information `
    -Message "run_id=$runId outcome=success orders=$count flow=order-placement"
  Write-Prom @{ last_run = $now; last_success = $now; ok = 1; count = $count }
}
catch {
  Write-EventLog -LogName Application -Source $Source -EventId 1001 -EntryType Error `
    -Message "run_id=$runId outcome=failure error=""$($_.Exception.Message)"" flow=order-placement"
  Write-Prom @{ last_run = $now; last_success = $prevSuccess; ok = 0; count = 0 }
  exit 1
}
