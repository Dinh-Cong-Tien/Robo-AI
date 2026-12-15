"""Theo dõi dáng ngồi: Ngồi thẳng / Cúi đầu / Gù lưng / Nghiêng người.

Hai góc nhìn được hỗ trợ:
  - NHÌN NGANG (camera bên cạnh): góc cổ (vai→tai) và góc thân (hông→vai)
    so với phương thẳng đứng.
  - NHÌN THẲNG (webcam laptop): độ nghiêng hai vai, độ cao đầu so với vai
    (chuẩn hoá theo bề rộng vai). Nên "hiệu chỉnh" khi đang ngồi thẳng để
    hệ thống học dáng chuẩn của riêng bạn.
"""
import time

from geometry import EMA, angle_from_up, dist, midpoint, tilt
from i18n import t
from pose_detector import L_EAR, L_HIP, L_SHOULDER, NOSE, R_EAR, R_HIP, R_SHOULDER

# Mã trạng thái (hiển thị qua i18n: "st_<mã>", câu nhắc: "alert_<mã>")
GOOD = "good"
HEAD_DOWN = "head_down"
HUNCHED = "hunched"
LEANING = "leaning"
ALERT_KEYS = [f"alert_{s}" for s in (HEAD_DOWN, HUNCHED, LEANING)]


class PostureMonitor:
    key = "posture"

    ALERT_AFTER = 3.0      # giây sai tư thế liên tục trước khi nhắc
    REPEAT_EVERY = 15.0    # nhắc lại nếu vẫn sai
    BREAK_EVERY = 30 * 60  # nhắc đứng dậy vận động sau mỗi 30 phút ngồi

    def __init__(self):
        self.baseline = None
        self.reset()

    @property
    def name(self):
        return t("name_posture")

    @property
    def hint(self):
        return t("hint_posture")

    @property
    def feedback(self):
        return t(self.fb_key) if self.fb_key else ""

    @property
    def state_label(self):
        return t(f"st_{self.state}") if self.state != "-" else "-"

    def reset(self):
        self.state = "-"
        self.fb_key = ""
        self.view = "-"
        self.metrics = {}
        self.good_time = 0.0
        self.bad_time = 0.0
        self.count = 0              # số lần bị nhắc
        self.side = None
        self.angle = None
        self.stage = "-"
        self._bad_since = None
        self._last_alert = 0.0
        self._alerted = False
        self._last_t = None
        self._sit_start = time.time()
        self._head = EMA(0.3)
        self._sw = EMA(0.3)

    # ------------------------------------------------------------------
    def _front_metrics(self, pose):
        p = pose.points
        ls, rs = p[L_SHOULDER], p[R_SHOULDER]
        sw = max(dist(ls, rs), 1)
        sm = midpoint(ls, rs)
        head_y = p[NOSE][1]   # luôn dùng mũi để giá trị ổn định (tai lúc thấy lúc không)
        m = {
            "tilt": tilt(ls, rs),
            "head": self._head((sm[1] - head_y) / sw),  # đầu cao bao nhiêu so với vai
            "sw": self._sw(sw),
        }
        if pose.visible(L_HIP, R_HIP, min_vis=0.6):
            m["lateral"] = angle_from_up(midpoint(p[L_HIP], p[R_HIP]), sm)
        return m

    def calibrate(self, pose):
        """Ghi nhớ dáng ngồi thẳng hiện tại làm chuẩn."""
        if pose is None or not pose.visible(L_SHOULDER, R_SHOULDER, NOSE):
            return False
        self._head.reset()
        self._sw.reset()
        self.baseline = self._front_metrics(pose)
        return True

    def _classify(self, pose):
        if not pose.visible(L_SHOULDER, R_SHOULDER, min_vis=0.3):
            return None
        p = pose.points
        shoulder_w = dist(p[L_SHOULDER], p[R_SHOULDER])
        hips = pose.visible(L_HIP, R_HIP, min_vis=0.5)
        torso_len = dist(midpoint(p[L_SHOULDER], p[R_SHOULDER]), midpoint(p[L_HIP], p[R_HIP])) if hips else 0
        ear_gap = abs(pose.vis[L_EAR] - pose.vis[R_EAR])
        side_view = (hips and shoulder_w < 0.45 * torso_len) or (not hips and ear_gap > 0.4)

        if side_view:
            self.view = "side"
            s = pose.best_side(("ear", "shoulder"), min_vis=0.4)
            if s is None:
                return None
            neck = angle_from_up(s["shoulder"], s["ear"])
            torso = angle_from_up(s["hip"], s["shoulder"]) if s["_vis"]["hip"] >= 0.5 else None
            self.metrics = {"m_neck": neck, "m_torso": torso}
            self.angle = neck
            if torso is not None and torso > 20:
                return HUNCHED
            if neck > 40:
                return HEAD_DOWN
            return GOOD

        self.view = "front"
        if not pose.visible(NOSE, min_vis=0.5):
            return None
        m = self._front_metrics(pose)
        self.metrics = {"m_tilt": m["tilt"], "m_head": m["head"]}
        self.angle = m["tilt"]
        base = self.baseline or {"head": 0.55, "sw": None}
        if m["tilt"] > 8 or m.get("lateral", 0) > 10:
            return LEANING
        if base.get("sw") and m["sw"] < 0.88 * base["sw"] and m["head"] < 0.8 * base["head"]:
            return HUNCHED  # vai co lại + đầu đổ xuống so với dáng chuẩn
        if m["head"] < 0.65 * base["head"]:
            return HEAD_DOWN
        return GOOD

    # ------------------------------------------------------------------
    def update(self, pose, now):
        msgs = []
        dt = 0 if self._last_t is None else min(now - self._last_t, 1.0)
        self._last_t = now
        state = self._classify(pose) if pose else None
        if state is None:
            self.state = "-"
            self.fb_key = "fb_posture_missing"
            self._bad_since = None
            return msgs

        self.state = self.stage = state
        if state == GOOD:
            self.good_time += dt
            self.fb_key = "fb_posture_good"
            if self._alerted:
                msgs.append(("info", t("posture_fixed")))
                self._alerted = False
            self._bad_since = None
        else:
            self.bad_time += dt
            self.fb_key = f"alert_{state}"
            if self._bad_since is None:
                self._bad_since = now
            held = now - self._bad_since
            if held >= self.ALERT_AFTER and now - self._last_alert >= self.REPEAT_EVERY:
                self._last_alert = now
                self._alerted = True
                self.count += 1
                msgs.append(("tip", t(f"alert_{state}")))

        if now - self._sit_start >= self.BREAK_EVERY:
            self._sit_start = now
            msgs.append(("info", t("posture_break")))
        return msgs

    @property
    def good_ratio(self):
        total = self.good_time + self.bad_time
        return self.good_time / total if total > 0 else 0.0

    def summary(self):
        total = self.good_time + self.bad_time
        if total < 10:
            return ""
        return t("sum_posture", p=round(self.good_ratio * 100))
