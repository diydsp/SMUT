"""Extended MIDI diagnostic — prints everything a thread needs to know about MIDI state.

Run with no args. Exit code: 0 = USB interface opens cleanly, 1 = busy, 2 = wedged, 3 = not present.
Prints a VERDICT line at the end for easy grepping.
"""
import ctypes, ctypes.wintypes as wt, subprocess, sys

winmm = ctypes.WinDLL("winmm")

class MIDIOUTCAPSW(ctypes.Structure):
    _fields_ = [("wMid", ctypes.c_ushort), ("wPid", ctypes.c_ushort),
                ("vDriverVersion", ctypes.c_uint), ("szPname", ctypes.c_wchar * 32),
                ("wTechnology", ctypes.c_ushort), ("wVoices", ctypes.c_ushort),
                ("wNotes", ctypes.c_ushort), ("wChannelMask", ctypes.c_ushort),
                ("dwSupport", ctypes.c_uint)]

class MIDIINCAPSW(ctypes.Structure):
    _fields_ = [("wMid", ctypes.c_ushort), ("wPid", ctypes.c_ushort),
                ("vDriverVersion", ctypes.c_uint), ("szPname", ctypes.c_wchar * 32),
                ("dwSupport", ctypes.c_uint)]

def err_text(rc):
    buf = ctypes.create_unicode_buffer(256)
    winmm.midiOutGetErrorTextW(rc, buf, 256)
    return f"{rc} ({buf.value})"


def section(title):
    print(f"\n=== {title} ===")


# ---------- suspect holder processes ----------
section("MIDI-app processes currently running")
holders = []
try:
    ps = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "Get-Process | Where-Object { $_.ProcessName -match "
         "'midi|cakewalk|sonar|ableton|reaper|bitwig|cubase|protools|lmms|pocket' } | "
         "Select-Object ProcessName, Id, MainWindowTitle | Format-Table -AutoSize"],
        capture_output=True, text=True, timeout=10)
    out = ps.stdout.strip()
    if out:
        print(out)
        holders = [line for line in out.splitlines() if line.strip() and not line.startswith("-") and "ProcessName" not in line]
    else:
        print("(none)")
except Exception as e:
    print(f"process check failed: {e}")


# ---------- winmm enumeration ----------
section("winmm enumeration")
n_out = winmm.midiOutGetNumDevs()
n_in  = winmm.midiInGetNumDevs()
print(f"midiOutGetNumDevs = {n_out}, midiInGetNumDevs = {n_in}")

usb_out_index = None
usb_in_index  = None
for i in range(n_out):
    c = MIDIOUTCAPSW()
    winmm.midiOutGetDevCapsW(i, ctypes.byref(c), ctypes.sizeof(c))
    print(f"  OUT {i}: '{c.szPname}'")
    if "USB MIDI" in c.szPname:
        usb_out_index = i
for i in range(n_in):
    c = MIDIINCAPSW()
    winmm.midiInGetDevCapsW(i, ctypes.byref(c), ctypes.sizeof(c))
    print(f"  IN  {i}: '{c.szPname}'")
    if "USB MIDI" in c.szPname:
        usb_in_index = i


# ---------- open attempt ----------
section("open attempt on USB MIDI Interface")
if usb_out_index is None:
    print("USB MIDI Interface NOT present in winmm enumeration")
    out_rc = None
else:
    h = wt.HANDLE()
    out_rc = winmm.midiOutOpen(ctypes.byref(h), wt.UINT(usb_out_index), 0, 0, 0)
    print(f"midiOutOpen dev={usb_out_index} -> {err_text(out_rc)}")
    if out_rc == 0:
        winmm.midiOutClose(h)

if usb_in_index is None:
    print("USB MIDI Interface IN not present")
    in_rc = None
else:
    h = wt.HANDLE()
    in_rc = winmm.midiInOpen(ctypes.byref(h), wt.UINT(usb_in_index), 0, 0, 0)
    print(f"midiInOpen  dev={usb_in_index} -> {err_text(in_rc)}")
    if in_rc == 0:
        winmm.midiInClose(h)


# ---------- PnP state ----------
section("PnP state for VID_FC02&PID_0101 and MIDII_* entries")
try:
    ps = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "Get-PnpDevice | Where-Object { $_.InstanceId -match 'VID_FC02&PID_0101' "
         "-or $_.InstanceId -match 'MIDII_' } | "
         "Select-Object Status, Class, FriendlyName, InstanceId | "
         "Format-Table -AutoSize -Wrap"],
        capture_output=True, text=True, timeout=10)
    print(ps.stdout.strip() or "(nothing)")
except Exception as e:
    print(f"PnP check failed: {e}")


# ---------- verdict ----------
section("VERDICT")
if usb_out_index is None:
    print("VERDICT: not-present (USB MIDI Interface is not enumerated — is it plugged in?)")
    sys.exit(3)
if out_rc == 0 and (in_rc is None or in_rc == 0):
    print("VERDICT: OK (USB MIDI Interface opens cleanly)")
    sys.exit(0)
if out_rc == 4 or (in_rc == 4):  # MMSYSERR_ALLOCATED
    print("VERDICT: busy (another process has the port; close it and retry)")
    sys.exit(1)
if out_rc == 7 and (in_rc == 7 or in_rc is None):
    print("VERDICT: wedged (NOMEM on both sides — driver instance is wedged, REBOOT needed)")
    sys.exit(2)
print(f"VERDICT: unknown (out_rc={out_rc}, in_rc={in_rc})")
sys.exit(1)
