import threading
import time


class Sequencer:
    """16-step sequencer. One dedicated thread drives timing;
    reads song state under the song's lock each step."""

    def __init__(self, song, midi, on_tick=None):
        self.song = song
        self.midi = midi
        self.on_tick = on_tick
        self.step = 0
        self._stop = threading.Event()
        self._thread = None
        self._current_note = None

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True, name="smut-sequencer")
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=1.0)

    def _run(self):
        next_time = time.perf_counter()
        while not self._stop.is_set():
            self._fire_step()
            if self.on_tick is not None:
                try:
                    self.on_tick(self.step)
                except Exception as e:
                    print("[sequencer] on_tick error:", e)
            self.step = (self.step + 1) % self.song.NUM_STEPS

            with self.song.lock:
                bpm = self.song.bpm
            interval = 60.0 / bpm / 4.0

            next_time += interval
            sleep = next_time - time.perf_counter()
            if sleep > 0:
                # use Event.wait so stop() can interrupt a long sleep
                if self._stop.wait(sleep):
                    break
            else:
                next_time = time.perf_counter()
        # kill any hanging note on shutdown
        if self._current_note is not None:
            self.midi.note_off(self._current_note)
            self._current_note = None

    def _fire_step(self):
        if self._current_note is not None:
            self.midi.note_off(self._current_note)
            self._current_note = None
        with self.song.lock:
            s = self.song.steps[self.step]
            note = s.note
            enabled = s.enabled
        if enabled:
            self.midi.note_on(note, velocity=100)
            self._current_note = note
