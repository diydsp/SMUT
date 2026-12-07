# SMUT — Simultaneous Multi-User Tracker

A tiny browser-based collaborative step sequencer. Multiple people edit the same
16-step song in their browsers; the server runs the sequencer, sends MIDI out
in real time, and broadcasts tick + state updates over a WebSocket.

- `server/main.py` — FastAPI app, `/ws` WebSocket, static UI mount.
- `server/sequencer.py` — single-thread event-queue sequencer with one-step
  microtiming look-ahead.
- `server/midi_out.py` — `python-rtmidi` wrapper; cross-platform port picking.
- `server/midi_fanout.py` — multiplexer so one sequencer drives multiple sinks.
- `server/usb_midi_out.py` — Windows winmm direct-ctypes USB MIDI sink.
- `server/fluid_source.py` — software synth channel B (pyFluidSynth).
- `server/audio_stream.py` — WASAPI loopback capture + fluid mix + MP3 encode.
- `server/song.py` — shared `SongState` (16 steps, bpm, GM program).
- `server/static/` — browser UI.
- `run.py` — `uvicorn.run("server.main:app", host="0.0.0.0", port=8765)`.

Future-plan hook: the server will encode the audio produced by the connected
synth and push it back to the browsers over WebRTC. The MIDI path below is
what that encoder taps.

## Running on Linux

Tested on Ubuntu 22.04 with python 3.10.

```bash
./install-linux.sh    # system packages + python deps (uses sudo apt for packages)
./start-linux.sh      # launches fluidsynth if available, then the server
```

Open the `http://<ip>:8765` URL the server prints.

### What the Linux setup actually does

1. `install-linux.sh` installs:
   - `python3`, `python3-pip`, `python3-venv`
   - `fluidsynth` — software synthesizer that turns MIDI into audio
   - `timgm6mb-soundfont` — a small General MIDI soundfont
     (`/usr/share/sounds/sf2/TimGM6mb.sf2`)
   - `alsa-utils` — provides `aconnect` to wire MIDI clients together
   - Python requirements into `.venv_linux_pkgs/` via `pip3 install --target=`
     (the tracked `.venv/` is a Windows venv; we leave it alone)
2. `start-linux.sh`:
   - Starts `fluidsynth -is -a pulseaudio -m alsa_seq <soundfont>` in the
     background if it isn't already running.
   - `aconnect 'SMUT' 'FLUID Synth'` — routes the server's virtual MIDI
     output to fluidsynth's input.
   - Runs the FastAPI server.
3. `server/midi_out.py` opens a virtual ALSA port named `SMUT` on Linux/macOS
   (on Windows it searches for the Microsoft GS Wavetable Synth instead,
   since rtmidi can't create virtual ports on Windows).

### Manual MIDI routing

If you'd rather run fluidsynth yourself, or point SMUT at a DAW:

```bash
# in one terminal
fluidsynth -a pulseaudio -m alsa_seq /usr/share/sounds/sf2/TimGM6mb.sf2
# in another, after the server is running
aconnect -l                           # see all MIDI clients
aconnect 'SMUT' 'FLUID Synth'         # or any other input
```

`aconnect -l` shows the current ALSA MIDI graph. SMUT's port shows up under
`'RtMidiOut Client'` with port name `'SMUT'`.

### Recording the output without speakers

Even without working audio output, fluidsynth will still render — you can
capture it to a WAV without a soundcard:

```bash
fluidsynth -s -i -a file -m alsa_seq \
  -o audio.file.name=out.wav -o audio.file.type=wav \
  /usr/share/sounds/sf2/default-GM.sf2
# in another terminal, after start-linux.sh is running
aconnect 'SMUT' 'FLUID Synth'
# ... play ...
# Ctrl-C fluidsynth; out.wav contains the mix.
# Note: killing fluidsynth hard leaves the RIFF size field at 0; players
# that rely on that header (like Python's wave module) may complain.
# ffmpeg and audacity read it fine.
```

Verified end-to-end on this box: with steps 0/4/8/12 enabled at 120 BPM
and program 0 (Acoustic Grand Piano), the resulting WAV has clean note
onsets every 500ms exactly as expected.

This is also the shape of the eventual WebRTC path: the synth renders samples,
something else encodes and ships them.

## Running on Windows

Tested on Windows 10.

```powershell
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
py run.py
```

Windows: the server finds the built-in **Microsoft GS Wavetable Synth** by
name and opens it, so it makes sound through the system mixer with no extra
setup. The Windows build also supports:

- a USB MIDI output via direct winmm (see `server/usb_midi_out.py` and
  `win10_midi/README.md` for the diagnostic recipe for stuck drivers);
- a software synth (channel B of the mini-mixer) via pyFluidSynth —
  drop `.sf2` files into `soundfonts/` and the DLLs into `libs/`;
- WASAPI loopback capture (channel A of the mini-mixer) for mixing the
  system output into the broadcast stream.

If you want a different hardware MIDI port by default, set an explicit
`port_index` when constructing `MidiOut` in `server/main.py`.

## Repository notes

- `main` is the integration branch. `linux_port` and `claude_one_shot_walking_skeleton`
  are the Linux-side and Windows-side development branches respectively; they're
  merged into `main` when they're known-good on their platform.
- The tracked `.venv/` is a Windows venv. That's non-standard — normally a
  venv is per-machine and listed in `.gitignore`. Cleaning it up is a
  separate chore (`git rm -r --cached .venv/`).
