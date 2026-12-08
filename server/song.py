from threading import RLock


class Step:
    __slots__ = ("note", "enabled", "velocity", "on_time", "microtiming")

    def __init__(self, note: int = 60, enabled: bool = False,
                 velocity: int = 7, on_time: float = 0.9,
                 microtiming: int = 0):
        self.note = note
        self.enabled = enabled
        self.velocity = velocity
        self.on_time = on_time
        self.microtiming = microtiming  # -6..+6 in 1/12-step units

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
        self.program = 0

    def to_dict(self):
        with self.lock:
            return {
                "bpm": self.bpm,
                "num_steps": self.NUM_STEPS,
                "program": self.program,
                "steps": [s.to_dict() for s in self.steps],
            }

    def rotate(self, delta: int) -> None:
        """Rotate the pattern by `delta` steps (wrap-around). Positive =
        shift right. Preserves every per-step attribute; handy for trying
        the same motif starting on a different beat."""
        with self.lock:
            n = self.NUM_STEPS
            if n == 0:
                return
            d = int(delta) % n
            if d == 0:
                return
            self.steps = self.steps[-d:] + self.steps[:-d]

    def load_from_dict(self, data: dict) -> None:
        """Apply a previously saved dict, clamping each field. Unknown keys ignored."""
        with self.lock:
            if isinstance(data.get("bpm"), int):
                self.bpm = max(20, min(300, data["bpm"]))
            if isinstance(data.get("program"), int):
                self.program = max(0, min(127, data["program"]))
            steps = data.get("steps")
            if isinstance(steps, list):
                for i, sd in enumerate(steps[: self.NUM_STEPS]):
                    if not isinstance(sd, dict):
                        continue
                    s = self.steps[i]
                    if isinstance(sd.get("note"), int):
                        s.note = max(0, min(127, sd["note"]))
                    if isinstance(sd.get("enabled"), bool):
                        s.enabled = sd["enabled"]
                    if isinstance(sd.get("velocity"), int):
                        s.velocity = max(1, min(9, sd["velocity"]))
                    if isinstance(sd.get("on_time"), (int, float)):
                        s.on_time = round(max(0.1, min(4.0, float(sd["on_time"]))), 1)
                    if isinstance(sd.get("microtiming"), int):
                        s.microtiming = max(-6, min(6, sd["microtiming"]))
