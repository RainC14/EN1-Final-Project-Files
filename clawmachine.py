"""
clawmachine.py  -  runs the XY robot as a CLAW MACHINE, steered with the D-pad hub
=================================================================================
    python3 clawmachine.py              real hubs + the D-pad hub
    python3 clawmachine.py --keyboard   real hubs, but you type the D-pad buttons (no D-pad hub)
    python3 clawmachine.py --sim        pretend hubs and typed buttons, no robot needed

The D-pad (hub_dpad.py):
    A = Y left      B = Y right      C = X toward 0      D = X away from 0
    Hold a button to move, let go to stop. A or B plus C or D moves diagonally.
    E = GRAB: the open claw goes down, closes on the prize, goes back up, and the robot
        drives home to 0,0 with the claw still closed, then opens it to drop the prize.
    The claw is OPEN at its motor's absolute 0.

The harder an arrow is pressed, the faster that cart moves (100 up to 400 deg/s for X, 300 for Y).

Typed buttons (--keyboard / --sim):  "d 1.5" holds D for 1.5 s at full force, "d 2 30" holds it
at 30% force, "d 3 20-100" presses harder and harder, "ad 1" holds A and D, "e" taps E.
"quit" stops everything.

This file uses the same hubs and the same Bluetooth code as plotter.py (it imports it).
The Y hub runs hub_y_claw.py instead of hub_y.py.
"""

import asyncio
import sys

import plotter
from plotter import (Hub, Robot, BleLink, SimLink, PlotError, HUB_NAMES, ALREADY_THERE,
                     load_cal, start_keyboard)

# ---------------------------------------------------------------------------
# SETTINGS you can change
# ---------------------------------------------------------------------------
PAD_NAME = "PlotPad"     # must match NAME in hub_dpad.py
# The harder a D-pad arrow is pressed, the faster the cart moves (degrees per second):
X_JOG_MAX = 400          # X speed at a full press
Y_JOG_MAX = 300          # Y speed at a full press
JOG_MIN = 100            # X and Y speed at the lightest press (the hubs won't go slower than 100)
FULL_PRESS = 80          # force (0-100, 100 = 10 N) that counts as a full press
SPEED_STEP = 20          # only send a new speed when it changes by at least this much
Y_LEFT = -1              # button A moves Y toward smaller numbers (toward home). If A goes right: 1
EDGE_MARGIN = 20         # degrees: jogging stops this far inside the travel measured by autocal

LIFT_DOWN = 360          # degrees the linear actuator turns to lower the claw (use -360 if it goes up)
LIFT_SPEED = 400
CLAW_CLOSE = 100         # degrees the claw motor turns from open (its absolute 0) to closed.
                         # If it opens wider instead of closing, use -100.
CLAW_SPEED = 300
GRIP_PAUSE = 0.3         # seconds to let the claw settle on the prize before lifting
HOME_X_SPEED = 250       # degrees per second while carrying the prize home (slow, so it doesn't swing loose)
HOME_Y_SPEED = 200
DROP_DELAY = 0.5         # seconds to wait at home before opening the claw

# D-pad button -> (axis, direction in motor numbers). Buttons arrive as "KEYS;ABCDE", e.g. "KEYS;10010".
BUTTONS = "ABCDE"
STEER = {"A": ("Y", Y_LEFT), "B": ("Y", -Y_LEFT), "C": ("X", -1), "D": ("X", 1)}
GRAB = "E"


