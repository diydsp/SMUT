import asyncio
import hashlib
import json
import socket
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from server.audio_stream import AudioStreamer
from server.midi_clock import MidiClock
from server.midi_fanout import MidiFanout
from server.midi_out import MidiOut
from server.sequencer import Sequencer
from server.song import SongState
from server.usb_midi_out import UsbMidiOut

STATIC = Path(__file__).parent / "static"
STATE_PATH = Path(__file__).resolve().parent.parent / "state.json"
SAVE_INTERVAL = 10.0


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
midi_out = MidiOut()
usb_midi = UsbMidiOut()
broadcaster = Broadcaster()
audio_streamer = AudioStreamer()
# MidiFanout drives the GS Wavetable (channel 0), the fluid synth (channel B),
# and the USB MIDI port (own channel enforced by the sink). Fluid's own
# availability is decided inside audio_streamer.start(); either way the fanout
# holds the reference now so the sequencer never changes sinks.
midi = MidiFanout([midi_out, audio_streamer.fluid, usb_midi])
# Local MIDI routing: when False, notes stop going to the hardware/GS Wavetable
# port (useful to kill the loopback feedback loop when you listen on the same
# machine). Only ever affects midi_out membership in the fanout; fluid stays.
midi_local_enabled = True

# MIDI sync broadcast: Transport messages (0xFA/0xFB/0xFC) and clock ticks
# (0xF8) go to the USB MIDI sink only — the fluid synth and the Wavetable
# aren't meant to receive these. Both default OFF so a user plugging a new
# sequencer in doesn't see unexpected sync traffic.
send_midi_transport = False
send_midi_clock = False
_last_playing = False
midi_clock = MidiClock(lambda: usb_midi)


def _set_midi_local(enabled: bool) -> bool:
    global midi_local_enabled
    enabled = bool(enabled)
    if enabled == midi_local_enabled:
        return midi_local_enabled
    midi_local_enabled = enabled
    if enabled:
        if midi_out not in midi.sinks:
            midi.add(midi_out)
    else:
        try:
            midi_out.all_notes_off()
        except Exception:
            pass
        midi.remove(midi_out)
    print(f"[smut] local MIDI -> {'on' if enabled else 'off'}")
    return enabled


def _on_step(step: int):
    broadcaster.send_all_threadsafe({"type": "tick", "step": step})


def _on_transport(playing: bool, step: int):
    global _last_playing
    # MIDI sync broadcast: edge-trigger the transport bytes. Start vs
    # Continue is decided by whether the sequencer is at step 0 at the
    # moment we transition to playing (stop() rewinds to 0, pause() leaves
    # position alone), which matches the spec's Start=from-top /
    # Continue=from-wherever distinction well enough for a first pass.
    if send_midi_transport and usb_midi.enabled and playing != _last_playing:
        try:
            if playing:
                if step == 0:
                    usb_midi.send_transport_start()
                else:
                    usb_midi.send_transport_continue()
            else:
                usb_midi.send_transport_stop()
        except Exception as e:
            print(f"[smut] midi transport err: {e}")
    _last_playing = playing
    midi_clock.set_playing(playing)
    # The sequencer owns the stopped-vs-paused distinction via its
    # stopped_flag (set by stop(), cleared by play()/pause()), so pausing on
    # the downbeat still shows "paused" rather than masquerading as stopped.
    broadcaster.send_all_threadsafe({
        "type": "transport",
        "playing": playing,
        "step": step,
        "stopped": sequencer.stopped_flag,
    })


def _on_measure(num_steps: int, step_dur: float):
    """Per-measure sync anchor. Lets clients re-pin their predictive
    playhead to the server's clock once per bar."""
    broadcaster.send_all_threadsafe({
        "type": "sync",
        "step": 0,
        "bpm": song.bpm,
        "step_period_ms": step_dur * 1000.0,
        "measure_period_ms": step_dur * num_steps * 1000.0,
        "num_steps": num_steps,
    })


sequencer = Sequencer(song, midi, on_step=_on_step)
sequencer.set_on_transport(_on_transport)
sequencer.on_measure = _on_measure


def _lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


