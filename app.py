from PySide6.QtWidgets import QApplication, QMainWindow, QFileDialog, QMessageBox
from PySide6.QtGui import QIcon
from PySide6.QtCore import QSize,Signal
from PySide6.QtBluetooth import QBluetoothDeviceInfo
from window_ui import Ui_MainWindow
from Noitom import NoitomPN3
from PolarH10 import PolarScanner, PolarClient
from datetime import datetime
from typing import List
import numpy as np
import time
import os


class AppClient(QMainWindow):

    noitom_plot_sig = Signal()
    polar_plot_sig = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.ui = Ui_MainWindow()
        self.ui.setupUi(self)
        self.noitom_client = NoitomPN3()
        self.polar_scanner = PolarScanner()
        self.polar_client = PolarClient()
        self.polar_devices = []         # 设备列表

        self.noitom_client.data_update.connect(self.update_noitom_data)
        self.noitom_client.status_update.connect(self.show_status)
        self.polar_scanner.sensor_update.connect(self.update_polar_sensors)
        self.polar_scanner.status_update.connect(self.show_status)
        self.polar_client.status_update.connect(self.show_status)
        self.polar_client.ecg_update.connect(self.update_polar_ecg_data)
        self.polar_client.ibi_update.connect(self.update_polar_ibi_data)

        self.ui.noitom_connect_start.clicked.connect(self.noitom_connect_start)
        self.ui.polar_scan.clicked.connect(self.scan_polar_devices)
        self.ui.polar_connect.clicked.connect(self.connect_polar_device)
        self.ui.polar_disconnect.clicked.connect(self.polar_client.disconnect_client)
        self.ui.record.clicked.connect(self.recording_control)
        self.is_recording = False
        self.stopped_icon = QIcon()
        self.stopped_icon.addFile(u":/rec_stopped/images/record_stopped.png", QSize(), QIcon.Normal, QIcon.Off)
        self.started_icon = QIcon()
        self.started_icon.addFile(u":/rec_started/images/record_started.png", QSize(), QIcon.Normal, QIcon.Off)

        self.record_file_dir = None  # 先各自保存到一个文件夹下
        self.ui.select_file.clicked.connect(self.select_file_dir)
        self.ui.file_path.textChanged.connect(self.get_file_path)

        # 文件读写句柄
        self.hr_file = None
        self.ecg_file = None
        self.noitom_file = None

        # 数据存储
        self.noitom_data_buf = np.zeros([1000, 27*6])  # 1000代表数据点数，27*6代表27个关节，每个关节6个轴
        self.polar_ecg_buf = np.zeros([1000, 1])  # 1000代表数据点数，1代表ECG信号
        self.polar_ibi_buf = np.zeros([20, 1])  # 1000代表数据点数，1代表IBI信号

        self.noitom_plot_sig.connect(self.noitom_fresh_plot)
        self.polar_plot_sig.connect(self.polar_fresh_plot)

        self.ui.SensorDataTab.currentChanged.connect(self.get_current_tab)
        self.currentIndex = 0
        self.count = 0
        self.noitom_pos_data_buf = lambda: self.noitom_data_buf[:, self.currentIndex*6:self.currentIndex*6+3]
        self.noitom_rot_data_buf = lambda: self.noitom_data_buf[:, self.currentIndex*6+3:self.currentIndex*6+6]

        # 图形设置
        self.ui.IBI_plot.fig.subplots_adjust(left=0.12, right=0.98, top=0.95, bottom=0.1)
        self.ui.ECG_plot.fig.subplots_adjust(left=0.12, right=0.98, top=0.95, bottom=0.1)
        self.ui.pos_plot.fig.subplots_adjust(left=0.12, right=0.98, top=0.95, bottom=0.1)
        self.ui.rot_plot.fig.subplots_adjust(left=0.12, right=0.98, top=0.95, bottom=0.1)

        self.ui.IBI_plot.update_lines(self.polar_ibi_buf, ['HR'], ["red"], "HeartRate(bpm)")
        self.ui.ECG_plot.update_lines(self.polar_ecg_buf, ['ECG'], ["blue"], "ECG(mV)")
        self.ui.pos_plot.update_lines(self.noitom_pos_data_buf(), ["X", "Y", "Z"], ["red", "green", "blue"], "Position(m)")
        self.ui.rot_plot.update_lines(self.noitom_rot_data_buf(), ["X", "Y", "Z"], ["red", "green", "blue"], "Rotation(°)")

    def scan_polar_devices(self):
        '''	@func: 扫描Polar设备
            @para	None
            @return: None
        '''
        # 扫描之前先清空现有列表
        self.ui.device_list.clear()
        self.polar_scanner.scan()

    def update_polar_sensors(self, polar_sensors: List[QBluetoothDeviceInfo]):
        '''	@func: 更新设备列表,点击scan时自动更新
            @para
            @return:
        '''
        print("hello")
        self.polar_devices = polar_sensors
        # 还要显示在界面上
        self.ui.device_list.addItems([d.name()+', '+d.address().toString() for d in self.polar_devices])
        if len(self.polar_devices) == 1:  # 只有一个设备，直接连接
            self.connect_polar_device()

    def connect_polar_device(self):
        '''	@func: 连接Polar设备
            @para	None
            @return: None
        '''
        if self.ui.device_list.count() == 0:  # 没有找到设备
            self.show_status("No device selected.", print_to_terminal=True)
            return
        self.show_status(f"Connecting to {self.polar_devices[0].name()}")
        self.polar_client.connect_client(self.polar_devices[self.ui.device_list.currentIndex()])

    def noitom_connect_start(self):
        '''	@func: 连接Noitom设备
            @para	None
            @return: None
        '''
        self.show_status("Connecting to Noitom device...")
        if self.noitom_client.connect_to_server():
            self.noitom_client.start_receive()
            self.show_status("Connected to Noitom device.")
            self.ui.noitom_connect_start.setText("Connected✅")

    def update_noitom_data(self, data:np.ndarray):
        '''	@func: 处理Noitom设备发来的数据
            @para	data: numpy格式的数据
            @return: None
        '''
        # 首先是将数据显示在图像上
        self.noitom_data_buf = np.roll(self.noitom_data_buf, -1, axis=0)  # 先向前滚动一个数值
        self.noitom_data_buf[-1] = data.flatten()[1:]  # 再将最新的数据放到最后一个位置
        self.count = self.count + 1
        if self.count % 10 == 0: self.noitom_plot_sig.emit()  # 需要降低频率，否则界面会卡住
        # 其次如果在录制数据，将数据写入到文件中
        if self.is_recording:
            self.noitom_file.write(",".join(data.flatten().astype(str)) + "\n")

    def update_polar_ecg_data(self, data: np.ndarray):
        '''	@func: 更新Polar ECG数据
            @para	data: numpy格式的数据
            @return: None
        '''
        # 首先是将数据显示在图像上
        for item in data:
            self.polar_ecg_buf = np.roll(self.polar_ecg_buf, -1, axis=0)  # 先向前滚动一个数值
            self.polar_ecg_buf[-1] = item[1]  # 再将最新的数据放到最后一个位置
        self.polar_plot_sig.emit()
        # 其次如果在录制数据，将数据写入到文件中
        if self.is_recording:
            for item in data:
                self.ecg_file.write(",".join(item.flatten().astype(str)) + "\n")

    def update_polar_ibi_data(self, data: np.ndarray):
        '''	@func: 更新Polar IBI(RRI)数据, 散点形式
            @para	data: numpy格式的数据
            @return: None
        '''
        # 首先是将数据显示在图像上
        self.polar_ibi_buf = np.roll(self.polar_ibi_buf, -1, axis=0)  # 先向前滚动一个数值
        self.polar_ibi_buf[-1] = data[1]  # 再将最新的数据放到最后一个位置
        self.polar_plot_sig.emit()
        # 其次如果在录制数据，将数据写入到文件中
        if self.is_recording:
            self.hr_file.write(",".join(data.flatten().astype(str)) + "\n")

    def show_status(self, status: str, print_to_terminal=False):
        '''	@func: 显示状态信息
            @para	status: 状态信息
            @return: None
        '''
        self.ui.statusbar.showMessage(status, 0)
        if print_to_terminal:
            print(status)

    def recording_control(self):
        '''	@func: 传感器记录数据控制函数
            @para	None
            @return: None
        '''
        if self.is_recording:  # 停止记录数据
            self.ui.record.setIcon(self.stopped_icon)
            self.is_recording = False
            self.ui.record.setToolTip("Start recording")
            # 关闭文件句柄
            if self.hr_file:
                self.hr_file.close()
            if self.ecg_file:
                self.ecg_file.close()
            if self.noitom_file:
                self.noitom_file.close()

        else:  # 开始记录数据
            # 先排除掉一些不能错误情况
            if self.ui.file_path.text() == "":
                QMessageBox(QMessageBox.Warning, "Warning", "Please select or input a file path.").exec()
                return
            hr_file_path = os.path.join(self.record_file_dir,
                                        f"hr_data_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.csv")
            ecg_file_path = os.path.join(self.record_file_dir,
                                        f"ecg_data_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.csv")
            noitom_file_path = os.path.join(self.record_file_dir,
                                        f"noitom_data_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.csv")
            self.hr_file = open(hr_file_path, "a+")
            self.hr_file.write("TimeStamp,HeartRate,RRI_1,RRI_2,RRI_3\n")
            self.noitom_file = open(noitom_file_path, "a+")
            self.noitom_file.write(",".join(self.noitom_client.form_title) + "\n")
            self.ecg_file = open(ecg_file_path, "a+")
            self.ecg_file.write("TimeStamp,ECG\n")

            self.ui.record.setIcon(self.started_icon)
            self.is_recording = True
            self.ui.record.setToolTip("End recording")

    def select_file_dir(self):
        '''	@func: 选择保存数据的文件夹
            @para	None
            @return: None
        '''
        self.record_file_dir = QFileDialog.getExistingDirectory(self, "Select Directory")
        if self.record_file_dir:
            self.ui.file_path.setText(self.record_file_dir)

    def get_file_path(self):
        '''	@func: 考虑到可能直接复制粘贴路径, 所以特意设计成内容改变时文件夹路径也更新
            @para	None
            @return: None
        '''
        self.record_file_dir = self.ui.file_path.text()
        if not os.path.exists(self.record_file_dir):  # 检验为合法路径
            QMessageBox(QMessageBox.Warning, "Information", "File dir is valid.").exec()

    def noitom_fresh_plot(self):
        '''	@func: 更新绘图
            @para	None
            @return: None
        '''
        self.ui.pos_plot.update_plot(self.noitom_pos_data_buf())
        self.ui.rot_plot.update_plot(self.noitom_rot_data_buf())
        time.sleep(0.01)

    def polar_fresh_plot(self):
        '''	@func: 更新绘图
            @para	None
            @return: None
        '''
        self.ui.ECG_plot.update_plot(self.polar_ecg_buf)
        self.ui.IBI_plot.update_plot(self.polar_ibi_buf)
        time.sleep(0.01)

    def get_current_tab(self):
        '''	@func: 获取当前tab页
            @para	None
            @return: None
        '''
        self.currentIndex = self.ui.SensorDataTab.currentIndex()

    def close(self):
        '''	@func: 重写关闭函数,主要用于各种收尾
            @para	None
            @return: None
        '''
        self.polar_client.disconnect_client()
        self.noitom_client.stop_receive()
        super().close()


if __name__ ==  "__main__":
    app = QApplication([]) #先建立一个app
    wid = AppClient() #初始化一个对象，调用init函数，已加载设计的ui文件
    wid.show() #显示这个ui
    os._exit(app.exec()) #执行app（运行界面，响应按钮等操作）
