# smut / win10_midi — MIDI on this Windows 10 box

A one-page brief for any thread that will send MIDI from smut on this machine.
Read this before touching MIDI code — it saves you the hour we spent diagnosing.

## The hardware

- Dimestore USB MIDI interface, called "HiFing" by the user. USB VID `FC02` PID `0101`.
- Enumerates as **USB Composite Device** → one MIDI interface (`MI_00`). No audio-streaming interface.
- Driven by Microsoft's stock `usbaudio.sys` (version 10.0.19041.5794, Apr 2025). No vendor driver — Windows auto-reinstalls the stock one if you uninstall.
- Windows reports it with `wTechnology = MOD` (FM Synth). That's wrong — it's actually a MIDIPORT — but it doesn't affect usability. Ignore the bogus caps field.
- OS: Windows 10 Pro 22H2 (build 19045). No "Windows MIDI Services" (MIDI 2.0) installed.

## How to open it correctly

Use **direct winmm via ctypes**, not PortMidi. PortMidi (pygame.midi, python-rtmidi) mixes
inputs and outputs into one index space, and its enumeration reports stale indices after
device replug, which is how we lost an hour. See `winmm_probe.py` for the canonical recipe.

Index map when the device is plugged in and the stack is healthy:

| winmm index | Device                       |
|-------------|------------------------------|
| 0           | Microsoft GS Wavetable Synth |
| 1           | USB MIDI Interface (HiFing)  |
| -1          | MIDI_MAPPER (routes to default; registry default below points at the USB interface) |

Registry hint already set: `HKCU\Software\Microsoft\Windows\CurrentVersion\Multimedia\MIDIMap\szPname = "USB MIDI Interface"`, so anything that opens MIDI_MAPPER routes through to the USB device.

## Known failure modes and how to tell them apart

| What `midiOutOpen` returns | What it means | What to do |
|---|---|---|
| `MMSYSERR_ALLOCATED` (4) — PortMidi calls this "Host error" | Another process has the port open (PocketMIDI, MidiEditor, a DAW). The MME stack is exclusive. | Close the other MIDI app. |
| `MMSYSERR_NOMEM` (7) on **both** midiOutOpen **and** midiInOpen, surviving replug and port-swap | `usbaudio.sys` driver instance is wedged. **WinRT also refuses the open with `FromIdAsync` returning null.** MidiEditor's output dropdown silently falls back to GS Wavetable — a quick visual tell. | **Reboot.** User-mode fixes won't work; nothing is holding the port, the driver's internal state is bad. Don't repeat our diagnostic odyssey. |
| Open succeeds then `midiOutShortMsg` fails | Usually means the open actually failed and PortMidi returned a dud handle. Check the stderr line. | Treat as failed open; same triage as above. |

## Automatable diagnostic + recovery

Scripts in this folder:

- **`winmm_probe.py [dev]`** — direct winmm enumerate + open + 16-channel salvo. Pass `1` for the USB interface, `-1` for MIDI_MAPPER, no arg to try all. Canonical "does it work?" test.
- **`winmm_input.py`** — same but for inputs. Use to prove the "both-sides-blocked" wedge pattern.
- **`winrt_midi.ps1`** — WinRT MIDI open probe (bypasses MMSystem entirely). Useful signal: if WinRT *also* fails to open, it's the driver-wedge pattern, go straight to reboot.
- **`diag.py`** — full extended diagnostic in one shot: processes holding MIDI, winmm enum, open attempts, PnP state (live + ghosts). Run this first when anything is weird; it prints a verdict line at the end.
- **`unstick.ps1`** — non-admin unstick attempt: lists suspect holder processes, offers to close them, retries. If that fails, points at elevated commands to try next.
- **`ghost_cleanup.ps1`** — elevated. Lists disconnected (ghost) USB MIDI PnP entries and offers to `/remove-device` them. Safe — only touches `Unknown`-status entries. Run periodically.

### Recommended auto-sequence for a thread doing MIDI output work

```
# before first open
python win10_midi/diag.py      # if verdict is "OK: opens cleanly", proceed
                                # if "wedged (NOMEM both sides)", tell the user: reboot needed
                                # if "port busy (ALLOCATED)", list the holder from the report

# on an open failure at runtime
# 1. retry once after 300ms
# 2. if still failing, run diag.py and surface verdict to the user
# 3. do NOT loop-retry indefinitely or try port-swap/replug — those don't fix NOMEM
```

### What a thread CAN'T do automatically here

- Elevate itself — any recovery that needs admin (`Disable-PnpDevice`/`Enable-PnpDevice`, `pnputil /remove-device`) must be surfaced to the user to run.
- Reboot without asking. Always ask.
- Rip a MIDI handle away from another process — surface it, don't kill.

## Current state of the user's rig

- Synths patched on channels 7, 8, 9, 10 as a test harness. C4 (note 60) at velocity 100 produces an audible test tone on all four. Channels 1–6 and 11–16 are free.
- Driver state is currently **good** (confirmed with full 16-channel salvo immediately after reboot on 2026-12-04).

## Known-good test invocation

```powershell
python C:\Users\Noah\Projects\Claude\smut\win10_midi\winmm_probe.py 1
```

Expected: 16 "ch N ping" lines, "closed dev=1", no error. User hears short C4 notes from synths on ch 7, 8, 9, 10.

## Coming attractions

User plans to test "the same / similar MIDI interface" under Ubuntu on a different laptop.
ALSA + rtmidi will replace the winmm path there; most of this doc won't apply, but the
"driver wedge → reboot" pattern and the ghost-registration lesson almost certainly will
have analogues. Not this session's problem.
