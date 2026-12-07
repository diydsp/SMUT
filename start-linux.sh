#!/usr/bin/env bash
# SMUT launcher for Linux.
# The tracked .venv/ is a Windows venv, so we keep Linux packages separate
# in .venv_linux_pkgs/ and run the module with PYTHONPATH set to it.
set -euo pipefail

cd "$(dirname "$0")"

PKG_DIR=".venv_linux_pkgs"

if [ ! -d "$PKG_DIR" ]; then
  echo "[smut] installing python deps into $PKG_DIR ..."
  pip3 install --target="$PKG_DIR" -r requirements.txt
fi

# fluidsynth is the easiest way to actually hear the MIDI on Linux.
# Start it if the user has it installed and nothing is already serving on
# the FLUID Synth ALSA client. Non-fatal if missing.
if command -v fluidsynth >/dev/null 2>&1; then
  if ! pgrep -x fluidsynth >/dev/null 2>&1; then
    SF=""
    for f in /usr/share/sounds/sf2/default-GM.sf2 /usr/share/sounds/sf2/TimGM6mb.sf2; do
      [ -f "$f" ] && SF="$f" && break
    done
    if [ -n "$SF" ]; then
      echo "[smut] starting fluidsynth with $SF"
      # -g 2.0 bumps the master gain; default 0.2 is quite quiet.
      fluidsynth -is -a pulseaudio -m alsa_seq -g 2.0 "$SF" >/dev/null 2>&1 &
      FLUID_PID=$!
      trap 'kill $FLUID_PID 2>/dev/null || true' EXIT
      # give it a moment to register its ALSA client, then wire SMUT -> FLUID Synth
      sleep 1
      aconnect 'SMUT' 'FLUID Synth' 2>/dev/null || true
    fi
  fi
else
  echo "[smut] fluidsynth not installed; MIDI will reach the 'SMUT' ALSA port but"
  echo "[smut] won't make sound until you connect a synth. Install with:"
  echo "[smut]   sudo apt install fluidsynth timgm6mb-soundfont"
fi

PYTHONPATH="$PKG_DIR" exec python3 -u run.py
