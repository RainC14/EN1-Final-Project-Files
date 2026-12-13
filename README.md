# LEGO XY Robot: claw machine and pen plotter

A Cartesian (XY) robot built from LEGO SPIKE Prime. A Python program on a laptop controls three SPIKE hubs over Bluetooth. It runs in one of two modes:

- **Claw machine** (`clawmachine.py`): a 4th hub with five force sensors is a D-pad. Steer the claw, press grab, and the robot picks up a prize and carries it home.
- **Pen plotter** (`plotter.py`): kids draw on a web page, and the robot draws the picture with a pen.

The two modes share the same robot, hubs and Bluetooth code. The only hardware difference is what's on the Y cart: a claw on a linear actuator, or a pen.

*README written with help from Claude.*

## Contents

- [Files](#files)
- [Hardware](#hardware)
- [Setting up the laptop](#setting-up-the-laptop)
- [Loading the hubs](#loading-the-hubs)
- [Claw machine mode](#claw-machine-mode)
- [Pen plotter mode](#pen-plotter-mode)
- [Troubleshooting](#troubleshooting)

## Files

| File | Runs on | What it is |
|---|---|---|
| `clawmachine.py` | laptop | claw machine mode |
| `plotter.py` | laptop | pen plotter mode, plus calibration (`autocal`) for both modes |
| `spikecomm.py` | every hub | Bluetooth messaging (copied onto the hubs) |
| `plotbot.py` | X1, X2, Y hubs | motor control: moves, end sensors, pen/actuator, claw (copied onto the hubs) |
| `hub_x1.py`, `hub_x2.py` | X1, X2 hubs | start files: which hub is which |
| `hub_y_claw.py` | Y hub | start file for claw mode |
| `hub_y.py` | Y hub | start file for drawing mode |
| `hub_dpad.py` | D-pad hub | reads the five D-pad force sensors |
| `calibration.json` | laptop | measured travel, drawing area and pen positions (written by `plotter.py`) |
| `drawing-pad.html` | browser | the drawing page; saves drawings as CSV files |
| `receiver.py` | laptop | optional: serves the drawing page to a tablet and saves its drawings here |
| `*.csv` | laptop | sample drawings |

## Hardware

Each X carriage and the Y carriage has a SPIKE hub and a motor-driven wheel on the beam. The two X carriages are joined by a metal beam and move together.

| Hub | Port A | Other ports |
|---|---|---|
| **X1** | X carriage motor | none |
| **X2** | X carriage motor | **D, F**: X end sensors |
| **Y** (claw mode) | Y carriage motor | **B**: claw motor. **D**: linear actuator motor. **C, E**: Y end sensors |
| **Y** (drawing mode) | Y carriage motor | **B**: pen motor. **C, E**: Y end sensors |
| **D-pad** (claw mode) | Y left | **B**: Y right. **C**: X toward 0. **D**: X away from 0. **E**: grab |

Notes:

- **End sensors** are force sensors at each end of the track. It doesn't matter which end is plugged into which of the two ports. A sensor counts as pressed when the hub's built-in `force_sensor.pressed()` says so.
- **Both X end sensors are on X2.** The carriages are joined, so when X2 hits a sensor the laptop stops X1 at the same moment.
- **X1 and X2 face opposite ways on the beam,** so `hub_x1.py` reverses X1's motor (`axis_direction=-1`). If your two carriages face the same way, change that to `1`.
- **The linear actuator port** is set by `LIFT_PORT` in `hub_y_claw.py` (port D). Change it if yours is plugged in elsewhere.

## Setting up the laptop

Install **Python 3.11 or newer** from python.org. On Windows, tick **"Add python.exe to PATH"** in the installer.

The commands in this README are for **Windows PowerShell**. On a Mac or Linux, use `python3` instead of `py`, and `mpremote` instead of `py -m mpremote`.

1. Unzip the project and open PowerShell in its folder. If the path has a space in it, put it in quotes:
   ```
   cd "C:\Users\Your Name\Downloads\plotter-py-claw\plotter-py"
   ```
   Run every command from this folder, because they look for the files in the folder you're in.
2. Install the two Python packages (once):
   ```
   py -m pip install mpremote bleak
   ```
   `mpremote` loads programs onto the hubs over USB, and `bleak` talks to the hubs over Bluetooth. A yellow warning that a folder is "not on PATH" is normal. It's why the commands here start with `py -m mpremote` instead of plain `mpremote`.

On Windows, **don't pair the hubs** in Bluetooth settings. The programs find them by name. Claw mode connects to four hubs at once; most laptop Bluetooth adapters handle that, but some older USB adapters can't.

## Loading the hubs

Getting a hub ready has two steps:

1. **Copy** the library files onto the hub (`cp`). They're saved on the hub and survive turning it off, so you only do this once per hub, and again whenever `spikecomm.py` or `plotbot.py` changes.
2. **Run** the hub's start file (`run`). It tells the hub which one it is and which ports to use. It isn't saved on the hub, so you do this **every time** the hub is turned on.

| Hub | Copy once | Run every session |
|---|---|---|
| X1 | `spikecomm.py`, `plotbot.py` | `hub_x1.py` |
| X2 (the one with the X end sensors) | `spikecomm.py`, `plotbot.py` | `hub_x2.py` |
| Y | `spikecomm.py`, `plotbot.py` | `hub_y_claw.py` (claw) or `hub_y.py` (drawing) |
| D-pad | `spikecomm.py` | `hub_dpad.py` |

The hubs are identical until they run a start file, so **label them**. Each X carriage must run its own start file: never `hub_x1.py` on both.

### Copy the files (once per hub)

Close the LEGO SPIKE App first: while it's open, it holds the hub's USB connection. Then turn on **one** hub, plug it in over USB, and run:

```
py -m mpremote cp spikecomm.py :spikecomm.py
py -m mpremote cp plotbot.py :plotbot.py
py -m mpremote ls
```

The `:` means "on the hub". `ls` should list both files. For the D-pad hub, copy only `spikecomm.py`. Unplug the hub and repeat for the next one.

### Start the hubs (every session)

For each hub: turn it on, plug it in, and run its start file, for example:

```
py -m mpremote run hub_x1.py
```

Wait until it prints **"ready. Waiting for the laptop ..."**, then **unplug the USB cable**. The program keeps running on the hub's battery. PowerShell may show an error when you unplug, which is normal.

Don't press **Ctrl+C** while `mpremote run` is going: that stops the program on the hub. If a hub was turned off or stopped, plug it in and run its start file again.

## Claw machine mode

### Start

1. **Raise the claw all the way.** The Y hub takes that spot as the actuator's 0.
2. Start the four hubs:
   ```
   py -m mpremote run hub_x1.py
   py -m mpremote run hub_x2.py
   py -m mpremote run hub_y_claw.py
   py -m mpremote run hub_dpad.py
   ```
3. Start the game:
   ```
   py clawmachine.py
   ```

It connects to all four hubs, opens the claw, and auto-homes: both axes drive to their home sensors and set 0,0 just off them. 0,0 is where prizes are dropped.

### Play

- **Steer:** hold a D-pad arrow to move and let go to stop.
  - **The harder you press, the faster it goes:** from 100°/s at the lightest press up to 400°/s for X and 300°/s for Y at a full press. You can change speed while moving.
  - Hold an X arrow and a Y arrow together to move diagonally.
  - Each axis stops by itself at 0 and near its far end (from the travel `autocal` measured). The end sensors also stop the carriages, and the X carriages always stop together.
- **Grab:** press **E**. The robot:
  1. lowers the open claw (360° on the actuator),
  2. closes the claw by turning it 100°. If it closes on a prize first, it stops there and holds on,
  3. raises the claw,
  4. drives slowly home to 0,0 with the claw still closed,
  5. waits half a second, then opens the claw and drops the prize. The claw stays open for the next game.

The arrows and E do nothing while a grab is in progress. Type `quit` or press **Ctrl+C** to stop everything; the claw rises before the program exits.

The claw is **open at its motor's absolute 0** (the mark on the motor's hub lines up with the dot on its case). Mount the claw on the motor fully open at that position.

### Without the D-pad, or without the robot

```
py clawmachine.py --keyboard     real robot; you type the D-pad buttons
py clawmachine.py --sim          no hubs at all; pretend robot
```

Typed buttons:

| Type | Does |
|---|---|
| `d 1.5` | hold D for 1.5 s at full force |
| `d 2 30` | hold D for 2 s at 30% force |
| `d 3 20-100` | hold D for 3 s, pressing harder and harder |
| `ad 1` | hold A and D together for 1 s |
| `e` | press grab |

### Settings

At the top of `clawmachine.py`:

| Setting | Default | What it does |
|---|---|---|
| `X_JOG_MAX`, `Y_JOG_MAX` | 400, 300 | speed (degrees per second) at a full press |
| `JOG_MIN` | 100 | speed at the lightest press. The hubs won't go below 100 |
| `FULL_PRESS` | 80 | force (0–100) that counts as a full press. Lower it if top speed is too hard to reach |
| `Y_LEFT` | -1 | if button A moves the claw right, change it to `1` |
| `LIFT_DOWN` | 360 | how far the actuator lowers the claw. Use `-360` if it goes up instead |
| `CLAW_CLOSE` | 100 | how far the claw turns from open to closed. Flip the sign if it opens wider instead |
| `GRIP_PAUSE` | 0.3 | seconds the claw settles on the prize before lifting |
| `HOME_X_SPEED`, `HOME_Y_SPEED` | 250, 200 | speed while carrying the prize home |
| `DROP_DELAY` | 0.5 | seconds to wait at home before opening. `0` opens on arrival |
| `EDGE_MARGIN` | 20 | how far (degrees) steering stops short of the measured far end |

`LIFT_PORT` (the actuator's port) is in `hub_y_claw.py`. After changing it, run `hub_y_claw.py` on the Y hub again.

## Pen plotter mode

### How it works

```
drawing-pad.html  ──CSV──►  plotter.py (laptop)  ──Bluetooth──►  X1, X2, Y hubs
```

1. A kid draws on `drawing-pad.html` and clicks **Save my picture**, which downloads the drawing as a CSV file.
2. `plotter.py` reads the CSV, simplifies each line (dropping dots that lie almost on a straight line), converts the points to motor angles, and sends the moves to the hubs one point at a time.

To draw on a tablet instead, run `py receiver.py` on the laptop and open the address it prints on the tablet (on the same Wi-Fi). Drawings sent from the tablet are saved into this folder.

### Start

With the pen fitted on the Y cart:

```
py -m mpremote run hub_x1.py
py -m mpremote run hub_x2.py
py -m mpremote run hub_y.py
py plotter.py
```

`plotter.py` connects to the three hubs and waits for commands. Type `help` to list them.

### Calibrate

1. `autocal`. The robot:
   - drives X and Y to their home sensors and sets 0 just past where each sensor releases,
   - drives each axis to its far sensor and records the total travel,
   - sets the drawing area from the bounds (5% to 95% of each axis by default) and saves everything to `calibration.json`.
2. Set the pen by hand: `pen 10` (repeat) until the tip just touches the paper, then `set pendown`. Raise it a little, then `set penup`. Press lightly: a pen pushing hard on the paper drags and makes wavy lines.
3. `corners` to check the drawing area.

Run `autocal` again whenever the robot or the sensors move. Claw mode also uses the travel `autocal` measured, so run it once before the first game.

### Drawing area

The drawing area is a percentage of each axis's measured travel, counted from the home end.

| Command | Effect |
|---|---|
| `bounds` | show the current area |
| `bounds x 10 90` | X uses 10% to 90% of its travel |
| `bounds y 0 100` | Y uses its full travel |

Changes take effect immediately, without re-measuring. The defaults are `X_BOUNDS_PERCENT` and `Y_BOUNDS_PERCENT` at the top of `plotter.py`.

To keep drawings from being stretched, set the drawing page's paper width and height to the same proportions as the drawing area.

### Draw

Put the CSV in the project folder, then:

```
plot robot-drawing-2026-12-06.csv
```

Every `plot` starts with an auto-home. **Ctrl+C** stops all motors and lifts the pen.

### Commands

| Command | What it does |
|---|---|
| `help` | list the commands |
| `autocal` | auto-home, measure both axes, set the drawing area |
| `autohome` | find 0,0 with the home sensors |
| `home` | set 0,0 where the robot is now (no sensors) |
| `bounds`, `bounds x 5 95` | show or set the drawing area |
| `sensors` | whether the X and Y end sensors are pressed, and their force in % |
| `where` | positions of every motor |
| `x 100`, `y -50` | move by that many motor degrees |
| `x1 20`, `x2 20` | move one X carriage alone (to straighten the beam) |
| `pen up`, `pen down`, `pen 10` | lift, lower, or turn the pen motor by degrees |
| `goto 0.5 0.5` | go to a point in the drawing area (0 to 1) |
| `corners` | visit the four corners of the drawing area |
| `set left/right/top/bottom/penup/pendown` | set a calibration point by hand |
| `cal`, `cal reset` | show or clear the calibration |
| `plot file.csv` | draw a CSV |
| `simplify`, `simplify 3` | show or set how much lines are simplified, in degrees (until you quit) |
| `messages on` / `off` | show every message to and from the hubs |
| `quit` | disconnect |

To try it without the robot: `py plotter.py --sim`.

### CSV format

One row per point, after a header row `x,y,pen`. `x` and `y` run from 0 to 1 (0,0 is the top-left of the drawing area). `pen` is 1 to draw while moving to that point and 0 to move there with the pen up.

## Troubleshooting

### Setting up

| Problem | Fix |
|---|---|
| `'py' is not recognized` | Python isn't installed, or was installed without the launcher. Install it from python.org, then reopen PowerShell. |
| `'mpremote' is not recognized` | Use `py -m mpremote ...` instead of `mpremote ...`. |
| `cd` fails with "A positional parameter cannot be found" | The folder path has a space in it. Put the path in quotes. |
| `mp remote ...` asks for "Name[0]" | Typo: it's one word, `mpremote`. Press Ctrl+C to cancel. |
| mpremote finds no device, or can't open the port | Close the SPIKE App, check the hub is on, and try another USB cable (some only carry power). With several devices plugged in, find the port with `py -m mpremote connect list` and name it: `py -m mpremote connect COM5 run hub_x1.py`. |
| `ImportError: no module named plotbot` (or `spikecomm`) | That hub never got the copy step. Copy the files onto it. |

### Connecting

| Problem | Fix |
|---|---|
| "Can't find PlotX1" (or another hub) | That hub's start file isn't running: it was turned off, or Ctrl+C stopped it. Plug it in and run its start file again. |
| The fourth hub won't connect in claw mode | The laptop's Bluetooth may not handle four connections. Try the built-in Bluetooth or a newer adapter. Test the robot without the D-pad using `--keyboard`. |
| "Hub X disconnected" | The hub turned off (battery?) or went out of range. Restart its start file and the program. |

### Moving

| Problem | Fix |
|---|---|
| "Hub X1/X2 hit something and stopped, but its end sensor wasn't pressed" | Watch the carriages during auto-home. If they twitch and stop almost at once, the two X motors are fighting: change `axis_direction` in `hub_x1.py` (see [Hardware](#hardware)). If they drive to the end and stop there, the sensor isn't being read: check `hub_x2.py` runs on the hub with the sensors, the sensors are in ports D and F, and the carriage presses the sensor before it hits the frame. Use `sensors` in `plotter.py` while pressing each sensor by hand to check. |
| "drove 5000° and never reached an end sensor" | A sensor is unplugged or the carriage misses it. Check with `sensors` while pressing it by hand. |
| A carriage moves the wrong way | Change `axis_direction` in that hub's start file (`1` or `-1`) and run it again. |
| The two X carriages drift apart | Auto-home lines them up again. If it keeps happening, lower the speeds, and check the drive wheels for slipping. |
| The force reading never gets near 100% at a firm press | Set `FORCE_FULL_SCALE` in `plotbot.py` to the reading you see, then copy `plotbot.py` onto the hubs again. |

### Claw

| Problem | Fix |
|---|---|
| The claw closes when it should open, or opens wider instead of closing | Flip the sign of `CLAW_CLOSE` in `clawmachine.py`. |
| The claw doesn't open fully at the start or at the drop | The claw isn't mounted open at the motor's absolute 0. Remount it (see [Play](#play)). |
| The claw goes up instead of down | Use `LIFT_DOWN = -360`. |
| The wrong motor moves when grabbing | The actuator isn't on port D. Set `LIFT_PORT` in `hub_y_claw.py` and run it again. |
| Every D-pad press moves at full speed | The D-pad hub is running an old `hub_dpad.py`. Run the current one on it again. |
| Button A moves the claw right | Change `Y_LEFT` to `1` in `clawmachine.py`. |
