# unstick.ps1 — non-admin attempt to free a stuck USB MIDI port.
# Lists suspect holder processes and retries the open. Does not force-close anything.
# If this doesn't help, see the elevated commands at the end.

$ErrorActionPreference = 'Stop'

Write-Host "--- suspect MIDI-app processes ---"
$suspects = Get-Process | Where-Object {
    $_.ProcessName -match 'midi|cakewalk|sonar|ableton|reaper|bitwig|cubase|protools|lmms|pocket'
}
if (-not $suspects) {
    Write-Host "(none) — no known MIDI apps are running"
} else {
    $suspects | Select-Object ProcessName, Id, MainWindowTitle | Format-Table -AutoSize
    Write-Host ""
    Write-Host "Close any of these before proceeding (save work first). Press Enter when done, or Ctrl+C to abort."
    $null = Read-Host
}

Write-Host "`n--- retry diag ---"
$diag = Join-Path $PSScriptRoot 'diag.py'
if (Test-Path $diag) {
    & python $diag
    $code = $LASTEXITCODE
    switch ($code) {
        0 { Write-Host "`nOK — port is open and working."; exit 0 }
        1 { Write-Host "`nStill busy. A MIDI app is holding the port." }
        2 { Write-Host "`nWedged (NOMEM both sides). Non-admin fixes won't help." }
        3 { Write-Host "`nUSB MIDI Interface not present. Plug it in." }
        default { Write-Host "`nUnexpected diag exit: $code" }
    }
}

Write-Host ""
Write-Host "--- if still stuck, elevated options (run these in an admin PowerShell) ---"
Write-Host "  # cycle the device driver (replace the InstanceId with your current one):"
Write-Host "  Get-PnpDevice | Where-Object { `$_.InstanceId -match 'VID_FC02&PID_0101' -and `$_.Status -eq 'OK' } | ForEach-Object {"
Write-Host "    Disable-PnpDevice -InstanceId `$_.InstanceId -Confirm:`$false"
Write-Host "    Start-Sleep -Milliseconds 800"
Write-Host "    Enable-PnpDevice -InstanceId `$_.InstanceId -Confirm:`$false"
Write-Host "  }"
Write-Host ""
Write-Host "  # or nuke ghost entries first (see ghost_cleanup.ps1), then replug"
Write-Host "  # or just reboot — it's the fastest path for the NOMEM-both-sides state"
