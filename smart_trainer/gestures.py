"""Nhận diện cử chỉ tay + hành động cơ thể, và quyết định robot Bin phản ứng thế nào.

1) Cử chỉ tay: mô hình MediaPipe Gesture Recognizer (đã được Google huấn luyện sẵn
   trên bộ dữ liệu ảnh tay lớn), nhận 7 cử chỉ:
       Thumb_Up (like), Thumb_Down (dislike), Open_Palm (xoè tay), Closed_Fist (nắm tay),
       Victory (chữ V), Pointing_Up (chỉ lên), ILoveYou (tay "I love you").
   Bổ sung bằng luật hình học trên 21 điểm khớp bàn tay:
       OK (ngón cái chạm ngón trỏ), Call (gọi điện: ngón cái + ngón út), đếm số ngón tay.
2) Hành động cơ thể (từ 33 điểm khớp MediaPipe Pose):
       vẫy tay, giơ một tay, giơ hai tay; cử chỉ đầu: gật đầu, lắc đầu.
3) Chống nhận nhầm: bỏ phiếu theo thời gian — một cử chỉ phải chiếm ≥ 70% số khung hình trong
   ~0,5 giây gần nhất mới được tính (chịu được vài khung hình nhận sai / mất dấu); mỗi cử chỉ có
   thời gian chờ trước khi phản ứng lại.
4) Bàn tay 3D: dùng toạ độ 3D thật của 21 khớp để tính độ gập từng ngón (theo góc khớp, đúng cả khi
   bàn tay xoay nghiêng) và hướng của bàn tay (để robot xoay cổ tay theo).
"""
import math
import os
import tempfile
import time
from collections import deque

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision

from i18n import t
from pose_detector import L_HIP, L_SHOULDER, L_WRIST, NOSE, R_HIP, R_SHOULDER, R_WRIST, head_angles

HAND_CONNECTIONS = [(c.start, c.end) for c in vision.HandLandmarksConnections.HAND_CONNECTIONS]
WRIST, THUMB_MCP, THUMB_IP, THUMB_TIP = 0, 2, 3, 4
INDEX_MCP, MIDDLE_MCP, PINKY_MCP = 5, 9, 17
FINGERS = {"index": (6, 8), "middle": (10, 12), "ring": (14, 16), "pinky": (18, 20)}   # (khớp giữa, đầu ngón)

# Mã cử chỉ -> (động tác robot đáp lại, hành động đặc biệt)
REACTIONS = {
    "Thumb_Up": ("thumbs_up", None), "Thumb_Down": ("shake", None), "Open_Palm": (None, None),
    "Closed_Fist": ("fist_pump", None), "Victory": ("victory", "photo"), "Pointing_Up": ("point_up", "listen"),
    "ILoveYou": ("ily", None), "OK": ("ok", None), "Call": ("call", None),
    "wave": ("wave", None), "raise_hand": ("nod", "listen"), "both_up": ("cheer", None),
    "nod": ("nod", None), "shake": ("shake", None),
    "bow": ("bow", None), "namaste": ("namaste", None),
    "clap": ("clap", None), "heart": ("heart", None), "think": ("think", None),
    "hands_on_head": ("shrug", None), "cover_face": ("peekaboo", None), "cross_arms": ("cross_arms", None),
}
DYNAMIC = ("wave", "nod", "shake", "bow", "clap")   # cử chỉ chuyển động: đã kiểm tra trong cả cửa sổ thời gian
# tư thế cả người: ưu tiên hơn cử chỉ bàn tay (lúc này bàn tay hay bị nhận nhầm thành cử chỉ khác)
BODY_FIRST = ("namaste", "heart", "think", "hands_on_head", "cover_face", "cross_arms")
SILENT = {"Open_Palm"}     # chỉ ghi nhận, không hiện câu phản hồi
GESTURES = list(REACTIONS)

