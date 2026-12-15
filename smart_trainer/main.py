"""ROBO-AI: robot "Bin" (tiếng Việt mặc định, có tiếng Anh):
robot hình người 3D (MuJoCo, Unitree G1) bắt chước cơ thể, bàn tay và cử chỉ của người qua webcam,
phiên dịch giọng nói, trả lời câu hỏi (tra cứu Internet).

Chạy:
    python main.py                       # webcam, tiếng Việt
    python main.py --lang en             # dùng tiếng Anh
    python main.py --no-translate        # tắt phiên dịch tự động khi mở
    python main.py --source video.mp4    # chạy trên file video
    python main.py --help                # xem tất cả tuỳ chọn
"""
import argparse
import collections
import csv
import datetime
import math
import os
import sys
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor

os.environ.setdefault("GLOG_minloglevel", "2")       # ẩn bớt log của MediaPipe
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import cv2

import assistant
import smalltalk
from chatbot import ChatBot
from commands import ALWAYS_COMMAND, is_question, parse
from i18n import LANGS, get_lang, set_lang, t
from pose_detector import L_SHOULDER, L_WRIST, NOSE, R_SHOULDER, R_WRIST, PoseDetector, draw_skeleton
from gestures import GESTURES, GestureDetector, GestureMonitor, draw_hands
from humanoid_sim import HumanoidSim
from translator import Interpreter
from ui import H as UI_H, SIM_SIZE, W as UI_W, Dashboard
from voice import Listener, Speaker


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(HERE, "models", "pose_landmarker_{}.task")
GESTURE_MODEL = os.path.join(HERE, "models", "gesture_recognizer.task")
LOG_PATH = os.path.join(HERE, "logs", "gestures.csv")
PHOTO_DIR = os.path.join(HERE, "captures")
WINDOW = "Robo-AI - Bin"


