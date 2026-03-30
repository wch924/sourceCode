from PySide6.QtCore import QObject, Signal, QByteArray
from PySide6.QtBluetooth import (
    QBluetoothDeviceDiscoveryAgent,
    QLowEnergyController,
    QLowEnergyService,
    QLowEnergyCharacteristic,
    QBluetoothUuid,
    QBluetoothDeviceInfo,
    QLowEnergyDescriptor,
)
from typing import Union
from math import ceil
import numpy as np
import platform
import math
import time


class PolarScanner(QObject):
    ''' 蓝牙扫描
    '''
    sensor_update = Signal(object)
    status_update = Signal(str)

    def __init__(self):
        super().__init__()
        self.scanner = QBluetoothDeviceDiscoveryAgent()
        self.scanner.finished.connect(self._handle_scan_result)
        self.scanner.errorOccurred.connect(self._handle_scan_error)
        self.scanner.deviceDiscovered.connect(self._handle_device_discovered)
        self.deviceFound = False
        self.OneDevice = True  # 是否只有一个设备

    def scan(self):
        if self.scanner.isActive():
            self.status_update.emit("Already searching for sensors.")
            return
        self.status_update.emit("Searching for sensors (this might take a while).")
        self.scanner.start()

    def _handle_device_discovered(self, device_info: QBluetoothDeviceInfo):
        '''	@func: 扫描到一个设备执行的回调函数
            @para	device_info: 设备信息
            @return: None
        '''
        # print(device_info.name())
        if self.OneDevice:
            if "Polar" in str(device_info.name()) and device_info.rssi() <= 0:
                # about rssi: https://www.mokoblue.com/measures-of-bluetooth-rssi/
                self.status_update.emit(f"Found sensor: {device_info.name()}")
                self.sensor_update.emit([device_info])
                self.deviceFound = True
                self.scanner.stop()
        else:
            pass

    def _handle_scan_result(self):
        '''	@func: 扫描结束后执行的回调函数
            @para	None
            @return: None
        '''
        if self.OneDevice:
            if not self.deviceFound:
                self.status_update.emit("Couldn't find sensor.")
        else:
            polar_sensors: list[QBluetoothDeviceInfo] = [
                d
                for d in self.scanner.discoveredDevices()
                if "Polar" in str(d.name()) and d.rssi() <= 0
            ]
            if not polar_sensors:
                self.status_update.emit("Couldn't find sensors.")
                return
            self.sensor_update.emit(polar_sensors)
            self.status_update.emit(f"Found {len(polar_sensors)} sensor(s).")

    def _handle_scan_error(self, error):
        '''	@func: 扫描过程中出现错误时执行的回调函数
            @para	error: 错误信息
            @return: None
        '''
        print("Scanning ERROR is {}".format(error))


def _get_sensor_address(sensor: QBluetoothDeviceInfo):
    '''返回设备的MAC地址 (Windows,Linux) 或者UUID (MacOS)
       sensor: 设备信息
    '''
    system = platform.system()
    sensor_remote_address = ""
    if system in ["Linux", "Windows"]:
        sensor_remote_address = sensor.address().toString()
    elif system == "Darwin":
        sensor_remote_address = sensor.deviceUuid().toString().strip("{}")

    return sensor_remote_address