# ---------------------------------------------------------------------------
# JOG: one axis moving while a button is held
# ---------------------------------------------------------------------------
class Jog:
    def __init__(self, robot, axis, far):
        self.robot = robot
        self.axis = axis                                    # "X" or "Y"
        self.group = ["X1", "X2"] if axis == "X" else ["Y"]
        self.far = far                                      # degrees: the far end of this axis
        self.task = None                                    # the MOVE that's going, or None
        self.dir = 0                                        # 1, -1, or 0 when not moving
        self.target = 0
        self.speed = 0

    async def set_speed(self, speed):
        """Pressing harder or lighter while moving: send the same MOVE again at the new speed."""
        if self.task is None or self.task.done() or abs(speed - self.speed) < SPEED_STEP:
            return
        self.speed = speed
        await asyncio.gather(*(self.robot.hubs[k].link.send(f"MOVE;{round(self.target)};{speed}")
                               for k in self.group), return_exceptions=True)

    async def start(self, direction, speed):
        await self.stop()
        robot = self.robot
        if self.axis == "X" and robot.x_blocked == direction:
            # Last time X went this way it hit an end sensor. Still pressed? Then don't move.
            answer = await robot.hubs["X2"].ask("WHERE")
            if len(answer) > 3 and answer[3] == "pressed":
                print("  X is at the end of its track: it can't go further that way.")
                return
            robot.x_blocked = 0
        target = 0 if direction < 0 else self.far
        here = robot.hubs[self.group[-1]].pos
        if abs(target - here) <= ALREADY_THERE:
            return                                          # already at that end
        timeout = abs(target - here) / JOG_MIN + 10         # long enough even at the slowest speed
        self.dir, self.target, self.speed = direction, target, speed
        self.task = asyncio.create_task(robot.send_together(
            {k: f"MOVE;{round(target)};{speed}" for k in self.group}, timeout,
            direction if self.axis == "X" else 0))

    async def stop(self):
        """Button let go (or another button needs this axis): stop, and say why if it stopped early."""
        task, direction = self.task, self.dir
        self.task, self.dir = None, 0
        if task is None:
            return
        robot = self.robot
        if not task.done():
            await asyncio.gather(*(robot.hubs[k].link.send("STOP") for k in self.group),
                                 return_exceptions=True)
        try:
            answers, sensor = await asyncio.wait_for(task, 8)
        except Exception as e:
            print(f"  ! {self.axis} didn't stop cleanly: {e}")
            return
        for k, answer in answers.items():
            if isinstance(answer, Exception):
                print(f"  ! {answer}")
            elif answer[0] in ("SENSOR", "LIMIT"):
                print(f"  ({self.axis} reached the end of its track)")
            elif answer[0] == "STUCK":
                print(f"  ! Hub {k} got stuck at {answer[1]}°")
        if self.axis == "X":
            if not sensor and robot.x_blocked and direction != robot.x_blocked:
                robot.x_blocked = 0                         # drove away from the sensor
            if abs(robot.hubs["X1"].pos - robot.hubs["X2"].pos) > 10:
                try:
                    await robot.line_up_x()
                except PlotError as e:
                    print(f"  ! {e}")


