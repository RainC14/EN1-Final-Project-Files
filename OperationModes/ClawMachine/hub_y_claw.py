from hub import port
import plotbot

# Claw machine version of hub_y.py. Port A: Y cart motor. Port B: claw motor.
# LIFT_PORT: the linear actuator motor that lowers and raises the claw. Change it if yours is elsewhere.
# Start this hub with the claw raised all the way: that spot is the actuator's 0.
LIFT_PORT = port.D

plotbot.PlotBot("PlotY", port.A, axis_direction=1, pen_port=LIFT_PORT, claw_port=port.B,
                sensors=(port.C, port.E), sensor_stops_me=True).run()
