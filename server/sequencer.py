import heapq
import threading
import time


def velocity_to_midi(v: int) -> int:
    """Map UI velocity 1..9 → MIDI velocity 1..127 linearly."""
    v = max(1, min(9, int(v)))
    return int(round(1 + (v - 1) * 126 / 8))


class Sequencer:
    """Event-queue sequencer. A single dedicated thread handles step
    fires, scheduled note-offs, and program changes from one min-heap.
    """

    def __init__(self, song, midi, on_step=None):
        self.song = song
        self.midi = midi
        self.on_step = on_step
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread = None
        self._events = []  # min-heap of (fire_at, counter, fn)
        self._counter = 0
        self._ev_lock = threading.Lock()
        self._current_step = 0

    @property
    def current_step(self):
        return self._current_step

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True, name="smut-seq")
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._wake.set()
        if self._thread:
            self._thread.join(timeout=1.0)

    def request_program_change(self):
        """Fire a program change immediately (safe to call from any thread)."""
        self._enqueue(time.perf_counter(), self._send_program_change)

    def _step_duration(self) -> float:
        with self.song.lock:
            return 60.0 / self.song.bpm / 4.0

    def _enqueue(self, t, fn):
        with self._ev_lock:
            self._counter += 1
            heapq.heappush(self._events, (t, self._counter, fn))
        self._wake.set()

    def _peek_time(self):
        with self._ev_lock:
            return self._events[0][0] if self._events else None

    def _pop_due(self, now):
        due = []
        with self._ev_lock:
            while self._events and self._events[0][0] <= now:
                due.append(heapq.heappop(self._events))
        return due

    def _run(self):
        now = time.perf_counter()
        step_dur = self._step_duration()
        # send the current program at startup, then step 0 fires 0.5 steps later
        # so the PC lands before the first note.
        self._enqueue(now, self._send_program_change)
        first_step_time = now + 0.5 * step_dur
        self._enqueue(first_step_time, lambda t=first_step_time: self._fire_step(0, t))

        while not self._stop.is_set():
            now = time.perf_counter()
            for _, _, fn in self._pop_due(now):
                try:
                    fn()
                except Exception as e:
                    print("[seq] event error:", e)

            nxt = self._peek_time()
            if nxt is None:
                self._wake.clear()
                self._wake.wait(timeout=0.1)
                continue
            now = time.perf_counter()
            sleep = nxt - now
            if sleep > 0:
                self._wake.clear()
                self._wake.wait(timeout=sleep)

        # shutdown: quiet any still-playing notes
        try:
            self.midi.all_notes_off()
        except Exception:
            pass

    def _send_program_change(self):
        with self.song.lock:
            prog = self.song.program
        try:
            self.midi.program_change(prog)
        except Exception as e:
            print("[seq] program_change error:", e)

    def _fire_step(self, step_index: int, planned_time: float):
        self._current_step = step_index
        step_dur = self._step_duration()

        with self.song.lock:
            num = len(self.song.steps)
            s = self.song.steps[step_index]
            note = s.note
            enabled = s.enabled
            vel = velocity_to_midi(s.velocity)
            on_time = max(0.1, min(4.0, s.on_time))

        if enabled:
            self.midi.note_on(note, velocity=vel)
            off_at = time.perf_counter() + on_time * step_dur
            self._enqueue(off_at, (lambda n=note: self.midi.note_off(n)))

        if self.on_step is not None:
            try:
                self.on_step(step_index)
            except Exception as e:
                print("[seq] on_step err:", e)

        # schedule next step at planned_time + step_dur (drift-free baseline)
        next_index = (step_index + 1) % num
        next_time = planned_time + step_dur
        self._enqueue(next_time, (lambda i=next_index, t=next_time: self._fire_step(i, t)))

        # on wrap, schedule the PC for 0.5 steps before the next step 0
        if next_index == 0:
            pc_time = next_time - 0.5 * step_dur
            self._enqueue(pc_time, self._send_program_change)