class PolarClient(QObject):
    """
    Connect to a Polar sensor that acts as a Bluetooth server / peripheral.
    On Windows, the sensor must already be paired with the machine running
    OpenHRV. Pairing isn't implemented in Qt6.

    In Qt terminology client=central, server=peripheral.
    """
    ibi_update = Signal(np.ndarray)
    status_update = Signal(str)
    ecg_update = Signal(np.ndarray)

    def __init__(self):
        super().__init__()
        self.client: Union[None, QLowEnergyController] = None
        self.hr_service: Union[None, QLowEnergyService] = None  # 提供心跳数据的服务
        self.ecg_service: Union[None, QLowEnergyService] = None  # 提供心电（ECG）数据的服务

        self.hr_notification: Union[None, QLowEnergyDescriptor] = None  # 特征描述符，带有Notify属性的特征都有一个notification描述符
        self.ecg_notification: Union[None, QLowEnergyDescriptor] = None

        self.ENABLE_NOTIFICATION: QByteArray = QByteArray.fromHex(b"0100")
        self.DISABLE_NOTIFICATION: QByteArray = QByteArray.fromHex(b"0000")

        self.HR_SERVICE: QBluetoothUuid.ServiceClassUuid = (
            QBluetoothUuid.ServiceClassUuid.HeartRate
        )
        self.HR_SERVICE_UUID = "0000180d-0000-1000-8000-00805f9b34fb"
        self.HR_CHARACTERISTIC_UUID = "00002a37-0000-1000-8000-00805f9b34fb"
        self.HR_CHARACTERISTIC: QBluetoothUuid.CharacteristicType = (
            QBluetoothUuid.CharacteristicType.HeartRateMeasurement
        )

        ## Polar Measurement Data (PMD) Service
        self.PMD_SERVICE_UUID = "fb005c80-02e7-f387-1cad-8acd2d8df0c8"
        self.PMD_CHAR1_UUID = "fb005c81-02e7-f387-1cad-8acd2d8df0c8"  # read, write, indicate – Request stream settings?
        self.PMD_CHAR2_UUID = "fb005c82-02e7-f387-1cad-8acd2d8df0c8"  # notify – Start the notify stream?
        self.ECG_WRITE = bytearray([0x02, 0x00, 0x00, 0x01, 0x82, 0x00, 0x01, 0x01, 0x0E, 0x00])
        self.ACC_WRITE = bytearray([0x02, 0x02, 0x00, 0x01, 0xC8, 0x00, 0x01, 0x01, 0x10, 0x00, 0x02, 0x01, 0x08, 0x00])
        self.ECG_SAMPLING_FREQ = 130  # ECG数据采样频率
        self.first_ecg_record = True

    def connect_client(self, sensor: QBluetoothDeviceInfo):
        '''	@func: 连接设备(Device), 类似于client连接server(central连接peripheral)
            @para	sensor: 设备信息,用于创建连接该设备的客户端(与client对应的central)
            @return: None
        '''
        if self.client is not None:
            msg = (
                f"Currently connected to sensor at {_get_sensor_address(sensor)}."
                " Please disconnect before (re-)connecting to (another) sensor."
            )
            self.status_update.emit(msg)
            return
        self.status_update.emit(
            f"Connecting to sensor at {_get_sensor_address(sensor)} (this might take a while)."
        )
        self.client = QLowEnergyController.createCentral(sensor)  # 相当于创建一个服务端对应的客户端
        # 因此需要首先扫描获得一个设备，即服务端
        self.client.connected.connect(self._discover_services)  # 设备连接完成之后开始查找服务
        print("1")
        self.client.discoveryFinished.connect(self._connect_services)  # 查找服务完毕开始连接获取数据的服务
        print("2")
        self.client.errorOccurred.connect(self._catch_error)  # 出错回调函数
        self.client.disconnected.connect(self._reset_connection)  # 设备断连回调函数
        self.client.connectToDevice()  # 连接设备

    def disconnect_client(self, sensor: QBluetoothDeviceInfo):
        '''	@func: 断开设备连接, 完成一些收尾工作
            @para	None
            @return: None
        '''
        ## 先关闭订阅的特征数据（有两个）
        if self.hr_notification is not None and self.hr_service is not None:
            if not self.hr_notification.isValid():
                return
            print("Unsubscribing from HR service.")
            self.hr_service.writeDescriptor(
                self.hr_notification, self.DISABLE_NOTIFICATION
            )
        if self.ecg_notification is not None and self.ecg_service is not None:
            if not self.ecg_notification.isValid():
                return
            print("Unsubscribing from ECG service.")
            self.ecg_service.writeDescriptor(
                self.ecg_notification, self.DISABLE_NOTIFICATION
            )
        ## 再断开设备连接
        if self.client is not None:
            self.status_update.emit(
                f"Disconnecting from sensor at {_get_sensor_address(sensor)}."
            )
            self.client.disconnectFromDevice()

    def _discover_services(self):
        '''	@func: 连接设备之后查找所有服务。这里有点奇怪, 没有任何返回值和写入操作, 但测试发现不能没有这个函数
            @para	None
            @return: None
        '''
        if self.client is not None:
            self.client.discoverServices()
            self.status_update.emit("Device connected. Discovering services...")

    def _connect_services(self):
        '''	@func: 连接数据服务,主要是ECG数据服务和HR数据服务
            @para	None
            @return: None
        '''
        if self.client is None:
            return
        print(self.client.services())
        # 遍历所有服务，找到需要的HR服务和ECG服务
        for service in self.client.services():
            try:
                service_str = service.toString().strip("{}")
                if service_str == self.PMD_SERVICE_UUID:
                    self.ecg_service = self.client.createServiceObject(service)
                if service == self.HR_SERVICE:
                    self.hr_service = self.client.createServiceObject(service)
            except Exception as e:
                print(f"Error creating service object: {e}")

        # 排错：没有找到对应的服务
        if not self.hr_service:
            print(f"Couldn't establish connection to HR service on .")
            return
        if not self.ecg_service:
            print(f"Couldn't establish connection to ECG service on .")
            return

        # 服务相关的信号关联
        '''服务具有特征,所谓特征,即这个服务提供的内容直接相关的东西,比如这里的特征就是心率数据和ECG数据
           另外这些信号: 状态改变是因为服务有多个状态,比如未连接,已连接
        '''
        self.hr_service.stateChanged.connect(self._start_hr_notification)
        self.hr_service.characteristicChanged.connect(self._hr_data_handler)
        self.hr_service.discoverDetails()  # 用于发现该服务所有的特征和描述符

        self.ecg_service.stateChanged.connect(self._start_ecg_notification)
        self.ecg_service.characteristicChanged.connect(self._ecg_data_handler)
        self.ecg_service.discoverDetails()

    def _start_hr_notification(self, state: QLowEnergyService.ServiceState):
        '''	@func: 开启hr服务的订阅,前提是服务已连接,操作方式就是在该特征的描述符中写入使能字节
            @para	state: 服务所处的状态, 可选项注意和pyside6中进行区分
            @return: None
        '''
        # print("HR Service state is", state)
        if state != QLowEnergyService.ServiceState.ServiceDiscovered:  # 仍然在查找服务
            # print("Service is still discovering...")
            return
        self.status_update.emit("HR Service discovered.")
        hr_char: QLowEnergyCharacteristic = self.hr_service.characteristic(  # 这个特征是心率服务下提供心率数据的特征
            self.HR_CHARACTERISTIC
        )
        if not hr_char.isValid():
            print(f"Couldn't find HR characterictic on .")
        self.hr_notification = hr_char.descriptor(  # 一般带有通知属性的特征都可以通过写入描述符来订阅通知
            QBluetoothUuid.DescriptorType.ClientCharacteristicConfiguration
        )
        if not self.hr_notification.isValid():
            print("HR characteristic is invalid.")
        self.hr_service.writeDescriptor(self.hr_notification, self.ENABLE_NOTIFICATION)
        self.hr_service.descriptorWritten.connect(self._service_notification_written)

    def _service_notification_written(self, descriptor: QLowEnergyDescriptor, error):
        '''	@func: 服务的特征写入描述符后的回调函数
            @para	descriptor: 描述符
            @para	error: 错误信息
            @return: None
        '''
        if descriptor == self.hr_notification:
            if error:
                self.status_update.emit(f"Error enabling HR notifications: {error}")
            else:
                self.status_update.emit("HR notifications enabled.")
        if descriptor == self.ecg_notification:
            if error:
                self.status_update.emit(f"Error enabling ECG notifications: {error}")
            else:
                self.status_update.emit("ECG notifications enabled.")

    def _start_ecg_notification(self, state: QLowEnergyService.ServiceState):
        '''	@func: 开启ecg服务的特征订阅, 操作和上面开启hr服务的特征订阅一致
            @para	state: 服务的状态
            @return: None
        '''
        # print("ECG Service state is", state)
        if state != QLowEnergyService.ServiceState.ServiceDiscovered:  # 仍然在查找服务
            # print("Service is still discovering...")
            return
        self.status_update.emit("ECG Service discovered.")
        ecg_char1 = self.ecg_service.characteristics()[0]  # 特征1相当于一个选择开关，有write属性，写入不同的字节会导致特征2输出不同的数据（ACC，ECG）
        # print(ecg_char1.properties()) # 查看特征1有哪些属性
        ecg_char2 = self.ecg_service.characteristics()[1]  # 特征2相当于真正的数据来源，可以是ACC，也可以是ECG，取决于特征1写入的字节
        # print(ecg_char2.properties()) # 查看特征2有哪些属性

        self.ecg_service.writeCharacteristic(ecg_char1, self.ECG_WRITE)  # 特征1写入ECG相关的字节，特征2输出ECG数据
        # self.ecg_service.writeCharacteristic(ecg_char1, self.ACC_WRITE)  # 特征1写入ACC相关的字节，特征2输出ACC数据

        time.sleep(1)  # 等待0.5s，确保特征1写入成功

        self.ecg_notification = ecg_char2.descriptor(
            QBluetoothUuid.DescriptorType.ClientCharacteristicConfiguration
        )
        if not self.ecg_notification.isValid():
            print("ECG characteristic is invalid.")
        self.ecg_service.writeDescriptor(self.ecg_notification, self.ENABLE_NOTIFICATION)
        self.ecg_service.descriptorWritten.connect(self._service_notification_written)

    def _reset_connection(self):
        '''	@func: 重置连接, 主要用于出现错误时收尾
            @para	None
            @return: None
        '''
        print(f"Discarding sensor at .")
        self._remove_service()
        self._remove_client()

    def _remove_service(self):
        '''	@func: 移除所有服务
            @para	None
            @return: None
        '''
        if self.hr_service is None:
            return
        try:
            self.hr_service.deleteLater()
        except Exception as e:
            print(f"Couldn't remove HR service: {e}")
        finally:
            self.hr_service = None
            self.hr_notification = None

        if self.ecg_service is None:
            return
        try:
            self.ecg_service.deleteLater()
        except Exception as e:
            print(f"Couldn't remove ECG service: {e}")
        finally:
            self.ecg_service = None
            self.ecg_notification = None

    def _remove_client(self):
        '''	@func: 移除客户端,相当于断开和设备的连接
            @para	None
            @return: None
        '''
        if self.client is None:
            return
        try:
            self.client.disconnected.disconnect()
            self.client.deleteLater()
        except Exception as e:
            print(f"Couldn't remove client: {e}")
        finally:
            self.client = None

    def _catch_error(self, error):
        '''	@func: 客户端连接出现错误时的回调函数
            @para	error: 出现的错误类型
            @return: None
        '''
        self.status_update.emit(f"An error occurred: {error}. Disconnecting sensor.")
        self._reset_connection()

    def _hr_data_handler(self, _, data: QByteArray):  # _ is unused but mandatory argument
        """
        `data` is formatted according to the
        "GATT Characteristic and Object Type 0x2A37 Heart Rate Measurement"
        which is one of the three characteristics included in the
        "GATT Service 0x180D Heart Rate".

        `data` can include the following bytes:
        - flags
            Always present.
            - bit 0: HR format (uint8 vs. uint16)
            - bit 1, 2: sensor contact status
            - bit 3: energy expenditure status
            - bit 4: RR interval status
        - HR
            Encoded by one or two bytes depending on flags/bit0. One byte is
            always present (uint8). Two bytes (uint16) are necessary to
            represent HR > 255.
        - energy expenditure
            Encoded by 2 bytes. Only present if flags/bit3.
        - inter-beat-intervals (IBIs)
            One IBI is encoded by 2 consecutive bytes. Up to 18 bytes depending
            on presence of uint16 HR format and energy expenditure.
        """
        time_stamp = time.time()  # 当前时间戳
        datalist = np.zeros((5, 1))  # 从左至右依次是 timestamp, hr, rr1, rr2, rr3 (实测发现最多两个数据一起出现)
        index = 0
        datalist[index] = time_stamp
        index += 1

        heart_rate_measurement_bytes: bytes = data.data()

        byte0: int = heart_rate_measurement_bytes[0]
        uint8_format: bool = (byte0 & 1) == 0
        energy_expenditure: bool = ((byte0 >> 3) & 1) == 1
        rr_interval: bool = ((byte0 >> 4) & 1) == 1  # RRI和IBI好像是同一个概念

        if not rr_interval:
            return

        first_rr_byte: int = 2
        if uint8_format:
            hr = data[1]
            hr_data = int.from_bytes(hr, byteorder='big', signed=False)
            # print("8 bit hr is {}".format(hr_data))
            pass
        else:
            hr = (data[2] << 8) | data[1]  # uint16
            hr_data = int.from_bytes(hr, byteorder='big', signed=False)
            print("16 bit hr is {}".format(hr_data))
            first_rr_byte += 1
        datalist[index] = hr_data
        index += 1

        if energy_expenditure:
            # ee = (data[first_rr_byte + 1] << 8) | data[first_rr_byte]
            first_rr_byte += 2

        for i in range(first_rr_byte, len(heart_rate_measurement_bytes), 2):
            ibi: int = (
                               heart_rate_measurement_bytes[i + 1] << 8
                       ) | heart_rate_measurement_bytes[i]
            # Polar H7, H9, and H10 record IBIs in 1/1024 seconds format.
            # Convert 1/1024 sec format to milliseconds.
            # TODO: move conversion to model and only convert if sensor doesn't
            # transmit data in milliseconds.
            ibi = ceil(ibi / 1024 * 1000)  # 向上取整
            # print("ibi is {}".format(ibi))
            datalist[index] = ibi
            index += 1

        self.ibi_update.emit(datalist)

    @staticmethod
    def convert_array_to_signed_int(data, offset, length):
        return int.from_bytes(
            bytearray(data[offset: offset + length]), byteorder="little", signed=True,
        )

    @staticmethod
    def convert_to_unsigned_long(data, offset, length):
        return int.from_bytes(
            bytearray(data[offset: offset + length]), byteorder="little", signed=False,
        )

    def _ecg_data_handler(self, sender, data):
        '''	@func: ECG数据处理函数, 参数格式必须和这个保持一致
                   数据格式参考下方注释
            @para	None
            @return: None
        '''
        # [00 EA 1C AC CC 99 43 52 08 00 68 00 00 58 00 00 46 00 00 3D 00 00 32 00 00 26 00 00 16 00 00 04 00 00 ...]
        # 00 = ECG;
        # EA 1C AC CC 99 43 52 08 = last sample timestamp in nanoseconds;
        # 00 = ECG frameType;
        # sample0 = [68 00 00] microVolts(104) ;
        # sample1, sample2, ....

        # print("Got ecg data")
        # print(data)
        if data[0] == b'\x00':
            timestamp = self.convert_to_unsigned_long(data, 1, 8) / 1.0e9  # 将时间戳转换成s为单位
            step = 3  # 3个字节为一个数据点
            time_step = 1.0 / self.ECG_SAMPLING_FREQ
            samples = data[10:]
            n_samples = math.floor(len(samples) / step)
            offset = 0
            recordDuration = (n_samples - 1) * time_step  # 采集这些数据所消耗的时间

            if self.first_ecg_record:
                stream_start_t_epoch_s = time.time_ns() / 1.0e9 - recordDuration
                stream_start_t_polar_s = timestamp - recordDuration
                self.polar_to_epoch_s = stream_start_t_epoch_s - stream_start_t_polar_s
                self.first_ecg_record = False

            sample_timestamp = timestamp - recordDuration + self.polar_to_epoch_s  # timestamp of the first sample in the record in epoch seconds
            # print(sample_timestamp)
            ecg_data = np.zeros((n_samples, 2))  # n行2列数据
            index = 0
            while offset < len(samples):
                ecg = self.convert_array_to_signed_int(samples, offset, step)
                offset += step
                ecg_data[index] = np.array([sample_timestamp, ecg])
                index += 1
                sample_timestamp += time_step

            # print(ecg_data)
            self.ecg_update.emit(ecg_data)


