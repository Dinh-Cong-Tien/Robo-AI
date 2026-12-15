"""Vẽ giao diện lên khung hình. OpenCV không hiển thị được tiếng Việt có dấu
nên chữ được vẽ bằng Pillow với font hệ thống (Segoe UI / Arial)."""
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

WHITE = (255, 255, 255)
GREEN = (80, 220, 100)
RED = (255, 90, 90)
YELLOW = (255, 210, 60)
GRAY = (190, 190, 190)
CYAN = (90, 210, 255)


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
        self._texts = []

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

    @staticmethod
    def panel(frame, x1, y1, x2, y2, color=(20, 20, 20), alpha=0.6):
        h, w = frame.shape[:2]
        x1, y1, x2, y2 = max(0, x1), max(0, y1), min(w, x2), min(h, y2)
        if x2 <= x1 or y2 <= y1:
            return
        roi = frame[y1:y2, x1:x2]
        overlay = np.full_like(roi, color)
        cv2.addWeighted(overlay, alpha, roi, 1 - alpha, 0, roi)

    def text(self, s, xy, size=22, color=WHITE, bold=False, anchor="la"):
        """Ghi nhận chữ cần vẽ (màu RGB). Gọi flush() để vẽ tất cả một lần."""
        self._texts.append((s, xy, size, color, bold, anchor))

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

    def flush(self, frame):
        if not self._texts:
            return frame
        img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        draw = ImageDraw.Draw(img)
        for s, xy, size, color, bold, anchor in self._texts:
            draw.text(xy, s, font=self._font(size, bold, s), fill=color, anchor=anchor,
                      stroke_width=1 if size >= 30 else 0, stroke_fill=(0, 0, 0))
        self._texts.clear()
        frame[:] = cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)
        return frame
