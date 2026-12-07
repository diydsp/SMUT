"""FluidSynth-backed audio source (channel B of the mixer).

Doubles as a MIDI sink (note_on / note_off / program_change / all_notes_off)
so the Sequencer can drive it alongside the real MIDI output, and as an
audio source that renders samples on demand (no audio driver — the mixer
pulls `read(frames)` to match whatever rate the clock is running at).

Availability is best-effort:
  - if `fluidsynth` can't be imported (missing libfluidsynth.dll on Windows),
    the source is marked unavailable and all methods become no-ops;
  - if no .sf2 file is found (env SMUT_SF2, then smut/soundfonts/*.sf2),
    same outcome.

To enable:
  1. drop libfluidsynth DLLs into smut/libs/ (we add that to the DLL path)
  2. drop a .sf2 into smut/soundfonts/
"""
import os
import threading
from pathlib import Path
from typing import Optional

import numpy as np

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_LIBS_DIR = _PROJECT_ROOT / "libs"
_SF2_DIR = _PROJECT_ROOT / "soundfonts"

# Make bundled libfluidsynth findable BEFORE importing fluidsynth.
# pyFluidSynth uses ctypes.util.find_library which doesn't see
# add_dll_directory, so we have to also prepend PATH. See
# https://github.com/nwhitehead/pyfluidsynth/blob/master/fluidsynth.py#L48
if _LIBS_DIR.exists():
    libs_str = str(_LIBS_DIR)
    if hasattr(os, "add_dll_directory"):
        try:
            os.add_dll_directory(libs_str)
        except Exception:
            pass
    os.environ["PATH"] = libs_str + os.pathsep + os.environ.get("PATH", "")

try:
    import fluidsynth  # pyFluidSynth
    HAVE_FLUID = True
    _FLUID_ERR = ""
except Exception as e:
    HAVE_FLUID = False
    _FLUID_ERR = str(e)


def list_soundfonts() -> list[Path]:
    """Every .sf2 that lives in smut/soundfonts/, alphabetical."""
    if not _SF2_DIR.exists():
        return []
    return sorted(_SF2_DIR.glob("*.sf2"))


def _find_soundfont() -> Optional[Path]:
    env = os.environ.get("SMUT_SF2")
    if env:
        p = Path(env)
        if p.is_file():
            return p
    cands = list_soundfonts()
    return cands[0] if cands else None


