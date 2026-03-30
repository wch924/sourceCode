from PySide6.QtCore import QObject, Signal, QByteArray
import socket
import binascii
import struct
import threading
import numpy as np
import datetime

class NoitomDataFrame:
    '''Noitom传输的数据帧格式
    '''
    def __init__(self) -> None:
        self.head_token_1 = b'\xff\xdd'   # 帧头, 2字节，0xffdd
        self.version = None               # BVH广播版本，4字节
        self.datacount = None             # 数据长度，2字节
        self.withDisp = None              # 是否带位移，1字节，01带位移，00不带位移
        self.WithReference = None         # 是否带参考点，1字节
        self.avatarIndex = None           # 角色序号，4字节，仅适用于多个角色时
        self.avatar_name = None           # 角色名称，32字节
        self.frameIndex = None            # 内部参数，可忽略，4字节
        self.Rotation = None              # 内部参数，可忽略，4字节
        self.Timecode = None              # 时间码，4字节
        self.TimecodeSubframe = None      # 帧序号，4字节
        self.head_token_2 = None          # 令牌，2字节，0xffee, 后面都是BVH数据
        self.BVH_Data = None              # BVH数据，1416字节, 59(bones) * 6(Axises) * 4(bytes of float)

        self.frame_time = datetime.datetime.now()   # 帧时间，便于转换成时间戳
        self.parsed_bvh_data = None       # 解析后的BVH数据，28个关节，每个关节6个轴
        self.sensor_index = [0, 1, 2, 3, 4, 5, 6, 9, 12, 13, 14, 15, 16, 18, 22, 26, 30, 34, 36, 37, 38, 39, 41, 45, 49, 53, 57]

    def parse_data(self,data_series: bytes, save_time: bool = True):
        '''	@func: 解析数据
            @para	data_series: bytes, 从socket接收到的数据,去除head_token_1的数据, 总计1478字节
                    save_time: bool, 是否节约时间, 即不计算无关变量
            @return: None
        '''
        if not save_time:
            self.version = struct.unpack(">f", data_series[0:4])
            self.datacount = struct.unpack(">h", data_series[4:6])
            self.withDisp = struct.unpack(">B", data_series[6:7])
            self.WithReference = struct.unpack(">B", data_series[7:8])
            self.avatarIndex = struct.unpack(">I", data_series[8:12])
            self.avatar_name = data_series[12:44].decode("utf-8")
            self.frameIndex = struct.unpack(">I", data_series[44:48])
            self.Rotation = struct.unpack(">I", data_series[48:52])
            self.TimecodeSubframe = struct.unpack(">I", data_series[56:60])

        # print(self.head_token_2)

        '''关于时间戳:
           时间码格式 \xaa   \xbb    \xcc   \xdd , 四个字节从左到右依次是
               毫秒(0-30)  秒(0-236,每次进位+4)  分(0-59)  时(从0开始是0xf0,在此基础上增加)
           而且这个时间是从开始时计算的
        '''
        # print(f"h:{data_series[55]}, m:{data_series[54]}, s:{data_series[53]}, ms:{data_series[52]}")
        # self.frame_time.replace(microsecond = data_series[52])   # 字节字符串取一个元素得到的是一个整型数
        # self.frame_time.replace(second = int(data_series[53] / 4))  # 有除法会产生小数，要转换成整数
        # self.frame_time.replace(minute = data_series[54])
        # self.frame_time.replace(hour = self.frame_time.hour + data_series[55] - 240)
        # self.frame_time.replace(hour = self.frame_time.hour + data_series[55] - 0)
        # print(self.frame_time.strftime('%Y-%m-%d %H:%M:%S.%f'))

        self.head_token_2 = data_series[60:62]
        if self.head_token_2 == b'\xff\xee':
            self.parsed_bvh_data = np.array(struct.unpack('<'+'f'*59*6, data_series[62:1478]))
            self.parsed_bvh_data = self.parsed_bvh_data.reshape(59, 6)[self.sensor_index,:]  # 只取需要的数据
            self.parsed_bvh_data = np.append(self.frame_time.timestamp(), self.parsed_bvh_data.flatten())


