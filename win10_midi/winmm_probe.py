"""Direct winmm.dll probe: enumerate midi outputs, open each, send a note on ch 1..16."""
import ctypes, ctypes.wintypes as wt, time, sys

winmm = ctypes.WinDLL("winmm")

# MIDIOUTCAPSW: short wMid; short wPid; MMVERSION vDriverVersion; WCHAR szPname[MAXPNAMELEN(=32)];
# WORD wTechnology; WORD wVoices; WORD wNotes; WORD wChannelMask; DWORD dwSupport
class MIDIOUTCAPSW(ctypes.Structure):
    _fields_ = [
        ("wMid", ctypes.c_ushort),
        ("wPid", ctypes.c_ushort),
        ("vDriverVersion", ctypes.c_uint),
        ("szPname", ctypes.c_wchar * 32),
        ("wTechnology", ctypes.c_ushort),
        ("wVoices", ctypes.c_ushort),
        ("wNotes", ctypes.c_ushort),
        ("wChannelMask", ctypes.c_ushort),
        ("dwSupport", ctypes.c_uint),
    ]

TECH = {1:"MOD",2:"FM",3:"MIDIPORT",4:"WAVETABLE",5:"SWSYNTH",6:"MAPPER",7:"STREAM"}

def err_text(rc):
    buf = ctypes.create_unicode_buffer(256)
    winmm.midiOutGetErrorTextW(rc, buf, 256)
    return f"{rc} ({buf.value})"

n = winmm.midiOutGetNumDevs()
print(f"midiOutGetNumDevs = {n}")

# device -1 is MIDI_MAPPER
devs = [-1] + list(range(n))
for d in devs:
    caps = MIDIOUTCAPSW()
    rc = winmm.midiOutGetDevCapsW(d if d >= 0 else wt.UINT(-1).value,
                                  ctypes.byref(caps), ctypes.sizeof(caps))
    label = "MAPPER(-1)" if d == -1 else f"dev {d}"
    if rc != 0:
        print(f"  {label}: caps err={err_text(rc)}")
        continue
    tech = TECH.get(caps.wTechnology, f"tech={caps.wTechnology}")
    print(f"  {label}: '{caps.szPname}' tech={tech} voices={caps.wVoices} support=0x{caps.dwSupport:x}")

# Try to open each real device + mapper, send note on all 16 channels
target_arg = sys.argv[1] if len(sys.argv) > 1 else None
if target_arg is not None:
    try_list = [int(target_arg)]
else:
    try_list = [-1] + list(range(n))

for d in try_list:
    hmo = wt.HANDLE()
    uDev = wt.UINT(d) if d >= 0 else wt.UINT(0xFFFFFFFF)  # -1 as UINT = MIDI_MAPPER
    print(f"\nmidiOutOpen dev={d} ...", end=" ", flush=True)
    rc = winmm.midiOutOpen(ctypes.byref(hmo), uDev, 0, 0, 0)
    if rc != 0:
        print(f"FAIL err={err_text(rc)}")
        continue
    print(f"OK handle=0x{hmo.value:x}")
    # send notes on channels 1..16
    for ch in range(16):
        # pack short message: status | (data1<<8) | (data2<<16)
        note_on  = 0x90 | ch | (60 << 8) | (100 << 16)
        note_off = 0x80 | ch | (60 << 8) | (0   << 16)
        winmm.midiOutShortMsg(hmo, note_on)
        time.sleep(0.25)
        winmm.midiOutShortMsg(hmo, note_off)
        time.sleep(0.08)
        print(f"  ch {ch+1:>2} ping", flush=True)
    # reset + close
    winmm.midiOutReset(hmo)
    winmm.midiOutClose(hmo)
    print(f"closed dev={d}")
