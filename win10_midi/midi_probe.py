"""Re-enumerate and try opening every USB MIDI output; also try MIDI Mapper."""
import time, pygame.midi as m

m.init()
print("fresh enumeration:")
for i in range(m.get_count()):
    interf, name, is_in, is_out, opened = m.get_device_info(i)
    print(f"  {i}: {'in' if is_in else 'out':<3} opened={opened} "
          f"'{name.decode()}' [{interf.decode()}]")

print(f"\ndefault output id: {m.get_default_output_id()}")

# try every output device
for i in range(m.get_count()):
    interf, name, is_in, is_out, _ = m.get_device_info(i)
    if not is_out:
        continue
    print(f"\nattempt open #{i} ({name.decode()}):", end=" ", flush=True)
    for attempt in range(3):
        try:
            out = m.Output(i, latency=0)
            print(f"OK (attempt {attempt+1})")
            # send one note on channel 1 as a liveness ping
            out.write_short(0x90, 60, 100)
            time.sleep(0.2)
            out.write_short(0x80, 60, 0)
            del out
            break
        except Exception as e:
            print(f"fail({attempt+1}): {e}", end="; ", flush=True)
            time.sleep(0.5)
    else:
        print("giving up")

m.quit()
