"""MIDI real-time clock tick sender.

Runs a thread that paces MIDI 0xF8 clock ticks at 24 PPQN based on the
current BPM, only while enabled AND the sequencer is playing. The
0xFA/0xFB/0xFC transport bytes are one-shot and go out inline from
main.py's on_transport callback; this module is only the recurring tick
engine.

The ticker reads bpm/playing/enabled under a lock so set_* calls can
arrive from any thread without racing the pacing math.
"""
import threading
import time


class MidiClock:
    PPQN = 24  # MIDI spec: 24 clock ticks per quarter note.

    def __init__(self, sink_getter):
        """`sink_getter()` returns the MIDI sink (e.g. UsbMidiOut) each tick.
        Kept as a callable so a hot-swapped port picks up without the
        caller having to re-wire the clock."""
        self._get_sink = sink_getter
        self._bpm = 120.0
        self._playing = False
        self._enabled = False
        self._shutdown = threading.Event()
        self._wake = threading.Event()
        self._lock = threading.Lock()
        self._thread = threading.Thread(
            target=self._run, daemon=True, name="smut-midiclock"
        )

    def start(self):
        self._thread.start()

    def shutdown(self):
        self._shutdown.set()
        self._wake.set()

    def set_bpm(self, bpm):
        with self._lock:
            self._bpm = max(1.0, float(bpm))
        self._wake.set()

    def set_playing(self, playing):
        with self._lock:
            self._playing = bool(playing)
        self._wake.set()

    def set_enabled(self, enabled):
        with self._lock:
            self._enabled = bool(enabled)
        self._wake.set()

    def _tick_dur(self):
        return 60.0 / max(1.0, self._bpm) / self.PPQN

    def _run(self):
        next_tick = time.perf_counter()
        while not self._shutdown.is_set():
            with self._lock:
                run = self._enabled and self._playing
                tick_dur = self._tick_dur()
            if not run:
                self._wake.clear()
                self._wake.wait(timeout=0.1)
                # Resync the schedule so resumed playback doesn't fire a
                # burst of catch-up ticks.
                next_tick = time.perf_counter()
                continue
            now = time.perf_counter()
            if now >= next_tick:
                sink = self._get_sink()
                if sink is not None:
                    try:
                        sink.send_clock_tick()
                    except Exception as e:
                        print(f"[midi-clock] tick err: {e}")
                next_tick += tick_dur
                # If we're > half a tick behind (GC pause, OS hiccup) jump
                # ahead rather than hammering the sink to catch up.
                if now - next_tick > 0.5 * tick_dur:
                    next_tick = now + tick_dur
                continue
            sleep = next_tick - now
            self._wake.clear()
            self._wake.wait(timeout=max(0.001, sleep))
