"""Opus encoder + Ogg Opus muxer for the audio stream.

Opus is a lower-latency codec than MP3, and when enabled it unlocks two
useful switches:
  * FEC (forward error correction) — buries a redundant low-quality copy
    of each frame in the next packet, so a single dropped packet is
    inaudible. Costs ~5–10% bitrate.
  * DTX (discontinuous transmission) — stops emitting packets during
    silence. Saves bandwidth; the browser interpolates with silence.

Browser playback of a raw Opus packet stream is not a thing — browsers
expect Opus wrapped in Ogg (audio/ogg) or WebM (audio/webm). We ship Ogg
Opus because the muxer is tiny and this gives us the broadest browser
support. The Ogg Opus spec is RFC 7845.

Availability is best-effort:
  * if opuslib is not installed (`pip install opuslib`), HAVE_OPUS is
    False and the audio_streamer keeps its MP3 pipeline.
  * if opuslib loads but libopus-0.dll can't be found on Windows
    (or libopus.so.0 on Linux), the first encoder() call blows up and
    the module records the error. The user drops libopus-0.dll into
    smut/libs/ to enable it — same convention as libfluidsynth and
    sndfile. Windows builds: https://github.com/ShiftMediaProject/opus/releases
"""
import os
import random
import struct
from pathlib import Path
from typing import Optional, List

import numpy as np

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_LIBS_DIR = _PROJECT_ROOT / "libs"

# opuslib uses ctypes.util.find_library('opus'), which on Windows only
# searches PATH — not add_dll_directory. Prepend libs/ to PATH so our
# bundled DLL is found before importing opuslib.
if _LIBS_DIR.exists():
    libs_str = str(_LIBS_DIR)
    if hasattr(os, "add_dll_directory"):
        try:
            os.add_dll_directory(libs_str)
        except Exception:
            pass
    os.environ["PATH"] = libs_str + os.pathsep + os.environ.get("PATH", "")

try:
    import opuslib
    import opuslib.api.encoder as _opus_api_encoder
    import opuslib.api.ctl as _opus_ctl
    HAVE_OPUS = True
    _OPUS_ERR = ""
except Exception as _e:
    HAVE_OPUS = False
    _OPUS_ERR = str(_e)


# Ogg CRC-32 uses polynomial 0x04C11DB7, no reflection, no final XOR.
# zlib.crc32 uses the reflected IEEE polynomial, so it won't work.
def _build_ogg_crc_table():
    table = []
    for i in range(256):
        r = i << 24
        for _ in range(8):
            r = ((r << 1) & 0xFFFFFFFF) ^ (0x04C11DB7 if r & 0x80000000 else 0)
        table.append(r & 0xFFFFFFFF)
    return table


_OGG_CRC_TABLE = _build_ogg_crc_table()


def _ogg_crc(data: bytes) -> int:
    crc = 0
    for b in data:
        crc = ((crc << 8) & 0xFFFFFFFF) ^ _OGG_CRC_TABLE[((crc >> 24) ^ b) & 0xFF]
    return crc & 0xFFFFFFFF


