import matplotlib as mpl
mpl.use('Qt5Agg')
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure

class MyFigure(FigureCanvas):
    def __init__(self, parent=None):
        self.fig = Figure()
        super().__init__(self.fig)
        self.axes = self.fig.add_subplot(111)
        self.y_data = []
        self.lines = self.axes.plot(self.y_data)  # 得到的是一个列表，如果只有一条线，那可以取下标0

    def update_lines(self,
                     initial_y_data,
                     labels: list[str],
                     colors: list[str],
                     y_axis_label: str):
        self.lines = self.axes.plot(initial_y_data)  # 按列绘制的图
        for i in range(len(self.lines)):
            self.lines[i].set_color(colors[i])
            self.lines[i].set_label(labels[i])
        self.axes.legend(loc = "upper right")
        self.axes.set_ylabel(y_axis_label, labelpad=5)

    def update_plot(self, new_y_data):
        if len(self.lines) > 1:
            for i in range(len(self.lines)):
                self.lines[i].set_ydata(new_y_data[:,i]) # 这里也要按列取数据
        else:
            self.lines[0].set_ydata(new_y_data)
        self.axes.relim()
        self.axes.autoscale_view()
        self.draw()
