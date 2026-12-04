import asyncio
import json
import socket
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles

from server.midi_out import MidiOut
from server.sequencer import Sequencer
from server.song import SongState

STATIC = Path(__file__).parent / "static"


class Broadcaster:
    def __init__(self):
        self.clients: set[WebSocket] = set()
        self.loop = None

    def set_loop(self, loop):
        self.loop = loop

    async def register(self, ws):
        self.clients.add(ws)

    async def unregister(self, ws):
        self.clients.discard(ws)

    async def send_all(self, msg):
        if not self.clients:
            return
        payload = json.dumps(msg)
        dead = []
        for ws in list(self.clients):
            try:
                await ws.send_text(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.clients.discard(ws)

    def send_all_threadsafe(self, msg):
        if self.loop is None:
            return
        try:
            asyncio.run_coroutine_threadsafe(self.send_all(msg), self.loop)
        except RuntimeError:
            pass


song = SongState()
midi = MidiOut()
broadcaster = Broadcaster()


def _on_step(step: int):
    broadcaster.send_all_threadsafe({"type": "tick", "step": step})


sequencer = Sequencer(song, midi, on_step=_on_step)


def _lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    broadcaster.set_loop(asyncio.get_running_loop())
    midi.open()
    sequencer.start()
    ip = _lan_ip()
    print(f"[smut] on http://{ip}:8765  (also http://localhost:8765)")
    try:
        yield
    finally:
        sequencer.stop()
        midi.close()


app = FastAPI(lifespan=lifespan)


def _handle_edit(msg: dict) -> bool:
    t = msg.get("type")
    if t == "set_note":
        step = int(msg["step"])
        note = max(0, min(127, int(msg["note"])))
        with song.lock:
            if 0 <= step < len(song.steps):
                song.steps[step].note = note
                return True
    elif t == "nudge_note":
        step = int(msg["step"])
        delta = int(msg["delta"])
        with song.lock:
            if 0 <= step < len(song.steps):
                s = song.steps[step]
                s.note = max(0, min(127, s.note + delta))
                return True
    elif t == "nudge_velocity":
        step = int(msg["step"])
        delta = int(msg["delta"])
        with song.lock:
            if 0 <= step < len(song.steps):
                s = song.steps[step]
                s.velocity = max(1, min(9, s.velocity + delta))
                return True
    elif t == "nudge_microtiming":
        step = int(msg["step"])
        delta = int(msg["delta"])
        with song.lock:
            if 0 <= step < len(song.steps):
                s = song.steps[step]
                s.microtiming = max(-6, min(6, s.microtiming + delta))
                return True
    elif t == "nudge_on_time":
        step = int(msg["step"])
        delta = float(msg["delta"])
        with song.lock:
            if 0 <= step < len(song.steps):
                s = song.steps[step]
                s.on_time = round(max(0.1, min(4.0, s.on_time + delta)), 1)
                return True
    elif t == "toggle":
        step = int(msg["step"])
        with song.lock:
            if 0 <= step < len(song.steps):
                song.steps[step].enabled = not song.steps[step].enabled
                return True
    elif t == "bpm":
        bpm = max(20, min(300, int(msg["bpm"])))
        with song.lock:
            song.bpm = bpm
            return True
    elif t == "nudge_program":
        delta = int(msg["delta"])
        with song.lock:
            song.program = max(0, min(127, song.program + delta))
        sequencer.request_program_change()
        return True
    return False


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    await broadcaster.register(ws)
    try:
        await ws.send_text(json.dumps({"type": "state", "song": song.to_dict()}))
        while True:
            text = await ws.receive_text()
            try:
                msg = json.loads(text)
            except json.JSONDecodeError:
                continue
            if _handle_edit(msg):
                await broadcaster.send_all({"type": "state", "song": song.to_dict()})
    except WebSocketDisconnect:
        pass
    finally:
        await broadcaster.unregister(ws)


app.mount("/", StaticFiles(directory=str(STATIC), html=True), name="static")
