from threading import RLock


class Step:
    __slots__ = ("note", "enabled")

    def __init__(self, note: int = 60, enabled: bool = False):
        self.note = note
        self.enabled = enabled

    def to_dict(self):
        return {"note": self.note, "enabled": self.enabled}


class SongState:
    NUM_STEPS = 16

    def __init__(self):
        self.lock = RLock()
        self.steps = [Step(note=60 + (i % 8), enabled=False) for i in range(self.NUM_STEPS)]
        self.bpm = 120

    def to_dict(self):
        with self.lock:
            return {
                "bpm": self.bpm,
                "num_steps": self.NUM_STEPS,
                "steps": [s.to_dict() for s in self.steps],
            }