STABLE_FOR = 0.45      # giây giữ cử chỉ trước khi tính
VOTE = 0.7             # tỉ lệ khung hình tối thiểu trong cửa sổ bỏ phiếu
COOLDOWN = 4.0         # giây trước khi phản ứng lại cùng một cử chỉ
HOLD_STILL = 1.2       # tư thế cả người phải giữ yên ít nhất chừng này giây (tay chỉ thoáng qua mặt thì bỏ qua)
REACT_SCORE = 0.75     # cử chỉ bàn tay phải chắc chắn cỡ này robot mới làm động tác đáp lại
STILL_COOLDOWN = 15.0  # tư thế giữ lâu (suy nghĩ, khoanh tay...): không đáp lại liên tục
MIN_SCORE = 0.6


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


class Hand:
    def __init__(self, landmarks, w, h, handedness, gesture, score, world=None):
        self.points = [(lm.x * w, lm.y * h) for lm in landmarks]
        # toạ độ 3D (mét, gốc ở tâm bàn tay, trục theo camera: x phải, y xuống, z ra xa)
        self.world = np.array([(lm.x, lm.y, lm.z) for lm in world]) if world else None
        self.side = handedness             # "Left" / "Right" (đã lật gương)
        self.model_gesture = gesture
        self.model_score = score
        self.fingers = self._fingers()
        self.curls = self._curls()
        self.count = sum(self.fingers.values())
        self.gesture, self.score = self._classify()

    def _fingers(self):
        p = self.points
        out = {}
        for name, (pip, tip) in FINGERS.items():
            out[name] = _d(p[tip], p[WRIST]) > 1.15 * _d(p[pip], p[WRIST])
        out["thumb"] = (_d(p[THUMB_TIP], p[PINKY_MCP]) > 1.2 * _d(p[THUMB_MCP], p[PINKY_MCP])
                        and _d(p[THUMB_TIP], p[INDEX_MCP]) > 0.6 * _d(p[WRIST], p[INDEX_MCP]))
        return out

    def _curls(self):
        """Mức gập từng ngón: 0 = duỗi thẳng, 1 = gập hẳn (dùng cho bàn tay robot)."""
        if self.world is not None:
            return self._curls_3d()
        p = self.points
        palm = max(_d(p[WRIST], p[MIDDLE_MCP]), 1)
        out = {}
        for name, (mcp, tip) in {"index": (5, 8), "middle": (9, 12), "ring": (13, 16), "pinky": (17, 20)}.items():
            r = _d(p[tip], p[WRIST]) / palm
            out[name] = min(1.0, max(0.0, (1.85 - r) / 0.95))
        r = _d(p[THUMB_TIP], p[PINKY_MCP]) / max(_d(p[THUMB_MCP], p[PINKY_MCP]), 1)
        out["thumb"] = min(1.0, max(0.0, (1.45 - r) / 0.55))
        return out

    def _curls_3d(self):
        """Độ gập = tổng góc gập tại các khớp ngón (tính trong không gian 3D, không phụ thuộc góc nhìn)."""
        w = self.world

        def bend(chain):
            total = 0.0
            for a, b, c in zip(chain, chain[1:], chain[2:]):
                u, v = w[b] - w[a], w[c] - w[b]
                cos = float(np.dot(u, v) / (np.linalg.norm(u) * np.linalg.norm(v) + 1e-9))
                total += math.acos(max(-1.0, min(1.0, cos)))
            return total
        out = {}
        for name, mcp in (("index", 5), ("middle", 9), ("ring", 13), ("pinky", 17)):
            # duỗi thẳng ~0,3 rad, nắm chặt ~3,6 rad (gốc + giữa + đầu ngón)
            out[name] = min(1.0, max(0.0, (bend([0, mcp, mcp + 1, mcp + 2, mcp + 3]) - 0.45) / 2.6))
        ang = min(1.0, max(0.0, (bend([1, 2, 3, 4]) - 0.35) / 1.2))
        # ngón cái gập vào lòng bàn tay -> đầu ngón cái gần gốc ngón út
        palm = np.linalg.norm(w[MIDDLE_MCP] - w[WRIST]) + 1e-9
        reach = np.linalg.norm(w[THUMB_TIP] - w[PINKY_MCP]) / palm
        dist = min(1.0, max(0.0, (1.25 - reach) / 0.6))
        out["thumb"] = max(ang, dist)
        return out

    def frame(self, unmirror=False):
        """Hướng bàn tay (ma trận 3x3, cột = trục x dọc ngón tay, y, z về phía ngón cái) trong hệ toạ độ
        camera của MediaPipe; None nếu không có toạ độ 3D."""
        if self.world is None:
            return None
        w = self.world * np.array([-1.0, 1.0, 1.0]) if unmirror else self.world   # bỏ lật gương ảnh webcam
        x = w[MIDDLE_MCP] - w[WRIST]
        x /= np.linalg.norm(x) + 1e-9
        z = w[INDEX_MCP] - w[PINKY_MCP]
        z -= np.dot(z, x) * x
        n = np.linalg.norm(z)
        if n < 1e-6:
            return None
        z /= n
        return np.column_stack([x, np.cross(z, x), z])

    def _classify(self):
        p, f = self.points, self.fingers
        palm = max(_d(p[WRIST], p[MIDDLE_MCP]), 1)
        # Mô hình đã học sẵn được ưu tiên
        if self.model_gesture not in (None, "None") and self.model_score >= MIN_SCORE:
            return self.model_gesture, self.model_score
        # Luật bổ sung
        if _d(p[THUMB_TIP], p[8]) < 0.3 * palm and f["middle"] and f["ring"] and f["pinky"]:
            return "OK", 0.8
        if f["thumb"] and f["pinky"] and not (f["index"] or f["middle"] or f["ring"]):
            return "Call", 0.75
        return None, 0.0


