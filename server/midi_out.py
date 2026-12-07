import platform
import threading

try:
    import rtmidi
    HAVE_RTMIDI = True
except ImportError:
    HAVE_RTMIDI = False


class MidiOut:
    def __init__(self, port_index=None):
        self.midi = None
        self.port_index = port_index
        self.lock = threading.Lock()
        self.active_notes = set()
        self.enabled = False

    def open(self):
        if not HAVE_RTMIDI:
            print("[midi] python-rtmidi not installed; MIDI disabled.")
            return
        self.midi = rtmidi.MidiOut()
        ports = self.midi.get_ports()
        system = platform.system()

        # Explicit port index wins on any OS.
        if self.port_index is not None:
            if not ports:
                print(f"[midi] port_index={self.port_index} requested but no MIDI ports present.")
                return
            idx = self.port_index
            self.midi.open_port(idx)
            self.enabled = True
            print(f"[midi] Opened MIDI port {idx}: {ports[idx]}")
            return

        if system == "Windows":
            # Windows: no virtual-port support in rtmidi. Try GS Wavetable, else first port.
            if not ports:
                print("[midi] No MIDI ports found. SMUT will run silently.")
                return
            idx = 0
            for i, name in enumerate(ports):
                if "Microsoft GS" in name or "wavetable" in name.lower():
                    idx = i
                    break
            self.midi.open_port(idx)
            self.enabled = True
            print(f"[midi] Opened MIDI port {idx}: {ports[idx]}")
            return

        # Linux / macOS: open a virtual port by default so the user can route it
        # to any synth (fluidsynth, qsynth, DAW, etc.). Opening an existing port
        # like ALSA "Midi Through" would be silent on most setups.
        self.midi.open_virtual_port("SMUT")
        self.enabled = True
        print("[midi] Opened virtual port 'SMUT'. Connect a synth to it, e.g.:")
        print("[midi]   fluidsynth -a pulseaudio -m alsa_seq /usr/share/sounds/sf2/default-GM.sf2")
        print("[midi]   aconnect 'SMUT' 'FLUID Synth'")

    def _send(self, msg):
        if not self.enabled:
            return
        with self.lock:
            self.midi.send_message(msg)

    def note_on(self, note, velocity=100, channel=0):
        self._send([0x90 | (channel & 0x0F), note & 0x7F, velocity & 0x7F])
        if self.enabled:
            self.active_notes.add(note)

    def note_off(self, note, channel=0):
        self._send([0x80 | (channel & 0x0F), note & 0x7F, 0])
        self.active_notes.discard(note)

    def program_change(self, program, channel=0):
        program = max(0, min(127, int(program)))
        self._send([0xC0 | (channel & 0x0F), program & 0x7F])

    def all_notes_off(self, channel=0):
        for note in list(self.active_notes):
            self.note_off(note, channel)

    def panic(self):
        """Hard silence: note-off every tracked note, then CC 123 + CC 120 on
        every channel. For a MIDI panic button or recovery from stuck state.
        """
        for note in list(self.active_notes):
            self.note_off(note, 0)
        self.active_notes.clear()
        for ch in range(16):
            # CC 123 = All Notes Off, CC 120 = All Sound Off (harsher; cuts
            # release tails too, which matters for a real stuck-note panic).
            self._send([0xB0 | ch, 123, 0])
            self._send([0xB0 | ch, 120, 0])

    def close(self):
        self.all_notes_off()
        if self.midi is not None and self.enabled:
            try:
                self.midi.close_port()
            except Exception:
                pass
