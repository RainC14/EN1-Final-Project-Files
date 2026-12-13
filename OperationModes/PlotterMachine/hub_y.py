from hub import port
import plotbot
plotbot.PlotBot("PlotY", port.A, axis_direction=1, pen_port=port.B, sensors=(port.C, port.E), sensor_stops_me=True).run()
