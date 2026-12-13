"""
hub_dpad.py  -  the claw machine's D-pad (a 4th hub with 5 force sensors)
==========================================================================
    Port A: move Y left       Port B: move Y right
    Port C: move X toward 0   Port D: move X away from 0
    Port E: grab (and, once the prize is home, drop it)

It only reports the buttons; clawmachine.py on the laptop decides what the robot does.
Message: "KEYS;10010;0,0,0,45,0"
    10010         which buttons are pressed (A B C D E, 1 = pressed)
    0,0,0,45,0    how hard each one is pressed, 0-100 (100 = 10 N, the sensor's full scale)
Sent when a button is pressed or let go, and while one is held, when its force changes.

Load once:   mpremote cp spikecomm.py :spikecomm.py
Every time:  mpremote run hub_dpad.py      (unplug when it prints "ready")
"""
import time
import force_sensor
from hub import port, light_matrix
from spikecomm import Peripheral

NAME = "PlotPad"                 # must match PAD_NAME in clawmachine.py
BUTTONS = (port.A, port.B, port.C, port.D, port.E)
STEADY_MS = 30                   # a press or let-go must last this long to count (ignores a shaky touch)
FORCE_STEP = 5                   # a held button's force must change this much to be sent again
FORCE_EVERY_MS = 100             # ... and at most this often

inbox = []


def on_message(msg):
    if len(inbox) < 20:
        inbox.append(msg)


def read_buttons():
    """Returns ("10010", [0, 0, 0, 45, 0]): which are pressed, and how hard."""
    keys, forces = "", []
    for p in BUTTONS:
        try:
            pressed = force_sensor.pressed(p)
            force = force_sensor.force(p)
        except OSError:                  # sensor unplugged: counts as not pressed
            pressed, force = False, 0
        keys += "1" if pressed else "0"
        forces.append(max(0, min(100, int(force))) if pressed else 0)
    return keys, forces


def message(keys, forces):
    return "KEYS;" + keys + ";" + ",".join(str(f) for f in forces)


link = Peripheral(NAME)
link.listen(on_message)
link.advertise()
seen, sent_forces = read_buttons()
sent = seen                          # sent = what the laptop was last told
seen_at = sent_at = time.ticks_ms()
light_matrix.write("P")
print(NAME, "ready. Waiting for the laptop ...")

try:
    while True:
        while inbox:
            msg = inbox.pop(0).strip()
            if msg == "HELLO":
                link.send("HI;" + NAME)
            elif msg == "KEYS":
                link.send(message(sent, sent_forces))
            elif msg in ("STOP", "LOST"):
                pass
            else:
                link.send("ERR;unknown " + msg)
        now, forces = read_buttons()
        ticks = time.ticks_ms()
        if now != seen:
            seen, seen_at = now, ticks
        elif now != sent and time.ticks_diff(ticks, seen_at) >= STEADY_MS:
            sent, sent_forces, sent_at = now, forces, ticks
            link.send(message(sent, sent_forces))    # dropped if nobody's connected; the laptop asks on connect
        elif (now == sent and "1" in sent and time.ticks_diff(ticks, sent_at) >= FORCE_EVERY_MS
              and max(abs(a - b) for a, b in zip(forces, sent_forces)) >= FORCE_STEP):
            sent_forces, sent_at = forces, ticks
            link.send(message(sent, sent_forces))
        time.sleep_ms(10)
finally:
    light_matrix.clear()
