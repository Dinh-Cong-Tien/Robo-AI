"""Bộ nhận diện tư thế dựa trên MediaPipe PoseLandmarker (API Tasks mới).

Code gốc của repo dùng `mp.solutions.pose`, API này đã bị gỡ khỏi các bản
mediapipe mới, nên module này viết lại bằng `mediapipe.tasks`.
"""
import math
import os
import tempfile

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision

# Chỉ số 33 điểm khớp của MediaPipe Pose
NOSE = 0
L_EYE, R_EYE = 2, 5
L_EAR, R_EAR = 7, 8
L_SHOULDER, R_SHOULDER = 11, 12
L_ELBOW, R_ELBOW = 13, 14
L_WRIST, R_WRIST = 15, 16
L_HIP, R_HIP = 23, 24
L_KNEE, R_KNEE = 25, 26
L_ANKLE, R_ANKLE = 27, 28

# Bộ khớp theo từng bên trái / phải
SIDES = {
    "left": dict(ear=L_EAR, shoulder=L_SHOULDER, elbow=L_ELBOW, wrist=L_WRIST,
                 hip=L_HIP, knee=L_KNEE, ankle=L_ANKLE),
    "right": dict(ear=R_EAR, shoulder=R_SHOULDER, elbow=R_ELBOW, wrist=R_WRIST,
                  hip=R_HIP, knee=R_KNEE, ankle=R_ANKLE),
}

CONNECTIONS = [(c.start, c.end) for c in vision.PoseLandmarksConnections.POSE_LANDMARKS]


class OneEuro:
    """Bộ lọc One Euro (Casiez 2012): chống rung khi đứng yên nhưng vẫn bám nhanh khi chuyển động nhanh."""

    def __init__(self, min_cutoff=1.0, beta=0.5, d_cutoff=1.0):
        self.min_cutoff, self.beta, self.d_cutoff = min_cutoff, beta, d_cutoff
        self.x = self.dx = self.t = None

    @staticmethod
    def _alpha(cutoff, dt):
        tau = 1.0 / (2 * math.pi * cutoff)
        return 1.0 / (1.0 + tau / dt)

    def __call__(self, x, t):
        x = np.asarray(x, dtype=float)
        if self.x is None or t - self.t > 0.5:        # mất dấu lâu -> khởi động lại
            self.x, self.dx, self.t = x, np.zeros_like(x), t
            return x
        dt = max(t - self.t, 1e-3)
        dx = (x - self.x) / dt
        self.dx = self.dx + self._alpha(self.d_cutoff, dt) * (dx - self.dx)
        cutoff = self.min_cutoff + self.beta * np.abs(self.dx)
        self.x = self.x + self._alpha(cutoff, dt) * (x - self.x)
        self.t = t
        return self.x


def head_angles(pose):
    """Góc đầu (yaw quay trái/phải, pitch cúi(+)/ngẩng(-), roll nghiêng) tính từ mũi, mắt, tai (toạ độ 3D),
    trong hệ toạ độ robot quay mặt về người xem (như soi gương). Trả về None nếu không thấy rõ mặt."""
    if pose is None or pose.world is None or not pose.visible(NOSE, L_EYE, R_EYE, min_vis=0.6):
        return None
    w = pose.world

    def r(i):                                           # MediaPipe -> hệ robot (x ra người xem, y phải màn hình, z lên)
        x, y, z = w[i]
        return np.array([-z, x, -y])
    ears_ok = pose.visible(L_EAR, R_EAR, min_vis=0.3)
    back = (r(L_EAR) + r(R_EAR)) / 2 if ears_ok else (r(L_EYE) + r(R_EYE)) / 2 - np.array([0.06, 0, 0])
    f = r(NOSE) - back
    yaw = math.atan2(f[1], f[0])
    pitch = math.atan2(-f[2], math.hypot(f[0], f[1]))
    e = r(L_EYE) - r(R_EYE)
    roll = math.atan2(e[2], math.hypot(e[0], e[1]))
    return yaw, pitch, roll


# Cặp điểm trái/phải của MediaPipe Pose (mắt, tai, miệng, vai, khuỷu, cổ tay, ngón, hông, gối, cổ chân, bàn chân)
LR_PAIRS = [(1, 4), (2, 5), (3, 6), (7, 8), (9, 10), (11, 12), (13, 14), (15, 16), (17, 18), (19, 20),
            (21, 22), (23, 24), (25, 26), (27, 28), (29, 30), (31, 32)]
_SWAP = {}
for _a, _b in LR_PAIRS:
    _SWAP[_a], _SWAP[_b] = _b, _a


