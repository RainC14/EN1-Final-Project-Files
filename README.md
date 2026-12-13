# LEGO XY Plotter (auto-calibration version)

A pen plotter built from LEGO SPIKE Prime that draws pictures made by kids. A kid draws on a web page, the drawing is saved as a CSV, and a Python program on the laptop sends it to three SPIKE hubs over Bluetooth.

This version measures the robot by itself: `autocal` drives each axis from end sensor to end sensor, records the total travel, and sets the drawing area as a percentage of it.

*README written with help from Claude.*

## How it works

```
drawing-pad.html  ──CSV──►  plotter.py (laptop)  ──Bluetooth──►  3 SPIKE hubs
```

- **`drawing-pad.html`**: drawing page. **Save my picture** downloads the drawing as a CSV.
- **`plotter.py`**: reads the CSV, converts each point to motor angles, and sends moves to the hubs one point at a time.
- **`plotbot.py`**: runs on each hub. It moves its motor when told to and reports back.

## Hardware

| Hub | Moves | Motor | End sensors |
|---|---|---|---|
| X1 | X cart 1 | port A | none |
| X2 | X cart 2 | port A | force sensors on D and F |
| Y | Y cart and pen | port A (cart), port B (pen) | force sensors on C and E |

An end sensor counts as pressed when its force reaches **25%** of full scale (`PRESS_THRESHOLD` in `plotbot.py`). When an X sensor is pressed, the laptop stops both X carts at the same moment. When a Y sensor is pressed, the Y hub stops on its own.

## Setup

```
python3 -m pip install mpremote bleak
```

**Load the hubs (once, and after any change to `plotbot.py`):** plug in each hub and run

```
mpremote cp spikecomm.py :spikecomm.py
mpremote cp plotbot.py :plotbot.py
```

**Start the hubs (every session):**

```
mpremote run hub_x1.py
mpremote run hub_x2.py
mpremote run hub_y.py
```

**Connect:**

```
python3 plotter.py
```

## Calibration

1. `autocal`. The robot:
   - drives X and Y to their home sensors and sets 0 just past the point where each sensor releases,
   - drives each axis to its far sensor and records the total travel,
   - sets the drawing area from the bounds (default 5% to 95% of each axis) and saves it.
2. Pen, by hand: `pen 10` until the tip touches the paper, then `set pendown`. Raise it, then `set penup`.
3. `corners` to check.

Run `autocal` again whenever the robot or the sensor positions change. Every `plot` starts with an `autohome`.

### Drawing area

The drawing area is a percentage of each axis's measured travel, counted from the home end.

| Command | Effect |
|---|---|
| `bounds` | show the current area |
| `bounds x 10 90` | X uses 10% to 90% of its travel |
| `bounds y 0 100` | Y uses its full travel |

Changing the bounds takes effect immediately, without re-measuring. The defaults are `X_BOUNDS_PERCENT` and `Y_BOUNDS_PERCENT` at the top of `plotter.py`.

For drawings that aren't stretched, set the drawing pad's paper width and height to the same proportions as the drawing area on the real paper.

## Drawing

Open `drawing-pad.html`, draw, and click **Save my picture**. Then:

```
plot robot-drawing-2026-12-06.csv
```

**Ctrl+C** stops all motors and lifts the pen.

## Commands

| Command | What it does |
|---|---|
| `autocal` | auto-home, measure both axes, set the drawing area |
| `autohome` | find 0 with the home sensors |
| `bounds`, `bounds x 5 95` | show or set the drawing area |
| `sensors` | pressed or not, and the force reading in % |
| `x 100`, `y -50` | move by motor degrees |
| `x1 20`, `x2 20` | move one X cart alone |
| `pen up`, `pen down` | lift or lower the pen |
| `where` | positions |
| `set left/right/top/bottom/penup/pendown` | set a calibration point by hand |
| `cal`, `cal reset` | show or clear the calibration |
| `corners` | visit the four corners |
| `plot file.csv` | draw a CSV |
| `quit` | disconnect |

