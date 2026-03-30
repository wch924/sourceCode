import matplotlib.pyplot as plt
import matplotlib.font_manager as fm

# 设置中文字体，防止乱码
plt.rcParams['font.sans-serif'] = ['SimHei'] # 用来正常显示中文标签
plt.rcParams['axes.unicode_minus'] = False  # 用来正常显示负号

# 数据准备 (基于提供的表格图片)
# 注意：表格中 'C1-调整期' 的 RPE 值为空。
# 为了保持图表折线的连贯性，这里暂时将其估算为 6.5 (介于前一周和后一周之间，且符合调整期强度下降的趋势)
categories = [
    'C1-准备期W1\n(6.23-6.29)',
    'C1-准备期W2\n(6.30-7.6)',
    'C1-准备期W3\n(7.7-7.12)',
    'C1-调整期\n(7.13-7.17)',
    'C2-准备期W1\n(7.30-8.5)',
    'C2-准备期W2\n(8.6-8.12)',
    'C2-调整期\n(8.13-8.18)'
]

hours = [19, 18, 32, 24, 30, 32.5, 27.5] # 左轴：训练总时长
rpe = [6, 5.5, 7, 6.5, 8, 8.8, 6.5]      # 右轴：平均RPE (index 3 估算补全)

# 创建图表
fig, ax1 = plt.subplots(figsize=(12, 6))

# 1. 绘制柱状图 (左Y轴 - 蓝色)
bar_width = 0.5
bars = ax1.bar(categories, hours, color='#74a9cf', width=bar_width, label='周训练总时长(h)', alpha=0.8)
ax1.set_ylabel('训练总时长 (小时)', fontsize=12)
ax1.set_ylim(0, 45) # 设置左轴上限，留出上方空间

# 在柱子上显示数值
for bar in bars:
    height = bar.get_height()
    ax1.text(bar.get_x() + bar.get_width() / 2, height + 0.5,
             f'{height}h', ha='center', va='bottom', fontsize=10)

# 2. 绘制折线图 (右Y轴 - 橙色)
ax2 = ax1.twinx()
line = ax2.plot(categories, rpe, color='orange', marker='D', markersize=8, linewidth=2.5, label='平均RPE值')
ax2.set_ylabel('平均RPE值 (右Y轴)', fontsize=12, rotation=270, labelpad=15)
ax2.set_ylim(0, 10) # 设置右轴上限

# 在折线点上显示数值
for i, txt in enumerate(rpe):
    ax2.text(i, txt + 0.3, f'{txt}', ha='center', va='bottom', fontsize=10, color='black')

# 3. 添加分割线和周期标注
# 在 C1 和 C2 之间画一条虚线 (索引 3 和 4 之间)
split_index = 3.5
plt.axvline(x=split_index, color='gray', linestyle='--', alpha=0.6)

# 添加周期文字标注 (C1, C2)
# 坐标需根据轴的范围微调
ax2.text(1.5, 9.2, '第一竞赛周期C1', ha='center', fontsize=12, fontweight='bold', color='#333')
ax2.text(5, 9.2, '第二竞赛周期C2', ha='center', fontsize=12, fontweight='bold', color='#333')

# 4. 图表整理
ax1.set_xlabel('周期阶段', fontsize=12)

# 合并图例
lines_1, labels_1 = ax1.get_legend_handles_labels()
lines_2, labels_2 = ax2.get_legend_handles_labels()
ax1.legend(lines_1 + lines_2, labels_1 + labels_2, loc='upper left')

plt.tight_layout()
plt.show()