class FluidSource:
    """Audio source + MIDI sink. Thread-safe."""

    def __init__(self, sample_rate: int = 44100, gain: float = 2.0):
        self.sample_rate = int(sample_rate)
        self.gain = float(gain)   # internal fluidsynth gain (0.0–10.0)
        self.enabled = False
        self.error: str = ""
        self.soundfont_path: Optional[Path] = None
        self._synth = None
        self._sfid = None
        self._current_program = 0
        self._lock = threading.Lock()

    # ---- availability ----

    def start(self):
        if not HAVE_FLUID:
            self.error = f"pyFluidSynth unavailable: {_FLUID_ERR}"
            print(f"[fluid] {self.error}")
            return
        sf = _find_soundfont()
        if sf is None:
            self.error = (
                f"no .sf2 found (set SMUT_SF2 or drop one into {_SF2_DIR})"
            )
            print(f"[fluid] {self.error}")
            return
        try:
            # Only 16 channels (standard MIDI) — default is 256 which triggers
            # a page of "no preset on channel N" warnings per soundfont load.
            synth = fluidsynth.Synth(samplerate=float(self.sample_rate), gain=self.gain, channels=16)
            sfid = synth.sfload(str(sf))
            synth.program_select(0, sfid, 0, 0)
            self._synth = synth
            self._sfid = sfid
            self.soundfont_path = sf
            self.enabled = True
            self.error = ""
            print(f"[fluid] loaded {sf.name} @ {self.sample_rate}Hz")
        except Exception as e:
            self.error = f"fluidsynth init failed: {e}"
            print(f"[fluid] {self.error}")
            self._synth = None

    def stop(self):
        with self._lock:
            if self._synth is not None:
                try:
                    self._synth.delete()
                except Exception:
                    pass
                self._synth = None
            self.enabled = False

    def status(self) -> dict:
        return {
            "available": self.enabled,
            "error": self.error or None,
            "soundfont": self.soundfont_path.name if self.soundfont_path else None,
            "soundfonts": [p.name for p in list_soundfonts()],
        }

    def load_soundfont(self, filename: str) -> dict:
        """Hot-swap to another .sf2 in smut/soundfonts/.

        Accepts the filename (as list_soundfonts reports it) and swaps on the
        fly. If fluidsynth was never available, this just records the error
        for the client to surface.
        """
        if not HAVE_FLUID:
            raise RuntimeError(f"pyFluidSynth unavailable: {_FLUID_ERR}")
        cands = {p.name: p for p in list_soundfonts()}
        if filename not in cands:
            raise ValueError(f"unknown soundfont {filename!r}")
        target = cands[filename]
        with self._lock:
            # silence any held notes before pulling the rug
            if self._synth is not None:
                try:
                    self._synth.cc(0, 123, 0)
                except Exception:
                    pass
                if self._sfid is not None:
                    try:
                        self._synth.sfunload(self._sfid, 1)
                    except Exception:
                        pass
                    self._sfid = None
            if self._synth is None:
                # synth didn't come up at start — try now
                try:
                    self._synth = fluidsynth.Synth(samplerate=float(self.sample_rate), gain=self.gain, channels=16)
                except Exception as e:
                    self.error = f"fluidsynth init failed: {e}"
                    raise
            try:
                sfid = self._synth.sfload(str(target))
                self._synth.program_select(0, sfid, 0, self._current_program)
                self._sfid = sfid
                self.soundfont_path = target
                self.enabled = True
                self.error = ""
                print(f"[fluid] soundfont -> {target.name}")
            except Exception as e:
                self.error = f"load {filename} failed: {e}"
                self.enabled = False
                raise
        return self.status()

    # ---- MIDI sink interface ----

    def note_on(self, note, velocity=100, channel=0):
        if not self.enabled:
            return
        with self._lock:
            try:
                self._synth.noteon(channel & 0x0F, int(note) & 0x7F, int(velocity) & 0x7F)
            except Exception as e:
                print(f"[fluid] noteon err: {e}")

    def note_off(self, note, channel=0):
        if not self.enabled:
            return
        with self._lock:
            try:
                self._synth.noteoff(channel & 0x0F, int(note) & 0x7F)
            except Exception as e:
                print(f"[fluid] noteoff err: {e}")

    def program_change(self, program, channel=0):
        self._current_program = int(program) & 0x7F
        if not self.enabled:
            return
        with self._lock:
            try:
                # Re-select so bank is forced to 0 and the correct sfid stays bound.
                self._synth.program_select(channel & 0x0F, self._sfid, 0, self._current_program)
            except Exception as e:
                print(f"[fluid] program_change err: {e}")

    def all_notes_off(self, channel=0):
        if not self.enabled:
            return
        with self._lock:
            try:
                # CC 123 = All Notes Off
                self._synth.cc(channel & 0x0F, 123, 0)
            except Exception as e:
                print(f"[fluid] all_notes_off err: {e}")

    def panic(self):
        """Cut every note on every channel. Harder than all_notes_off."""
        if not self.enabled:
            return
        with self._lock:
            for ch in range(16):
                try:
                    self._synth.cc(ch, 123, 0)  # All Notes Off
                    self._synth.cc(ch, 120, 0)  # All Sound Off
                except Exception as e:
                    print(f"[fluid] panic ch{ch} err: {e}")
                    break

    # ---- audio source interface ----

    def read(self, frames: int) -> np.ndarray:
        """Return `frames` stereo samples as (frames, 2) float32 in [-1, 1].

        When disabled, returns silence so the mixer code path stays uniform.
        """
        if not self.enabled:
            return np.zeros((frames, 2), dtype=np.float32)
        with self._lock:
            try:
                raw = self._synth.get_samples(frames)  # int16 interleaved, len=frames*2
            except Exception as e:
                print(f"[fluid] get_samples err: {e}")
                return np.zeros((frames, 2), dtype=np.float32)
        arr = np.frombuffer(raw, dtype=np.int16) if isinstance(raw, (bytes, bytearray)) else np.asarray(raw)
        if arr.size < frames * 2:
            # Shouldn't happen, but pad just in case.
            padded = np.zeros(frames * 2, dtype=np.int16)
            padded[: arr.size] = arr.astype(np.int16, copy=False)
            arr = padded
        return (arr[: frames * 2].astype(np.float32) / 32768.0).reshape(-1, 2)
