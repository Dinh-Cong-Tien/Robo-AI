"""Công cụ vẽ giao diện. OpenCV không hiển thị được tiếng Việt có dấu nên chữ và
các khối bo góc được vẽ bằng Pillow với font hệ thống (Segoe UI / Arial).

Cách dùng: gọi rect()/text()/circle() để ghi nhận lệnh vẽ (theo thứ tự),
rồi flush(frame) để vẽ tất cả lên khung hình BGR trong một lần."""
import os
import re

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT_CANDIDATES = [
    r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf",
]
FONT_BOLD_CANDIDATES = [
    r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]

# Font cho các chữ viết mà Segoe UI / Arial không có (dùng khi hiển thị câu phiên dịch)
SCRIPT_FONTS = [
    (re.compile(r"[\u3040-\u30ff\u31f0-\u31ff]"),                       # chữ Nhật (kana)
     [r"C:\Windows\Fonts\meiryo.ttc", r"C:\Windows\Fonts\msgothic.ttc", r"C:\Windows\Fonts\NotoSansJP-VF.ttf"]),
    (re.compile(r"[\u1100-\u11ff\u3130-\u318f\uac00-\ud7af]"),          # chữ Hàn
     [r"C:\Windows\Fonts\malgun.ttf"]),
    (re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]"),                       # chữ Hán (Trung)
     [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\msgothic.ttc"]),
    (re.compile(r"[\u0e00-\u0e7f]"),                                      # chữ Thái
     [r"C:\Windows\Fonts\LEELAWAD.TTF", r"C:\Windows\Fonts\tahoma.ttf"]),
]

# Bảng màu (RGB)
WHITE = (240, 244, 250)
TEXT = (226, 231, 240)
MUTED = (140, 150, 170)
GRAY = MUTED
GREEN = (72, 210, 120)
RED = (255, 95, 95)
YELLOW = (255, 206, 84)
CYAN = (88, 196, 255)
BG = (14, 17, 24)
CARD = (25, 30, 41)
CARD_2 = (34, 40, 55)
BORDER = (46, 54, 72)


def _find(cands):
    for p in cands:
        if os.path.exists(p):
            return p
    return None


class Hud:
    def __init__(self):
        self._regular = _find(FONT_CANDIDATES)
        self._bold = _find(FONT_BOLD_CANDIDATES) or self._regular
        self._fonts = {}
        self._ops = []

    def _font(self, size, bold, text=""):
        path = self._bold if bold else self._regular
        for pattern, cands in SCRIPT_FONTS:
            if pattern.search(text):
                path = _find(cands) or path
                break
        key = (size, path)
        if key not in self._fonts:
            self._fonts[key] = ImageFont.truetype(path, size) if path else ImageFont.load_default()
        return self._fonts[key]

    # ------------------------------------------------------------ lệnh vẽ
    @staticmethod
    def panel(frame, x1, y1, x2, y2, color=(20, 20, 20), alpha=0.6):
        """Khối nền trong suốt vẽ ngay bằng OpenCV (màu BGR)."""
        h, w = frame.shape[:2]
        x1, y1, x2, y2 = max(0, x1), max(0, y1), min(w, x2), min(h, y2)
        if x2 <= x1 or y2 <= y1:
            return
        roi = frame[y1:y2, x1:x2]
        overlay = np.full_like(roi, color)
        cv2.addWeighted(overlay, alpha, roi, 1 - alpha, 0, roi)

    def rect(self, x1, y1, x2, y2, fill=CARD, radius=14, outline=None, width=1):
        self._ops.append(("rect", (x1, y1, x2, y2), fill, radius, outline, width))

    def circle(self, cx, cy, r, fill):
        self._ops.append(("circle", (cx - r, cy - r, cx + r, cy + r), fill))

    def shape(self, kind, *args, **kw):
        """Hình bất kỳ của Pillow ImageDraw: "line", "arc", "ellipse", "polygon"..."""
        self._ops.append(("shape", kind, args, kw))

    def text(self, s, xy, size=22, color=TEXT, bold=False, anchor="la"):
        if s:
            self._ops.append(("text", s, xy, size, color, bold, anchor))

    def pill(self, x, y, label, color, size=16, bg=CARD_2, dot=True):
        """Nhãn bo tròn có chấm màu. Trả về toạ độ x kết thúc."""
        w = int(self.text_width(label, size)) + (34 if dot else 20)
        h = size + 14
        self.rect(x, y, x + w, y + h, bg, radius=h // 2)
        tx = x + 10
        if dot:
            self.circle(x + 14, y + h // 2, 5, color)
            tx = x + 26
        self.text(label, (tx, y + h // 2), size, color if not dot else TEXT, anchor="lm")
        return x + w

    # ------------------------------------------------------------ đo chữ
    def text_width(self, s, size=22, bold=False):
        return self._font(size, bold, s).getlength(s)

    def wrap(self, s, max_width, size=22, bold=False, max_lines=3):
        """Ngắt dòng theo bề rộng. Ngôn ngữ không có dấu cách (Nhật, Trung...) ngắt theo ký tự."""
        tokens = s.split(" ") if " " in s else list(s)
        sep = " " if " " in s else ""
        lines, cur = [], ""
        for tok in tokens:
            trial = f"{cur}{sep}{tok}" if cur else tok
            if self.text_width(trial, size, bold) <= max_width:
                cur = trial
            else:
                if cur:
                    lines.append(cur)
                cur = tok
        if cur:
            lines.append(cur)
        if len(lines) > max_lines:
            lines = lines[:max_lines]
            lines[-1] = lines[-1][: max(0, len(lines[-1]) - 1)] + "…"
        return lines

    # ------------------------------------------------------------ vẽ ra khung hình
    def flush(self, frame):
        if not self._ops:
            return frame
        img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        draw = ImageDraw.Draw(img)
        for op in self._ops:
            if op[0] == "rect":
                _, box, fill, radius, outline, width = op
                draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)
            elif op[0] == "shape":
                getattr(draw, op[1])(*op[2], **op[3])
            elif op[0] == "circle":
                draw.ellipse(op[1], fill=op[2])
            else:
                _, s, xy, size, color, bold, anchor = op
                draw.text(xy, s, font=self._font(size, bold, s), fill=color, anchor=anchor)
        self._ops.clear()
        frame[:] = cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)
        return frame
