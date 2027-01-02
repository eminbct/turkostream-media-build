"""Windows libmpv smoke test. No media, sound device or ffmpeg.exe needed."""
import ctypes as c
import math
from pathlib import Path
import struct
import sys
import tempfile
import time
import wave


class Info(c.Structure):
    _fields_ = [("generation", c.c_uint64), ("sample_rate", c.c_int32),
                ("total_samples", c.c_int32), ("start_pts", c.c_double),
                ("end_pts", c.c_double), ("audio_id", c.c_int32), ("enabled", c.c_int32)]


dll = c.CDLL(str(Path(sys.argv[1]).resolve()))
dll.mpv_create.restype = c.c_void_p
dll.mpv_initialize.argtypes = [c.c_void_p]
dll.mpv_terminate_destroy.argtypes = [c.c_void_p]
dll.mpv_terminate_destroy.restype = None
dll.mpv_set_option_string.argtypes = [c.c_void_p, c.c_char_p, c.c_char_p]
dll.mpv_command.argtypes = [c.c_void_p, c.POINTER(c.c_char_p)]
dll.mpv_audio_tap_set_enabled.argtypes = [c.c_void_p, c.c_int]
dll.mpv_audio_tap_info_get.argtypes = [c.c_void_p, c.POINTER(Info)]
dll.mpv_audio_tap_read.argtypes = [c.c_void_p, c.c_double, c.POINTER(c.c_int16),
                                   c.c_int32, c.POINTER(c.c_double), c.POINTER(c.c_uint64)]


dll.mpv_audio_tap_me_read.argtypes = dll.mpv_audio_tap_read.argtypes


class DecodeInfo(c.Structure):
    _fields_ = [("rate", c.c_int32), ("channels", c.c_int32),
                ("kbps", c.c_int32), ("codec", c.c_int32),
                ("duration", c.c_double), ("pts", c.c_double),
                ("mono", c.c_int32), ("me", c.c_int32)]


dll.mpv_fusion_decode.argtypes = [c.c_char_p, c.c_int32, c.c_double, c.c_double,
                                  c.POINTER(c.c_int16), c.POINTER(c.c_int16),
                                  c.c_int32, c.POINTER(DecodeInfo)]


def check(rc):
    if rc < 0:
        raise RuntimeError(f"mpv returned {rc}")


def info():
    i = Info()
    check(dll.mpv_audio_tap_info_get(ctx, c.byref(i)))
    return i


def command(*args):
    check(dll.mpv_command(ctx, (c.c_char_p * (len(args) + 1))(*args, None)))


def wait_for(predicate):
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        i = info()
        if predicate(i):
            return i
        time.sleep(0.04)
    raise RuntimeError(f"tap timeout: {i.generation=} {i.total_samples=} {i.start_pts=}")


def read(start, expected):
    pcm = (c.c_int16 * 3200)()
    pts, generation = c.c_double(), c.c_uint64()
    n = dll.mpv_audio_tap_read(ctx, start, pcm, len(pcm), c.byref(pts), c.byref(generation))
    assert n == len(pcm) and generation.value == expected
    assert max(pcm) > 9000 and min(pcm) < -9000
    crossings = sum(a <= 0 < b for a, b in zip(pcm, pcm[1:]))
    assert abs(crossings - 88) <= 1, crossings  # 440 Hz, 200 ms
    print(f"generation={generation.value} pts={pts.value:.6f} n={n} "
          f"nonzero={sum(bool(x) for x in pcm)} peak={max(pcm)} crossings={crossings}")
    return pts.value


with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "tone.wav"
    with wave.open(str(path), "wb") as wav:
        wav.setparams((2, 2, 44100, 0, "NONE", ""))
        tone = b"".join(struct.pack("<hh", v, v) for v in
                        (round(10000 * math.sin(2 * math.pi * 440 * n / 44100))
                         for n in range(44100)))
        wav.writeframes(tone * 8)

    data = path.read_bytes()
    mono, me = (c.c_int16 * 4000)(), (c.c_int16 * 4000)()
    meta = DecodeInfo()
    assert dll.mpv_fusion_decode(data, len(data), 0.25, 0.2, mono, me, len(me), c.byref(meta)) == 0
    assert (meta.rate, meta.channels, meta.codec, meta.mono, meta.me) == (44100, 2, 8, 3200, 3200)
    assert 14000 < max(mono) < 14300 and max(map(abs, me)) <= 1

    ctx = dll.mpv_create()
    if not ctx:
        sys.exit("mpv_create failed")
    try:
        for opt, val in [(b"config", b"no"), (b"load-scripts", b"no"), (b"ytdl", b"no"),
                         (b"ao", b"null"), (b"vid", b"no"), (b"keep-open", b"yes"),
                         (b"mute", b"yes"), (b"volume", b"0")]:
            check(dll.mpv_set_option_string(ctx, opt, val))
        check(dll.mpv_initialize(ctx))
        assert not info().enabled and info().audio_id == -1
        check(dll.mpv_audio_tap_set_enabled(ctx, 1))
        command(b"loadfile", str(path).encode())
        i = wait_for(lambda x: x.total_samples >= 8000)
        assert i.enabled and i.sample_rate == 16000 and i.audio_id == 1
        assert abs((i.end_pts - i.start_pts) * 16000 - i.total_samples) < 1e-5
        first = read(i.start_pts, i.generation)
        second = read(first + 0.2, i.generation)
        assert abs(second - first - 0.2) < 1e-7
        latest = read(-1, i.generation)
        pts, generation = c.c_double(), c.c_uint64()
        assert dll.mpv_audio_tap_me_read(ctx, -1, me, 3200, c.byref(pts), c.byref(generation)) == 3200
        assert generation.value == i.generation and pts.value >= latest - 1e-7
        assert latest >= i.end_pts - 0.2 - 1e-7 and not any(me)
        command(b"seek", b"4", b"absolute+exact")
        j = wait_for(lambda x: x.generation > i.generation and x.total_samples >= 3200)
        assert read(-1, j.generation) > second
        check(dll.mpv_audio_tap_set_enabled(ctx, 0))
        assert not info().enabled and info().total_samples == 0
        print("16 kHz mono PCM, muted playback, seek and disable passed")
    finally:
        dll.mpv_terminate_destroy(ctx)
