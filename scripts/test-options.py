"""Exercise mpv's Windows option parser without initializing playback."""
import ctypes as c
from pathlib import Path
import sys


def quote(value):
    return b"%" + str(len(value)).encode() + b"%" + value


mpv = c.CDLL(str(Path(sys.argv[1]).resolve()))
mpv.mpv_create.restype = c.c_void_p
mpv.mpv_set_option_string.argtypes = [c.c_void_p, c.c_char_p, c.c_char_p]
mpv.mpv_terminate_destroy.argtypes = [c.c_void_p]
mpv.mpv_terminate_destroy.restype = None
handle = mpv.mpv_create()
if not handle:
    sys.exit("mpv_create failed")
try:
    lib = br"C:\TurkoStream\media\rife\rife.dll"
    model = br"C:\TurkoStream\media\rife\rife-4.25.lite-exits.gguf"
    vf = (b"@kmotion:rife=factor=2:same=0:cut=0.8:level=720/4:library=" + quote(lib)
          + b":model=" + quote(model))
    for suffix, valid in [
        (b"", True),
        (b":share-memory=no", True),
        (b":share-memory=yes", True),
        (b":max-width=1920:max-height=804", True),
        (b":max-width=16385", False),
        (b":cut=1.2", False),
        (b":invalid-option=1", False),
    ]:
        result = mpv.mpv_set_option_string(handle, b"vf", vf + suffix)
        if (result == 0) != valid:
            sys.exit(f"Unexpected vf result {result} for {suffix!r}")
    print("Native RIFE options passed, including size limits and share-memory")
finally:
    mpv.mpv_terminate_destroy(handle)
