"""
MIDI diag: short salvo across all 16 channels on the USB MIDI Interface.
Usage: python midi_salvo.py [device_id]  (default: auto-pick 'USB MIDI Interface')
"""
import sys, time
import pygame.midi as m

NOTE = 60           # C4 — middle C, lands on most patches
VELOCITY = 100
NOTE_MS = 300       # how long each note sounds
GAP_MS = 120        # silence between channels


def pick_device(arg=None):
    if arg is not None:
        return int(arg)
    for i in range(m.get_count()):
        _interf, name, is_in, is_out, _ = m.get_device_info(i)
        if is_out and b"USB MIDI" in name:
            return i
    raise RuntimeError("No 'USB MIDI Interface' output found")


def main():
    m.init()
    try:
        dev = pick_device(sys.argv[1] if len(sys.argv) > 1 else None)
        interf, name, _, _, _ = m.get_device_info(dev)
        print(f"opening #{dev}: {name.decode()} ({interf.decode()})")
        out = m.Output(dev, latency=0)

        # panic reset first — all sound off + all notes off on every channel
        for ch in range(16):
            out.write_short(0xB0 | ch, 120, 0)   # CC 120 All Sound Off
            out.write_short(0xB0 | ch, 123, 0)   # CC 123 All Notes Off

        print(f"sending C4 ({NOTE}) vel {VELOCITY} on channels 1..16")
        for ch in range(16):
            status_on  = 0x90 | ch
            status_off = 0x80 | ch
            out.write_short(status_on, NOTE, VELOCITY)
            print(f"  ch {ch+1:>2}: note-on", flush=True)
            time.sleep(NOTE_MS / 1000)
            out.write_short(status_off, NOTE, 0)
            time.sleep(GAP_MS / 1000)

        # final cleanup
        for ch in range(16):
            out.write_short(0xB0 | ch, 123, 0)

        time.sleep(0.2)
        del out
    finally:
        m.quit()
    print("done.")


if __name__ == "__main__":
    main()