def _collect_state() -> dict:
    """Everything we persist: song + audio/mixer + routing settings.

    The snapshot is deliberately a *settings* snapshot, not live telemetry —
    e.g. bitrate and capture_mode are saved, but listener counts and transient
    error strings are not. On load, each section is best-effort and ignored
    if malformed; unknown keys are kept so hand-edits round-trip.
    """
    a = audio_streamer.status()
    channels = a.get("channels") or {}
    cap = channels.get("capture") or {}
    syn = channels.get("synth") or {}
    return {
        **song.to_dict(),
        "audio": {
            "bitrate_kbps": a.get("bitrate_kbps"),
            "capture_mode": a.get("capture_mode"),
            "block_size": a.get("block_size"),
            "enc_quality": a.get("enc_quality"),
            "codec": a.get("codec"),
            "opus_fec": a.get("opus_fec"),
            "opus_dtx": a.get("opus_dtx"),
            "channels": {
                "capture": {"gain": cap.get("gain"), "mute": cap.get("mute")},
                "synth":   {"gain": syn.get("gain"), "mute": syn.get("mute")},
            },
            "soundfont": syn.get("soundfont"),
        },
        "routing": {
            "midi_local": midi_local_enabled,
            "usb_midi": {
                "enabled": usb_midi.want_enabled,
                "channel": usb_midi.channel,
                "device_index": usb_midi._device_index,
            },
            "midi_transport": send_midi_transport,
            "midi_clock": send_midi_clock,
        },
    }


def _apply_audio_settings(a: dict):
    if not isinstance(a, dict):
        return
    try:
        if isinstance(a.get("bitrate_kbps"), int):
            audio_streamer.bitrate_kbps = a["bitrate_kbps"]  # pre-start: no encoder yet
        if isinstance(a.get("capture_mode"), str):
            audio_streamer.capture_mode = a["capture_mode"]
        if isinstance(a.get("block_size"), int):
            audio_streamer.block_size = a["block_size"]
        if isinstance(a.get("enc_quality"), int):
            audio_streamer.enc_quality = a["enc_quality"]
        if isinstance(a.get("opus_fec"), bool):
            audio_streamer.opus_fec = a["opus_fec"]
        if isinstance(a.get("opus_dtx"), bool):
            audio_streamer.opus_dtx = a["opus_dtx"]
        # Codec restore is deferred until after start(): if libopus isn't
        # there, we silently stay on mp3. _pending_codec carries the wish.
        if isinstance(a.get("codec"), str):
            audio_streamer._pending_codec = a["codec"]
        chans = a.get("channels") or {}
        for name in ("capture", "synth"):
            c = chans.get(name) or {}
            if name in audio_streamer.channels:
                ch = audio_streamer.channels[name]
                if isinstance(c.get("gain"), (int, float)):
                    ch.gain = max(0.0, min(2.0, float(c["gain"])))
                if isinstance(c.get("mute"), bool):
                    ch.mute = c["mute"]
    except Exception as e:
        print(f"[smut] audio settings apply err: {e}")


def _apply_routing_settings(r: dict):
    """Captured at startup; the actual port open happens after midi_out.open()."""
    global midi_local_enabled, _pending_usb_cfg, send_midi_transport, send_midi_clock
    if not isinstance(r, dict):
        return
    if isinstance(r.get("midi_local"), bool):
        midi_local_enabled = r["midi_local"]
    u = r.get("usb_midi") or {}
    if isinstance(u, dict):
        _pending_usb_cfg = {
            "enabled": bool(u.get("enabled", False)),
            "channel": int(u.get("channel", UsbMidiOut.DEFAULT_CHANNEL)),
            "device_index": u.get("device_index"),
        }
    if isinstance(r.get("midi_transport"), bool):
        send_midi_transport = r["midi_transport"]
    if isinstance(r.get("midi_clock"), bool):
        send_midi_clock = r["midi_clock"]


_pending_usb_cfg: Optional[dict] = None


def _load_state():
    if not STATE_PATH.exists():
        return
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        song.load_from_dict(data)
        _apply_audio_settings(data.get("audio") or {})
        _apply_routing_settings(data.get("routing") or {})
        print(f"[smut] loaded state from {STATE_PATH}")
    except Exception as e:
        print(f"[smut] failed to load state: {e}")


