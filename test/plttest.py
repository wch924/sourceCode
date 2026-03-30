import matplotlib.pyplot as plt
import numpy as np

a = plt.figure()
axes = a.add_subplot(111)
data = np.array([[1,2], [3,4], [5,6]])
print(data)
data2 = [1, 2, 3, 4, 5]
lines = axes.plot(data)
axes.legend(['a'], loc = "upper right")
print(lines)
plt.show()