class GestureDetector:
    def __init__(self, model_path, num_hands=2):
        with open(model_path, "rb") as fh:
            model = fh.read()
        options = vision.GestureRecognizerOptions(
            base_options=BaseOptions(model_asset_buffer=model),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=num_hands,
            min_hand_detection_confidence=0.6,
            min_hand_presence_confidence=0.6,
            min_tracking_confidence=0.6,
        )
        cwd = os.getcwd()
        os.chdir(tempfile.gettempdir())     # MediaPipe lỗi với thư mục có dấu tiếng Việt
        try:
            self.recognizer = vision.GestureRecognizer.create_from_options(options)
        finally:
            os.chdir(cwd)
        self._last_ts = -1

    def process(self, frame_bgr, timestamp_ms):
        ts = max(int(timestamp_ms), self._last_ts + 1)
        self._last_ts = ts
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        res = self.recognizer.recognize_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), ts)
        h, w = frame_bgr.shape[:2]
        hands = []
        worlds = res.hand_world_landmarks or []
        for i, lms in enumerate(res.hand_landmarks):
            g = res.gestures[i][0] if i < len(res.gestures) and res.gestures[i] else None
            side = res.handedness[i][0].category_name if i < len(res.handedness) and res.handedness[i] else "?"
            hands.append(Hand(lms, w, h, side, g.category_name if g else None, g.score if g else 0.0,
                              worlds[i] if i < len(worlds) else None))
        return hands

    def close(self):
        self.recognizer.close()


def draw_hands(frame, hands):
    for hand in hands:
        color = (80, 220, 120) if hand.gesture else (255, 200, 90)
        for a, b in HAND_CONNECTIONS:
            pa, pb = hand.points[a], hand.points[b]
            cv2.line(frame, (int(pa[0]), int(pa[1])), (int(pb[0]), int(pb[1])), color, 3, cv2.LINE_AA)
        for x, y in hand.points:
            cv2.circle(frame, (int(x), int(y)), 4, (255, 255, 255), -1, cv2.LINE_AA)


def _turns(values, min_step):
    """Số lần đổi chiều chuyển động (bỏ qua dao động nhỏ hơn min_step)."""
    turns, direction, ref = 0, 0, values[0]
    for v in values[1:]:
        step = v - ref
        if abs(step) < min_step:
            continue
        d = 1 if step > 0 else -1
        if direction and d != direction:
            turns += 1
        direction, ref = d, v
    return turns