class NoitomPN3(QObject):
    '''NoitomPN3传输数据
    '''
    data_update = Signal(np.ndarray)
    status_update = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.server_ip = "127.0.0.1"
        self.server_port = 7003
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.data_thread = threading.Thread(target=self._data_thread)
        self.form_title = [
            "TimeStamp",
            "HipsXPos", "HipsYPos", "HipsZPos", "HipsXRot", "HipsYRot", "HipsZRot",
            "RightUpLegXPos", "RightUpLegYPos", "RightUpLegZPos", "RightUpLegXRot", "RightUpLegYRot", "RightUpLegZRot",
            "RightLegXPos", "RightLegYPos", "RightLegZPos", "RightLegXRot", "RightLegYRot", "RightLegZRot",
            "RightFootXPos", "RightFootYPos", "RightFootZPos", "RightFootXRot", "RightFootYRot", "RightFootZRot",
            "LeftUpLegXPos", "LeftUpLegYPos", "LeftUpLegZPos", "LeftUpLegXRot", "LeftUpLegYRot", "LeftUpLegZRot",
            "LeftLegXPos", "LeftLegYPos", "LeftLegZPos", "LeftLegXRot", "LeftLegYRot", "LeftLegZRot",
            "LeftFootXPos", "LeftFootYPos", "LeftFootZPos", "LeftFootXRot", "LeftFootYRot", "LeftFootZRot",
            "Spine2XPos", "Spine2YPos", "Spine2ZPos", "Spine2XRot", "Spine2YRot", "Spine2ZRot",
            "HeadXPos", "HeadYPos", "HeadZPos", "HeadXRot", "HeadYRot", "HeadZRot",
            "RightShoulderXPos", "RightShoulderYPos", "RightShoulderZPos", "RightShoulderXRot", "RightShoulderYRot", "RightShoulderZRot",
            "RightArmXPos", "RightArmYPos", "RightArmZPos", "RightArmXRot", "RightArmYRot", "RightArmZRot",
            "RightForeArmXPos", "RightForeArmYPos", "RightForeArmZPos", "RightForeArmXRot", "RightForeArmYRot", "RightForeArmZRot",
            "RightHandXPos", "RightHandYPos", "RightHandZPos", "RightHandXRot", "RightHandYRot", "RightHandZRot",
            "RightThumb2XPos", "RightThumb2YPos", "RightThumb2ZPos", "RightThumb2XRot", "RightThumb2YRot", "RightThumb2ZRot",
            "RightIndex2XPos", "RightIndex2YPos", "RightIndex2ZPos", "RightIndex2XRot", "RightIndex2YRot", "RightIndex2ZRot",
            "RightMiddle2XPos", "RightMiddle2YPos", "RightMiddle2ZPos", "RightMiddle2XRot", "RightMiddle2YRot", "RightMiddle2ZRot",
            "RightRing2XPos", "RightRing2YPos", "RightRing2ZPos", "RightRing2XRot", "RightRing2YRot", "RightRing2ZRot",
            "RightPinky2XPos", "RightPinky2YPos", "RightPinky2ZPos", "RightPinky2XRot", "RightPinky2YRot", "RightPinky2ZRot",
            "LeftShoulderXPos", "LeftShoulderYPos", "LeftShoulderZPos", "LeftShoulderXRot", "LeftShoulderYRot", "LeftShoulderZRot",
            "LeftArmXPos", "LeftArmYPos", "LeftArmZPos", "LeftArmXRot", "LeftArmYRot", "LeftArmZRot",
            "LeftForeArmXPos", "LeftForeArmYPos", "LeftForeArmZPos", "LeftForeArmXRot", "LeftForeArmYRot", "LeftForeArmZRot",
            "LeftHandXPos", "LeftHandYPos", "LeftHandZPos", "LeftHandXRot", "LeftHandYRot", "LeftHandZRot",
            "LeftThumb2XPos", "LeftThumb2YPos", "LeftThumb2ZPos", "LeftThumb2XRot", "LeftThumb2YRot", "LeftThumb2ZRot",
            "LeftIndex2XPos", "LeftIndex2YPos", "LeftIndex2ZPos", "LeftIndex2XRot", "LeftIndex2YRot", "LeftIndex2ZRot",
            "LeftMiddle2XPos", "LeftMiddle2YPos", "LeftMiddle2ZPos", "LeftMiddle2XRot", "LeftMiddle2YRot", "LeftMiddle2ZRot",
            "LeftRing2XPos", "LeftRing2YPos", "LeftRing2ZPos", "LeftRing2XRot", "LeftRing2YRot", "LeftRing2ZRot",
            "LeftPinky2XPos", "LeftPinky2YPos", "LeftPinky2ZPos", "LeftPinky2XRot", "LeftPinky2YRot", "LeftPinky2ZRot"
        ]

    def connect_to_server(self):
        '''	@func: 连接到服务器
            @para	None
            @return: None
        '''
        try:
            self.sock.connect((self.server_ip, self.server_port))
        except Exception as e:
            self.status_update.emit(f"Noitom connection error, Error is {e}")
            return False
        self.status_update.emit(f"Connected to {self.server_ip}:{self.server_port}")
        return True

    def start_receive(self):
        '''	@func: 开始接收数据
            @para	None
            @return: None
        '''
        self.data_thread.start()

    def stop_receive(self):
        '''	@func: 停止接收数据
            @para	None
            @return: None
        '''
        self.data_thread.join()

    def _data_thread(self):
        '''	@func: 数据接收线程
            @para	None
            @return: None
        '''
        while True:
            head_token = self.sock.recv(2)
            if head_token != b'\xff\xdd':
                continue
            buff = self.sock.recv(1478)
            # print(buff)
            self.data_frame = NoitomDataFrame()
            self.data_frame.parse_data(buff)
            self.data_update.emit(self.data_frame.parsed_bvh_data)


if __name__ == "__main__":
    test = NoitomPN3()
    test.connect_to_server()
    test.start_receive()
