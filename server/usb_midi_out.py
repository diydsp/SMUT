"""USB MIDI output via direct winmm.dll (ctypes).

Why not python-rtmidi? See smut/win10_midi/README.md — PortMidi/rtmidi mixes
input/output index spaces and returns stale indices after device replug.
On this rig we ate an hour of diagnostic time before falling back to the
plain Win32 MME API, which is exactly what winmm_probe.py uses.

This module is intentionally Windows-only; on other platforms it imports
cleanly, reports unavailable, and every method is a no-op.

Routing contract:
  - It's a MidiFanout sink (note_on/note_off/program_change/all_notes_off).
  - It *ignores* the channel argument coming from the sequencer and sends
    on its own self.channel. That's so the hardware can live on a dedicated
    channel (default 7 on this rig — the test harness synths live on 7-10)
    while the fluid/GS Wavetable monitor stays on channel 0.
"""
from __future__ import annotations

import os
import platform
import threading
from typing import Optional

_IS_WINDOWS = platform.system() == "Windows"
# Set SMUT_MIDI_TRACE=1 before launching to dump every byte sent to the
# USB MIDI port. Prints the wire bytes exactly as they'll hit the device,
# which is what you need to diagnose running-status or real-time-mid-
# message issues when an external MIDI monitor can't share the port.
_TRACE = os.environ.get("SMUT_MIDI_TRACE") == "1"

if _IS_WINDOWS:
    import ctypes
    import ctypes.wintypes as wt

    _winmm = ctypes.WinDLL("winmm")

    class _MIDIOUTCAPSW(ctypes.Structure):
        _fields_ = [
            ("wMid", ctypes.c_ushort),
            ("wPid", ctypes.c_ushort),
            ("vDriverVersion", ctypes.c_uint),
            ("szPname", ctypes.c_wchar * 32),
            ("wTechnology", ctypes.c_ushort),
            ("wVoices", ctypes.c_ushort),
            ("wNotes", ctypes.c_ushort),
            ("wChannelMask", ctypes.c_ushort),
            ("dwSupport", ctypes.c_uint),
        ]

    _MIDI_MAPPER_UINT = 0xFFFFFFFF  # winmm sentinel for MIDI_MAPPER (device -1)

    def _err_text(rc: int) -> str:
        buf = ctypes.create_unicode_buffer(256)
        _winmm.midiOutGetErrorTextW(rc, buf, 256)
        return f"{rc} ({buf.value})"

    def list_output_ports() -> list[tuple[int, str]]:
        """Enumerate winmm MIDI outputs: [(device_index, name), ...].

        device_index -1 (MIDI_MAPPER) is included at the top so the caller
        can offer it as an option — per the win10_midi README its szPname
        on this machine is "Microsoft MIDI Mapper", which routes to the
        registry default (USB MIDI Interface).
        """
        results: list[tuple[int, str]] = []
        # MIDI_MAPPER
        caps = _MIDIOUTCAPSW()
        rc = _winmm.midiOutGetDevCapsW(_MIDI_MAPPER_UINT,
                                       ctypes.byref(caps), ctypes.sizeof(caps))
        if rc == 0:
            results.append((-1, caps.szPname))
        # Numbered devices
        n = _winmm.midiOutGetNumDevs()
        for d in range(n):
            caps = _MIDIOUTCAPSW()
            rc = _winmm.midiOutGetDevCapsW(d, ctypes.byref(caps), ctypes.sizeof(caps))
            if rc == 0:
                results.append((d, caps.szPname))
        return results
else:
    def list_output_ports() -> list[tuple[int, str]]:
        return []


def _trace_bytes(packed: int) -> None:
    """Dump the bytes midiOutShortMsg will transmit for a packed DWORD.
    Windows decides message length from the status byte; mirror that so
    the trace matches what actually leaves the port.
    """
    import time as _time
    status = packed & 0xFF
    if status >= 0xF8:          # System real-time: 1 byte
        n = 1
    elif status == 0xF0:         # SysEx: not via shortmsg
        n = 1
    elif status in (0xF1, 0xF3): # 2-byte system common
        n = 2
    elif status == 0xF2:         # 3-byte system common
        n = 3
    elif status in (0xF4, 0xF5, 0xF6, 0xF7):  # system common/misc 1-byte
        n = 1
    else:
        high = status & 0xF0
        if high in (0xC0, 0xD0): # program change / channel aftertouch: 2 bytes
            n = 2
        else:                     # note on/off, poly AT, CC, pitch bend: 3 bytes
            n = 3
    hexed = " ".join(f"{(packed >> (8 * i)) & 0xFF:02X}" for i in range(n))
    t = f"{_time.perf_counter():.4f}"
    tname = threading.current_thread().name
    print(f"[midi-trace t={t} th={tname}] {hexed}", flush=True)


