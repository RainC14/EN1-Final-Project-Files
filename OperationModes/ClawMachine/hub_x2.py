from hub import port
import plotbot
plotbot.PlotBot("PlotX2", port.A, axis_direction=1, sensors=(port.D, port.F)).run()
