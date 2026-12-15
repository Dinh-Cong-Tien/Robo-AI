"""Bộ nhận diện tư thế dựa trên MediaPipe PoseLandmarker (API Tasks mới).

Code gốc của repo dùng `mp.solutions.pose`, API này đã bị gỡ khỏi các bản
mediapipe mới, nên module này viết lại bằng `mediapipe.tasks`.
"""
import os
import tempfile

import cv2
import mediapipe as mp
from mediapipe.tasks.python import BaseOptions, vision

# Chỉ số 33 điểm khớp của MediaPipe Pose
NOSE = 0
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


class Pose:
    """Kết quả cho một người: toạ độ pixel + độ tin cậy (visibility) mỗi khớp."""

    def __init__(self, landmarks, width, height):
        self.points = {i: (lm.x * width, lm.y * height) for i, lm in enumerate(landmarks)}
        self.vis = {i: (lm.visibility if lm.visibility is not None else 1.0)
                    for i, lm in enumerate(landmarks)}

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
        return Pose(result.pose_landmarks[0], w, h)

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
