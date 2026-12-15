"""SMART TRAINER: theo dõi tư thế (dáng ngồi) của người bằng thị giác máy tính,
có trợ lý giọng nói "Bin" (tiếng Việt mặc định, có tiếng Anh) phản hồi, nhận lệnh nói và phiên dịch.

Chạy:
    python main.py                       # webcam, tiếng Việt
    python main.py --lang en             # dùng tiếng Anh
    python main.py --no-translate        # tắt phiên dịch tự động khi mở
    python main.py --source video.mp4    # chạy trên file video
    python main.py --help                # xem tất cả tuỳ chọn
"""
import argparse
import csv
import datetime
import os
import sys
import time

os.environ.setdefault("GLOG_minloglevel", "2")       # ẩn bớt log của MediaPipe
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import cv2

from commands import parse
from hud import CYAN, GRAY, GREEN, Hud, RED, WHITE, YELLOW
from i18n import LANGS, get_lang, lang_info, set_lang, t
from pose_detector import PoseDetector, draw_skeleton
from posture import ALERT_KEYS, GOOD, PostureMonitor
from translator import Interpreter, lang_name
from voice import Listener, Speaker

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(HERE, "models", "pose_landmarker_full.task")
LOG_PATH = os.path.join(HERE, "logs", "sessions.csv")
WINDOW = "Smart Trainer"

