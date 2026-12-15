"""Bộ não AI nhìn: hiểu bạn đang LÀM GÌ (không chỉ bắt chước) bằng mô hình Claude có thị giác.

Cách hoạt động:
- Mỗi khung hình, đo mức chuyển động của khung xương + bàn tay. Khi bạn làm một hành động
  (cử động rõ rồi dừng lại), giữ lại tối đa 4 ảnh nhỏ trải đều trong lúc cử động.
- Gửi các ảnh đó cho Claude kèm những gì bộ nhận diện trên máy đã thấy (cử chỉ, tay trái/phải).
  Claude trả về JSON: bạn đang làm gì, robot nên đáp lại bằng động tác nào, tay nào, và một câu phản hồi.
- Hỏi bằng giọng nói "mình đang làm gì?" thì gửi ngay khung hình hiện tại.

Chỉ chạy khi máy đã đăng nhập Anthropic (dùng chung với chatbot.py). Ảnh webcam được gửi lên Anthropic
để phân tích; bấm phím A để tắt / bật, hoặc chạy với --no-vision.
"""
import base64
import json
import queue
import threading

import cv2
import numpy as np

from i18n import get_lang
from pose_detector import L_ELBOW, L_SHOULDER, L_WRIST, NOSE, R_ELBOW, R_SHOULDER, R_WRIST

MODEL = "claude-opus-5-5"
COOLDOWN = 8.0          # giây tối thiểu giữa hai lần tự gửi ảnh
MOVE_ON, MOVE_OFF = 0.08, 0.03    # ngưỡng bắt đầu / kết thúc một hành động (độ dịch chuyển mỗi khung, theo cỡ người)
SNAP_EVERY = 0.3        # giây giữa hai ảnh chụp trong lúc cử động
MAX_SNAPS = 4
IMG_W = 512             # ảnh gửi đi được thu nhỏ cho nhanh và rẻ

SYSTEM = """Bạn là "mắt" và "bộ não" của Bin, một robot hình người 3D trên màn hình (đồ án Robotic & AI của \
sinh viên Việt Nam). Bạn nhận vài ảnh webcam liên tiếp (theo thứ tự thời gian) của người dùng đang làm một hành động, \
cùng ghi chú của bộ nhận diện trên máy. Nhiệm vụ: hiểu người đó ĐANG LÀM GÌ và chọn cách robot đáp lại cho phù hợp, \
như một người bạn thân thiện đứng đối diện.

Lưu ý về ảnh: ảnh đã được LẬT NHƯ GƯƠNG, nên tay ở NỬA TRÁI ảnh là tay TRÁI thật của người, tay ở nửa phải ảnh \
là tay PHẢI thật. Ghi chú của bộ nhận diện đã dùng tay trái/phải thật.

Chọn "robot_action" là một động tác có sẵn:
- wave: vẫy tay chào; bow: cúi chào; namaste: chắp tay chào; high_five: giơ tay đập tay
- thumbs_up / thumbs_down; victory: giơ chữ V; ily: "I love you"; ok: dấu OK; call: giả nghe điện thoại
- point_up: chỉ tay lên; fist_pump: nắm tay cổ vũ; cheer: giơ hai tay ăn mừng; clap: vỗ tay
- heart: vòng tay bắn tim; think: chống cằm suy nghĩ; shrug: nhún vai không biết; peekaboo: che mắt ú òa
- hands_on_head: ôm đầu; cross_arms: khoanh tay; nod: gật đầu; shake: lắc đầu
- none: không cần làm gì (người chỉ ngồi yên, chỉnh camera, gãi đầu, cử động vu vơ...)
Đáp lại cho HỢP NGỮ CẢNH chứ không nhất thiết bắt chước: ví dụ người vẫy tay chào -> wave; người giơ ly nước \
-> cheer hoặc thumbs_up; người ngáp/vươn vai -> cheer hoặc shrug; người buồn, ôm mặt -> nod hoặc heart để an ủi; \
người chỉ vào robot -> wave hoặc nod; người giơ đồ vật lên khoe -> thumbs_up.
"side": tay robot dùng để đáp lại — trùng tay thật người đó đã dùng (left/right); không rõ thì "right".
"description": mô tả ngắn hành động của người dùng, bắt đầu bằng "Bạn đang" (tiếng Việt) hoặc "You are" \
(tiếng Anh), tối đa 15 từ.
"reply": câu robot nói lại, thân thiện, tự nhiên, tối đa 20 từ, không emoji, xưng "mình" gọi "bạn".
Dùng ngôn ngữ ghi trong ghi chú (vi = tiếng Việt, en = tiếng Anh).
Nếu ảnh mờ hoặc không có người, đặt "understood" = false, "robot_action" = "none".
Không nhận xét về ngoại hình, tuổi, giới tính hay danh tính của người trong ảnh."""