To try it without the robot: `python3 plotter.py --sim`.

## CSV format

One row per point: `x,y,pen`. `x` and `y` run from 0 to 1 (0,0 is the top-left of the drawing area). `pen` is 1 to draw while moving to that point and 0 to move there with the pen up.

## Claw machine mode

The same robot runs as a claw machine: a claw replaces the pen on the Y cart, and a 4th hub with five force sensors is the D-pad. Drawing mode (`plotter.py`) is unchanged.

| Hub | Port | What's on it |
|---|---|---|
| Y (`hub_y_claw.py`) | A | Y cart motor |
| | B | claw motor |
| | D | linear actuator motor (raises and lowers the claw). Change `LIFT_PORT` in `hub_y_claw.py` if it's on another port |
| | C, E | Y end sensors, as before |
| D-pad (`hub_dpad.py`) | A | move Y left |
| | B | move Y right |
| | C | move X toward 0 |
| | D | move X away from 0 |
| | E | grab, then drop |

**Load the hubs (once, and after any change to `plotbot.py`):** the X1, X2 and Y hubs need `spikecomm.py` and `plotbot.py` as above. The D-pad hub only needs `spikecomm.py`.

**Start the hubs (every session).** Raise the claw all the way first: hub Y takes that spot as the actuator's 0.

```
mpremote run hub_x1.py
mpremote run hub_x2.py
mpremote run hub_y_claw.py
mpremote run hub_dpad.py
```

**Play:**

```
python3 clawmachine.py
```

It connects to all four hubs, closes the claw, and auto-homes. Then:

- **Hold** a D-pad arrow to move and let go to stop. Holding a Y arrow and an X arrow together moves diagonally. Each axis stops by itself at 0 and at the far edge measured by `autocal` (run `autocal` in `plotter.py` once). The end sensors still stop the carts, and both X carts always stop together.
- **Press E** to grab. The actuator lowers the claw 360°, the claw opens 50° counterclockwise, then closes back to its absolute 0. If it closes on a prize, it holds it. The claw then goes back up and the robot drives home to 0,0.
- **Press E again** to open the claw and drop the prize. The claw closes again, ready for the next game.

The arrows do nothing while a grab is in progress. **Ctrl+C** or `quit` stops everything and raises the claw.

Without the D-pad hub: `python3 clawmachine.py --keyboard` uses the real robot, and you type the buttons (`d 1.5` holds D for 1.5 s, `ad 1` holds A and D, `e` presses E). To practise with no robot at all: `python3 clawmachine.py --sim`.

**Settings** are at the top of `clawmachine.py`:

| Setting | What it does |
|---|---|
| `X_JOG_SPEED`, `Y_JOG_SPEED` | how fast the arrows move the carts |
| `Y_LEFT` | if button A moves Y right, change it to `1` |
| `LIFT_DOWN` | how far the claw goes down. Use `-360` if it goes up instead |
| `CLAW_OPEN` | how far the claw opens. Negative = counterclockwise |
| `OPEN_PAUSE`, `DROP_PAUSE` | how long the claw stays open |

## Troubleshooting

- **"hit something and stopped, but no end sensor reached the press threshold":** the cart hit the frame before its sensor was pressed hard enough. Move the sensor so the cart presses it squarely, or lower `PRESS_THRESHOLD`.
- **"never reached an end sensor":** a sensor is unplugged or misses the cart. Press it by hand and check `sensors`.
- **The force reading never gets near 100% at full press:** set `FORCE_FULL_SCALE` in `plotbot.py` to the reading you see at a firm press.
- **A cart moves the wrong way:** set `axis_direction=-1` in that hub's `hub_*.py` file and restart the hub.
- **The two X carts drift apart:** `autohome` re-syncs them. If it keeps happening, lower `X_SPEED`.