# Xương tay / chân (cha -> con) theo thứ tự từ thân ra ngoài
BONES = [(11, 13), (13, 15), (12, 14), (14, 16), (23, 25), (25, 27), (24, 26), (26, 28)]


class DepthRefiner:
    """Sửa độ sâu (trước - sau) của tay chân — phần MediaPipe ước lượng kém nhất từ một camera.
    Vị trí trên ẢNH (2D) rất chính xác; độ dài mỗi xương của một người thì không đổi. Nên:
    độ sâu của xương = ±sqrt(L² - (độ dài hình chiếu trên ảnh)²), dấu (+/-) lấy theo MediaPipe.
    L = trung vị độ dài 3D của xương đó trong vài giây gần nhất (tự hiệu chỉnh theo từng người)."""

    def __init__(self, history=90):
        self.lengths = {b: [] for b in BONES}
        self.history = history
        self.prev_dz = {}                                  # độ sâu (đã sửa) của mỗi xương ở khung trước

    def refine(self, pose):
        w, px, vis = pose.world, pose.points, pose.vis
        if not w:
            return
        W = {i: np.array(w[i], float) for i in w}
        # tỉ lệ mét / pixel: so hình chiếu 3D (x, y) với độ dài trên ảnh của các xương nhìn rõ
        ratios = []
        for a, b in BONES + [(11, 12), (11, 23), (12, 24)]:
            if vis.get(a, 0) > 0.7 and vis.get(b, 0) > 0.7:
                dp = np.hypot(px[b][0] - px[a][0], px[b][1] - px[a][1])
                if dp > 25:
                    ratios.append(np.hypot(*(W[b][:2] - W[a][:2])) / dp)
                L3 = np.linalg.norm(W[b] - W[a])
                if (a, b) in self.lengths:
                    hist = self.lengths[(a, b)]
                    hist.append(L3)
                    del hist[:-self.history]
        if len(ratios) < 2:
            return
        k = float(np.median(ratios))
        new = dict(W)
        for a, b in BONES:
            hist = self.lengths[(a, b)]
            if len(hist) < 10 or vis.get(b, 0) < 0.5 or vis.get(a, 0) < 0.5:
                continue
            L = float(np.median(hist))
            dxy = k * np.array([px[b][0] - px[a][0], px[b][1] - px[a][1]])
            dz_mp = W[b][2] - W[a][2]
            proj = float(np.hypot(*dxy))
            if proj >= L:                                  # xương nằm song song mặt ảnh
                dz = 0.0
                dxy = dxy * (L / proj)
            else:
                mag = math.sqrt(L * L - proj * proj)
                prev = self.prev_dz.get((a, b))
                # chiều trước/sau: theo MediaPipe khi nó chắc chắn; khi không chắc (gần mặt phẳng ảnh) giữ chiều
                # của khung trước — tay người không thể lật trước <-> sau trong 1/12 giây
                if abs(dz_mp) >= 0.2 * L or prev is None:
                    sign = 1.0 if dz_mp >= 0 else -1.0
                else:
                    sign = 1.0 if prev >= 0 else -1.0
                dz = sign * mag
                if abs(dz_mp) < 0.2 * L and mag > 0.35 * L and prev is not None and abs(prev) < 0.5 * L:
                    dz = 0.5 * (dz + prev)                 # chuyển chiều dần dần, không nhảy
            self.prev_dz[(a, b)] = dz
            new[b] = new[a] + np.array([dxy[0], dxy[1], dz])
        pose.world = {i: tuple(map(float, new[i])) for i in new}


