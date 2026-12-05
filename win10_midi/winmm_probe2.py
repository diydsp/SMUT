"""Try midiOutOpen with different flags and retries."""
import ctypes, ctypes.wintypes as wt, time, sys
winmm = ctypes.WinDLL("winmm")

CALLBACK_NULL     = 0x00000000
CALLBACK_WINDOW   = 0x00010000
CALLBACK_THREAD   = 0x00020000
CALLBACK_FUNCTION = 0x00030000
CALLBACK_EVENT    = 0x00050000

def err_text(rc):
    buf = ctypes.create_unicode_buffer(256)
    winmm.midiOutGetErrorTextW(rc, buf, 256)
    return f"{rc} ({buf.value})"

dev = int(sys.argv[1]) if len(sys.argv) > 1 else 1

# retry a bunch, varying flags
flagsets = [
    ("NULL",   CALLBACK_NULL),
    ("EVENT",  CALLBACK_EVENT),
    ("THREAD", CALLBACK_THREAD),
]
for name, fdw in flagsets:
    for attempt in range(1, 5):
        hmo = wt.HANDLE()
        if fdw == CALLBACK_EVENT:
            # create an event handle for callback
            k32 = ctypes.WinDLL("kernel32")
            evt = k32.CreateEventW(None, False, False, None)
            dw = evt
        else:
            dw = 0
        rc = winmm.midiOutOpen(ctypes.byref(hmo), wt.UINT(dev), dw, 0, fdw)
        print(f"flags={name:<6} attempt {attempt}: rc={err_text(rc)}", flush=True)
        if rc == 0:
            print(f"  OPENED. handle=0x{hmo.value:x} — closing immediately")
            winmm.midiOutClose(hmo)
            sys.exit(0)
        time.sleep(0.3)
print("all attempts failed")
