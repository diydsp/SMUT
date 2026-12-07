# WinRT MIDI probe — bypasses MMSystem entirely
$ErrorActionPreference = 'Stop'

# Load WinRT type projections
$null = [Windows.Devices.Enumeration.DeviceInformation, Windows.Devices.Enumeration, ContentType=WindowsRuntime]
$null = [Windows.Devices.Midi.MidiOutPort, Windows.Devices.Midi, ContentType=WindowsRuntime]
$null = [Windows.Devices.Midi.MidiNoteOnMessage, Windows.Devices.Midi, ContentType=WindowsRuntime]
$null = [Windows.Devices.Midi.MidiNoteOffMessage, Windows.Devices.Midi, ContentType=WindowsRuntime]

# Helper: run WinRT IAsyncOperation<T> synchronously
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() |
  Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
                 $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]

function Await($op, $resultType) {
    $task = $asTaskGeneric.MakeGenericMethod($resultType).Invoke($null, @($op))
    $task.Wait(-1) | Out-Null
    $task.Result
}

$selector = [Windows.Devices.Midi.MidiOutPort]::GetDeviceSelector()
Write-Host "WinRT selector: $selector"

$devs = Await ([Windows.Devices.Enumeration.DeviceInformation]::FindAllAsync($selector)) ([Windows.Devices.Enumeration.DeviceInformationCollection])
Write-Host "WinRT found $($devs.Count) MIDI output(s):"
for ($i = 0; $i -lt $devs.Count; $i++) {
    Write-Host ("  [{0}] {1}" -f $i, $devs[$i].Name)
    Write-Host ("        id={0}" -f $devs[$i].Id)
}

# Pick the USB MIDI one (not GS Wavetable)
$target = $devs | Where-Object { $_.Name -match 'USB MIDI' } | Select-Object -First 1
if (-not $target) { Write-Host "no USB MIDI device found via WinRT"; exit 1 }
Write-Host "`nopening: $($target.Name)"

$port = Await ([Windows.Devices.Midi.MidiOutPort]::FromIdAsync($target.Id)) ([Windows.Devices.Midi.IMidiOutPort])
if (-not $port) { Write-Host "FromIdAsync returned null - open refused"; exit 2 }
Write-Host "OPENED via WinRT! sending salvo 1..16"

for ($ch = 0; $ch -lt 16; $ch++) {
    $on  = [Windows.Devices.Midi.MidiNoteOnMessage]::new([byte]$ch, [byte]60, [byte]100)
    $off = [Windows.Devices.Midi.MidiNoteOffMessage]::new([byte]$ch, [byte]60, [byte]0)
    $port.SendMessage($on)
    Write-Host ("  ch {0,2} ping" -f ($ch + 1))
    Start-Sleep -Milliseconds 300
    $port.SendMessage($off)
    Start-Sleep -Milliseconds 120
}
$port.Close()
Write-Host "done."