class OggOpusMuxer:
    """Emits the two header pages (OpusHead + OpusTags) first, then wraps
    each Opus packet in a single-packet Ogg page. Live-stream friendly:
    the muxer never seeks and never buffers across pages.

    Granule position is the number of 48 kHz samples decoded so far. We
    advance it by the Opus frame duration on each packet (960 samples at
    48 kHz = 20 ms)."""

    OPUS_HEAD = b"OpusHead"
    OPUS_TAGS = b"OpusTags"

    def __init__(self, channels: int = 2):
        self.channels = int(channels)
        # Random 32-bit serial number — new stream each run.
        self.serial = random.getrandbits(32)
        self.seq = 0
        self.granule = 0

    def _page(self, packets: List[bytes], header_type: int, granule_pos: int) -> bytes:
        # Build segment table: each packet is split into 255-byte lacing
        # values + one trailing (0..254) value. A packet whose length is an
        # exact multiple of 255 ends with a 0-length segment.
        segments = bytearray()
        for p in packets:
            L = len(p)
            while L >= 255:
                segments.append(255)
                L -= 255
            segments.append(L)
        if len(segments) > 255:
            # Caller must split; we send one packet per page so this never
            # fires in practice unless a packet exceeds 255*255 bytes.
            raise ValueError("Ogg segment table overflow (packet too big)")

        page = bytearray()
        page += b"OggS"                            # capture pattern
        page += b"\x00"                            # stream structure version
        page += bytes([header_type & 0xFF])        # header type flag
        page += struct.pack("<q", granule_pos & ((1 << 64) - 1))
        page += struct.pack("<I", self.serial)
        page += struct.pack("<I", self.seq & 0xFFFFFFFF)
        page += b"\x00\x00\x00\x00"                # CRC placeholder
        page += bytes([len(segments)])
        page += bytes(segments)
        for p in packets:
            page += p

        crc = _ogg_crc(bytes(page))
        page[22:26] = struct.pack("<I", crc)
        self.seq += 1
        return bytes(page)

    def header_pages(self) -> bytes:
        """OpusHead + OpusTags. Reset seq/granule before calling."""
        self.seq = 0
        self.granule = 0
        # --- OpusHead (RFC 7845 §5.1) ---
        head = bytearray(self.OPUS_HEAD)
        head += b"\x01"                    # version
        head += bytes([self.channels])     # channel count
        head += struct.pack("<H", 312)     # pre-skip (default 312 samples @ 48k)
        head += struct.pack("<I", 48000)   # input sample rate (nominal, informative)
        head += struct.pack("<h", 0)       # output gain (0 dB in 7.8 Q)
        head += b"\x00"                    # channel mapping family 0 (mono/stereo)
        p_head = self._page([bytes(head)], header_type=0x02, granule_pos=0)  # BOS

        # --- OpusTags (RFC 7845 §5.2) ---
        tags = bytearray(self.OPUS_TAGS)
        vendor = b"SMUT"
        tags += struct.pack("<I", len(vendor))
        tags += vendor
        tags += struct.pack("<I", 0)       # 0 user comments
        p_tags = self._page([bytes(tags)], header_type=0x00, granule_pos=0)
        return p_head + p_tags

    def wrap_packet(self, opus_packet: bytes, frame_samples_48k: int) -> bytes:
        self.granule += frame_samples_48k
        return self._page([opus_packet], header_type=0x00, granule_pos=self.granule)


# Opus frame sizes at 48 kHz (samples per channel): 120 2.5ms, 240 5ms,
# 480 10ms, 960 20ms, 1920 40ms, 2880 60ms. 20ms is the sweet spot.
_OPUS_FRAME_SAMPLES_48K = 960