class BodyActions:
    """Vẫy tay / giơ một tay / giơ hai tay, tính từ khung xương toàn thân."""

    def __init__(self):
        self.track = {"left": deque(maxlen=45), "right": deque(maxlen=45)}
        self.head = deque(maxlen=60)                  # (thời điểm, yaw, pitch)
        self.bend = deque(maxlen=120)                 # (thời điểm, độ cúi người)
        self._last_seen, self._last_depth = 0.0, 0.0
        self.side = "right"                           # tay vừa vẫy (theo điểm khung xương)
        self.gap = deque(maxlen=60)                   # (thời điểm, khoảng cách 2 cổ tay) để nhận vỗ tay

    def bow_depth(self, pose, height):
        """Độ cúi người, ~0 khi đứng/ngồi thẳng, ~1 khi cúi chào sâu (chỉ so sánh tương đối theo thời gian).
        Dùng góc nghiêng thân 3D (nếu thấy hông), khoảng mũi -> vai trên ảnh, hoặc — khi ngồi sát camera
        không thấy vai — độ hạ của mũi trên khung hình."""
        p = pose.points
        if not pose.visible(L_SHOULDER, R_SHOULDER, min_vis=0.5):
            return float(np.clip(p[NOSE][1] / height * 2.5, 0, 2.5))
        sw = max(_d(p[L_SHOULDER], p[R_SHOULDER]), 1)
        mid_y = (p[L_SHOULDER][1] + p[R_SHOULDER][1]) / 2
        neck = (mid_y - p[NOSE][1]) / sw               # đứng thẳng ~0.6-0.9, cúi đầu sâu -> ~0 hoặc âm
        depth = float(np.clip((0.75 - neck) / 0.7, 0, 1.4))
        w = pose.world
        if w is not None and pose.visible(L_HIP, R_HIP, min_vis=0.5):
            sh = (np.array(w[L_SHOULDER]) + np.array(w[R_SHOULDER])) / 2
            hp = (np.array(w[L_HIP]) + np.array(w[R_HIP])) / 2
            v = sh - hp                                 # MediaPipe: y xuống, z ra xa camera
            lean = math.atan2(-v[2], -v[1])             # nghiêng về phía camera
            depth = max(depth, float(np.clip(lean / 0.6, 0, 1.4)))
        return depth

    def bow(self, pose, now, height):
        """Cúi chào: cúi người xuống rõ rệt rồi (đang) đứng lên lại trong ~3 giây."""
        if pose is None or not pose.visible(NOSE, min_vis=0.5):
            if self.bend and now - self._last_seen < 1.5:     # cúi sâu quá, đầu ra khỏi khung hình
                self.bend.append((now, self._last_depth + 0.8))
            return False
        self._last_seen, self._last_depth = now, self.bow_depth(pose, height)
        self.bend.append((now, self._last_depth))
        pts = [(ts, d) for ts, d in self.bend if now - ts <= 3.0]
        if len(pts) < 10:
            return False
        ds = [d for _, d in pts]
        low_i = int(np.argmax(ds))
        deepest, before = ds[low_i], min(ds[: low_i + 1])
        after = ds[-1]
        if deepest >= 0.8 and deepest - before >= 0.6 and deepest - after >= 0.3 and low_i < len(ds) - 2:
            self.bend.clear()
            self.head.clear()                           # tránh tính luôn thành gật đầu
            return True
        return False

    def clap(self, pose, now, sw):
        """Vỗ tay: hai cổ tay trước người, khoảng cách giữa chúng khép - mở >= 2 lần trong 2 giây."""
        p = pose.points
        if not pose.visible(L_WRIST, R_WRIST, min_vis=0.5):
            self.gap.clear()
            return False
        self.gap.append((now, _d(p[L_WRIST], p[R_WRIST]) / sw))
        ds = [d for ts, d in self.gap if now - ts <= 2.0]
        if len(ds) < 8 or min(ds) > 0.45 or max(ds) - min(ds) < 0.3:
            return False
        if _turns(ds, 0.1) >= 3:
            self.gap.clear()
            return True
        return False

    def static_pose(self, pose, sw):
        """Các tư thế đứng yên của cả người: bắn tim, ôm đầu, che mặt, chống cằm suy nghĩ, khoanh tay."""
        p = pose.points
        lw_ok, rw_ok = pose.visible(L_WRIST, min_vis=0.6), pose.visible(R_WRIST, min_vis=0.6)
        nx, ny = p[NOSE]
        mid_y = (p[L_SHOULDER][1] + p[R_SHOULDER][1]) / 2

        def near_face(w):
            return abs(p[w][0] - nx) < 0.55 * sw and abs(p[w][1] - ny) < 0.45 * sw

        def at_chin(w):
            return abs(p[w][0] - nx) < 0.45 * sw and 0.1 * sw < p[w][1] - ny < 0.75 * sw

        if lw_ok and rw_ok:
            lw, rw = p[L_WRIST], p[R_WRIST]
            gap = _d(lw, rw)
            if lw[1] < ny - 0.5 * sw and rw[1] < ny - 0.5 * sw and gap < 0.7 * sw:
                return "heart"                          # hai tay vòng lên đầu chụm lại
            if near_face(L_WRIST) and near_face(R_WRIST) and gap < 0.8 * sw:
                return "cover_face"
            if (lw[1] < ny + 0.2 * sw and rw[1] < ny + 0.2 * sw and lw[1] > ny - 1.0 * sw and rw[1] > ny - 1.0 * sw
                    and gap > 0.7 * sw and abs(lw[0] - nx) < 0.9 * sw and abs(rw[0] - nx) < 0.9 * sw):
                return "hands_on_head"                  # hai tay ôm hai bên đầu
            shoulder_dir = p[L_SHOULDER][0] - p[R_SHOULDER][0]
            if ((lw[0] - rw[0]) * shoulder_dir < 0 and abs(lw[0] - rw[0]) > 0.15 * sw
                    and mid_y < lw[1] < mid_y + 1.4 * sw and mid_y < rw[1] < mid_y + 1.4 * sw):
                return "cross_arms"                     # hai cổ tay bắt chéo trước ngực
        for w, other_ok, other in ((L_WRIST, rw_ok, R_WRIST), (R_WRIST, lw_ok, L_WRIST)):
            if pose.visible(w, min_vis=0.6) and at_chin(w) and not (other_ok and at_chin(other)):
                return "think"
        return None

    def namaste(self, pose):
        """Chắp tay trước ngực: hai cổ tay sát nhau, nằm giữa mũi và bụng, ở giữa người."""
        if not pose.visible(L_WRIST, R_WRIST, min_vis=0.6):
            return False
        p = pose.points
        sw = max(_d(p[L_SHOULDER], p[R_SHOULDER]), 1)
        lw, rw = p[L_WRIST], p[R_WRIST]
        mid_x = (p[L_SHOULDER][0] + p[R_SHOULDER][0]) / 2
        mid_y = (p[L_SHOULDER][1] + p[R_SHOULDER][1]) / 2
        cx, cy = (lw[0] + rw[0]) / 2, (lw[1] + rw[1]) / 2
        return (_d(lw, rw) < 0.4 * sw and abs(cx - mid_x) < 0.45 * sw
                and p[NOSE][1] < cy < mid_y + 1.1 * sw)

    def head_gesture(self, pose, now):
        """Gật đầu (pitch dao động) / lắc đầu (yaw dao động) trong 1,6 giây gần nhất."""
        ang = head_angles(pose)
        if ang is None:
            self.head.clear()
            return None
        self.head.append((now, ang[0], ang[1]))
        pts = [(y, p) for ts, y, p in self.head if now - ts <= 1.6]
        if len(pts) < 8:
            return None
        yaws, pitches = [y for y, _ in pts], [p for _, p in pts]
        ry, rp = max(yaws) - min(yaws), max(pitches) - min(pitches)
        if rp >= 0.22 and rp > 1.6 * ry and _turns(pitches, 0.04) >= 2:
            self.head.clear()
            return "nod"
        if ry >= 0.35 and ry > 1.6 * rp and _turns(yaws, 0.05) >= 2:
            self.head.clear()
            return "shake"
        return None

    def update(self, pose, now, height=720):
        if self.bow(pose, now, height):
            return "bow"
        head = self.head_gesture(pose, now)
        if head:
            return head
        if pose is None or not pose.visible(L_SHOULDER, R_SHOULDER, NOSE, min_vis=0.5):
            for q in self.track.values():
                q.clear()
            return None
        p = pose.points
        sw = max(_d(p[L_SHOULDER], p[R_SHOULDER]), 1)
        if self.clap(pose, now, sw):
            return "clap"
        if self.namaste(pose):
            return "namaste"
        still = self.static_pose(pose, sw)
        if still:
            return still
        p = pose.points
        sw = max(_d(p[L_SHOULDER], p[R_SHOULDER]), 1)
        up = {}
        for side, wrist, shoulder in (("left", L_WRIST, L_SHOULDER), ("right", R_WRIST, R_SHOULDER)):
            ok = pose.visible(wrist, min_vis=0.5)
            # giơ tay: cổ tay nhìn rõ và cao hơn mũi một khoảng (tránh nhận nhầm khi ngồi sát camera)
            up[side] = pose.visible(wrist, min_vis=0.8) and p[wrist][1] < p[NOSE][1] - 0.25 * sw
            q = self.track[side]
            if ok and p[wrist][1] < p[shoulder][1]:
                q.append((now, p[wrist][0] / sw))
            else:
                q.clear()
            if self._waving(q, now):
                self.side = side
                return "wave"
        if up["left"] and up["right"]:
            return "both_up"
        if up["left"] or up["right"]:
            return "raise_hand"
        return None

    @staticmethod
    def _waving(q, now):
        pts = [x for ts, x in q if now - ts <= 1.5]
        if len(pts) < 8:
            return False
        if max(pts) - min(pts) < 0.35:
            return False
        return _turns(pts, 0.02) >= 2