def _apply_pending_soundfont_from_state(path: Path):
    """If state.json named a soundfont, try to load it after fluid starts."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return
    sf = (data.get("audio") or {}).get("soundfont")
    if sf and audio_streamer.fluid.enabled:
        try:
            audio_streamer.fluid.load_soundfont(sf)
        except Exception as e:
            print(f"[smut] couldn't restore soundfont {sf!r}: {e}")


def _save_state_now():
    try:
        payload = json.dumps(_collect_state(), indent=2)
        tmp = STATE_PATH.with_suffix(".json.tmp")
        tmp.write_text(payload, encoding="utf-8")
        tmp.replace(STATE_PATH)
    except Exception as e:
        print(f"[smut] save error: {e}")


async def _save_loop(interval: float = SAVE_INTERVAL):
    last_hash = None
    try:
        while True:
            await asyncio.sleep(interval)
            payload = json.dumps(_collect_state(), sort_keys=True)
            h = hashlib.sha256(payload.encode()).hexdigest()
            if h != last_hash:
                _save_state_now()
                last_hash = h
    except asyncio.CancelledError:
        pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    loop = asyncio.get_running_loop()
    broadcaster.set_loop(loop)
    audio_streamer.set_loop(loop)
    _load_state()
    midi_out.open()
    audio_streamer.start()  # starts fluid synth too (if sf2 + libfluidsynth present)
    # Apply deferred codec from state.json (lazily, so libopus errors don't
    # block the whole server from coming up).
    pending_codec = getattr(audio_streamer, "_pending_codec", None)
    if pending_codec and pending_codec != audio_streamer.codec:
        try:
            audio_streamer.set_codec(pending_codec)
        except Exception as e:
            print(f"[smut] couldn't restore codec {pending_codec!r}: {e}")
    # Restore the saved soundfont (fluid must be up by now) + USB MIDI routing.
    if STATE_PATH.exists():
        _apply_pending_soundfont_from_state(STATE_PATH)
    if _pending_usb_cfg is not None:
        usb_midi.channel = max(0, min(15, int(_pending_usb_cfg["channel"])))
        if _pending_usb_cfg["enabled"]:
            usb_midi.open(device_index=_pending_usb_cfg.get("device_index"))
    # If we loaded midi_local=False from state, drop the GS Wavetable sink.
    if not midi_local_enabled and midi_out in midi.sinks:
        midi.remove(midi_out)
    sequencer.start()
    midi_clock.set_bpm(song.bpm)
    midi_clock.set_playing(sequencer.is_playing)
    midi_clock.set_enabled(send_midi_clock)
    midi_clock.start()
    ip = _lan_ip()
    print(f"[smut] on http://{ip}:8765  (also http://localhost:8765)")
    saver_task = asyncio.create_task(_save_loop())
    try:
        yield
    finally:
        saver_task.cancel()
        try:
            await saver_task
        except (Exception, asyncio.CancelledError):
            pass
        audio_streamer.stop()
        sequencer.shutdown()
        midi_clock.shutdown()
        midi_out.close()
        usb_midi.close()
        _save_state_now()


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
        midi_clock.set_bpm(bpm)
        return True
    elif t == "nudge_program":
        delta = int(msg["delta"])
        with song.lock:
            song.program = max(0, min(127, song.program + delta))
        sequencer.request_program_change()
        return True
    elif t == "rotate":
        delta = int(msg.get("delta", 0))
        song.rotate(delta)
        return True
    elif t == "transport":
        action = msg.get("action")
        if action == "play":
            sequencer.play()
        elif action == "pause":
            sequencer.pause()
        elif action == "stop":
            sequencer.stop()
        elif action == "panic":
            sequencer.panic()
        return False
    elif t == "mixer":
        try:
            audio_streamer.set_channel(
                msg["channel"],
                gain=msg.get("gain"),
                mute=msg.get("mute"),
            )
        except Exception as e:
            print(f"[smut] mixer edit err: {e}")
        broadcaster.send_all_threadsafe({"type": "audio", "audio": audio_streamer.status()})
        return False
    elif t == "bitrate":
        try:
            audio_streamer.set_bitrate(int(msg["kbps"]))
        except Exception as e:
            print(f"[smut] bitrate err: {e}")
        broadcaster.send_all_threadsafe({"type": "audio", "audio": audio_streamer.status()})
        return False
    elif t == "block_size":
        try:
            audio_streamer.set_block_size(int(msg["frames"]))
        except Exception as e:
            print(f"[smut] block_size err: {e}")
        broadcaster.send_all_threadsafe({"type": "audio", "audio": audio_streamer.status()})
        return False
    elif t == "enc_quality":
        try:
            audio_streamer.set_enc_quality(int(msg["q"]))
        except Exception as e:
            print(f"[smut] enc_quality err: {e}")
        broadcaster.send_all_threadsafe({"type": "audio", "audio": audio_streamer.status()})
        return False
    elif t == "codec":
        try:
            audio_streamer.set_codec(str(msg["codec"]))
        except Exception as e:
            print(f"[smut] codec err: {e}")
        broadcaster.send_all_threadsafe({"type": "audio", "audio": audio_streamer.status()})
        return False
    elif t == "opus_fec":
        try:
            audio_streamer.set_opus_fec(bool(msg.get("enabled", False)))
        except Exception as e:
            print(f"[smut] opus_fec err: {e}")
        broadcaster.send_all_threadsafe({"type": "audio", "audio": audio_streamer.status()})
        return False
    elif t == "opus_dtx":
        try:
            audio_streamer.set_opus_dtx(bool(msg.get("enabled", False)))
        except Exception as e:
            print(f"[smut] opus_dtx err: {e}")
        broadcaster.send_all_threadsafe({"type": "audio", "audio": audio_streamer.status()})
        return False
    elif t == "record":
        # action: "start" | "pause" | "stop". Pause toggles into/out of
        # paused state from recording; see record_pause().
        action = str(msg.get("action", "")).lower()
        try:
            if action == "start":
                audio_streamer.record_start()
            elif action == "pause":
                audio_streamer.record_pause()
            elif action == "stop":
                audio_streamer.record_stop()
            else:
                print(f"[smut] unknown record action {action!r}")
        except Exception as e:
            print(f"[smut] record err: {e}")
        broadcaster.send_all_threadsafe({"type": "audio", "audio": audio_streamer.status()})
        return False
    elif t == "capture":
        try:
            audio_streamer.set_capture_mode(str(msg["mode"]))
        except Exception as e:
            print(f"[smut] capture mode err: {e}")
        broadcaster.send_all_threadsafe({"type": "audio", "audio": audio_streamer.status()})
        return False
    elif t == "midi_local":
        _set_midi_local(bool(msg.get("enabled", True)))
        broadcaster.send_all_threadsafe({"type": "routing", **_routing_snapshot()})
        return False
    elif t == "soundfont":
        try:
            audio_streamer.fluid.load_soundfont(str(msg["filename"]))
        except Exception as e:
            print(f"[smut] soundfont load err: {e}")
        broadcaster.send_all_threadsafe({"type": "audio", "audio": audio_streamer.status()})
        return False
    elif t == "usb_midi":
        try:
            if "channel" in msg:
                usb_midi.set_channel(int(msg["channel"]))
            if "device_index" in msg:
                # User-chosen port (incl. -1 for MIDI_MAPPER). Reopen if enabled.
                usb_midi.close()
                if usb_midi.want_enabled or msg.get("enabled"):
                    usb_midi.open(device_index=int(msg["device_index"]))
            if "enabled" in msg:
                usb_midi.set_enabled(bool(msg["enabled"]))
        except Exception as e:
            print(f"[smut] usb_midi err: {e}")
        broadcaster.send_all_threadsafe({"type": "routing", **_routing_snapshot()})
        return False
    elif t == "midi_transport":
        global send_midi_transport
        send_midi_transport = bool(msg.get("enabled", False))
        broadcaster.send_all_threadsafe({"type": "routing", **_routing_snapshot()})
        return False
    elif t == "midi_clock":
        global send_midi_clock
        send_midi_clock = bool(msg.get("enabled", False))
        midi_clock.set_enabled(send_midi_clock)
        broadcaster.send_all_threadsafe({"type": "routing", **_routing_snapshot()})
        return False
    return False


def _routing_snapshot() -> dict:
    return {
        "midi_local": midi_local_enabled,
        "usb_midi": usb_midi.status(),
        "midi_transport": send_midi_transport,
        "midi_clock": send_midi_clock,
    }


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    await broadcaster.register(ws)
    try:
        await ws.send_text(json.dumps({
            "type": "state",
            "song": song.to_dict(),
            "transport": {
                "playing": sequencer.is_playing,
                "step": sequencer.current_step,
                "stopped": sequencer.stopped_flag,
            },
            "audio": audio_streamer.status(),
            "routing": _routing_snapshot(),
        }))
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


@app.get("/audio")
async def audio_endpoint():
    if not audio_streamer.enabled:
        return PlainTextResponse(
            f"audio streaming unavailable: {audio_streamer.error or 'unknown'}",
            status_code=503,
        )
    q = audio_streamer.subscribe()

    async def gen():
        try:
            while True:
                chunk = await q.get()
                yield chunk
        except asyncio.CancelledError:
            raise
        finally:
            audio_streamer.unsubscribe(q)

    mime = "audio/ogg" if audio_streamer.codec == "opus" else "audio/mpeg"
    return StreamingResponse(gen(), media_type=mime, headers={
        "Cache-Control": "no-cache, no-store",
        "Pragma": "no-cache",
    })


@app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
async def serve_index():
    """Serve index.html with no-store so a browser never pins a stale HTML.
    Static assets (CSS/JS/images) still cache freely under the StaticFiles
    mount; their URLs carry a `?v=` version so a dumb cache can't hold them.
    The HTML has to re-validate every load for the version bumps to matter."""
    try:
        html = (STATIC / "index.html").read_text(encoding="utf-8")
    except Exception as e:
        return PlainTextResponse(f"index.html missing: {e}", status_code=500)
    return HTMLResponse(html, headers={
        "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
        "Pragma": "no-cache",
        "Expires": "0",
    })


app.mount("/", StaticFiles(directory=str(STATIC), html=True), name="static")
