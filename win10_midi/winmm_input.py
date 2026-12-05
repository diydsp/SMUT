"""Try midiInOpen on the USB MIDI Interface input side."""
import ctypes, ctypes.wintypes as wt, time
winmm = ctypes.WinDLL("winmm")

class MIDIINCAPSW(ctypes.Structure):
    _fields_ = [("wMid", ctypes.c_ushort), ("wPid", ctypes.c_ushort),
                ("vDriverVersion", ctypes.c_uint), ("szPname", ctypes.c_wchar*32),
                ("dwSupport", ctypes.c_uint)]

def err_text(rc):
    buf = ctypes.create_unicode_buffer(256); winmm.midiInGetErrorTextW(rc, buf, 256)
    return f"{rc} ({buf.value})"

n = winmm.midiInGetNumDevs()
print(f"midiInGetNumDevs = {n}")
for d in range(n):
    c = MIDIINCAPSW()
    winmm.midiInGetDevCapsW(d, ctypes.byref(c), ctypes.sizeof(c))
    print(f"  dev {d}: '{c.szPname}'")

# Try to open each input
for d in range(n):
    h = wt.HANDLE()
    rc = winmm.midiInOpen(ctypes.byref(h), wt.UINT(d), 0, 0, 0)
    print(f"midiInOpen dev={d} -> {err_text(rc)}")
    if rc == 0:
        winmm.midiInClose(h)