class HandWave:
    """Vẫy tay tính từ chính bàn tay (không cần thấy vai/khuỷu) — dùng khi ngồi sát camera.
    Bàn tay xoè, đầu bàn tay chuyển động qua lại >= 2 lần trong 1,6 giây."""

    def __init__(self):
        self.pts = deque(maxlen=60)          # (thời điểm, x chuẩn hoá theo cỡ bàn tay, tay xoè?, x px)
        self.last_x = None

    def update(self, hands, now):
        while self.pts and now - self.pts[0][0] > 1.6:
            self.pts.popleft()
        open_hands = [h for h in hands if h.count >= 3]
        if not open_hands:
            if self.pts and now - self.pts[-1][0] > 0.7:     # mất tay quá lâu (mờ do vẫy nhanh thì vẫn giữ)
                self.pts.clear()
            return False
        h = max(open_hands, key=lambda hh: hh.score)
        size = max(_d(h.points[WRIST], h.points[MIDDLE_MCP]), 1)
        x = (h.points[WRIST][0] + h.points[MIDDLE_MCP][0]) / 2
        if self.pts and abs(x - self.pts[-1][3]) > 6 * size:   # nhảy sang bàn tay khác
            self.pts.clear()
        self.pts.append((now, x / size, True, x))
        self.last_x = x
        xs = [p[1] for p in self.pts]
        if len(xs) < 7 or max(xs) - min(xs) < 0.9:
            return False
        if _turns(xs, 0.25) >= 2:
            self.pts.clear()
            return True
        return False