# ---------------------------------------------------------------------------
# THE GAME
# ---------------------------------------------------------------------------
class ClawGame:
    def __init__(self, robot, pad, far_x, far_y):
        self.robot = robot
        self.pad = pad                     # the D-pad's link: its lines arrive in pad.replies
        self.keys = "00000"
        self.forces = None                 # how hard each button is pressed, 0-100 (None: not reported)
        self.jogs = {"X": Jog(robot, "X", far_x), "Y": Jog(robot, "Y", far_y)}

    def held(self, button):
        return self.keys[BUTTONS.index(button)] == "1"

    def speed_for(self, button, top):
        """Lightest press = JOG_MIN, FULL_PRESS or harder = top."""
        if self.forces is None:            # an old hub_dpad.py that doesn't send forces: full speed
            return top
        share = min(1.0, self.forces[BUTTONS.index(button)] / FULL_PRESS)
        return round(JOG_MIN + (top - JOG_MIN) * share)

    def take(self, line):
        """One line from the D-pad. Returns True if it was a button update."""
        if line == "LOST":
            raise PlotError("The D-pad hub disconnected")
        parts = line.split(";")
        if parts[0] == "KEYS" and len(parts) > 1 and len(parts[1]) == len(BUTTONS):
            self.keys = parts[1]
            if len(parts) > 2:
                try:
                    forces = [int(f) for f in parts[2].split(",")]
                    if len(forces) == len(BUTTONS):
                        self.forces = forces
                except ValueError:
                    pass
            return True
        return False

    async def next_keys(self):
        """Wait for the buttons (or how hard they're pressed) to change. Returns (before, now)."""
        while True:
            before = self.keys
            if self.take(await self.pad.replies.get()):
                return before, self.keys

    def catch_up(self):
        """Read every button change that arrived while we were busy (keep only the latest)."""
        while not self.pad.replies.empty():
            self.take(self.pad.replies.get_nowait())

    async def steer(self):
        """Make each axis do what the held buttons say."""
        for axis, jog in self.jogs.items():
            held = [(b, d) for b, (a, d) in STEER.items() if a == axis and self.held(b)]
            want = sum(d for b, d in held)
            want = (want > 0) - (want < 0)               # both directions held = stop
            top = X_JOG_MAX if axis == "X" else Y_JOG_MAX
            speed = max((self.speed_for(b, top) for b, d in held if d == want), default=0)
            if want != jog.dir:
                if want:
                    await jog.start(want, speed)
                else:
                    await jog.stop()
            elif want:
                await jog.set_speed(speed)

    async def stop_moving(self):
        for jog in self.jogs.values():
            await jog.stop()

    async def lift(self, degrees):
        y = self.robot.hubs["Y"]
        answer = await y.ask(f"PEN;{degrees};{LIFT_SPEED}", abs(degrees - y.pen) / LIFT_SPEED + 6)
        y.pen = int(answer[1])

    async def claw(self, how):
        await self.robot.hubs["Y"].ask(f"CLAW;{how};{CLAW_SPEED}", 6)

    async def play_round(self):
        print("Grab! Lowering the claw ...")
        await self.lift(LIFT_DOWN)
        print("  closing ...")
        await self.claw(CLAW_CLOSE)       # stops and holds on if it closes on a prize
        await asyncio.sleep(GRIP_PAUSE)
        print("  raising ...")
        await self.lift(0)
        print("  bringing it home to 0,0 ...")
        # robot.move() uses plotter.py's drawing speeds: swap in the slower ones just for this trip.
        fast = plotter.X_SPEED, plotter.Y_SPEED
        plotter.X_SPEED, plotter.Y_SPEED = HOME_X_SPEED, HOME_Y_SPEED
        try:
            await self.robot.move({"X1": 0, "X2": 0, "Y": 0})
        except PlotError as e:                    # still holding the prize: let them drop it anyway
            print(f"  ! Couldn't get all the way home: {e}")
        finally:
            plotter.X_SPEED, plotter.Y_SPEED = fast
        await asyncio.sleep(DROP_DELAY)           # let the prize stop swinging
        print("  dropping ...")
        await self.claw("ZERO")           # back to absolute 0 = open, ready for the next grab
        print("Ready for the next game!")

    async def run(self):
        print("\nClaw machine ready. Hold the D-pad arrows to move, press the grab button to grab.")
        while True:
            before, now = await self.next_keys()
            grab = BUTTONS.index(GRAB)
            if now[grab] == "1" and before[grab] == "0":
                await self.stop_moving()
                try:
                    await self.play_round()
                except PlotError as e:
                    if "disconnected" in str(e):
                        raise
                    print(f"  ✖ {e}")
                    await self.robot.stop_all()     # stops everything and raises the claw
                    print("Round stopped. You can keep playing.")
                self.catch_up()
            try:
                await self.steer()
            except PlotError as e:
                if "disconnected" in str(e):
                    raise
                print(f"  ✖ {e}")


# ---------------------------------------------------------------------------
# PRETEND HARDWARE (--sim, --keyboard)
# ---------------------------------------------------------------------------
class SimClawLink(SimLink):
    """plotter.py's pretend hub, plus the claw on hub Y."""
    def __init__(self, name):
        super().__init__(name)
        self.claw = 0.0

    async def send(self, text):
        parts = text.split(";")
        if parts[0] != "CLAW":
            return await super().send(text)
        if not self.name.endswith("Y"):
            self.replies.put_nowait("ERR;this hub has no claw")
            return
        if self.task:
            self.task.cancel()
        target = 0.0 if parts[1] == "ZERO" else self.claw + float(parts[1])
        speed = max(100, abs(float(parts[2])))

        async def turn():
            await asyncio.sleep(abs(target - self.claw) / speed / self.SPEEDUP)
            self.claw = target
            self.replies.put_nowait(f"DONE;{round(target)}")
        self.task = asyncio.create_task(turn())


class TypedPad:
    """A pretend D-pad: typed lines like "d 1.5 40" press buttons."""
    def __init__(self, name):
        self.name = name
        self.replies = asyncio.Queue()
        self.keys = "00000"
        self.forces = [0] * len(BUTTONS)

    async def connect(self):
        print("  (typed) D-pad: 'd 1.5' holds D for 1.5 s, 'd 2 30' at 30% force, "
              "'d 3 20-100' presses harder and harder, 'e' presses grab")

    async def send(self, text):
        if text == "HELLO":
            self.replies.put_nowait("HI;" + self.name)
        elif text == "KEYS":
            self.replies.put_nowait(self.message())

    def message(self):
        return "KEYS;" + self.keys + ";" + ",".join(str(f) for f in self.forces)

    def set(self, letters, force):
        self.keys = "".join("1" if b.lower() in letters else "0" for b in BUTTONS)
        self.forces = [round(force) if k == "1" else 0 for k in self.keys]
        self.replies.put_nowait(self.message())

    async def press(self, letters, seconds, start=100, end=None):
        """Hold the buttons for `seconds` at force `start`, or ramp from `start` to `end`."""
        end = start if end is None else end
        steps = max(1, int(seconds / 0.2)) if end != start else 1
        for i in range(steps):
            self.set(letters, start + (end - start) * i / max(1, steps - 1))
            await asyncio.sleep(seconds / steps)
        self.set("", 0)

    async def close(self):
        pass


