"""Giao diện 1600x900:

    ┌──────────────────── thanh tiêu đề + trạng thái ─────────────────────────┐
    │ ┌──────────── robot hình người 3D (MuJoCo) ──────────────┐ ┌── camera của bạn ──┐ │
    │ │                                             │ ├── cử chỉ ──────────┤ │
    │ │                                             │ ├── hội thoại ───────┤ │
    │ │   [khung phiên dịch nổi ở dưới]             │ ├── phím tắt ────────┤ │
    │ └─────────────────────────────────────────────┘ └────────────────────┘ │
    └──────────────────────────────────────────────────────────────────────────┘
"""
import cv2
import numpy as np

from hud import BG, BORDER, CARD, CARD_2, CYAN, GREEN, Hud, MUTED, RED, TEXT, WHITE, YELLOW
from i18n import get_lang, lang_info, t
from translator import lang_name

W, H = 1600, 900
PAD = 20
HEADER_H = 64
SIDE_W = 420
SIM = (PAD, HEADER_H + 12, W - PAD - SIDE_W - 20, H - PAD)            # 1120 x 804
SX1, SX2 = SIM[2] + 20, W - PAD
CAM = (SX1, SIM[1], SX2, SIM[1] + 236)                                 # 16:9
GESTURE = (SX1, CAM[3] + 14, SX2, CAM[3] + 14 + 214)
KEYS = (SX1, H - PAD - 92, SX2, H - PAD)
CHAT = (SX1, GESTURE[3] + 14, SX2, KEYS[1] - 14)
SIM_SIZE = (SIM[2] - SIM[0], SIM[3] - SIM[1])                           # (w, h) cho bộ dựng hình


def _bgr(rgb):
    return rgb[::-1]