class GestureMonitor:
    """Gộp cử chỉ tay + hành động cơ thể, chống rung, sinh phản ứng cho robot."""

    def __init__(self):
        self.body = BodyActions()
        self.hand_wave = HandWave()
        self.wave_x = None            # vị trí x (px) bàn tay vừa vẫy, để chọn tay robot đáp lại
        self.reset()

    def reset(self):
        self.current = None          # cử chỉ đang thấy (để hiển thị)
        self.score = 0.0
        self.hand_info = None        # (tay, số ngón)
        self.counts = {g: 0 for g in GESTURES}
        self.events = deque(maxlen=50)
        self._cand = None
        self._cand_since = 0.0
        self._votes = deque()
        self._last_fire = {}
        self._fired_current = False

    @property
    def total(self):
        return sum(self.counts.values())

    def update(self, hands, pose, now, height=720):
        """Trả về danh sách phản ứng: (mã cử chỉ, câu nói hoặc None, động tác robot, hành động)."""
        cand, score = None, 0.0
        best = max(hands, key=lambda h: h.score, default=None)
        if best is not None:
            self.hand_info = (best.side, best.count)
            if best.gesture:
                cand, score = best.gesture, best.score
        else:
            self.hand_info = None
        body = self.body.update(pose, now, height)
        self.wave_x = None
        if body == "wave":
            pass
        elif self.hand_wave.update(hands, now) and body not in ("bow", "nod", "shake"):
            body, self.wave_x = "wave", self.hand_wave.last_x
        if body in BODY_FIRST:
            cand, score = body, 0.9            # tư thế cả người: bàn tay lúc này hay bị nhận nhầm cử chỉ khác
        if body in DYNAMIC:
            # cử chỉ động: đã kiểm tra dao động trong cả cửa sổ thời gian nên tính ngay
            self._votes.clear()
            self._votes.extend([(now - STABLE_FOR, body, 0.9), (now, body, 0.9)])
        elif cand is None and body:
            cand, score = body, 0.9
        if body not in DYNAMIC:
            self._votes.append((now, cand, score))
        while self._votes and now - self._votes[0][0] > STABLE_FOR + 0.05:
            self._votes.popleft()
        # bỏ phiếu: cử chỉ chiếm đa số trong cửa sổ STABLE_FOR giây
        tally = {}
        for _, c, sc in self._votes:
            tally.setdefault(c, []).append(sc)
        winner = max(tally, key=lambda c: len(tally[c])) if tally else None
        span = now - self._votes[0][0] if self._votes else 0.0
        share = len(tally.get(winner, [])) / max(len(self._votes), 1)
        cand = winner if (winner is not None and share >= VOTE and span >= STABLE_FOR - 0.05) else None
        if cand is not None:
            score = sum(tally[cand]) / len(tally[cand])
        if cand is None and winner is None:
            self._fired_current = False

        if cand != self._cand:
            if cand is not None:
                self._fired_current = False
            self._cand, self._cand_since = cand, now
        stable = cand is not None
        if stable:
            self.current, self.score = cand, score
        elif cand is None:
            self.current, self.score = None, 0.0

        out = []
        held_enough = cand not in BODY_FIRST or now - self._cand_since >= HOLD_STILL
        if (stable and held_enough and not self._fired_current
                and now - self._last_fire.get(cand, -99) >= (STILL_COOLDOWN if cand in BODY_FIRST else COOLDOWN)):
            self._fired_current = True
            self._last_fire[cand] = now
            self.counts[cand] += 1
            self.events.append((time.strftime("%H:%M:%S"), cand, round(score, 2)))
            anim, action = REACTIONS[cand]
            if cand[0].isupper() and score < REACT_SCORE:
                anim = None                    # cử chỉ tay chưa chắc chắn: chỉ ghi nhận, robot không đáp lại
            out.append((cand, None if cand in SILENT else t(f"say_{cand}"), anim, action))
        return out

    def summary(self):
        parts = [f"{t('g_' + g)} {n}" for g, n in self.counts.items() if n]
        if not parts:
            return ""
        return t("sum_gestures", items=", ".join(parts))
