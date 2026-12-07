# ghost_cleanup.ps1 - remove disconnected (ghost) PnP entries for the USB MIDI device.
# Needs admin to apply. Only touches entries with Status = 'Unknown' (ghosts, not live ones).
# Dry-run by default; pass -Apply to actually remove.

param([switch]$Apply)

# admin check - only required to actually remove; dry-run is read-only
$isAdmin = ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()
).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if ($Apply -and -not $isAdmin) {
    Write-Host "To apply, run this in an elevated PowerShell (right-click PowerShell -> Run as administrator)."
    exit 1
}

$ghosts = Get-PnpDevice | Where-Object {
    $_.Status -eq 'Unknown' -and
    ($_.InstanceId -match 'VID_FC02&PID_0101' -or $_.InstanceId -match 'MIDII_')
}

if (-not $ghosts) {
    Write-Host "No ghost MIDI entries found. Clean state."
    exit 0
}

Write-Host "Ghost entries found:"
$ghosts | Select-Object Status, Class, FriendlyName, InstanceId | Format-Table -AutoSize -Wrap

if (-not $Apply) {
    Write-Host ""
    Write-Host "(dry run - re-run with -Apply to actually remove these)"
    exit 0
}

foreach ($g in $ghosts) {
    Write-Host "removing: $($g.FriendlyName) [$($g.InstanceId)]"
    try {
        & pnputil /remove-device $g.InstanceId
    } catch {
        Write-Host "  failed: $($_.Exception.Message)"
    }
}
Write-Host "Done. Re-plug the interface to re-register cleanly."