if __name__ == "__main__":
    import sys
    import os

    ''' 测试程序, 有两个版本, 分别是基于QCoreApplication(PySide独有)和一般的QApplication结构
        程序运行通过变量method来选择
    '''
    method = 0

    from PySide6.QtWidgets import QApplication, QWidget


    class Test1(QWidget):
        def __init__(self):
            super().__init__()
            self.scanner = PolarScanner()
            self.scanner.sensor_update.connect(self.update_sensor)  # 扫描完成
            self.scanner.status_update.connect(self.show_status)
            self.client = PolarClient()
            self.scanner.scan()

        def update_sensor(self, sensors):
            print(sensors)
            self.client.connect_client(sensors[0])

        def show_status(self, status):
            print(status)


    from PySide6.QtCore import QCoreApplication


    class Test2(QCoreApplication):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.scanner = PolarScanner()
            self.scanner.sensor_update.connect(self.update_sensor)
            self.scanner.status_update.connect(self.show_status)
            self.client = PolarClient()
            self.scanner.scan()
            os._exit(self.exec())

        def update_sensor(self, sensors):
            print(sensors)
            self.client.connect_client(sensors[0])

        def show_status(self, status):
            print(status)


    if method == 1:
        app = QApplication([])
        window = Test1()
        window.show()
        os._exit(app.exec())
    else:
        app = Test2(sys.argv)
