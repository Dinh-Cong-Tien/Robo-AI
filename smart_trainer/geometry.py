"""Các hàm hình học dùng để phân tích tư thế từ toạ độ khớp (pixel)."""
import math

import numpy as np


def angle(a, b, c):
    """Góc ABC (độ) tại đỉnh b, tạo bởi ba điểm a-b-c."""
    a, b, c = np.asarray(a, float), np.asarray(b, float), np.asarray(c, float)
    ba, bc = a - b, c - b
    denom = np.linalg.norm(ba) * np.linalg.norm(bc)
    if denom < 1e-6:
        return 0.0
    cos = np.clip(np.dot(ba, bc) / denom, -1.0, 1.0)
    return float(np.degrees(np.arccos(cos)))


def angle_from_up(p_from, p_to):
    """Góc (độ) giữa vector p_from→p_to và phương thẳng đứng hướng LÊN.
    0° = thẳng đứng, càng lớn càng nghiêng. (Trục y ảnh hướng xuống.)"""
    dx, dy = p_to[0] - p_from[0], p_to[1] - p_from[1]
    return angle((p_from[0], p_from[1] - 100), p_from, (p_from[0] + dx, p_from[1] + dy))


def angle_from_down(p_from, p_to):
    """Góc (độ) giữa vector p_from→p_to và phương thẳng đứng hướng XUỐNG."""
    return 180.0 - angle_from_up(p_from, p_to)


def tilt(p1, p2):
    """Độ nghiêng (độ) của đoạn p1-p2 so với phương ngang, 0° = nằm ngang."""
    dx, dy = abs(p2[0] - p1[0]), abs(p2[1] - p1[1])
    return math.degrees(math.atan2(dy, dx + 1e-6))


def dist(p1, p2):
    return math.hypot(p1[0] - p2[0], p1[1] - p2[1])


def midpoint(p1, p2):
    return ((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2)


class EMA:
    """Làm mượt tín hiệu (exponential moving average) để giảm rung."""

    def __init__(self, alpha=0.5):
        self.alpha = alpha
        self.value = None

    def __call__(self, x):
        self.value = x if self.value is None else self.alpha * x + (1 - self.alpha) * self.value
        return self.value

    def reset(self):
        self.value = None
