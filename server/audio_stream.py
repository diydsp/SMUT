"""Streaming pipeline with a two-channel mini-mixer.

Signal path:
    ┌─ WASAPI loopback ──┐
    │ (channel A)        │
    │                    ├── Mixer ── lameenc(MP3) ── HTTP /audio
    │ FluidSource        │               ^
    │ (channel B)        │               │
    └────────────────────┘               bitrate switchable at runtime

The WASAPI loopback callback is the clock: whenever it delivers N frames,
the mixer pulls N frames from the fluid synth, sums with per-channel gain
and mute, encodes, and broadcasts. Without WASAPI (sounddevice fallback,
or no capture backend), the mixer runs on a wallclock thread so channel B
alone can still stream.

Encoder swap: changing the bitrate flushes the existing encoder and
installs a new one under a lock. MP3 tolerates header changes mid-stream.
"""
import asyncio
import datetime as _dt
import platform
import threading
import time
from pathlib import Path as _Path
from typing import Optional, Tuple

try:
    import numpy as np
    HAVE_NP = True
except Exception as _e:
    HAVE_NP = False
    _NP_ERR = str(_e)
else:
    _NP_ERR = ""

try:
    import sounddevice as sd
    HAVE_SD = True
except Exception as _e:
    HAVE_SD = False
    _SD_ERR = str(_e)
else:
    _SD_ERR = ""

try:
    import lameenc
    HAVE_LAME = True
except Exception as _e:
    HAVE_LAME = False
    _LAME_ERR = str(_e)
else:
    _LAME_ERR = ""

try:
    import pyaudiowpatch as pyaudio
    HAVE_PAW = True
except Exception:
    HAVE_PAW = False

from server.fluid_source import FluidSource
from server.opus_source import (
    HAVE_OPUS, _OPUS_ERR, OpusEncoder, OggOpusMuxer,
)

ALLOWED_BITRATES = (64, 96, 128, 160, 192, 256, 320)
CAPTURE_MODES = ("off", "loopback", "input")
# Codec choice. "mp3" is the lameenc path (default, broadest support).
# "opus" switches to libopus + Ogg Opus muxing, enables FEC/DTX controls.
ALLOWED_CODECS = ("mp3", "opus")
# Audio block size in frames — the mixer processes this many at a time.
# Smaller = lower latency but more encoder/callback overhead. Must be a
# power of two in practice because WASAPI/sounddevice prefer them.
ALLOWED_BLOCK_SIZES = (128, 256, 512, 1024, 2048)
# lameenc quality: 0 = slow/best, 9 = fast/worst. 5 is lameenc's default.
MIN_ENC_QUALITY = 0
MAX_ENC_QUALITY = 9


class ChannelCfg:
    __slots__ = ("gain", "mute")

    def __init__(self, gain: float = 1.0, mute: bool = False):
        self.gain = float(gain)
        self.mute = bool(mute)

    def effective(self) -> float:
        return 0.0 if self.mute else self.gain

    def to_dict(self) -> dict:
        return {"gain": round(self.gain, 3), "mute": self.mute}