ACTIONS = ["wave", "bow", "namaste", "high_five", "thumbs_up", "thumbs_down", "victory", "ily", "ok", "call",
           "point_up", "fist_pump", "cheer", "clap", "heart", "think", "shrug", "peekaboo", "hands_on_head",
           "cross_arms", "nod", "shake", "none"]

SCHEMA = {
    "type": "object",
    "properties": {
        "understood": {"type": "boolean"},
        "description": {"type": "string"},
        "robot_action": {"type": "string", "enum": ACTIONS},
        "side": {"type": "string", "enum": ["left", "right"]},
        "reply": {"type": "string"},
    },
    "required": ["understood", "description", "robot_action", "side", "reply"],
    "additionalProperties": False,
}

KEYS = (NOSE, L_SHOULDER, R_SHOULDER, L_ELBOW, R_ELBOW, L_WRIST, R_WRIST)


def _jpeg(frame):
    h, w = frame.shape[:2]
    small = cv2.resize(frame, (IMG_W, int(h * IMG_W / w)))
    ok, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 70])
    return base64.standard_b64encode(buf.tobytes()).decode("ascii") if ok else None


class VisionBrain:
    def __init__(self, bot, enabled=True):
        self.bot = bot                       # ChatBot: dùng chung client và trạng thái đăng nhập
        self.enabled = enabled
        self.busy = False
        self.results = queue.Queue()         # (kết quả dict, có phải câu hỏi bằng giọng nói không)
        self.last_error = None
        self._prev = None                    # điểm mốc khung trước (đã chuẩn hoá)
        self._moving = False
        self._hot = 0
        self._move_start = 0.0
        self._quiet_since = None
        self._snaps = []                     # (thời điểm, ảnh base64)
        self._last_snap = 0.0
        self._last_sent = -99.0
        self._notes = []                     # (thời điểm, ghi chú) từ bộ nhận diện trên máy

    @property
    def ready(self):
        return self.enabled and self.bot.client is not None and self.bot.status in ("ready", "busy")

    @property
    def status(self):
        if not self.enabled:
            return "off"
        if self.bot.client is None or self.bot.status == "no_key":
            return "no_key"
        return "busy" if self.busy else "ready"

    def note(self, text, now):
        """Ghi lại điều bộ nhận diện trên máy vừa thấy (đưa vào bối cảnh cho AI)."""
        self._notes.append((now, text))
        self._notes = [(t, n) for t, n in self._notes if now - t <= 4.0]

    # ------------------------------------------------------------ đo chuyển động
    def _points(self, pose, hands, width):
        pts = []
        if pose is not None and pose.visible(L_SHOULDER, R_SHOULDER, min_vis=0.5):
            p = pose.points
            scale = max(np.hypot(p[L_SHOULDER][0] - p[R_SHOULDER][0], p[L_SHOULDER][1] - p[R_SHOULDER][1]), 1)
            pts = [(p[i][0] / scale, p[i][1] / scale) if pose.visible(i, min_vis=0.5) else None for i in KEYS]
        else:                                # ngồi sát camera: dùng bàn tay + mũi, chuẩn hoá theo bề rộng ảnh
            scale = width / 4
            if pose is not None and pose.visible(NOSE, min_vis=0.5):
                pts.append((pose.points[NOSE][0] / scale, pose.points[NOSE][1] / scale))
        for h in hands[:2]:
            pts.append((h.points[0][0] / (width / 4), h.points[0][1] / (width / 4)))
            pts.append((h.points[9][0] / (width / 4), h.points[9][1] / (width / 4)))
        return pts

    def _motion(self, pts):
        prev, self._prev = self._prev, pts
        if not prev or len(prev) != len(pts):
            return 0.0
        d = [np.hypot(a[0] - b[0], a[1] - b[1]) for a, b in zip(pts, prev) if a is not None and b is not None]
        return float(max(d)) if d else 0.0          # điểm cử động nhiều nhất (thường là bàn tay)

    def feed(self, frame, pose, hands, now):
        """Gọi mỗi khung hình. Tự gửi ảnh cho AI khi vừa xong một hành động."""
        if not self.ready:
            return
        person = pose is not None or hands
        m = self._motion(self._points(pose, hands, frame.shape[1])) if person else 0.0
        self._hot = self._hot + 1 if m > MOVE_ON else 0
        if not self._moving:
            if self._hot >= 2 and person:          # cử động rõ 2 khung liền (không phải nhiễu 1 khung)
                self._moving, self._move_start, self._quiet_since = True, now, None
                self._snaps = []
                self._last_snap = 0.0
        if self._moving:
            if now - self._last_snap >= SNAP_EVERY:
                img = _jpeg(frame)
                if img:
                    self._snaps.append((now, img))
                self._last_snap = now
            if m < MOVE_OFF:
                self._quiet_since = self._quiet_since or now
            else:
                self._quiet_since = None
            done = (self._quiet_since and now - self._quiet_since > 0.5) or now - self._move_start > 3.0
            if done:
                self._moving = False
                img = _jpeg(frame)                       # thêm khung kết thúc (tư thế giữ lại)
                if img:
                    self._snaps.append((now, img))
                long_enough = now - self._move_start >= 0.6
                if long_enough and not self.busy and now - self._last_sent >= COOLDOWN and len(self._snaps) >= 2:
                    self._send(self._pick(self._snaps), now, question=None)

    @staticmethod
    def _pick(snaps):
        if len(snaps) <= MAX_SNAPS:
            return [s for _, s in snaps]
        idx = np.linspace(0, len(snaps) - 1, MAX_SNAPS).round().astype(int)
        return [snaps[i][1] for i in idx]

    def ask_now(self, frame, question, now):
        """Câu hỏi bằng giọng nói ("mình đang làm gì?"): gửi ngay khung hình hiện tại (+ ảnh gần nhất)."""
        if not self.ready or self.busy:
            return False
        imgs = [s for _, s in self._snaps[-2:]] + [_jpeg(frame)]
        self._send([i for i in imgs if i], now, question=question)
        return True

    # ------------------------------------------------------------ gọi Claude
    def _send(self, images, now, question):
        self.busy = True
        self._last_sent = now
        notes = "; ".join(n for _, n in self._notes) or "không có"
        text = (f"[Ghi chú] ngôn ngữ: {get_lang()}; bộ nhận diện trên máy vừa thấy: {notes}. "
                f"{len(images)} ảnh theo thứ tự thời gian.")
        if question:
            text += f' Người dùng vừa hỏi bằng giọng nói: "{question}" — hãy trả lời câu đó trong "reply".'
        content = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": img}}
                   for img in images] + [{"type": "text", "text": text}]
        threading.Thread(target=self._worker, args=(content, question), daemon=True).start()

    def _worker(self, content, question):
        a = self.bot._anthropic
        try:
            response = self.bot.client.beta.messages.create(
                model=MODEL,
                max_tokens=2048,
                system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
                output_config={"effort": "low",
                               "format": {"type": "json_schema", "schema": SCHEMA}},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                messages=[{"role": "user", "content": content}],
            )
            if response.stop_reason == "refusal":
                self.last_error = "refusal"
                return
            text = next((b.text for b in response.content if b.type == "text"), "")
            data = json.loads(text)
            self.last_error = None
            self.results.put((data, question is not None))
        except (a.AuthenticationError, a.PermissionDeniedError, TypeError):
            self.bot.status = "no_key"
            self.last_error = "auth"
        except a.APIConnectionError:
            self.last_error = "network"
        except a.RateLimitError:
            self.last_error = "busy"
        except a.APIStatusError as e:
            self.last_error = "error"
            print(f"[AI nhìn] Lỗi {e.status_code}: {e.message}")
        except (json.JSONDecodeError, StopIteration) as e:
            self.last_error = "error"
            print(f"[AI nhìn] Không đọc được kết quả: {e}")
        finally:
            self.busy = False
