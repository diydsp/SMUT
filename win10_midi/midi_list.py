import pygame.midi as m
m.init()
print(f"{'id':>3}  {'io':<6} {'interface':<16} {'name'}")
print("-" * 70)
for i in range(m.get_count()):
    interf, name, is_in, is_out, opened = m.get_device_info(i)
    io = "input" if is_in else "output"
    print(f"{i:>3}  {io:<6} {interf.decode():<16} {name.decode()}")
print()
print("default out id:", m.get_default_output_id())
print("default in  id:", m.get_default_input_id())
m.quit()
