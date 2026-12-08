#!/usr/bin/env bash
# One-shot setup for SMUT on a Debian/Ubuntu Linux box.
# Idempotent: safe to re-run.
set -euo pipefail

cd "$(dirname "$0")"

say() { printf '[smut-install] %s\n' "$*"; }

# ---- 1. System packages ------------------------------------------------------
# python3 + venv for the server, pip for installing requirements,
# fluidsynth + a General MIDI soundfont so the MIDI the server emits becomes
# audible, and alsa-utils for `aconnect` to wire the virtual port.
# libopus0 is the native Opus codec for the opus_source.py path. Without it
# the server stays on MP3 and the Opus/FEC/DTX switches are greyed in the UI.
NEED_APT=(python3 python3-pip python3-venv fluidsynth timgm6mb-soundfont alsa-utils libopus0 libsndfile1)
MISSING=()
for p in "${NEED_APT[@]}"; do
  dpkg -s "$p" >/dev/null 2>&1 || MISSING+=("$p")
done

if [ "${#MISSING[@]}" -gt 0 ]; then
  say "installing: ${MISSING[*]}"
  sudo apt-get update
  sudo apt-get install -y "${MISSING[@]}"
else
  say "system packages already present"
fi

# ---- 2. Python dependencies --------------------------------------------------
# We install into a local --target directory rather than a real venv so the
# project's tracked Windows .venv/ is left untouched. start-linux.sh runs the
# server with PYTHONPATH pointing here.
PKG_DIR=".venv_linux_pkgs"
say "installing python deps into $PKG_DIR/"
pip3 install --target="$PKG_DIR" --upgrade -r requirements.txt

# ---- 3. Done -----------------------------------------------------------------
say "ready. Start the server with:  ./start-linux.sh"
say "then open the printed http://<ip>:8765 URL in a browser."