class UsbMidiOut:
    """winmm MIDI output sink with its own channel.

    Call `open(name_hint=…)` to bind to a device. You can pass:
      - an explicit `device_index` (-1 for MIDI_MAPPER, 0.. for real devices),
      - a `name_hint` substring matched case-insensitively against szPname
        (default "USB MIDI" — matches "USB MIDI Interface"),
      - nothing, in which case the first non-GS, non-mapper device wins.

    `set_enabled(False)` closes the port and silences all held notes; the
    sink stays in the fanout as a no-op until re-enabled.

    `set_channel(ch)` (0-15) retargets future notes and sends ANO on the
    previous channel to clean up.
    """

    DEFAULT_CHANNEL = 6   # 0-indexed == channel 7 in user terms
    _RETRY_DELAY_MS = 300

    def __init__(self,
                 channel: int = DEFAULT_CHANNEL,
                 enabled: bool = False,
                 preferred_name: str = "USB MIDI"):
        self.channel = max(0, min(15, int(channel)))
        self.want_enabled = bool(enabled)
        self.preferred_name = preferred_name

        self._handle = None   # wt.HANDLE() when open, else None
        self._device_index: Optional[int] = None
        self._device_name: Optional[str] = None
        # RLock because panic() / _silence_all() hold the lock while calling
        # _shortmsg + _send_cc, which also try to acquire it. With a plain
        # Lock that deadlocks the sequencer thread mid-stop.
        self._lock = threading.RLock()
        self._active_notes: set[tuple[int, int]] = set()  # (channel, note)
        self.last_error: Optional[str] = None

    # ---- discovery ----

    @staticmethod
    def list_ports() -> list[dict]:
        """Public port list for UI/status. Returns dicts with index + name."""
        return [{"index": idx, "name": name} for idx, name in list_output_ports()]

    # ---- lifecycle ----

    def open(self, device_index: Optional[int] = None,
             name_hint: Optional[str] = None) -> dict:
        """Open a winmm MIDI output. Returns self.status()."""
        if not _IS_WINDOWS:
            self.last_error = "USB MIDI output is Windows-only (winmm)"
            return self.status()

        target = self._pick_target(device_index, name_hint)
        if target is None:
            self.last_error = "no winmm MIDI output device matched"
            return self.status()
        idx, name = target
        if not self._do_open(idx, name):
            return self.status()
        self.want_enabled = True
        return self.status()

    def _pick_target(self, device_index, name_hint):
        if device_index is not None:
            # Even if it isn't currently listed (hot-replug), honour the user's choice.
            for idx, name in list_output_ports():
                if idx == device_index:
                    return (idx, name)
            return (device_index, f"dev {device_index}")
        hint = (name_hint or self.preferred_name or "").lower()
        ports = list_output_ports()
        if hint:
            for idx, name in ports:
                if idx >= 0 and hint in name.lower():
                    return (idx, name)
        for idx, name in ports:
            # Skip the software synth and the mapper; we want the real port.
            low = name.lower()
            if idx == -1 or "microsoft gs" in low or "wavetable" in low:
                continue
            return (idx, name)
        # Last resort: MIDI_MAPPER (routes via the registry default).
        for idx, name in ports:
            if idx == -1:
                return (idx, name)
        return None

    def _do_open(self, idx: int, name: str) -> bool:
        hmo = wt.HANDLE()
        uDev = wt.UINT(idx) if idx >= 0 else wt.UINT(_MIDI_MAPPER_UINT)
        rc = _winmm.midiOutOpen(ctypes.byref(hmo), uDev, 0, 0, 0)
        if rc != 0:
            # One retry after a brief pause — per the README, a transient
            # ALLOCATED can resolve, but a wedged NOMEM won't; don't spin.
            import time
            time.sleep(self._RETRY_DELAY_MS / 1000.0)
            hmo = wt.HANDLE()
            rc = _winmm.midiOutOpen(ctypes.byref(hmo), uDev, 0, 0, 0)
        if rc != 0:
            msg = _err_text(rc)
            self.last_error = f"midiOutOpen dev={idx} '{name}': {msg}"
            print(f"[usb-midi] {self.last_error}")
            if "NOMEM" in msg.upper():
                self.last_error += " — driver wedged; reboot likely required (see win10_midi/README.md)"
            return False
        self._handle = hmo
        self._device_index = idx
        self._device_name = name
        self.last_error = None
        print(f"[usb-midi] opened dev={idx} '{name}' on channel {self.channel + 1}")
        return True

    def close(self):
        self._silence_all()
        with self._lock:
            if self._handle is not None:
                try:
                    _winmm.midiOutReset(self._handle)
                except Exception:
                    pass
                try:
                    _winmm.midiOutClose(self._handle)
                except Exception:
                    pass
            self._handle = None
            self._device_index = None
            self._device_name = None

    # ---- runtime controls ----

    def set_enabled(self, enabled: bool) -> dict:
        enabled = bool(enabled)
        if enabled == self.is_open and enabled == self.want_enabled:
            return self.status()
        self.want_enabled = enabled
        if enabled:
            if not self.is_open:
                self.open()
        else:
            self.close()
        return self.status()

    def set_channel(self, channel: int) -> int:
        ch = max(0, min(15, int(channel)))
        if ch == self.channel:
            return ch
        # ANO on the previous channel so held notes don't hang.
        old = self.channel
        if self.is_open:
            self._send_cc(old, 123, 0)
        with self._lock:
            # Drop any tracked notes on the old channel.
            self._active_notes = {(c, n) for c, n in self._active_notes if c != old}
        self.channel = ch
        print(f"[usb-midi] channel -> {ch + 1}")
        return ch

    # ---- state ----

    @property
    def is_open(self) -> bool:
        return self._handle is not None

    @property
    def enabled(self) -> bool:
        """Does this sink actively emit? (open AND wanted-on)."""
        return self.is_open and self.want_enabled

    def status(self) -> dict:
        return {
            "available": _IS_WINDOWS,
            "enabled": self.enabled,
            "want_enabled": self.want_enabled,
            "device_index": self._device_index,
            "device_name": self._device_name,
            "channel": self.channel,
            "ports": self.list_ports(),
            "error": self.last_error,
        }

    # ---- MIDI sink interface (ignores incoming `channel`; uses self.channel) ----

    def note_on(self, note, velocity=100, channel=0):
        if not self.enabled:
            return
        note = int(note) & 0x7F
        vel = int(velocity) & 0x7F
        ch = self.channel
        msg = 0x90 | ch | (note << 8) | (vel << 16)
        if self._shortmsg(msg):
            with self._lock:
                self._active_notes.add((ch, note))

    def note_off(self, note, channel=0):
        if not self.enabled:
            return
        note = int(note) & 0x7F
        ch = self.channel
        msg = 0x80 | ch | (note << 8)
        self._shortmsg(msg)
        with self._lock:
            self._active_notes.discard((ch, note))

    def program_change(self, program, channel=0):
        if not self.enabled:
            return
        prog = int(program) & 0x7F
        ch = self.channel
        msg = 0xC0 | ch | (prog << 8)
        self._shortmsg(msg)

    def all_notes_off(self, channel=0):
        if not self.enabled:
            return
        self._silence_all()

    # ---- MIDI real-time (System Real-Time) messages ----
    # These are single-byte status messages (0xF8-0xFF) that may be
    # interleaved with running status. midiOutShortMsg takes a 4-byte DWORD;
    # for a 1-byte message the status sits in the low byte and the rest are 0.

    def send_realtime(self, status_byte: int):
        if not self.enabled:
            return
        self._shortmsg(status_byte & 0xFF)

    def send_clock_tick(self):
        self.send_realtime(0xF8)

    def send_transport_start(self):
        self.send_realtime(0xFA)

    def send_transport_continue(self):
        self.send_realtime(0xFB)

    def send_transport_stop(self):
        self.send_realtime(0xFC)

    def panic(self):
        """Nuclear silence for stuck notes from any source — the sequencer,
        a MIDI-clock-driven arpeggiator on the synth, a prior session we
        never cleaned up, anything.

        Order matters:
          1. note_offs for every note we *think* is held, so a compliant
             synth hears an exact release even if it ignores CC 123/120;
          2. blanket note_off across all 128 pitches on self.channel, which
             catches notes the synth is holding that we never sent (e.g.
             an arpeggiator chord retained after Transport Stop);
          3. CC 123 / 120 on every channel as the standard general panic.
        """
        if not self.enabled:
            return
        with self._lock:
            for ch, note in list(self._active_notes):
                self._shortmsg(0x80 | ch | (note << 8))
            self._active_notes.clear()
        for note in range(128):
            self._shortmsg(0x80 | self.channel | (note << 8))
        for ch in range(16):
            self._send_cc(ch, 123, 0)  # All Notes Off
            self._send_cc(ch, 120, 0)  # All Sound Off

    # ---- primitives ----

    def _shortmsg(self, packed: int) -> bool:
        with self._lock:
            if self._handle is None:
                return False
            try:
                # Pass handle as-is (the HANDLE ctypes object) and let winmm
                # take the DWORD as a plain Python int, matching winmm_probe.py.
                rc = _winmm.midiOutShortMsg(self._handle, packed & 0xFFFFFFFF)
            except Exception as e:
                self.last_error = f"midiOutShortMsg: {e}"
                return False
            if _TRACE:
                _trace_bytes(packed)
        if rc != 0:
            self.last_error = f"midiOutShortMsg rc={_err_text(rc)}"
            return False
        return True

    def _send_cc(self, channel: int, cc: int, value: int):
        msg = 0xB0 | (channel & 0x0F) | ((cc & 0x7F) << 8) | ((value & 0x7F) << 16)
        self._shortmsg(msg)

    def _silence_all(self):
        """CC 123 on every channel we've touched, plus note-offs for tracked notes."""
        if not self.is_open:
            self._active_notes.clear()
            return
        # Note-offs first (respects any synth that ignores CC 123).
        with self._lock:
            for ch, note in list(self._active_notes):
                self._shortmsg(0x80 | ch | (note << 8))
            touched = {ch for ch, _ in self._active_notes}
            self._active_notes.clear()
        # Then CC 123 All Notes Off on the current channel at minimum.
        touched.add(self.channel)
        for ch in touched:
            self._send_cc(ch, 123, 0)