class AudioStreamer:
    DEFAULT_SR = 44100
    CHANNELS = 2
    DEFAULT_BLOCK_SIZE = 1024
    DEFAULT_ENC_QUALITY = 5

    def __init__(self):
        self.enabled: bool = False
        self.error: Optional[str] = None
        self.bitrate_kbps: int = 128
        self.enc_quality: int = self.DEFAULT_ENC_QUALITY
        self.block_size: int = self.DEFAULT_BLOCK_SIZE
        self.source_desc: str = ""
        self.sample_rate: int = self.DEFAULT_SR
        # Codec state. The lameenc pipeline is always primed; Opus is only
        # primed when selected (libopus is an optional native dep).
        self.codec: str = "mp3"
        self.opus_fec: bool = False
        self.opus_dtx: bool = False
        self.opus_error: Optional[str] = None if HAVE_OPUS else _OPUS_ERR
        self._opus_enc: Optional[OpusEncoder] = None
        self._opus_mux: Optional[OggOpusMuxer] = None
        # Cached Ogg header bytes for new subscribers to kick-start playback.
        self._opus_header_cache: bytes = b""
        # --- recorder state ---
        # Records the SAME encoded bytes we broadcast, tee'd to a file.
        # record_state: "idle" | "recording" | "paused". The file stays open
        # across pause (so resume continues the same file).
        self._rec_lock = threading.Lock()
        self.record_state: str = "idle"
        self.record_path: Optional[_Path] = None
        self._rec_fh = None
        self._rec_bytes_written: int = 0
        self._rec_started_at: float = 0.0
        self._rec_total_seconds: float = 0.0  # excluding paused time
        self._rec_last_resume: float = 0.0

        # Capture mode is the user-selected source for channel A.
        # "loopback" is the default on Windows (captures speaker output,
        # which can feed back if you also play the stream on this machine);
        # "input" uses sounddevice's default input device (line-in / mic);
        # "off" produces silence on channel A.
        self.capture_mode: str = "loopback"
        self._capture_lock = threading.Lock()

        # Mixer channels (initial values are the live defaults).
        self.channels = {
            "capture": ChannelCfg(gain=1.0, mute=False),
            "synth":   ChannelCfg(gain=0.9, mute=False),
        }

        self.fluid = FluidSource(sample_rate=self.DEFAULT_SR)

        self.loop: Optional[asyncio.AbstractEventLoop] = None
        self.subscribers: set = set()
        self._encoder = None
        self._enc_lock = threading.Lock()

        self._sd_stream = None
        self._paw = None
        self._paw_stream = None

        # wallclock thread (runs when no live capture backend is open)
        self._wallclock_thread: Optional[threading.Thread] = None
        self._wallclock_stop = threading.Event()

    def set_loop(self, loop):
        self.loop = loop

    # ---- lifecycle ----

    def start(self):
        if not HAVE_LAME:
            self.error = f"lameenc not available: {_LAME_ERR}"
            print(f"[stream] {self.error}")
            return
        if not HAVE_NP:
            self.error = f"numpy not available: {_NP_ERR}"
            print(f"[stream] {self.error}")
            return

        desc, sample_rate = self._open_capture_for(self.capture_mode)
        self.sample_rate = sample_rate
        self.fluid.sample_rate = sample_rate
        self.fluid.start()

        with self._enc_lock:
            self._encoder = self._make_encoder(sample_rate)

        self.source_desc = desc or f"(capture: {self.capture_mode})"
        self.enabled = True

        if not self._has_live_capture():
            self._start_wallclock()

        print(
            f"[stream] running @ {sample_rate}Hz, {self.bitrate_kbps}kbps MP3, "
            f"capture={self.capture_mode} ({self.source_desc}), "
            f"fluid={'on' if self.fluid.enabled else 'off'}"
        )

    def stop(self):
        self.enabled = False
        # Close any open recording so the file isn't left truncated.
        if self.record_state != "idle":
            try:
                self.record_stop()
            except Exception as e:
                print(f"[rec] stop on shutdown err: {e}")
        self._wallclock_stop.set()
        if self._wallclock_thread is not None:
            try:
                self._wallclock_thread.join(timeout=0.5)
            except Exception:
                pass
            self._wallclock_thread = None
        if self._sd_stream is not None:
            try:
                self._sd_stream.stop()
                self._sd_stream.close()
            except Exception:
                pass
            self._sd_stream = None
        self._cleanup_paw()
        self.fluid.stop()
        with self._enc_lock:
            if self._encoder is not None:
                try:
                    self._encoder.flush()
                except Exception:
                    pass
                self._encoder = None

    # ---- encoder ----

    def _make_encoder(self, sample_rate: int):
        enc = lameenc.Encoder()
        enc.set_bit_rate(self.bitrate_kbps)
        enc.set_in_sample_rate(sample_rate)
        enc.set_channels(self.CHANNELS)
        enc.set_quality(self.enc_quality)
        return enc

    def set_enc_quality(self, q: int) -> int:
        q = max(MIN_ENC_QUALITY, min(MAX_ENC_QUALITY, int(q)))
        if q == self.enc_quality:
            return q
        self.enc_quality = q
        if not HAVE_LAME:
            return q
        with self._enc_lock:
            old = self._encoder
            if old is not None:
                try:
                    tail = old.flush()
                    if tail:
                        self._broadcast(bytes(tail))
                except Exception:
                    pass
            self._encoder = self._make_encoder(self.sample_rate)
        print(f"[stream] enc_quality -> {q}")
        return q

    def set_block_size(self, frames: int) -> int:
        """Change the audio block size. Swap requires re-opening the capture
        backend so the WASAPI/sounddevice callbacks come in at the new size."""
        frames = int(frames)
        if frames not in ALLOWED_BLOCK_SIZES:
            frames = min(ALLOWED_BLOCK_SIZES, key=lambda b: abs(b - frames))
        if frames == self.block_size:
            return frames
        self.block_size = frames
        print(f"[stream] block_size -> {frames}")
        # Re-open the current capture mode with the new blocksize.
        if self.enabled:
            # set_capture_mode(same mode) forces a re-open on the new blocksize.
            with self._capture_lock:
                cur = self.capture_mode
            self.set_capture_mode(cur)
        return frames

    def set_bitrate(self, kbps: int) -> int:
        kbps = int(kbps)
        if kbps not in ALLOWED_BITRATES:
            # snap to nearest allowed
            kbps = min(ALLOWED_BITRATES, key=lambda b: abs(b - kbps))
        if kbps == self.bitrate_kbps:
            return kbps
        self.bitrate_kbps = kbps
        with self._enc_lock:
            if HAVE_LAME and self._encoder is not None:
                try:
                    tail = self._encoder.flush()
                    if tail and self.codec == "mp3":
                        self._broadcast(bytes(tail))
                except Exception:
                    pass
                self._encoder = self._make_encoder(self.sample_rate)
            if self._opus_enc is not None:
                try:
                    self._opus_enc.set_bitrate(kbps)
                except Exception as e:
                    print(f"[stream] opus bitrate err: {e}")
        print(f"[stream] bitrate -> {kbps} kbps")
        return kbps

    # ---- opus codec ----

    def set_codec(self, codec: str) -> str:
        codec = str(codec).lower()
        if codec not in ALLOWED_CODECS:
            raise ValueError(f"unknown codec {codec!r}")
        if codec == "opus" and not HAVE_OPUS:
            print(f"[stream] opus refused: {_OPUS_ERR}")
            self.opus_error = _OPUS_ERR
            return self.codec
        if codec == self.codec:
            return codec
        # Codec switch breaks whatever recording is open (the file would
        # become half MP3, half Ogg Opus). Finalize it first.
        if self.record_state != "idle":
            print("[stream] codec switch finalizing recording")
            self.record_stop()
        with self._enc_lock:
            self.codec = codec
            # Tear down the Opus side if we're leaving it; keep MP3 encoder
            # always primed so a switch back is instant.
            if codec == "mp3":
                self._opus_enc = None
                self._opus_mux = None
                self._opus_header_cache = b""
            else:
                try:
                    self._opus_enc = OpusEncoder(
                        self.sample_rate, self.CHANNELS, self.bitrate_kbps,
                        fec=self.opus_fec, dtx=self.opus_dtx,
                    )
                    self._opus_mux = OggOpusMuxer(channels=self.CHANNELS)
                    self._opus_header_cache = self._opus_mux.header_pages()
                    self.opus_error = None
                except Exception as e:
                    self.opus_error = str(e)
                    self.codec = "mp3"
                    self._opus_enc = None
                    self._opus_mux = None
                    print(f"[stream] opus init failed: {e}")
                    return self.codec
        print(f"[stream] codec -> {self.codec}")
        return self.codec

    def set_opus_fec(self, enabled: bool) -> bool:
        self.opus_fec = bool(enabled)
        with self._enc_lock:
            if self._opus_enc is not None:
                try:
                    self._opus_enc.set_fec(self.opus_fec)
                except Exception as e:
                    print(f"[stream] opus fec err: {e}")
        print(f"[stream] opus_fec -> {self.opus_fec}")
        return self.opus_fec

    def set_opus_dtx(self, enabled: bool) -> bool:
        self.opus_dtx = bool(enabled)
        with self._enc_lock:
            if self._opus_enc is not None:
                try:
                    self._opus_enc.set_dtx(self.opus_dtx)
                except Exception as e:
                    print(f"[stream] opus dtx err: {e}")
        print(f"[stream] opus_dtx -> {self.opus_dtx}")
        return self.opus_dtx

    # ---- tape recorder ----
    # The recorder tees whatever bytes we broadcast into a file: same codec,
    # same bitrate, same framing. For Opus we include the Ogg header pages
    # so the file is a self-contained .ogg; for MP3 the stream is already
    # self-synchronising. Pause keeps the file open (resume continues the
    # same file); stop closes it. Changing codec mid-recording stops the
    # recorder so you don't end up with a Franken-file.

    def _rec_dir(self) -> _Path:
        from pathlib import Path as _P
        return _P(__file__).resolve().parent.parent / "recordings"

    def _rec_ext(self) -> str:
        return "ogg" if self.codec == "opus" else "mp3"

    def record_start(self) -> dict:
        with self._rec_lock:
            if self.record_state != "idle":
                return self.record_status()
            try:
                d = self._rec_dir()
                d.mkdir(parents=True, exist_ok=True)
                ts = _dt.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
                path = d / f"smut-{ts}.{self._rec_ext()}"
                self._rec_fh = open(path, "wb")
                # For Opus, start the file with the OpusHead/OpusTags so it
                # is a valid standalone Ogg Opus file.
                if self.codec == "opus" and self._opus_header_cache:
                    self._rec_fh.write(self._opus_header_cache)
                    self._rec_bytes_written = len(self._opus_header_cache)
                else:
                    self._rec_bytes_written = 0
                self.record_path = path
                self.record_state = "recording"
                now = time.monotonic()
                self._rec_started_at = now
                self._rec_last_resume = now
                self._rec_total_seconds = 0.0
            except Exception as e:
                print(f"[rec] start failed: {e}")
                self._rec_fh = None
                self.record_path = None
                self.record_state = "idle"
        print(f"[rec] started -> {self.record_path}")
        return self.record_status()

    def record_pause(self) -> dict:
        with self._rec_lock:
            if self.record_state == "recording":
                self._rec_total_seconds += time.monotonic() - self._rec_last_resume
                self.record_state = "paused"
                print(f"[rec] paused @ {self._rec_total_seconds:.1f}s")
            elif self.record_state == "paused":
                self._rec_last_resume = time.monotonic()
                self.record_state = "recording"
                print("[rec] resumed")
        return self.record_status()

    def record_stop(self) -> dict:
        with self._rec_lock:
            if self.record_state == "recording":
                self._rec_total_seconds += time.monotonic() - self._rec_last_resume
            final_path = self.record_path
            final_bytes = self._rec_bytes_written
            final_secs = self._rec_total_seconds
            if self._rec_fh is not None:
                try:
                    self._rec_fh.flush()
                    self._rec_fh.close()
                except Exception as e:
                    print(f"[rec] close err: {e}")
                self._rec_fh = None
            self.record_state = "idle"
            self.record_path = None
            self._rec_bytes_written = 0
            self._rec_total_seconds = 0.0
        if final_path:
            print(f"[rec] stopped -> {final_path} ({final_bytes} bytes, {final_secs:.1f}s)")
        return self.record_status()

    def record_status(self) -> dict:
        secs = self._rec_total_seconds
        if self.record_state == "recording":
            secs = secs + (time.monotonic() - self._rec_last_resume)
        return {
            "state": self.record_state,
            "path": str(self.record_path) if self.record_path else None,
            "filename": self.record_path.name if self.record_path else None,
            "bytes": self._rec_bytes_written,
            "seconds": round(secs, 1),
            "codec": self.codec,
        }

    def _rec_write(self, chunk: bytes):
        # Called from the broadcast hot path. Keep it cheap.
        if self.record_state != "recording":
            return
        fh = self._rec_fh
        if fh is None:
            return
        try:
            fh.write(chunk)
            self._rec_bytes_written += len(chunk)
        except Exception as e:
            print(f"[rec] write err: {e}")

    # ---- channel controls ----

    def set_channel(self, name: str, gain: Optional[float] = None, mute: Optional[bool] = None) -> dict:
        if name not in self.channels:
            raise ValueError(f"unknown channel {name!r}")
        ch = self.channels[name]
        if gain is not None:
            ch.gain = max(0.0, min(2.0, float(gain)))
        if mute is not None:
            ch.mute = bool(mute)
        return ch.to_dict()

    # ---- capture source ----

    def _has_live_capture(self) -> bool:
        return self._paw_stream is not None or self._sd_stream is not None

    def _close_live_capture(self):
        if self._sd_stream is not None:
            try:
                self._sd_stream.stop()
                self._sd_stream.close()
            except Exception:
                pass
            self._sd_stream = None
        self._cleanup_paw()

    def _open_capture_for(self, mode: str) -> Tuple[Optional[str], int]:
        if mode == "off":
            return "silent", self.sample_rate or self.DEFAULT_SR
        if mode == "loopback":
            if HAVE_PAW and platform.system() == "Windows":
                try:
                    return self._open_wasapi_loopback()
                except Exception as e:
                    print(f"[stream] WASAPI loopback unavailable ({e}); falling back to input")
                    self._cleanup_paw()
            # On non-Windows (or no pyaudiowpatch) there is no reliable
            # "capture what the OS is playing" path — fall through to input.
            mode = "input"
        if mode == "input":
            if HAVE_SD:
                try:
                    return self._open_sd_default()
                except Exception as e:
                    print(f"[stream] sounddevice capture failed ({e})")
            return "input unavailable", self.sample_rate or self.DEFAULT_SR
        return "silent", self.sample_rate or self.DEFAULT_SR

    def set_capture_mode(self, mode: str) -> str:
        if mode not in CAPTURE_MODES:
            raise ValueError(f"unknown capture mode {mode!r}")
        with self._capture_lock:
            if mode == self.capture_mode and (self.enabled or not self.sample_rate):
                return mode
            # Stop wallclock so it doesn't race while we swap backends.
            self._wallclock_stop.set()
            if self._wallclock_thread is not None:
                try:
                    self._wallclock_thread.join(timeout=0.5)
                except Exception:
                    pass
                self._wallclock_thread = None

            self._close_live_capture()
            prev_sr = self.sample_rate
            desc, sample_rate = self._open_capture_for(mode)
            self.capture_mode = mode
            self.source_desc = desc or f"(capture: {mode})"

            # If sample rate changed (e.g. loopback 48k → input 44.1k), swap encoder.
            if sample_rate != prev_sr:
                self.sample_rate = sample_rate
                self.fluid.sample_rate = sample_rate
                with self._enc_lock:
                    if self._encoder is not None:
                        try:
                            self._encoder.flush()
                        except Exception:
                            pass
                    self._encoder = self._make_encoder(sample_rate)

            if not self._has_live_capture() and self.enabled:
                self._start_wallclock()
        print(f"[stream] capture -> {mode} ({self.source_desc})")
        return mode

    def _open_wasapi_loopback(self) -> Tuple[str, int]:
        self._paw = pyaudio.PyAudio()
        try:
            wasapi_info = self._paw.get_host_api_info_by_type(pyaudio.paWASAPI)
        except OSError as e:
            raise RuntimeError(f"no WASAPI host API: {e}")
        default_speakers = self._paw.get_device_info_by_index(wasapi_info["defaultOutputDevice"])
        loopback = None
        base_name = default_speakers["name"]
        for d in self._paw.get_loopback_device_info_generator():
            if base_name in d["name"]:
                loopback = d
                break
        if loopback is None:
            for d in self._paw.get_loopback_device_info_generator():
                loopback = d
                break
        if loopback is None:
            raise RuntimeError("no WASAPI loopback device found")

        sr = int(loopback["defaultSampleRate"])
        ch = min(int(loopback["maxInputChannels"]), self.CHANNELS)

        def paw_callback(in_data, frame_count, time_info, status_flags):
            try:
                arr = np.frombuffer(in_data, dtype=np.float32).reshape(-1, ch)
                self._on_capture_block(arr)
            except Exception as e:
                print(f"[stream] capture callback err: {e}")
            return (None, pyaudio.paContinue)

        self._paw_stream = self._paw.open(
            format=pyaudio.paFloat32,
            channels=ch,
            rate=sr,
            frames_per_buffer=self.block_size,
            input=True,
            input_device_index=loopback["index"],
            stream_callback=paw_callback,
        )
        return f'WASAPI loopback "{loopback["name"]}"', sr

    def _open_sd_default(self) -> Tuple[str, int]:
        def sd_callback(indata, frames, time_info, status):
            try:
                self._on_capture_block(indata)
            except Exception as e:
                print(f"[stream] capture callback err: {e}")

        self._sd_stream = sd.InputStream(
            samplerate=self.DEFAULT_SR,
            channels=self.CHANNELS,
            dtype="float32",
            blocksize=self.block_size,
            callback=sd_callback,
        )
        self._sd_stream.start()
        try:
            info = sd.query_devices(self._sd_stream.device, "input")
            name = info["name"]
        except Exception:
            name = "default input"
        return f'input "{name}"', self.DEFAULT_SR

    # ---- wallclock pump (for synth-only mode) ----

    def _start_wallclock(self):
        self._wallclock_stop.clear()
        t = threading.Thread(target=self._wallclock_run, daemon=True, name="smut-mix-wc")
        t.start()
        self._wallclock_thread = t

    def _wallclock_run(self):
        block_period = self.block_size / float(self.sample_rate)
        next_time = time.perf_counter()
        silence = np.zeros((self.block_size, self.CHANNELS), dtype=np.float32)
        while not self._wallclock_stop.is_set():
            self._on_capture_block(silence)
            next_time += block_period
            delay = next_time - time.perf_counter()
            if delay > 0:
                self._wallclock_stop.wait(timeout=delay)
            elif delay < -block_period:
                # fell far behind; resync so we don't burst-encode
                next_time = time.perf_counter()

    # ---- mixing + encoding ----

    def _on_capture_block(self, captured: np.ndarray):
        if not self.enabled:
            return
        if captured.ndim == 1:
            captured = captured.reshape(-1, 1)
        if captured.shape[1] == 1:
            captured = np.repeat(captured, 2, axis=1)
        elif captured.shape[1] > 2:
            captured = captured[:, :2]

        frames = captured.shape[0]
        synth_block = self.fluid.read(frames)

        g_cap = self.channels["capture"].effective()
        g_syn = self.channels["synth"].effective()

        if g_cap == 0.0 and g_syn == 0.0:
            mixed = np.zeros_like(captured)
        else:
            mixed = captured * np.float32(g_cap) + synth_block * np.float32(g_syn)

        np.clip(mixed, -1.0, 1.0, out=mixed)

        if self.codec == "opus":
            # Opus path: encoder yields a list of (opus_packet, frame_samples)
            # tuples. Each tuple becomes one Ogg page.
            packets = []
            with self._enc_lock:
                if self._opus_enc is None or self._opus_mux is None:
                    return
                try:
                    packets = self._opus_enc.encode(mixed)
                except Exception as e:
                    print(f"[stream] opus encode err: {e}")
                    return
                out = bytearray()
                for pkt, samples_48k in packets:
                    out += self._opus_mux.wrap_packet(pkt, samples_48k)
            if out:
                self._broadcast(bytes(out))
            return

        # MP3 path.
        pcm16 = (mixed * 32767.0).astype(np.int16)
        with self._enc_lock:
            enc = self._encoder
            if enc is None:
                return
            try:
                mp3 = enc.encode(pcm16.tobytes())
            except Exception as e:
                print(f"[stream] encode err: {e}")
                return
        if mp3:
            self._broadcast(bytes(mp3))

    # ---- subscriber fanout ----

    def _broadcast(self, chunk: bytes):
        # Tee recording bytes BEFORE subscriber delivery — if the loop is
        # None or there are no listeners, we still want the file written.
        self._rec_write(chunk)
        loop = self.loop
        if loop is None or not self.subscribers:
            return
        for q in list(self.subscribers):
            try:
                loop.call_soon_threadsafe(self._put_safely, q, chunk)
            except Exception:
                pass

    @staticmethod
    def _put_safely(q, chunk):
        try:
            if q.full():
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            q.put_nowait(chunk)
        except Exception:
            pass

    def subscribe(self) -> asyncio.Queue:
        q = asyncio.Queue(maxsize=200)
        # Opus listeners need the OpusHead + OpusTags pages first so the
        # browser can initialize the codec; MP3 is self-synchronizing.
        if self.codec == "opus" and self._opus_header_cache:
            try:
                q.put_nowait(self._opus_header_cache)
            except Exception:
                pass
        self.subscribers.add(q)
        return q

    def unsubscribe(self, q):
        self.subscribers.discard(q)

    # ---- status ----

    def status(self) -> dict:
        return {
            "available": self.enabled,
            "bitrate_kbps": self.bitrate_kbps,
            "allowed_bitrates": list(ALLOWED_BITRATES),
            "block_size": self.block_size,
            "allowed_block_sizes": list(ALLOWED_BLOCK_SIZES),
            "enc_quality": self.enc_quality,
            "codec": self.codec,
            "allowed_codecs": list(ALLOWED_CODECS),
            "opus_available": bool(HAVE_OPUS),
            "opus_error": self.opus_error,
            "opus_fec": self.opus_fec,
            "opus_dtx": self.opus_dtx,
            "recording": self.record_status(),
            "sample_rate": self.sample_rate,
            "source": self.source_desc,
            "error": self.error,
            "listeners": len(self.subscribers),
            "capture_mode": self.capture_mode,
            "capture_modes": list(CAPTURE_MODES),
            "channels": {
                "capture": {
                    **self.channels["capture"].to_dict(),
                    "label": "capture",
                    "desc": self.source_desc or "—",
                    "available": self.capture_mode != "off" and self._has_live_capture(),
                },
                "synth": {
                    **self.channels["synth"].to_dict(),
                    "label": "synth",
                    "desc": (self.fluid.soundfont_path.name
                             if self.fluid.soundfont_path else "—"),
                    "available": self.fluid.enabled,
                    "error": self.fluid.error or None,
                    "soundfont": (self.fluid.soundfont_path.name
                                  if self.fluid.soundfont_path else None),
                    "soundfonts": self.fluid.status().get("soundfonts", []),
                },
            },
        }

    def _cleanup_paw(self):
        if self._paw_stream is not None:
            try:
                self._paw_stream.stop_stream()
                self._paw_stream.close()
            except Exception:
                pass
            self._paw_stream = None
        if self._paw is not None:
            try:
                self._paw.terminate()
            except Exception:
                pass
            self._paw = None
