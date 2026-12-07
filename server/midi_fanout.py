"""Tiny MIDI multiplexer so the sequencer can drive several sinks."""


class MidiFanout:
    """Quacks like MidiOut; forwards each call to every sink it's told about.

    Each sink must implement note_on / note_off / program_change /
    all_notes_off. Exceptions in a sink are logged but never propagate —
    one dead channel must not take the rest down.
    """

    def __init__(self, sinks=None):
        self.sinks = list(sinks or [])

    def add(self, sink):
        self.sinks.append(sink)

    def remove(self, sink):
        try:
            self.sinks.remove(sink)
        except ValueError:
            pass

    def _call(self, name, *args, **kwargs):
        for s in self.sinks:
            fn = getattr(s, name, None)
            if fn is None:
                continue
            try:
                fn(*args, **kwargs)
            except Exception as e:
                print(f"[midi-fanout] {s.__class__.__name__}.{name}: {e}")

    def note_on(self, note, velocity=100, channel=0):
        self._call("note_on", note, velocity, channel)

    def note_off(self, note, channel=0):
        self._call("note_off", note, channel)

    def program_change(self, program, channel=0):
        self._call("program_change", program, channel)

    def all_notes_off(self, channel=0):
        self._call("all_notes_off", channel)

    def panic(self):
        """Broad all-notes/sound-off across every channel on every sink.
        Sinks that don't implement panic fall back to all_notes_off."""
        for s in self.sinks:
            try:
                if hasattr(s, "panic"):
                    s.panic()
                elif hasattr(s, "all_notes_off"):
                    s.all_notes_off(0)
            except Exception as e:
                print(f"[midi-fanout] {s.__class__.__name__}.panic: {e}")