class Dashboard:
    def __init__(self):
        self.hud = Hud()
        self.base = np.full((H, W, 3), _bgr(BG), np.uint8)
        self.r = r = 14
        m = np.zeros((2 * r, 2 * r), np.uint8)
        cv2.circle(m, (r, r), r, 255, -1, cv2.LINE_AA)
        m = (m.astype(np.float32) / 255)[..., None]
        self.corners = [m[:r, :r], m[:r, r:], m[r:, :r], m[r:, r:]]
        self.bg_corner = np.full((r, r, 3), _bgr(BG), np.float32)

    # ------------------------------------------------------------------
    def render(self, app, frame, sim_rgb):
        canvas = self.base.copy()
        self._place(canvas, SIM, cv2.cvtColor(sim_rgb, cv2.COLOR_RGB2BGR))
        self._place(canvas, CAM, frame)
        self._header(app)
        self._sim_overlay(canvas, app)
        self._camera_overlay(canvas, app)
        self._gesture(app)
        self._chat(app)
        self._keys()
        self.hud.flush(canvas)
        return canvas

    def _place(self, canvas, box, img):
        """Đặt ảnh vừa khung (giữ tỉ lệ, cắt bớt phần thừa) và bo góc."""
        x1, y1, x2, y2 = box
        bw, bh = x2 - x1, y2 - y1
        fh, fw = img.shape[:2]
        k = max(bw / fw, bh / fh)
        nw, nh = max(bw, int(fw * k)), max(bh, int(fh * k))
        if (nw, nh) != (fw, fh):
            img = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_LINEAR)
        ox, oy = (nw - bw) // 2, (nh - bh) // 2
        canvas[y1:y2, x1:x2] = img[oy:oy + bh, ox:ox + bw]
        r = self.r
        for (cy, cx), m in zip(((y1, x1), (y1, x2 - r), (y2 - r, x1), (y2 - r, x2 - r)), self.corners):
            roi = canvas[cy:cy + r, cx:cx + r]
            roi[:] = (roi * m + self.bg_corner * (1 - m)).astype(np.uint8)

    # ------------------------------------------------------------------ tiêu đề
    def _header(self, app):
        hud = self.hud
        hud.text("ROBO-AI", (PAD, HEADER_H // 2 + 4), 28, CYAN, bold=True, anchor="lm")
        hud.text(t("app_subtitle"), (PAD + hud.text_width("ROBO-AI", 28, True) + 16, HEADER_H // 2 + 6),
                 17, MUTED, anchor="lm")
        tr_status = app.interpreter.status if app._tr_wanted else "idle"
        chips = [
            (lang_info()["label"], CYAN),
            (f"{t('ui_voice')}: {t(app.speaker.status)}", GREEN if app.speaker.status == "s_on" else RED),
            (f"{t('ui_mic')}: {t(app.listener.status)}", GREEN if app.listener.status == "s_listening" else RED),
            (f"{t('ui_translate')}: {t('tr_st_' + tr_status)}",
             YELLOW if tr_status in ("loading", "busy") else GREEN if app._tr_wanted else MUTED),
            (f"AI: {t('ai_st_' + app.bot.status)}",
             YELLOW if app.bot.status == "busy" else GREEN if app.bot.status == "ready"
             else RED if app.bot.status in ("no_key", "error") else MUTED),
            (f"{t('ui_eye')}: {t('eye_st_' + app.vision.status)}",
             YELLOW if app.vision.status == "busy" else GREEN if app.vision.status == "ready"
             else RED if app.vision.status == "no_key" else MUTED),
            (f"{app._fps:.0f} FPS", MUTED),
        ]
        widths = [hud.text_width(c[0], 15) + 34 for c in chips]
        x = W - PAD - sum(widths) - 8 * (len(chips) - 1)
        for (label, color), w in zip(chips, widths):
            hud.pill(int(x), 16, label, color, size=15)
            x += w + 8

    # ------------------------------------------------------------------ robot
    def _sim_overlay(self, canvas, app):
        hud, sim = self.hud, app.sim
        x1, y1, x2, y2 = SIM
        if sim.anim_name:
            status, color = t("rs_react", g=getattr(app, "_react_label", "") or sim.anim_name), YELLOW
        elif sim.status == "mimic":
            status, color = t("rs_follow"), GREEN
        else:
            status, color = t("rs_idle"), MUTED
        hud.panel(canvas, x1 + 16, y1 + 16, x1 + 98 + int(hud.text_width(status, 20, True)) + 18, y1 + 56,
                  (25, 25, 25), 0.55)
        hud.text("G1", (x1 + 30, y1 + 36), 15, MUTED, bold=True, anchor="lm")
        hud.circle(x1 + 66, y1 + 36, 6, color)
        hud.text(status, (x1 + 80, y1 + 36), 20, WHITE, bold=True, anchor="lm")
        mode = t("rs_mode_react" if app.react_mode else "rs_mode_mimic") + "  (B)"
        mx = x1 + 98 + int(hud.text_width(status, 20, True)) + 30
        hud.pill(mx, y1 + 24, mode, YELLOW if app.react_mode else CYAN, size=14)
        if sim.status == "mimic":
            x = x1 + 16
            for limb in ("head", "right_arm", "left_arm", "right_leg", "left_leg"):
                on = limb in sim.tracked
                x = hud.pill(x, y1 + 64, t("limb_" + limb), GREEN if on else MUTED, size=13) + 6

        msg, mcolor = None, YELLOW
        if app.camera_dark:
            msg, mcolor = t("cam_dark"), RED
        elif app.paused:
            msg = t("ui_paused")
        if msg:
            hud.panel(canvas, x1 + 16, y1 + 100, x2 - 16, y1 + 170, (15, 15, 15), 0.7)
            for i, line in enumerate(hud.wrap(msg, x2 - x1 - 80, 20, True, max_lines=2)):
                hud.text(line, ((x1 + x2) // 2, y1 + 122 + i * 26), 20, mcolor, bold=True, anchor="mm")
        self._translation(canvas, app)

    def _translation(self, canvas, app):
        """Khung phiên dịch nổi ở đáy khung robot."""
        hud = self.hud
        x1, _, x2, y2 = SIM
        if not app._tr_wanted:
            return
        tr = app.translation
        bx1, bx2, by2 = x1 + 16, x2 - 16, y2 - 16
        by1 = by2 - (150 if tr else 48)
        hud.panel(canvas, bx1, by1, bx2, by2, (24, 18, 12), 0.78)
        status = app.interpreter.status
        hud.text(t("ui_tr_title"), (bx1 + 18, by1 + 14), 14, MUTED, bold=True)
        hud.text(t("tr_st_" + status), (bx2 - 18, by1 + 14), 14,
                 YELLOW if status in ("loading", "busy") else GREEN, bold=True, anchor="ra")
        if not tr:
            hud.text(t("ui_tr_hint"), (bx1 + 130, by1 + 11), 18, TEXT)
            return
        nx = hud.pill(bx1 + 18, by1 + 38, lang_name(tr["src"]), CYAN, size=13)
        hud.text("→", (nx + 8, by1 + 51), 16, MUTED, anchor="lm")
        hud.pill(nx + 30, by1 + 38, lang_name(get_lang()), YELLOW, size=13)
        line = hud.wrap(tr["text"], bx2 - bx1 - 36, 19, max_lines=1)
        hud.text(line[0] if line else "", (bx1 + 18, by1 + 74), 19, TEXT)
        if tr.get("translated") is None:
            hud.text(t("tr_st_busy"), (bx1 + 18, by1 + 106), 24, MUTED, bold=True)
            return
        for l in hud.wrap(tr["translated"], bx2 - bx1 - 36, 24, bold=True, max_lines=1):
            hud.text(l, (bx1 + 18, by1 + 106), 24, YELLOW, bold=True)

    # ------------------------------------------------------------------ camera
    def _camera_overlay(self, canvas, app):
        hud, m = self.hud, app.mode
        x1, y1, x2, y2 = CAM
        hud.panel(canvas, x1 + 10, y1 + 10, x1 + 30 + int(hud.text_width(t("ui_camera"), 12, True)), y1 + 34,
                  (20, 20, 20), 0.55)
        hud.text(t("ui_camera"), (x1 + 20, y1 + 22), 12, WHITE, bold=True, anchor="lm")
        hud.circle(x2 - 22, y1 + 22, 5, RED)
        hud.text("LIVE", (x2 - 32, y1 + 22), 12, RED, bold=True, anchor="rm")
        if m.current:
            label = t("g_" + m.current)
            hud.panel(canvas, x1 + 10, y2 - 40, x1 + 40 + int(hud.text_width(label, 18, True)), y2 - 10,
                      (20, 20, 20), 0.6)
            hud.text(label, (x1 + 24, y2 - 25), 18, GREEN, bold=True, anchor="lm")

    # ------------------------------------------------------------------ thẻ
    def _card(self, box, title, right=None, right_color=MUTED):
        x1, y1, x2, y2 = box
        self.hud.rect(x1, y1, x2, y2, CARD, radius=16, outline=BORDER)
        self.hud.text(title, (x1 + 18, y1 + 14), 14, MUTED, bold=True)
        if right:
            self.hud.text(right, (x2 - 18, y1 + 14), 14, right_color, bold=True, anchor="ra")

    def _gesture(self, app):
        hud, m = self.hud, app.mode
        x1, y1, x2, y2 = GESTURE
        self._card(GESTURE, t("ui_gesture_title"), f"{m.total} {t('ui_total')}", MUTED)
        tx = x1 + 18
        if m.current:
            hud.text(t("g_" + m.current), (tx, y1 + 40), 30, GREEN, bold=True)
            hud.text(f"{round(m.score * 100)}%", (x2 - 18, y1 + 52), 16, TEXT, bold=True, anchor="ra")
            hud.rect(tx, y1 + 86, x2 - 18, y1 + 94, CARD_2, radius=4)
            hud.rect(tx, y1 + 86, max(tx + 8, int(tx + (x2 - 18 - tx) * m.score)), y1 + 94, GREEN, radius=4)
        else:
            hud.text(t("ui_no_gesture") if (app.hands or app.last_pose) else t("ui_no_hand"),
                     (tx, y1 + 46), 22, MUTED, bold=True)
        if m.hand_info:
            side, count = m.hand_info
            hand = t("ui_hand_" + side) if side in ("Left", "Right") else side
            hud.text(f"{hand}  ·  {count} {t('ui_fingers')}", (tx, y1 + 108), 16, TEXT)
        top = sorted(((n, g) for g, n in m.counts.items() if n), reverse=True)[:6]
        x, y = tx, y1 + 140
        for n, g in top:
            label = f"{t('g_' + g)} ×{n}"
            w = int(hud.text_width(label, 13)) + 20
            if x + w > x2 - 16:
                x, y = tx, y + 30
            if y > y2 - 30:
                break
            hud.pill(x, y, label, MUTED, size=13, dot=False)
            x += w + 6

    def _chat(self, app):
        hud = self.hud
        x1, y1, x2, y2 = CHAT
        self._card(CHAT, t("ui_chat"))
        maxw = int((x2 - x1) * 0.82)
        y = y2 - 12
        for who, text in reversed(list(app.chat)):
            lines = hud.wrap(text, maxw - 24, 15, max_lines=3)
            bh = 12 + 20 * len(lines) + 18
            if y - bh < y1 + 40:
                break
            bw = int(max(hud.text_width(l, 15) for l in lines)) + 24
            bw = max(bw, int(hud.text_width(t("ui_you"), 11, True)) + 24)
            if who == "you":
                bx2, bx1, fill, name, ncolor = x2 - 14, x2 - 14 - bw, (40, 70, 110), t("ui_you"), (170, 205, 255)
            else:
                bx1, bx2, fill, name, ncolor = x1 + 14, x1 + 14 + bw, CARD_2, "Bin", CYAN
            hud.rect(bx1, y - bh, bx2, y, fill, radius=11)
            hud.text(name, (bx1 + 12, y - bh + 7), 11, ncolor, bold=True)
            for i, l in enumerate(lines):
                hud.text(l, (bx1 + 12, y - bh + 23 + i * 20), 15, TEXT)
            y -= bh + 8
        if not app.chat:
            hud.text(t("ui_chat_empty"), ((x1 + x2) // 2, (y1 + y2) // 2), 15, MUTED, anchor="mm")

    def _keys(self):
        hud = self.hud
        x1, y1, x2, y2 = KEYS
        self._card(KEYS, t("ui_keys_title"))
        x, y = x1 + 18, y1 + 38
        for key, label in t("keys_list"):
            kw = int(hud.text_width(key, 12, True)) + 12
            lw = int(hud.text_width(label, 13))
            if x + kw + 6 + lw > x2 - 14:
                x, y = x1 + 18, y + 26
            hud.rect(x, y, x + kw, y + 21, CARD_2, radius=5, outline=BORDER)
            hud.text(key, (x + kw // 2, y + 10), 12, WHITE, bold=True, anchor="mm")
            hud.text(label, (x + kw + 5, y + 10), 13, MUTED, anchor="lm")
            x += kw + lw + 16
