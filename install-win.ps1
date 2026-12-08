# One-shot setup for SMUT on a Windows (10 / 11) box.
# Run from PowerShell:   .\install-win.ps1
# Idempotent: safe to re-run.

$ErrorActionPreference = 'Stop'
Set-Location -Path $PSScriptRoot

function Say($m) { Write-Host "[smut-install] $m" }

# ---- 1. Python ---------------------------------------------------------------
# We need Python 3.10+. Use the system "py" launcher if available, else
# fall back to "python" on PATH. Does NOT auto-install Python — if it's
# missing, print how to get it and quit.
$py = $null
foreach ($cand in @('py', 'python')) {
    if (Get-Command $cand -ErrorAction SilentlyContinue) { $py = $cand; break }
}
if ($null -eq $py) {
    Say "Python not found. Install Python 3.11 from https://www.python.org/downloads/"
    Say "(Check the 'Add python.exe to PATH' box during setup.)"
    exit 1
}
Say "python launcher: $py"

# ---- 2. venv + requirements --------------------------------------------------
if (-not (Test-Path .venv)) {
    Say "creating .venv"
    & $py -m venv .venv
}
$pyExe = ".\.venv\Scripts\python.exe"
Say "installing python requirements"
& $pyExe -m pip install --upgrade pip | Out-Null
& $pyExe -m pip install --upgrade -r requirements.txt
& $pyExe -m pip install opuslib  # opus bindings; libopus DLL still required

# ---- 3. Native DLL audit -----------------------------------------------------
# These are the DLLs the server ships pre-populated in libs/. If any are
# missing, we tell the user where to grab them. We never download binaries
# for you — unsigned DLLs from the internet are not something a script
# should fetch silently.
$libs = Join-Path $PSScriptRoot 'libs'
if (-not (Test-Path $libs)) { New-Item -ItemType Directory -Path $libs | Out-Null }

$needed = @(
    @{ File = 'libfluidsynth-3.dll'; Purpose = 'software synth (channel B)'; Url = 'https://github.com/FluidSynth/fluidsynth/releases' },
    @{ File = 'sndfile.dll';         Purpose = 'sound-file loading for fluidsynth'; Url = 'https://github.com/libsndfile/libsndfile/releases' },
    @{ File = 'SDL3.dll';            Purpose = 'audio backend for fluidsynth'; Url = 'https://github.com/libsdl-org/SDL/releases' },
    @{ File = 'libopus-0.dll';       Purpose = 'Opus codec (optional; MP3 still works without it)'; Url = 'https://github.com/ShiftMediaProject/opus/releases' }
)

$missing = @()
foreach ($n in $needed) {
    $path = Join-Path $libs $n.File
    if (Test-Path $path) {
        Say "ok   libs\$($n.File)"
    } else {
        Say "MISS libs\$($n.File)  ($($n.Purpose))"
        $missing += $n
    }
}

if ($missing.Count -gt 0) {
    Write-Host ''
    Say 'Missing DLLs. Download these and drop them in libs/:'
    foreach ($m in $missing) {
        Write-Host ("   {0,-22}  <-  {1}" -f $m.File, $m.Url)
    }
    Write-Host ''
    Say 'Required ones (libfluidsynth, sndfile, SDL3) must be present; '
    Say 'libopus-0.dll is only needed if you want the Opus codec.'
} else {
    Say 'All native libs present.'
}

# ---- 4. Done -----------------------------------------------------------------
Say 'ready. Start the server with:'
Say '   .\.venv\Scripts\python.exe -m uvicorn server.main:app --host 0.0.0.0 --port 8765'
Say 'Then open the printed URL in a browser.'
