'''
def get_even_numbers_by_gen(the_list):
    for i in the_list:
        n = yield i
        print("N is {}".format(n))
        if i % 2 == 0:
            yield i

a = get_even_numbers_by_gen([1, 2, 3, 4, 5, 6, 7, 8, 9, 10])

print(next(a))
print(next(a))

b = a.throw(Exception)

print(b)
print(next(a))

import socket

sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
sock.fileno()
'''

'''
a = b'G'

print(int.from_bytes(a, byteorder='big', signed=False))
'''

import datetime

dt = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
dt_ms = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f') # 含微秒的日期时间，来源 比特量化
# print(dt)
# print(dt_ms)

import struct
a = b'\x01\xdf\x92\xbf\x6d\x2f\xc1\x42\x57\x67\xe2\x40\x5b\xfe\x27\x43\x4a\xc5\x33\xc3\xc2\xd5\x33\x43'

import numpy as np

a = np.array([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16]).reshape(8, 2)


a = ['hello']

print(a[0])