class App:
    def __init__(self, args):
        self.args = args
        set_lang(args.lang)
        print(t("loading"))
        model = MODEL_PATH.format(getattr(args, "model", "full"))
        if not os.path.exists(model):
            print(f"Không có {os.path.basename(model)}, dùng bản full. Tải tại: https://storage.googleapis.com/"
                  "mediapipe-models/pose_landmarker/pose_landmarker_heavy/float16/latest/pose_landmarker_heavy.task")
            model = MODEL_PATH.format("full")
        self.detector = PoseDetector(model)
        self.gesture_detector = GestureDetector(GESTURE_MODEL)
        self.mode = GestureMonitor()
        self._pool = ThreadPoolExecutor(max_workers=2)   # nhận diện tay + cơ thể chạy song song với mô phỏng robot
        self.sim = HumanoidSim(*SIM_SIZE)
        self.hands = []
        self._photo_pending = False

        self.speaker = Speaker(enabled=not args.no_voice)
        self.interpreter = Interpreter(args.whisper_model)
        self.listener = Listener(self.speaker, self.interpreter)
        self.translation = None          # kết quả phiên dịch gần nhất
        self._tr_wanted = False          # người dùng có đang muốn bật phiên dịch không
        self.ui = Dashboard()
        self.chat = collections.deque(maxlen=30)   # hội thoại: ("you" | "bin", câu)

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
        self._react_label = ""
        # Mặc định: BẮT CHƯỚC 100% (robot chỉ làm đúng y như bạn, không thêm động tác nào).
        # Chế độ Phản hồi (phím B / nói "chế độ phản hồi"): robot đáp lại cử chỉ bằng động tác riêng.
        self.react_mode = False
        self._last_pose = None
        self._frame_w = 1280
        self._last_user_text = 0.0
        self.bot = ChatBot(enabled=not args.no_ai, prefer=getattr(args, "llm", "small"))
        self._ai_warned = False
        self._fps = 0.0
        self.prefetch()

    def prefetch(self):
        """Tạo sẵn giọng đọc cho các câu hay dùng của ngôn ngữ hiện tại."""
        self.speaker.prefetch(
            [t(f"say_{g}") for g in GESTURES] + [t("hint_gesture"), t("greeting")])

    # ------------------------------------------------------------ giọng nói
    def say(self, text, kind="info", voice=False):
        """Bin chỉ ĐỌC TO khi đang trả lời câu ai đó vừa nói (voice=True);
        các thông báo khác (cử chỉ, trạng thái, cảnh báo) chỉ hiện chữ trên màn hình."""
        self.last_said = text
        self.chat.append(("bin", text))
        if voice:
            self.speaker.say(text, kind)
        else:
            print(f"[Bin] {text}")

    def set_language(self, lang, voice=False):
        if lang not in LANGS:
            return
        set_lang(lang)
        self.prefetch()
        self.say(t("lang_switched"), "priority", voice)

    # ------------------------------------------------------------ phiên dịch
    def set_translation(self, on, voice=False):
        """Bật/tắt chế độ phiên dịch: nói ngôn ngữ bất kỳ -> hiện + đọc bản dịch."""
        self._tr_wanted = on
        if not on:
            self.interpreter.enabled = False
            self.say(t("tr_off"), "priority", voice)
            return
        if not self.listener.active:
            self.listener.start()

        def ready(ok):
            if not self._tr_wanted:      # đã tắt trong lúc đang tải mô hình
                return
            if ok:
                self.interpreter.enabled = True
                self.say(t("tr_on"), "priority", voice)
            else:
                self.say(t("tr_load_fail"), "priority", voice)

        if self.interpreter.model is None:
            self.say(t("tr_loading"), "priority", voice)
        self.interpreter.load_async(on_ready=ready)

    def handle_event(self, kind, payload):
        if kind == "text":
            self.handle_text(payload)
        elif kind == "heard":
            # Hiện câu gốc ngay, bản dịch sẽ đến ngay sau đó
            self.translation = dict(payload, translated=None, time=time.time())
            self.chat.append(("you", payload["text"]))
        elif kind == "translation":
            payload["time"] = time.time()
            if not (self.translation and self.translation.get("text") == payload["text"]):
                self.chat.append(("you", payload["text"]))
            self.translation = payload
            print(f"[{payload['src']}] {payload['text']}  ->  {payload['translated']}")
            self.say(payload["translated"], "priority", voice=True)
        elif kind == "translate_error":
            if self.translation and self.translation.get("translated") is None:
                self.translation["translated"] = "…"
            self.say(t("tr_error"), "priority", voice=True)

    # ------------------------------------------------------------ cử chỉ
    def on_gesture(self, gesture, text, anim, action):
        """Robot phản ứng với một cử chỉ vừa nhận diện."""
        print(f"[Cử chỉ] {gesture}")
        self.chat.append(("you", f"[{t('g_' + gesture)}]"))
        # Chỉ nói khi không làm phiền cuộc trò chuyện: trong lúc Bin nói, micro phải bỏ qua âm thanh
        # (để không tự nghe giọng mình), nên nói quá nhiều sẽ "nuốt" mất câu của người dùng.
        if anim and self.react_mode and not self.paused:   # chế độ Phản hồi: robot đáp lại bằng động tác
            if gesture == "wave":             # vẫy lại đúng cách bạn vừa vẫy (phát lại chuyển động tay)
                self.sim.play_echo(self._gesture_side(gesture))
            else:
                self.sim.play(anim, self._gesture_side(gesture))
            self._react_label = t("g_" + gesture)
        if text:
            self.say(text)                     # chỉ hiện chữ, không đọc to
        if action == "photo":
            self._photo_pending = True
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
        new = not os.path.exists(LOG_PATH)
        with open(LOG_PATH, "a", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["thoi_gian", "cu_chi", "ten", "do_tin_cay"])
            w.writerow([datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), gesture,
                        t("g_" + gesture), round(self.mode.score, 2)])

    def take_photo(self, frame):
        os.makedirs(PHOTO_DIR, exist_ok=True)
        name = datetime.datetime.now().strftime("photo_%Y%m%d_%H%M%S.jpg")
        ok, buf = cv2.imencode(".jpg", frame)       # cv2.imwrite không ghi được đường dẫn có dấu
        if ok:
            with open(os.path.join(PHOTO_DIR, name), "wb") as f:
                f.write(buf.tobytes())
        self.chat.append(("bin", t("photo_saved", f=f"captures/{name}")))

    def reset_mode(self, voice=False):
        summary = self.mode.summary()
        if summary:
            self.history.append(summary)
        self.mode.reset()
        self.bot.reset()
        self.say(t("reset_done"), "priority", voice)

    # ------------------------------------------------------------ robot
    def control_robot(self, pose):
        """Robot bắt chước tư thế cơ thể + hình dạng bàn tay, ĐÚNG BÊN như người thật:
        tay trái của bạn <-> tay trái robot, quay đầu sang trái <-> robot quay sang trái của nó."""
        if self.paused:
            return
        self._last_pose = pose
        sides = {"left": (None, None), "right": (None, None)}
        for hand in self.hands:
            sides[hand.real_side] = (hand.curls, hand.frame(unmirror=True))
        for side, (curls, rot) in sides.items():
            self.sim.set_hand(side, curls, rot)
        self.sim.mimic(None if pose is None else pose.unmirrored(self._frame_w))

    def _gesture_side(self, gesture):
        """Tay robot dùng để đáp lại: ĐÚNG tay người vừa dùng (bạn vẫy tay trái -> robot vẫy tay trái của nó)."""
        if gesture == "wave":
            if self.mode.wave_x is not None:            # vẫy tính từ bàn tay: chọn theo vị trí trên ảnh
                pose = self._last_pose
                if pose is not None and pose.visible(L_SHOULDER, R_SHOULDER, min_vis=0.5):
                    mid = (pose.points[L_SHOULDER][0] + pose.points[R_SHOULDER][0]) / 2
                elif pose is not None and pose.visible(NOSE, min_vis=0.5):
                    mid = pose.points[NOSE][0]
                else:
                    return "right"
                # ảnh đã lật gương: tay ở nửa trái màn hình là tay TRÁI thật của bạn
                return "left" if self.mode.wave_x < mid else "right"
            # điểm khung xương "left" (L_WRIST) trên ảnh lật gương là tay PHẢI thật của bạn
            return "right" if self.mode.body.side == "left" else "left"
        best = max(self.hands, key=lambda h: h.score, default=None)
        return best.real_side if best is not None else "right"

    @staticmethod
    def _robot_side(hand, pose):
        """Bàn tay này là tay trái hay phải THẬT của người (= tay robot tương ứng) — xét theo VỊ TRÍ so với
        khung xương, không theo nhãn của MediaPipe (hay sai). Ảnh đã lật gương nên điểm 15 "L_WRIST"
        (bên phải ảnh) là tay PHẢI thật."""
        wx, wy = hand.points[0]
        if pose is not None and pose.visible(L_WRIST, R_WRIST, min_vis=0.2):
            dl = math.hypot(wx - pose.points[L_WRIST][0], wy - pose.points[L_WRIST][1])
            dr = math.hypot(wx - pose.points[R_WRIST][0], wy - pose.points[R_WRIST][1])
            return "right" if dl <= dr else "left"
        if pose is not None and pose.visible(L_SHOULDER, R_SHOULDER, min_vis=0.5):
            mid = (pose.points[L_SHOULDER][0] + pose.points[R_SHOULDER][0]) / 2
            return "right" if wx >= mid else "left"
        # nhãn của MediaPipe trên ảnh đã lật thường bị NGƯỢC (đã kiểm tra trên ảnh thật của bạn)
        return "left" if hand.side == "Right" else "right"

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
    def ask(self, func, *args):
        """Chạy câu hỏi cần tra mạng ở luồng nền để video không bị đứng."""
        def run():
            answer = func(*args)
            if answer:
                self.say(answer, "priority", voice=True)
        threading.Thread(target=run, daemon=True).start()

    def _ai_context(self):
        """Robot đang thấy gì — gửi kèm câu hỏi để AI trả lời có bối cảnh."""
        parts = []
        if self.mode.current:
            parts.append(f"cử chỉ đang thấy: {t('g_' + self.mode.current)}")
        if self.sim.status == "mimic":
            parts.append("người dùng đang đứng trước camera")
        else:
            parts.append("chưa thấy người dùng trong camera")
        return "; ".join(parts)

    def ask_ai(self, text, fallback):
        """Hỏi mô hình AI ở luồng nền; lỗi thì dùng cách trả lời cũ (fallback)."""
        context = self._ai_context()
        if self.bot.status in ("ready", "busy"):
            self.say(t("ai_thinking"), "priority")       # chỉ hiện chữ trong lúc mô hình suy nghĩ

        spoken = []

        def on_sentence(sentence):
            """Đọc to từng câu ngay khi mô hình viết xong (không chờ cả đoạn); khung chat hiện cả đoạn."""
            if not spoken:
                self.say(sentence, "priority", voice=True)
            else:
                self.speaker.say(sentence, "reply")       # xếp hàng nói tiếp sau câu trước
                if self.chat and self.chat[-1][0] == "bin":
                    self.chat[-1] = ("bin", self.chat[-1][1] + " " + sentence)
            spoken.append(sentence)

        def run():
            answer, err = self.bot.reply(text, context, on_sentence)
            if answer:
                if not spoken:
                    self.say(answer, "priority", voice=True)
                return
            if err == "loading" and not self._ai_warned:          # mô hình còn đang nạp: báo 1 lần (chữ)
                self._ai_warned = True
                self.say(t("ai_loading"), "priority")
            if fallback:
                answer = fallback()
                if answer:
                    self.say(answer, "priority", voice=True)
        threading.Thread(target=run, daemon=True).start()

    def handle_text(self, text):
        print(f"[You] {text}")
        self._last_user_text = time.time()
        self.chat.append(("you", text))
        cmd, arg = parse(text)
        if cmd == "hello" and len(text.split()) > 5:
            cmd = None                  # "Bin kể chuyện cười đi" là trò chuyện, không chỉ là lời chào
        if cmd not in ALWAYS_COMMAND and is_question(text):
            cmd = "question"            # vd. "Việt Nam có bao nhiêu tỉnh" là câu hỏi, không phải lệnh
        m = self.mode
        if cmd == "action":
            self.do_actions(arg)
            return
        if cmd == "action_ai":
            self.do_action_ai(arg)
            return
        if cmd in ("mode_mimic", "mode_react"):
            self.set_react_mode(cmd == "mode_react", voice=True)
            return
        if cmd == "look":
            # "mình đang làm gì?" -> nói cử chỉ / hành động máy đang nhận diện được
            g = m.current
            self.say(t("see_local", g=t("g_" + g)) if g else t("see_nothing"), "priority", voice=True)
            return
        if cmd in (None, "question") or (cmd == "hello" and len(text.split()) > 2):
            # câu giao tiếp quen thuộc (tên, khỏe không, cảm ơn, kể chuyện cười...): trả lời ngay trên máy
            answer, anim = smalltalk.reply(text)
            if answer:
                self.reply_with_motion(answer, anim)
                return
        ai_on = self.bot.available                       # mô hình trò chuyện trên máy đã có
        if ai_on and (cmd == "question" or cmd is None):
            # trò chuyện tự do / câu hỏi -> mô hình AI (lỗi thì tra Wikipedia / trả lời cơ bản)
            if cmd == "question" or assistant.looks_like_question(text):
                self.ask_ai(text, lambda: assistant.wiki_answer(text))
            else:
                self.ask_ai(text, lambda: smalltalk.fallback(text)[0])
        elif cmd == "question":                         # câu hỏi kiến thức ("... là gì", "... ở đâu")
            self.say(t("thinking"), "priority")          # chỉ hiện chữ
            self.ask(assistant.wiki_answer, text)
        elif cmd == "date":
            self.say(assistant.today_answer(), "priority", voice=True)
        elif cmd == "weather":
            self.say(t("weather_looking"), "priority")    # chỉ hiện chữ
            self.ask(assistant.weather_answer, text)
        elif cmd == "gesture":
            self.say(t("hint_gesture"), "priority", voice=True)
        elif cmd == "translate_on":
            self.set_translation(True, voice=True)
        elif cmd == "translate_off":
            self.set_translation(False, voice=True)
        elif cmd == "lang_en":
            self.set_language("en", voice=True)
        elif cmd == "lang_vi":
            self.set_language("vi", voice=True)
        elif cmd == "count":
            self.say(t("count_gestures", n=m.total, detail=m.summary()), "priority", voice=True)
        elif cmd == "reset":
            self.reset_mode(voice=True)
        elif cmd == "pause":
            self.paused = True
            self.say(t("paused"), "priority", voice=True)
        elif cmd == "resume":
            self.paused = False
            self.say(t("resumed"), "priority", voice=True)
        elif cmd == "summary":
            self.say(self.summary_text(), "priority", voice=True)
        elif cmd == "time":
            now = datetime.datetime.now()
            minutes = int((time.time() - self.session_start) // 60)
            self.say(t("time_now", h=now.hour, mi=now.minute, m=minutes), "priority", voice=True)
        elif cmd == "help":
            self.say(t("help"), "priority", voice=True)
        elif cmd == "hello":
            self.reply_with_motion(t("hello_reply"), "wave")
        elif cmd == "quit":
            self.say(t("goodbye"), "priority", voice=True)
            self.running = False
        else:
            # không khớp lệnh nào: vẫn đáp lại (nhắc lại ý đã nghe + hỏi thêm), không im lặng
            answer, anim = smalltalk.fallback(text)
            self.reply_with_motion(answer, anim)

    def set_react_mode(self, on, voice=False):
        self.react_mode = on
        if not on:
            self.sim.anim = None                  # dừng ngay động tác đang làm, quay lại bắt chước
        self.say(t("mode_react_on" if on else "mode_mimic_on"), "priority", voice=voice)

    def do_actions(self, plan, quiet=False):
        """Lệnh động tác bằng giọng nói (bất kỳ câu nào pose_composer hiểu được: "giơ tay trái lên cao",
        "nằm xuống", "giả làm con gà", "vẫy tay rồi cúi chào"...): robot làm ngay ở cả 2 chế độ
        (vì chính bạn yêu cầu) và Bin đáp lại bằng giọng nói."""
        self.sim.play_steps(plan.steps, plan.label)        # thay động tác cũ đang làm dở bằng lệnh mới
        self._react_label = plan.label
        if not quiet:
            what = plan.label or t("act_this")
            self.say(random.choice(t("act_reply").split("|")).format(a=what), "priority", voice=True)

    def do_action_ai(self, text):
        """Động tác lạ: nhờ AI trên máy đổi thành các lệnh đơn giản, rồi robot làm theo."""
        import pose_composer
        if not self.bot.available:
            self.say(t("act_unknown"), "priority", voice=True)
            return
        self.say(t("act_trying"), "priority", voice=True)

        def run():
            out, err = self.bot.complete(pose_composer.llm_messages(text))
            plan = pose_composer.parse(out) if out and "KHÔNG" not in out.upper() else None
            print(f"[AI động tác] {text!r} -> {out!r}")
            if plan:
                plan.label = pose_composer._clean_label(text)
                self.do_actions(plan, quiet=True)
                self.say(random.choice(t("act_reply").split("|")).format(a=plan.label), "priority", voice=True)
            else:
                self.say(t("act_unknown"), "priority", voice=True)
        threading.Thread(target=run, daemon=True).start()

    def reply_with_motion(self, answer, anim=None):
        """Bin trả lời bằng lời (đọc to) và robot làm động tác kèm theo."""
        self.say(answer, "priority", voice=True)
        if anim and self.react_mode and not self.paused:
            self.sim.play(anim, "right")
            self._react_label = t("talking")

    def handle_key(self, key):
        if ord("A") <= key <= ord("Z"):
            key += 32                    # bật Caps Lock vẫn dùng phím tắt được
        if key in (ord("q"), 27):
            self.running = False
        elif key == ord("r"):
            self.reset_mode()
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
        elif key == ord("b"):
            self.set_react_mode(not self.react_mode)
        elif key == ord("m"):
            if self.listener.active:
                self.listener.stop()
            else:
                self.listener.start()

    # ------------------------------------------------------------ vẽ
    def draw(self, frame, pose):
        draw_skeleton(frame, pose, (200, 200, 200))
        draw_hands(frame, self.hands)
        return self.ui.render(self, frame, self.sim_rgb)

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
            cv2.namedWindow(WINDOW, cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
        self.say(t("greeting"), "priority")
        if not a.no_translate:
            self.set_translation(True)       # mở lên là phiên dịch ngay: nói ngoại ngữ -> dịch sang tiếng Việt
        else:
            self.say(t("hint_gesture"), "priority")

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
            pose_job = self._pool.submit(self.detector.process, frame, ts_ms)
            hand_job = self._pool.submit(self.gesture_detector.process, frame, ts_ms)
            # trong lúc chờ nhận diện: chạy mô phỏng + dựng hình robot (OpenGL ở luồng chính)
            self.sim.talking = self.react_mode and self.speaker.speaking
            self.sim.speaking = self.speaker.speaking
            self.sim.step(min(0.1, max(0.01, time.time() - tick)))
            self.sim_rgb = self.sim.render()
            self._frame_w = frame.shape[1]
            self.hands = hand_job.result()
            pose = pose_job.result()
            for h in self.hands:                 # tay trái/phải THẬT (theo vị trí), dùng cho robot + hiển thị
                h.real_side = self._robot_side(h, pose)
                h.side = "Left" if h.real_side == "left" else "Right"
            self.last_pose = pose
            if self._photo_pending:
                self._photo_pending = False
                self.take_photo(frame)

            if not self.paused:
                for gesture, text, anim, action in self.mode.update(self.hands, pose, now, frame.shape[0]):
                    self.on_gesture(gesture, text, anim, action)
            self.control_robot(pose)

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
            elif pose is None and not self.hands and not self.paused:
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

            screen = None
            if not a.no_display or a.save:
                screen = self.draw(frame, pose)
            if a.save:
                if writer is None:
                    os.makedirs(os.path.dirname(os.path.abspath(a.save)) or ".", exist_ok=True)
                    writer = cv2.VideoWriter(a.save, cv2.VideoWriter_fourcc(*"mp4v"),
                                             fps_src if not is_cam else 20, (UI_W, UI_H))
                writer.write(screen)
            if not a.no_display:
                if frame_idx == 1:
                    cv2.resizeWindow(WINDOW, UI_W, UI_H)
                cv2.imshow(WINDOW, screen)
                key = cv2.waitKey(1) & 0xFF
                if self.bot.status == "busy":
                    time.sleep(0.12)                 # Bin đang nghĩ: xử lý ít khung hình hơn để dồn CPU cho AI
                if key != 255:
                    self.handle_key(key)
                if cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
                    self.running = False
            if a.max_frames and frame_idx >= a.max_frames:
                break

        # Kết thúc
        self.say(f"{self.summary_text()} {t('goodbye')}", "priority")
        self.listener.stop()
        cap.release()
        if writer:
            writer.release()
        cv2.destroyAllWindows()
        self.speaker.wait_until_done(timeout=12)
        self.speaker.close()
        self.detector.close()
        self.gesture_detector.close()
        self._pool.shutdown()
        self.sim.close()
        print(f"Log: {LOG_PATH}")


def main():
    p = argparse.ArgumentParser(description="Robo-AI: cánh tay robot 3D làm theo cử chỉ + phiên dịch + hỏi đáp bằng giọng nói (vi/en)")
    p.add_argument("--source", default="0", help="0 = webcam (1, 2... cho camera khác) hoặc đường dẫn file video")
    p.add_argument("--lang", default="vi", choices=list(LANGS), help="Ngôn ngữ: vi (mặc định) hoặc en")
    p.add_argument("--no-translate", action="store_true",
                   help="Không tự bật phiên dịch khi mở (mặc định: bật sẵn)")
    p.add_argument("--translate", action="store_true", help=argparse.SUPPRESS)  # giữ tương thích, đã bật mặc định
    p.add_argument("--whisper-model", default="base", choices=["tiny", "base", "small", "medium"],
                   help="Mô hình Whisper cho phiên dịch (lớn hơn = chính xác hơn nhưng chậm hơn)")
    p.add_argument("--model", default="full", choices=["full", "heavy"],
                   help="Mô hình tư thế: full (nhanh, mặc định) hoặc heavy (chậm hơn ~3 lần, ít rung hơn)")
    p.add_argument("--width", type=int, default=1280, help="Chiều rộng khung hình xử lý/hiển thị")
    p.add_argument("--no-voice", action="store_true", help="Tắt giọng nói")
    p.add_argument("--no-mic", action="store_true", help="Tắt nhận lệnh bằng giọng nói")
    p.add_argument("--llm", default="small", choices=["small", "3b"],
                   help="Mô hình trò chuyện: small = Qwen2.5 1.5B (mặc định, nhanh), 3b = thông minh hơn, chậm hơn")
    p.add_argument("--no-ai", action="store_true",
                   help="Không nạp mô hình AI trò chuyện trên máy (Bin chỉ trả lời bằng câu có sẵn / Wikipedia)")
    p.add_argument("--save", default=None, help="Lưu video kết quả ra file .mp4")
    p.add_argument("--no-display", action="store_true", help="Không mở cửa sổ (dùng để kiểm thử)")
    p.add_argument("--max-frames", type=int, default=0, help="Dừng sau N khung hình (kiểm thử)")
    App(p.parse_args()).run()


if __name__ == "__main__":
    main()