# ---------------------------------------------------------------------------
# START
# ---------------------------------------------------------------------------
async def keyboard(lines, pad):
    """Typed lines: 'quit' ends the program; with a typed D-pad, button presses too."""
    while True:
        text = (await lines.get()).lower().strip()
        if text in ("quit", "exit", "q"):
            return
        if not text:
            continue
        words = text.split()
        if isinstance(pad, TypedPad) and set(words[0]) <= set(BUTTONS.lower()):
            try:
                seconds = float(words[1]) if len(words) > 1 else 0.3
                force = [float(f) for f in words[2].split("-")] if len(words) > 2 else [100]
            except ValueError:
                print("  Like this: 'd 1.5', 'd 2 30' or 'd 3 20-100'.")
                continue
            asyncio.create_task(pad.press(words[0], seconds, *force[:2]))
        else:
            print("  Type 'quit' to stop." + ("  Buttons: 'd 1.5', 'd 2 30', 'd 3 20-100', 'ad 1', 'e'."
                                             if isinstance(pad, TypedPad) else ""))

async def main():
    simulate = "--sim" in sys.argv
    typed = simulate or "--keyboard" in sys.argv
    lines = asyncio.Queue()
    start_keyboard(asyncio.get_running_loop(), lines)

    print("Claw machine: connecting" + (" (pretend hubs)" if simulate else "") + " ...")
    hubs, pad, robot = {}, None, None
    try:
        for short, name in HUB_NAMES.items():
            link = SimClawLink(name) if simulate else BleLink(name)
            await link.connect()
            hubs[short] = Hub(short, link)
            answer = await hubs[short].ask("HELLO")
            print(f"  {short} says {';'.join(answer)}")
        pad = TypedPad(PAD_NAME) if typed else BleLink(PAD_NAME)
        await pad.connect()
        pad_hub = Hub("PAD", pad)
        print(f"  D-pad says {';'.join(await pad_hub.ask('HELLO'))}")
        keys = await pad_hub.ask("KEYS")

        cal = load_cal()
        cal["pen_up"] = 0                 # in claw mode, "pen up" = claw raised to where hub Y started
        robot = Robot(hubs, cal)
        await robot.where()

        print("Opening the claw ...")
        await hubs["Y"].ask(f"CLAW;ZERO;{CLAW_SPEED}", 6)
        await robot.autohome()            # also raises the claw; 0,0 is where the prize gets dropped
        far_x = cal["travel_x"] - EDGE_MARGIN if cal.get("travel_x") else 5000
        far_y = cal["travel_y"] - EDGE_MARGIN if cal.get("travel_y") else 5000
        if not (cal.get("travel_x") and cal.get("travel_y")):
            print("  (No measured travel in calibration.json: only the end sensors will stop the carts.\n"
                  "   Run 'autocal' in plotter.py once to set the edges.)")

        game = ClawGame(robot, pad, far_x, far_y)
        game.take(";".join(keys))
        play = asyncio.create_task(game.run())
        typing = asyncio.create_task(keyboard(lines, pad))
        done, _ = await asyncio.wait({play, typing}, return_when=asyncio.FIRST_COMPLETED)
        for task in (play, typing):
            if task not in done:
                task.cancel()
        for task in done:
            task.result()                 # raises the game's error, if it ended with one
    except PlotError as e:
        print(f"✖ {e}")
    finally:
        # quit, Ctrl+C or a crash: stop everything, raise the claw, disconnect.
        if len(hubs) == 3:
            await Robot(hubs, robot.cal if robot else dict(load_cal(), pen_up=0)).stop_all()
        for link in [h.link for h in hubs.values()] + ([pad] if pad else []):
            try:
                await link.close()
            except Exception:
                pass
        print("Disconnected. Bye!")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nStopped.")
