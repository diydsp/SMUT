from threading import RLock


class Step:
    __slots__ = ("note", "enabled", "velocity", "on_time", "microtiming")

    def __init__(self, note: int = 60, enabled: bool = False,
                 velocity: int = 7, on_time: float = 0.9,
                 microtiming: int = 0):
        self.note = note
        self.enabled = enabled
        self.velocity = velocity       # 1..9, maps linearly to MIDI 1..127
        self.on_time = on_time         # in step units, 0.1 resolution, 0.1..4.0
        self.microtiming = microtiming  # -6..+6, in 1/12-step units (±½ step)

    def to_dict(self):
        return {
            "note": self.note,
            "enabled": self.enabled,
            "velocity": self.velocity,
            "on_time": round(self.on_time, 1),
            "microtiming": self.microtiming,
        }


class SongState:
    NUM_STEPS = 16

    def __init__(self):
        self.lock = RLock()
        self.steps = [Step(note=60 + (i % 8)) for i in range(self.NUM_STEPS)]
        self.bpm = 120
        self.program = 0  # GM program 0..127 (0 = Acoustic Grand Piano)

    def to_dict(self):
        with self.lock:
            return {
                "bpm": self.bpm,
                "num_steps": self.NUM_STEPS,
                "program": self.program,
                "steps": [s.to_dict() for s in self.steps],
            }