class Pose:
    """Kết quả cho một người: toạ độ pixel + độ tin cậy (visibility) mỗi khớp."""

    def __init__(self, landmarks, width, height, world=None):
        self.points = {i: (lm.x * width, lm.y * height) for i, lm in enumerate(landmarks)}
        # Toạ độ 3D thật (mét, gốc ở giữa hông): x sang phải ảnh, y xuống dưới, z ra xa camera
        self.world = {i: (lm.x, lm.y, lm.z) for i, lm in enumerate(world)} if world else None
        self.vis = {i: (lm.visibility if lm.visibility is not None else 1.0)
                    for i, lm in enumerate(landmarks)}

    def unmirrored(self, width):
        """Bản "bỏ lật gương": ảnh webcam đã lật nên MediaPipe gọi tay PHẢI thật của người là "trái".
        Đổi lại nhãn trái/phải và lật trục x để L_WRIST... đúng là tay TRÁI thật của người."""
        p = Pose.__new__(Pose)
        p.points = {i: (width - self.points[_SWAP.get(i, i)][0], self.points[_SWAP.get(i, i)][1])
                    for i in self.points}
        p.vis = {i: self.vis[_SWAP.get(i, i)] for i in self.vis}
        p.world = None if self.world is None else {
            i: (-self.world[_SWAP.get(i, i)][0],) + tuple(self.world[_SWAP.get(i, i)][1:]) for i in self.world}
        return p

    def get(self, idx, min_vis=0.5):
        return self.points[idx] if self.vis.get(idx, 0) >= min_vis else None

    def visible(self, *idxs, min_vis=0.5):
        return all(self.vis.get(i, 0) >= min_vis for i in idxs)

    def best_side(self, joints, min_vis=0.5):
        """Chọn bên (trái/phải) nhìn rõ nhất cho các khớp cần dùng.
        Trả về dict {tên khớp: (x, y)} hoặc None nếu không bên nào đủ rõ."""
        best, best_score = None, -1
        for side in SIDES.values():
            idxs = [side[j] for j in joints]
            score = sum(self.vis.get(i, 0) for i in idxs)
            if score > best_score and self.visible(*idxs, min_vis=min_vis):
                best, best_score = side, score
        if best is None:
            return None
        out = {j: self.points[best[j]] for j in best}
        out["_vis"] = {j: self.vis[best[j]] for j in best}
        return out


class PoseDetector:
    def __init__(self, model_path, num_poses=1, min_conf=0.5):
        # MediaPipe (C++) lỗi khi thư mục hiện tại có ký tự Unicode (vd. "Dữ liệu"),
        # nên nạp model vào bộ nhớ và tạm chuyển sang thư mục TEMP (không dấu).
        with open(model_path, "rb") as f:
            model = f.read()
        options = vision.PoseLandmarkerOptions(
            base_options=BaseOptions(model_asset_buffer=model),
            running_mode=vision.RunningMode.VIDEO,
            num_poses=num_poses,
            min_pose_detection_confidence=min_conf,
            min_pose_presence_confidence=min_conf,
            min_tracking_confidence=min_conf,
        )
        cwd = os.getcwd()
        os.chdir(tempfile.gettempdir())
        try:
            self.landmarker = vision.PoseLandmarker.create_from_options(options)
        finally:
            os.chdir(cwd)
        self._last_ts = -1
        self._f_img = OneEuro(min_cutoff=1.5, beta=0.02)   # toạ độ pixel
        self._f_world = OneEuro(min_cutoff=1.2, beta=2.0)   # toạ độ 3D (mét)
        self._depth = DepthRefiner()

    def process(self, frame_bgr, timestamp_ms):
        """Nhận diện tư thế. Trả về Pose của người đầu tiên, hoặc None."""
        ts = max(int(timestamp_ms), self._last_ts + 1)  # timestamp phải tăng dần
        self._last_ts = ts
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        result = self.landmarker.detect_for_video(
            mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), ts)
        if not result.pose_landmarks:
            return None
        h, w = frame_bgr.shape[:2]
        world = result.pose_world_landmarks[0] if result.pose_world_landmarks else None
        pose = Pose(result.pose_landmarks[0], w, h, world)
        # Lọc chống rung theo thời gian
        t = ts / 1000.0
        n = len(pose.points)
        img = self._f_img(np.array([pose.points[i] for i in range(n)]), t)
        pose.points = {i: (float(img[i, 0]), float(img[i, 1])) for i in range(n)}
        if pose.world:
            self._depth.refine(pose)                      # sửa độ sâu tay chân bằng ràng buộc độ dài xương
            wd = self._f_world(np.array([pose.world[i] for i in range(n)]), t)
            pose.world = {i: tuple(map(float, wd[i])) for i in range(n)}
        return pose

    def close(self):
        self.landmarker.close()


def draw_skeleton(frame, pose, color=(255, 255, 255), highlight=None, highlight_color=(0, 255, 0)):
    """Vẽ khung xương. `highlight` là danh sách cặp khớp cần tô màu nổi bật."""
    if pose is None:
        return
    hl = set(highlight or [])
    for a, b in CONNECTIONS:
        if a < 11 or b < 11:  # bỏ các điểm trên mặt cho gọn
            continue
        pa, pb = pose.get(a), pose.get(b)
        if pa and pb:
            c = highlight_color if (a, b) in hl or (b, a) in hl else color
            cv2.line(frame, tuple(map(int, pa)), tuple(map(int, pb)), c, 3, cv2.LINE_AA)
    for i in range(11, 33):
        p = pose.get(i)
        if p:
            cv2.circle(frame, tuple(map(int, p)), 5, (0, 200, 255), -1, cv2.LINE_AA)