class App:
    def __init__(self, args):
        self.args = args
        set_lang(args.lang)
        print(t("loading"))
        self.detector = PoseDetector(MODEL_PATH)
        self.mode = PostureMonitor()

        self.speaker = Speaker(enabled=not args.no_voice)
        self.interpreter = Interpreter(args.whisper_model)
        self.listener = Listener(self.speaker, self.interpreter)
        self.translation = None          # kết quả phiên dịch gần nhất
        self._tr_wanted = False          # người dùng có đang muốn bật phiên dịch không
        self.hud = Hud()

        self.running = True
        self.paused = False
        self.last_pose = None
        self.last_said = ""
        self.history = []                # các hiệp đã hoàn thành
        self.session_start = time.time()
        self._absent_since = None
        self._last_absent_warn = 0.0
        self._dark_since = None
        self.camera_dark = False
        self._last_unknown = 0.0
        self._fps = 0.0
        self.prefetch()

    def prefetch(self):
        """Tạo sẵn giọng đọc cho các câu hay dùng của ngôn ngữ hiện tại."""
        self.speaker.prefetch(
            [t(k) for k in ALERT_KEYS] + [t("posture_fixed"), self.mode.hint, t("greeting")])

    # ------------------------------------------------------------ giọng nói
    def say(self, text, kind="info"):
        self.last_said = text
        self.speaker.say(text, kind)

    def set_language(self, lang):
        if lang not in LANGS:
            return
        set_lang(lang)
        self.prefetch()
        self.say(t("lang_switched"), "priority")

    # ------------------------------------------------------------ phiên dịch
    def set_translation(self, on):
        """Bật/tắt chế độ phiên dịch: nói ngôn ngữ bất kỳ -> hiện + đọc bản dịch."""
        self._tr_wanted = on
        if not on:
            self.interpreter.enabled = False
            self.say(t("tr_off"), "priority")
            return
        if not self.listener.active:
            self.listener.start()

        def ready(ok):
            if not self._tr_wanted:      # đã tắt trong lúc đang tải mô hình
                return
            if ok:
                self.interpreter.enabled = True
                self.say(t("tr_on"), "priority")
            else:
                self.say(t("tr_load_fail"), "priority")

        if self.interpreter.model is None:
            self.say(t("tr_loading"), "priority")
        self.interpreter.load_async(on_ready=ready)

    def handle_event(self, kind, payload):
        if kind == "text":
            self.handle_text(payload)
        elif kind == "translation":
            payload["time"] = time.time()
            self.translation = payload
            print(f"[{payload['src']}] {payload['text']}  ->  {payload['translated']}")
            self.say(payload["translated"], "priority")
        elif kind == "translate_error":
            self.say(t("tr_error"), "priority")

    # ------------------------------------------------------------ theo dõi
    def record_current(self):
        """Lưu kết quả lượt theo dõi hiện tại vào lịch sử + file CSV."""
        m = self.mode
        text = m.summary()
        if not text:
            return
        duration = int(m.good_time + m.bad_time)
        value, note = round(m.good_ratio * 100), t("log_reminded", n=m.count)
        self.history.append(text)
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
        new = not os.path.exists(LOG_PATH)
        with open(LOG_PATH, "a", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["thoi_gian", "che_do", "phan_tram_dung_tu_the", "thoi_luong_giay", "ghi_chu"])
            w.writerow([datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), m.name, value, duration, note])
        m.reset()  # đã lưu thì xoá để không tính trùng

    def reset_mode(self):
        self.record_current()
        self.mode.reset()
        self.say(t("reset_done"), "priority")

    def calibrate(self):
        if self.mode.calibrate(self.last_pose):
            self.say(t("calib_ok"), "priority")
        else:
            self.say(t("calib_fail"), "priority")

    def summary_text(self):
        items = list(self.history)
        current = self.mode.summary()
        if current:
            items.append(current)
        minutes = int((time.time() - self.session_start) // 60)
        if not items:
            return t("summary_empty", m=minutes)
        return t("summary", items=", ".join(items), m=minutes)

    # ------------------------------------------------------------ lệnh nói
    def handle_text(self, text):
        print(f"[You] {text}")
        cmd, arg = parse(text)
        m = self.mode
        if cmd == "posture":
            self.say(m.hint, "priority")
        elif cmd == "translate_on":
            self.set_translation(True)
        elif cmd == "translate_off":
            self.set_translation(False)
        elif cmd == "lang_en":
            self.set_language("en")
        elif cmd == "lang_vi":
            self.set_language("vi")
        elif cmd == "count":
            self.say(t("count_posture", p=round(m.good_ratio * 100), n=m.count), "priority")
        elif cmd == "reset":
            self.reset_mode()
        elif cmd == "pause":
            self.paused = True
            self.say(t("paused"), "priority")
        elif cmd == "resume":
            self.paused = False
            self.say(t("resumed"), "priority")
        elif cmd == "calibrate":
            self.calibrate()
        elif cmd == "summary":
            self.say(self.summary_text(), "priority")
        elif cmd == "time":
            now = datetime.datetime.now()
            minutes = int((time.time() - self.session_start) // 60)
            self.say(t("time_now", h=now.hour, mi=now.minute, m=minutes), "priority")
        elif cmd == "help":
            self.say(t("help"), "priority")
        elif cmd == "hello":
            self.say(f"{t('greeting')} {t('ask_what')}", "priority")
        elif cmd == "quit":
            self.running = False
        elif time.time() - self._last_unknown > 15:
            self._last_unknown = time.time()
            self.say(t("unknown"))

    def handle_key(self, key):
        if ord("A") <= key <= ord("Z"):
            key += 32                    # bật Caps Lock vẫn dùng phím tắt được
        if key in (ord("q"), 27):
            self.running = False
        elif key == ord("r"):
            self.reset_mode()
        elif key == ord("c"):
            self.calibrate()
        elif key == ord(" "):
            self.paused = not self.paused
        elif key == ord("s"):
            self.say(self.summary_text(), "priority")
        elif key == ord("t"):
            self.set_translation(not self._tr_wanted)
        elif key == ord("l"):
            self.set_language("en" if get_lang() == "vi" else "vi")
        elif key == ord("v"):
            self.speaker.enabled = not self.speaker.enabled
            self.speaker.status = "s_on" if self.speaker.enabled else "s_off"
        elif key == ord("m"):
            if self.listener.active:
                self.listener.stop()
            else:
                self.listener.start()

    # ------------------------------------------------------------ vẽ
    def draw(self, frame, pose):
        m, hud = self.mode, self.hud
        h, w = frame.shape[:2]

        # Khung xương: xanh khi ngồi đúng, đỏ khi sai tư thế
        color = (100, 220, 80) if m.state == GOOD else (80, 80, 255) if m.state != "-" else (255, 255, 255)
        draw_skeleton(frame, pose, color)

        # Bảng thông tin bên trái
        hud.panel(frame, 0, 0, 430, 200)
        hud.text(m.name.upper(), (16, 8), 26, CYAN, bold=True)
        c = GREEN if m.state == GOOD else RED if m.state != "-" else GRAY
        hud.text(m.state_label, (16, 42), 44, c, bold=True)
        view = t(f"view_{m.view}") if m.view != "-" else "-"
        hud.text(f"{t('ui_view')}: {view}" + (f"  •  {t('ui_calibrated')}" if m.baseline else ""),
                 (16, 104), 20, WHITE)
        hud.text(f"{t('ui_good_ratio')}: {round(m.good_ratio * 100)}%   •   {t('ui_reminded', n=m.count)}",
                 (16, 132), 20, WHITE)
        detail = "   ".join(f"{t(k)}: {v:.0f}°" if k != "m_head" else f"{t(k)}: {v:.2f}"
                           for k, v in m.metrics.items() if v is not None)
        hud.text(detail, (16, 162), 18, GRAY)

        # Trạng thái hệ thống bên phải
        hud.panel(frame, w - 330, 0, w, 176)
        hud.text(f"{t('ui_lang')}: {lang_info()['label']}", (w - 315, 10), 20, CYAN)
        hud.text(f"{t('ui_voice')}: {t(self.speaker.status)}", (w - 315, 38), 20,
                 GREEN if self.speaker.status == "s_on" else RED)
        hud.text(f"{t('ui_mic')}: {t(self.listener.status)}", (w - 315, 66), 20,
                 GREEN if self.listener.status == "s_listening" else RED)
        tr_on = self._tr_wanted
        tr_status = self.interpreter.status if tr_on else "idle"
        hud.text(f"{t('ui_translate')}: {t('tr_st_' + tr_status)}", (w - 315, 94), 20,
                 GREEN if tr_on else GRAY)
        hud.text(f"FPS: {self._fps:.0f}", (w - 315, 122), 20, WHITE)
        if self.paused:
            hud.text(t("ui_paused"), (w - 315, 146), 22, YELLOW, bold=True)

        # Khung phiên dịch: câu gốc (ngôn ngữ bất kỳ) + bản dịch
        if tr_on:
            y0 = h - 125 - 230
            hud.panel(frame, 0, y0, w, h - 125, (40, 25, 10), 0.75)
            hud.text(t("ui_tr_title"), (16, y0 + 8), 22, CYAN, bold=True)
            tr = self.translation
            if tr:
                hud.text(t("ui_tr_detected", lname=lang_name(tr["src"])), (16, y0 + 40), 18, GRAY)
                for i, line in enumerate(hud.wrap(tr["text"], w - 40, 24, max_lines=2)):
                    hud.text(line, (16, y0 + 62 + i * 30), 24, WHITE)
                hud.text(t("ui_tr_result", lname=lang_name(get_lang())), (16, y0 + 124), 18, GRAY)
                for i, line in enumerate(hud.wrap(tr["translated"], w - 40, 28, bold=True, max_lines=2)):
                    hud.text(line, (16, y0 + 146 + i * 36), 28, YELLOW, bold=True)
            else:
                hud.text(t("ui_tr_hint"), (16, y0 + 70), 26, GRAY)

        # Thanh dưới: nhận xét + hội thoại + phím tắt
        hud.panel(frame, 0, h - 125, w, h, alpha=0.65)
        fb = t("cam_dark") if self.camera_dark else (m.feedback or (t("ui_no_person") if pose is None else ""))
        fb = hud.wrap(fb, w - 32, 28, bold=True, max_lines=1)[0] if fb else ""
        fb_color = RED if self.camera_dark else GREEN if m.fb_key == "fb_posture_good" else YELLOW
        hud.text(fb, (16, h - 118), 28, fb_color, bold=True)
        you = f"{t('ui_you')}: "
        hud.text(you, (16, h - 78), 18, GRAY)   # vẽ riêng vì câu nói có thể là chữ Nhật/Hàn...
        hud.text(self.listener.last_heard[:120], (16 + hud.text_width(you, 18), h - 78), 18, GRAY)
        hud.text(f"Bin: {self.last_said}"[:140], (16, h - 54), 18, CYAN)
        hud.text(t("ui_keys"), (16, h - 26), 15, GRAY)
        hud.flush(frame)

    # ------------------------------------------------------------ vòng lặp chính
    def run(self):
        a = self.args
        src = int(a.source) if str(a.source).isdigit() else a.source
        is_cam = isinstance(src, int)
        cap = cv2.VideoCapture(src, cv2.CAP_DSHOW) if is_cam and os.name == "nt" else cv2.VideoCapture(src)
        if not cap.isOpened():
            print(f"Không mở được camera / video: {a.source}  (Cannot open video source)")
            print("Hãy kiểm tra camera có đang bị ứng dụng khác dùng không, hoặc thử --source 1")
            self.speaker.close()
            return
        if is_cam:
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        fps_src = cap.get(cv2.CAP_PROP_FPS) or 30

        if not a.no_mic:
            self.listener.start()
        if not a.no_display:
            cv2.namedWindow(WINDOW, cv2.WINDOW_NORMAL)
        self.say(t("greeting"), "priority")
        if not a.no_translate:
            self.set_translation(True)       # mở lên là phiên dịch ngay: nói ngoại ngữ -> dịch sang tiếng Việt
        else:
            self.say(self.mode.hint, "priority")

        writer = None
        frame_idx, t0, tick = 0, time.time(), time.time()
        last_frame = None
        while self.running:
            if self.paused and not is_cam and last_frame is not None:
                frame = last_frame.copy()            # video file: đứng hình khi tạm dừng
            else:
                ok, frame = cap.read()
                if not ok:
                    if is_cam:
                        print("Cannot read frame from camera.")
                    break
                frame_idx += 1
                if is_cam:
                    frame = cv2.flip(frame, 1)       # lật gương cho dễ nhìn
                scale = a.width / frame.shape[1]
                frame = cv2.resize(frame, (a.width, int(frame.shape[0] * scale)))
                last_frame = frame.copy()

            ts_ms = (time.time() - t0) * 1000 if is_cam else frame_idx * 1000 / fps_src
            now = time.time() if is_cam else t0 + ts_ms / 1000
            pose = self.detector.process(frame, ts_ms)
            self.last_pose = pose

            if not self.paused:
                for kind, text in self.mode.update(pose, now):
                    self.say(text, kind)

            # Camera trả về hình đen (bị che / bị tắt / ứng dụng khác chiếm)
            if is_cam and cv2.resize(frame, (32, 18)).mean() < 6:
                self._dark_since = self._dark_since or time.time()
                if time.time() - self._dark_since > 3 and not self.camera_dark:
                    self.camera_dark = True
                    self.say(t("cam_dark"), "priority")
            else:
                self._dark_since = None
                self.camera_dark = False

            # Nhắc khi không thấy người quá lâu
            if self.camera_dark:
                self._absent_since = None
            elif pose is None and not self.paused:
                self._absent_since = self._absent_since or time.time()
                if time.time() - self._absent_since > 6 and time.time() - self._last_absent_warn > 25:
                    self._last_absent_warn = time.time()
                    self.say(t("absent"))
            else:
                self._absent_since = None

            while not self.listener.events.empty():
                self.handle_event(*self.listener.events.get())

            dt = time.time() - tick
            tick = time.time()
            self._fps = 0.9 * self._fps + 0.1 * (1 / dt if dt > 0 else 0)

            if not a.no_display or a.save:
                self.draw(frame, pose)
            if a.save:
                if writer is None:
                    os.makedirs(os.path.dirname(os.path.abspath(a.save)) or ".", exist_ok=True)
                    writer = cv2.VideoWriter(a.save, cv2.VideoWriter_fourcc(*"mp4v"),
                                             fps_src if not is_cam else 20, (frame.shape[1], frame.shape[0]))
                writer.write(frame)
            if not a.no_display:
                if frame_idx == 1 or (self.paused and last_frame is None):
                    # Thu nhỏ cửa sổ cho vừa màn hình (video dọc có thể rất cao)
                    fh, fw = frame.shape[:2]
                    k = min(1.0, 900 / fh, 1600 / fw)
                    cv2.resizeWindow(WINDOW, int(fw * k), int(fh * k))
                cv2.imshow(WINDOW, frame)
                key = cv2.waitKey(1) & 0xFF
                if key != 255:
                    self.handle_key(key)
                if cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
                    self.running = False
            if a.max_frames and frame_idx >= a.max_frames:
                break

        # Kết thúc
        self.record_current()
        self.say(f"{self.summary_text()} {t('goodbye')}", "priority")
        self.listener.stop()
        cap.release()
        if writer:
            writer.release()
        cv2.destroyAllWindows()
        self.speaker.wait_until_done(timeout=12)
        self.speaker.close()
        self.detector.close()
        print(f"Log: {LOG_PATH}")


def main():
    p = argparse.ArgumentParser(description="Smart Trainer: theo dõi tư thế + trợ lý giọng nói + phiên dịch (vi/en)")
    p.add_argument("--source", default="0", help="0 = webcam (1, 2... cho camera khác) hoặc đường dẫn file video")
    p.add_argument("--lang", default="vi", choices=list(LANGS), help="Ngôn ngữ: vi (mặc định) hoặc en")
    p.add_argument("--no-translate", action="store_true",
                   help="Không tự bật phiên dịch khi mở (mặc định: bật sẵn)")
    p.add_argument("--translate", action="store_true", help=argparse.SUPPRESS)  # giữ tương thích, đã bật mặc định
    p.add_argument("--whisper-model", default="base", choices=["tiny", "base", "small", "medium"],
                   help="Mô hình Whisper cho phiên dịch (lớn hơn = chính xác hơn nhưng chậm hơn)")
    p.add_argument("--width", type=int, default=1280, help="Chiều rộng khung hình xử lý/hiển thị")
    p.add_argument("--no-voice", action="store_true", help="Tắt giọng nói")
    p.add_argument("--no-mic", action="store_true", help="Tắt nhận lệnh bằng giọng nói")
    p.add_argument("--save", default=None, help="Lưu video kết quả ra file .mp4")
    p.add_argument("--no-display", action="store_true", help="Không mở cửa sổ (dùng để kiểm thử)")
    p.add_argument("--max-frames", type=int, default=0, help="Dừng sau N khung hình (kiểm thử)")
    App(p.parse_args()).run()


if __name__ == "__main__":
    main()