class OpusEncoder:
    """Resamples PCM to 48 kHz, chunks into 20 ms Opus frames, encodes.

    Keeps a small internal tail of unprocessed samples so partial frames
    from one capture callback carry over into the next."""

    def __init__(self, in_sample_rate: int, channels: int, bitrate_kbps: int,
                 fec: bool = False, dtx: bool = False):
        if not HAVE_OPUS:
            raise RuntimeError(f"opuslib not available: {_OPUS_ERR}")
        self.in_sr = int(in_sample_rate)
        self.channels = int(channels)
        self.opus_sr = 48000
        self.frame_samples = _OPUS_FRAME_SAMPLES_48K
        # application=AUDIO for music (VOIP prioritizes speech).
        self.enc = opuslib.Encoder(self.opus_sr, self.channels,
                                   opuslib.APPLICATION_AUDIO)
        self.bitrate_kbps = int(bitrate_kbps)
        self.fec = bool(fec)
        self.dtx = bool(dtx)
        self._apply_settings()
        # Resample remainder: samples resampled-to-48k that didn't complete a
        # 960-sample frame yet. Shape (n, channels), float32 in [-1, 1].
        self._tail = np.zeros((0, self.channels), dtype=np.float32)
        # For linear resampling: the fractional output index position.
        self._resamp_pos = 0.0  # position within the next INPUT buffer (frames)
        # Keep last input frame for inter-block continuity.
        self._prev_last = np.zeros((1, self.channels), dtype=np.float32)

    # ---- opus setters ----

    def _apply_settings(self):
        try:
            self.enc.bitrate = self.bitrate_kbps * 1000
        except Exception as e:
            print(f"[opus] bitrate set err: {e}")
        # Opus CTL constants that aren't exposed as properties on opuslib.Encoder.
        # OPUS_SET_INBAND_FEC_REQUEST = 4012, OPUS_SET_DTX_REQUEST = 4016,
        # OPUS_SET_PACKET_LOSS_PERC_REQUEST = 4014.
        try:
            _opus_api_encoder.encoder_ctl(
                self.enc.encoder_state, _opus_ctl.set_inband_fec, 1 if self.fec else 0)
            # FEC only activates when expected packet loss > 0.
            _opus_api_encoder.encoder_ctl(
                self.enc.encoder_state, _opus_ctl.set_packet_loss_perc, 10 if self.fec else 0)
        except Exception as e:
            print(f"[opus] fec ctl err: {e}")
        try:
            _opus_api_encoder.encoder_ctl(
                self.enc.encoder_state, _opus_ctl.set_dtx, 1 if self.dtx else 0)
        except Exception as e:
            print(f"[opus] dtx ctl err: {e}")

    def set_bitrate(self, kbps: int):
        self.bitrate_kbps = int(kbps)
        try:
            self.enc.bitrate = self.bitrate_kbps * 1000
        except Exception as e:
            print(f"[opus] bitrate err: {e}")

    def set_fec(self, fec: bool):
        self.fec = bool(fec)
        self._apply_settings()

    def set_dtx(self, dtx: bool):
        self.dtx = bool(dtx)
        self._apply_settings()

    # ---- resampling ----

    def _resample_to_48k(self, pcm: np.ndarray) -> np.ndarray:
        """Linear interpolation resampler. Input sample rate is self.in_sr;
        output is always 48000. Audibly OK for a dev stream — swap for
        polyphase (scipy) if you want HiFi. Passthrough when already 48k."""
        if self.in_sr == self.opus_sr:
            return pcm.astype(np.float32, copy=False)
        n_in = pcm.shape[0]
        if n_in == 0:
            return np.empty((0, self.channels), dtype=np.float32)
        ratio = self.opus_sr / float(self.in_sr)
        n_out = int(n_in * ratio)
        if n_out <= 0:
            return np.empty((0, self.channels), dtype=np.float32)
        # Positions in the input, 0..n_in-1.
        idx = np.linspace(0.0, n_in - 1, n_out, dtype=np.float32)
        lo = np.floor(idx).astype(np.int32)
        hi = np.minimum(lo + 1, n_in - 1)
        frac = (idx - lo.astype(np.float32))[:, None]
        return (pcm[lo] * (1.0 - frac) + pcm[hi] * frac).astype(np.float32)

    # ---- encode ----

    def encode(self, pcm_float: np.ndarray) -> List[tuple]:
        """pcm_float: (frames, channels) float32 in [-1, 1].
        Returns a list of (opus_packet_bytes, frame_samples_48k) tuples —
        one per fully-encoded 20 ms frame."""
        if pcm_float.ndim == 1:
            pcm_float = pcm_float.reshape(-1, 1)
        if pcm_float.shape[1] == 1 and self.channels == 2:
            pcm_float = np.repeat(pcm_float, 2, axis=1)
        elif pcm_float.shape[1] > self.channels:
            pcm_float = pcm_float[:, :self.channels]

        resampled = self._resample_to_48k(pcm_float)
        if self._tail.shape[0]:
            buf = np.concatenate([self._tail, resampled], axis=0)
        else:
            buf = resampled

        out: List[tuple] = []
        i = 0
        n = buf.shape[0]
        frame_n = self.frame_samples
        while i + frame_n <= n:
            block = buf[i:i + frame_n]
            i += frame_n
            # Clip + convert to interleaved int16.
            pcm16 = (np.clip(block, -1.0, 1.0) * 32767.0).astype(np.int16)
            try:
                packet = self.enc.encode(pcm16.tobytes(), frame_n)
            except Exception as e:
                print(f"[opus] encode err: {e}")
                continue
            # DTX packets are 1-2 bytes ("empty"); still ship them so the
            # browser's timeline stays in sync. (Opus spec allows this.)
            out.append((bytes(packet), frame_n))
        self._tail = buf[i:].copy()
        return out
