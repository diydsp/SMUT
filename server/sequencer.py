import heapq
import threading
import time


def velocity_to_midi(v: int) -> int:
    v = max(1, min(9, int(v)))
    return int(round(1 + (v - 1) * 126 / 8))


class Sequencer:
    """Event-queue sequencer with transport (play/pause/stop).

    Thread lifecycle: start() → shutdown().
    Transport: play() / pause() / stop() (stop = pause + rewind to step 0).
    """

    def __init__(self, song, midi, on_step=None):
        self.song = song
        self.midi = midi
        self.on_step = on_step
        self.on_transport = None
        # Fires once per measure (when the step wraps back to 0). Clients use
        # it as a sync anchor for predictive playhead rendering so they can
        # keep the cursor matched to the server without a tick per step.
        self.on_measure = None
        self._shutdown_evt = threading.Event()
        self._wake = threading.Event()
        self._thread = None
        self._events = []           # min-heap of (fire_at, counter, fn)
        self._counter = 0
        self._ev_lock = threading.Lock()
        self._transport_lock = threading.Lock()
        self._current_step = 0
        self.is_playing = True
        # True only after an explicit stop() — distinguishes "stopped at 0"
        # (clean park) from "paused at 0" (user happened to hit pause on
        # the downbeat). Cleared by play() and pause().
        self.stopped_flag = False
        # Notes we have sent note_on for and not yet matched with a note_off.
        # Belt-and-suspenders over each sink's own tracking: on stop/pause
        # the sequencer iterates this set and sends explicit note_offs to
        # the fanout, so a voice can't sneak past CC 123/120 even if a sink
        # ignores them (some hardware synths do) or a note_on raced in
        # after a sink-level panic.
        self._active_notes: set[tuple[int, int]] = set()  # (channel, note)

    @property
    def current_step(self):
        return self._current_step

    def set_on_transport(self, cb):
        self.on_transport = cb

    # --- thread lifecycle ---

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True, name="smut-seq")
        self._thread.start()

    def shutdown(self):
        self._shutdown_evt.set()
        self._wake.set()
        if self._thread:
            self._thread.join(timeout=1.0)

    # --- transport ---

    def play(self):
        """Resume playback.

        Idempotent: if already playing we still (re-)prime when the event
        queue is empty. That's the recovery path for any stray state the
        thread may have gotten into — a stuck "is_playing=True with no
        pending events" is otherwise a dead end until the server restarts.
        """
        with self._transport_lock:
            was_playing = self.is_playing
            self.is_playing = True
            self.stopped_flag = False
            # Always re-prime if we have nothing scheduled, even when we
            # thought we were playing already (the bug the user hit).
            if not was_playing or self._peek_time() is None:
                self._clear_events()
                self._prime_from_current_step()
        self._notify_transport()

    def pause(self):
        changed = False
        with self._transport_lock:
            if self.is_playing:
                self.is_playing = False
                self.stopped_flag = False
                self._clear_events()
                self._silence_everything()
                changed = True
        if changed:
            self._notify_transport()

    def stop(self):
        """Transport stop: pause + rewind + panic (clears every held note)."""
        with self._transport_lock:
            self.is_playing = False
            self.stopped_flag = True
            self._clear_events()
            self._silence_everything(panic=True)
            self._current_step = 0
        self._notify_transport()

    def panic(self):
        """MIDI panic: all notes/sound off on every channel. No transport change."""
        # Explicit note_offs for anything the sequencer sent and hasn't
        # released yet, then each sink's panic (CC 123/120 everywhere).
        held = list(self._active_notes)
        self._active_notes.clear()
        for _ch, n in held:
            try:
                self.midi.note_off(n)
            except Exception as e:
                print("[seq] panic explicit note_off err:", e)
        try:
            self.midi.panic()
        except Exception as e:
            print("[seq] panic err:", e)

    def _silence_everything(self, panic: bool = False):
        """Belt-and-braces: send explicit note_offs for every note the
        sequencer currently thinks is sounding (covers sinks whose own
        tracking got out of sync), then either panic() every sink (all
        channels, CC 123/120) or do an all_notes_off() on channel 0."""
        # Explicit note_offs first — some hardware synths ignore CC 123/120
        # on specific channels, and a raw note_off is universally honored.
        held = list(self._active_notes)
        self._active_notes.clear()
        for _ch, n in held:
            try:
                self.midi.note_off(n)
            except Exception as e:
                print("[seq] explicit note_off err:", e)
        try:
            if panic and hasattr(self.midi, "panic"):
                self.midi.panic()
            else:
                self.midi.all_notes_off()
        except Exception as e:
            print("[seq] silence err:", e)

    def request_program_change(self):
        self._enqueue(time.perf_counter(), self._send_program_change)

    # --- internals ---

    def _notify_transport(self):
        if self.on_transport:
            try:
                self.on_transport(self.is_playing, self._current_step)
            except Exception as e:
                print("[seq] on_transport err:", e)
        if self.on_step:
            try:
                self.on_step(self._current_step)
            except Exception as e:
                print("[seq] on_step err:", e)

    def _clear_events(self):
        with self._ev_lock:
            self._events = []
        self._wake.set()

    def _prime_from_current_step(self):
        now = time.perf_counter()
        self._enqueue(now, self._send_program_change)
        step = self._current_step
        self._enqueue(now, (lambda i=step, t=now: self._fire_step(i, t)))
        self._schedule_step_notes(step, now)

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
        self._enqueue(now, self._send_program_change)
        first_step_time = now + 0.5 * step_dur
        self._enqueue(first_step_time, lambda t=first_step_time: self._fire_step(0, t))
        self._schedule_step_notes(0, first_step_time)

        while not self._shutdown_evt.is_set():
            # Outer try/except so a bug anywhere in the loop body can't kill
            # the thread and leave transport buttons silently non-functional.
            try:
                if not self.is_playing:
                    self._wake.clear()
                    self._wake.wait(timeout=0.2)
                    continue

                now = time.perf_counter()
                due = self._pop_due(now)
                for _, _, fn in due:
                    if not self.is_playing:
                        break
                    try:
                        fn()
                    except Exception as e:
                        print("[seq] event error:", e)
                    # If stop/pause flipped is_playing while fn() was
                    # halfway through sending a note_on, the main thread's
                    # panic has already completed and the new voice is now
                    # hanging. Re-panic from inside the sequencer thread so
                    # the race can't leak a held note past Stop. We use
                    # self.panic() (not self.midi.panic()) so the sequencer-
                    # level _active_notes set gets cleared too — otherwise
                    # a stale entry there would trip the do_note_on guard
                    # on the very next play.
                    if not self.is_playing:
                        try:
                            self.panic()
                        except Exception as e:
                            print("[seq] post-stop panic err:", e)
                        break

                if not self.is_playing:
                    continue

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
            except Exception as e:
                print(f"[seq] loop error (continuing): {e}")
                # Avoid tight spin if something keeps raising.
                self._shutdown_evt.wait(timeout=0.1)

        try:
            self.midi.panic()
        except Exception:
            pass

    def _send_program_change(self):
        with self.song.lock:
            prog = self.song.program
        try:
            self.midi.program_change(prog)
        except Exception as e:
            print("[seq] program_change error:", e)

    def _schedule_step_notes(self, step_index: int, step_time: float):
        step_dur = self._step_duration()
        with self.song.lock:
            mt = self.song.steps[step_index].microtiming
        offset = mt * step_dur / 12.0
        note_on_time = step_time + offset

        def do_note_on(idx=step_index):
            with self.song.lock:
                s = self.song.steps[idx]
                enabled = s.enabled
                note = s.note
                vel = velocity_to_midi(s.velocity)
                on_time = max(0.1, min(4.0, s.on_time))
            if not enabled:
                return
            # Guard against a previous note_off that never happened (a timing
            # edge or a user re-trigger on a slow release instrument stacks
            # voices otherwise). Send an explicit note_off first for the
            # same pitch, remove it from our active set, then the fresh
            # note_on starts cleanly.
            if (0, note) in self._active_notes:
                try:
                    self.midi.note_off(note)
                except Exception as e:
                    print("[seq] guard note_off err:", e)
                self._active_notes.discard((0, note))
            self.midi.note_on(note, velocity=vel)
            self._active_notes.add((0, note))
            step_d = self._step_duration()
            off_at = time.perf_counter() + on_time * step_d

            def do_note_off(n=note):
                try:
                    self.midi.note_off(n)
                finally:
                    self._active_notes.discard((0, n))

            self._enqueue(off_at, do_note_off)

        self._enqueue(note_on_time, do_note_on)

    def _fire_step(self, step_index: int, planned_time: float):
        self._current_step = step_index
        if self.on_step is not None:
            try:
                self.on_step(step_index)
            except Exception as e:
                print("[seq] on_step err:", e)

        step_dur = self._step_duration()
        with self.song.lock:
            num = len(self.song.steps)
        # Measure anchor: on step 0, give clients the freshest BPM / step
        # period so their predictive playhead can resync without waiting for
        # the next step tick. Position is implicitly 0 (that's the hook).
        if step_index == 0 and self.on_measure is not None:
            try:
                self.on_measure(num, step_dur)
            except Exception as e:
                print("[seq] on_measure err:", e)
        next_index = (step_index + 1) % num
        next_step_time = planned_time + step_dur

        self._enqueue(next_step_time, (lambda i=next_index, t=next_step_time: self._fire_step(i, t)))
        self._schedule_step_notes(next_index, next_step_time)
        if next_index == 0:
            pc_time = next_step_time - 0.5 * step_dur
            self._enqueue(pc_time, self._send_program_change)
