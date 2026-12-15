"""Giọng nói: đọc (edge-tts) và nghe lệnh (Google Speech Recognition).
Ngôn ngữ (tiếng Việt / tiếng Anh) lấy theo i18n.get_lang() tại thời điểm nói/nghe.

- Câu nói được tổng hợp thành mp3 và lưu cache trong thư mục TEMP, lần sau
  phát lại ngay không cần mạng.
- Đọc chạy ở luồng riêng nên không làm giật video.
- Trong lúc trợ lý đang nói, phần nghe bỏ qua âm thanh thu được để không
  tự "nghe" giọng của chính mình.
"""
import asyncio
import hashlib
import os
import queue
import tempfile
import threading
import time
from collections import deque

from commands import parse
from i18n import lang_info


class Speaker:
    EDGE_TIMEOUT = 2.5   # giây chờ tối đa giọng edge-tts trước khi chuyển sang giọng Google

    def __init__(self, enabled=True, rate="+10%"):
        self.enabled = enabled
        self.rate = rate
        self.cache_dir = os.path.join(tempfile.gettempdir(), "smart_trainer_tts")
        os.makedirs(self.cache_dir, exist_ok=True)
        self.speaking = False
        self._handling = False      # đang tạo hoặc phát một câu
        self.last_end = 0.0
        self.status = "s_on" if enabled else "s_off"
        self._items = deque()
        self._cv = threading.Condition()
        self._running = True
        self._mixer_ok = False
        self._edge_down_until = 0.0
        try:
            import pygame
            pygame.mixer.init()
            self._pg = pygame
            self._mixer_ok = True
        except Exception as e:  # không có thiết bị âm thanh
            print(f"[Giọng nói] Không khởi tạo được loa: {e}")
            self.status = "s_audio_error"
        threading.Thread(target=self._worker, daemon=True).start()

    # ---------------- API ----------------
    def say(self, text, kind="info"):
        """kind='count' : chỉ giữ số đếm mới nhất trong hàng đợi.
        kind='priority': xoá hàng đợi và nói ngay."""
        print(f"[Bin] {text}")
        if not (self.enabled and self._mixer_ok):
            return
        with self._cv:
            if kind == "priority":
                self._items.clear()
            elif kind == "count":
                self._items = deque(i for i in self._items if i[2] != "count")
            self._items.append((time.time(), text, kind, lang_info()["tts_voice"]))
            self._cv.notify()

    def prefetch(self, texts):
        """Tổng hợp trước các câu hay dùng (chạy nền)."""
        voice = lang_info()["tts_voice"]

        def run():
            for t in texts:
                if not self._running:
                    break
                try:
                    self._synth(t, voice)
                except Exception:
                    break  # mất mạng: bỏ qua
        threading.Thread(target=run, daemon=True).start()

    def heard_recently(self, since):
        """True nếu trợ lý đã/đang nói kể từ thời điểm `since`."""
        return self.speaking or self.last_end > since

    @property
    def busy(self):
        return self.speaking or self._handling or bool(self._items)

    def wait_until_done(self, timeout=10):
        end = time.time() + timeout
        while self.busy and time.time() < end:
            time.sleep(0.1)

    def close(self):
        self._running = False
        with self._cv:
            self._cv.notify()

    # ---------------- nội bộ ----------------
    def _path(self, text, voice):
        h = hashlib.md5(f"{voice}|{self.rate}|{text}".encode("utf-8")).hexdigest()
        return os.path.join(self.cache_dir, h + ".mp3")

    def _synth(self, text, voice):
        """Tạo file mp3 cho câu nói (có cache). Ưu tiên giọng edge-tts (tự nhiên hơn);
        nếu dịch vụ chậm quá EDGE_TIMEOUT giây hoặc lỗi thì dùng giọng Google (nhanh ~1s)."""
        path = self._path(text, voice)
        if os.path.exists(path):
            return path
        tmp = f"{path}.{threading.get_ident()}.tmp"
        try:
            if time.time() < self._edge_down_until:
                raise RuntimeError("edge-tts đang lỗi, dùng giọng Google")
            import edge_tts
            asyncio.run(asyncio.wait_for(
                edge_tts.Communicate(text, voice, rate=self.rate).save(tmp), timeout=self.EDGE_TIMEOUT))
            if os.path.getsize(tmp) == 0:
                raise RuntimeError("edge-tts trả về file rỗng")
        except Exception:
            if time.time() >= self._edge_down_until:
                self._edge_down_until = time.time() + 300     # 5 phút không thử lại edge-tts cho nhanh
            self._google_tts(text, voice.split("-")[0], tmp)
        os.replace(tmp, path)
        return path

    @staticmethod
    def _google_tts(text, lang, out_path):
        """Giọng đọc dự phòng của Google Translate (tối đa ~200 ký tự mỗi lần gọi)."""
        import re
        import requests
        chunks, cur = [], ""
        for part in re.split(r"(?<=[.,!?;:])\s+", text):
            while len(part) > 180:                      # câu quá dài: cắt theo dấu cách
                cut = part.rfind(" ", 0, 180)
                cut = cut if cut > 0 else 180
                chunks.append(part[:cut])
                part = part[cut:].strip()
            if cur and len(cur) + len(part) + 1 > 180:
                chunks.append(cur)
                cur = part
            else:
                cur = f"{cur} {part}".strip()
        if cur:
            chunks.append(cur)
        with open(out_path, "wb") as f:
            for chunk in chunks:
                r = requests.get("https://translate.google.com/translate_tts",
                                 params={"ie": "UTF-8", "client": "tw-ob", "tl": lang, "q": chunk},
                                 headers={"User-Agent": "Mozilla/5.0"}, timeout=8)
                r.raise_for_status()
                f.write(r.content)

    def _worker(self):
        while self._running:
            with self._cv:
                while self._running and not self._items:
                    self._cv.wait()
                if not self._running:
                    return
                ts, text, kind, voice = self._items.popleft()
                self._handling = True
            try:
                self._speak(ts, text, kind, voice)
            finally:
                self._handling = False

    def _speak(self, ts, text, kind, voice):
        if kind not in ("priority", "reply") and time.time() - ts > 8:
            return  # câu đã cũ, bỏ qua
        try:
            path = self._synth(text, voice)
            self.status = "s_on"
        except Exception as e:
            self.status = "s_offline"
            print(f"[Giọng nói] Không tạo được giọng: {e}")
            return
        try:
            self.speaking = True
            self._pg.mixer.music.load(path)
            self._pg.mixer.music.play()
            while self._pg.mixer.music.get_busy() and self._running:
                time.sleep(0.03)
            self._pg.mixer.music.unload()
        except Exception as e:
            print(f"[Giọng nói] Lỗi phát âm thanh: {e}")
        finally:
            self.speaking = False
            self.last_end = time.time()


_VI_CHARS = set("ăâđêôơưàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ")


def _looks_like_app_lang(text):
    """Câu Google nghe được (theo ngôn ngữ ứng dụng) có thật là ngôn ngữ đó không.
    Tiếng Việt: phải có chữ có dấu; tiếng Anh: chỉ chữ ASCII."""
    from i18n import get_lang
    letters = [c for c in text.lower() if c.isalpha()]
    if not letters:
        return False
    if get_lang() == "vi":
        return sum(c in _VI_CHARS for c in letters) / len(letters) >= 0.12
    return all(c.isascii() for c in letters)


class Listener:
    """Nghe liên tục ở luồng nền, đưa sự kiện vào hàng đợi `events`:
        ("text", câu)            – câu nhận dạng được (dùng làm lệnh)
        ("translation", {...})   – chế độ phiên dịch: câu gốc + bản dịch
        ("heard", {...})         – vừa nghe được câu ngoại ngữ (chưa dịch xong)
        ("translate_error", ...) – phiên dịch thất bại
    Khi `interpreter.enabled` = True, âm thanh được đưa cho Whisper (tự nhận
    diện ngôn ngữ) thay vì Google Speech."""

    def __init__(self, speaker, interpreter=None):
        self.speaker = speaker
        self.interpreter = interpreter
        self.events = queue.Queue()
        self.status = "s_off"
        self.last_heard = ""
        self._stop = None
        self._audio = queue.Queue(maxsize=4)  # đoạn âm thanh chờ nhận dạng
        self._worker = None

    @property
    def active(self):
        return self._stop is not None

    def start(self):
        if self._stop:
            return True
        try:
            import speech_recognition as sr
            self._sr = sr
            r = self.recognizer = sr.Recognizer()
            # Nghe trọn câu: chỉ coi là hết câu sau 1 giây im lặng (0,7 giây cắt đôi câu dài khi bạn ngập ngừng)
            r.pause_threshold = 1.0
            r.non_speaking_duration = 0.6           # giữ 0,6 giây trước tiếng nói -> không mất âm đầu câu
            r.phrase_threshold = 0.25               # bỏ tiếng động ngắn (gõ phím, ho) dưới 0,25 giây
            try:
                mic = sr.Microphone(sample_rate=16000)  # 16 kHz: đúng tần số Google / Whisper dùng, gửi nhanh hơn
                with mic as source:
                    r.adjust_for_ambient_noise(source, duration=1.0)
            except Exception:
                mic = sr.Microphone()                   # micro không hỗ trợ 16 kHz: dùng tần số mặc định
                with mic as source:
                    r.adjust_for_ambient_noise(source, duration=1.0)
            # Ngưỡng âm lượng tự thích nghi theo tiếng ồn nhưng không lên quá cao (giọng nhỏ vẫn nghe được)
            r.dynamic_energy_threshold = True
            r.dynamic_energy_ratio = 1.3
            self._floor = max(120.0, min(r.energy_threshold, 300.0))
            r.energy_threshold = self._floor * 1.2
            print(f"[Micro] Ngưỡng âm lượng ban đầu: {r.energy_threshold:.0f}")
            if self._worker is None:
                self._worker = threading.Thread(target=self._recognize_loop, daemon=True)
                self._worker.start()
            self._stop = r.listen_in_background(mic, self._callback, phrase_time_limit=12)
            self.status = "s_listening"
            return True
        except Exception as e:
            print(f"[Micro] Không mở được micro: {e}")
            self.status = "s_mic_error"
            return False

    def stop(self):
        if self._stop:
            self._stop(wait_for_stop=False)
            self._stop = None
        self.status = "s_off"

    def _callback(self, recognizer, audio):
        """Chạy ở luồng nghe: chỉ xếp đoạn âm thanh vào hàng đợi rồi nghe tiếp ngay — việc nhận dạng
        (gọi Google 1-2 giây) làm ở luồng khác, nên câu bạn nói trong lúc đó không bị mất."""
        r = self.recognizer
        if r.energy_threshold > self._floor * 3:      # ồn đột ngột làm ngưỡng tăng vọt: kéo về mức nghe được
            r.energy_threshold = self._floor * 3
        try:
            self._audio.put_nowait((time.time(), audio))
        except queue.Full:
            print("[Micro] Đang bận nhận dạng, bỏ một đoạn cũ")
            try:
                self._audio.get_nowait()
                self._audio.put_nowait((time.time(), audio))
            except queue.Empty:
                pass

    def _recognize_loop(self):
        while True:
            end_time, audio = self._audio.get()
            try:
                self._process(self.recognizer, audio, end_time)
            except Exception as e:
                print(f"[Micro] Lỗi nhận dạng: {e}")

    def _process(self, recognizer, audio, end_time):
        duration = len(audio.frame_data) / (audio.sample_rate * audio.sample_width)
        captured_from = end_time - duration + 0.3        # bỏ qua phần im lặng đệm ở đầu đoạn
        if self.speaker.heard_recently(captured_from):
            print(f"[Micro] Bỏ qua đoạn {duration:.1f}s vì lúc đó Bin đang nói")
            return  # đoạn thu có lẫn giọng của trợ lý
        print(f"[Micro] Thu được đoạn {duration:.1f}s, đang nhận dạng...")

        if self.interpreter is not None and self.interpreter.enabled:
            # Câu lệnh ngắn "tắt phiên dịch" dễ bị Whisper nhận nhầm ngôn ngữ, nên
            # kiểm tra bằng Google (theo ngôn ngữ của ứng dụng) trước.
            text = self._google(recognizer, audio)
            cmd = parse(text)[0] if text else None
            if cmd and (cmd == "translate_off" or _looks_like_app_lang(text) or len(text.split()) <= 2):
                # câu là lệnh của ứng dụng (tắt phiên dịch, "alo", "mấy giờ rồi"...) -> xử lý ngay, không dịch
                self.last_heard = text
                self.events.put(("text", text))
                return
            try:
                def heard(src, said):
                    if text and _looks_like_app_lang(text):
                        return              # thật ra là tiếng Việt -> không hiện khung "đang dịch"
                    self.last_heard = said
                    self.events.put(("heard", {"src": src, "text": said}))
                event = self.interpreter.process(audio, on_heard=heard)
            except Exception as e:
                print(f"[Phiên dịch] Lỗi: {e}")
                event = None
            if event is None and text:
                # Whisper chưa tải xong / không nghe ra chữ, nhưng Google đã nghe được -> dùng làm lệnh
                event = ("text", text)
            elif event and event[0] in ("translation", "translate_error") and text and _looks_like_app_lang(text):
                # Whisper nhận nhầm tiếng Việt thành ngôn ngữ khác (hay gặp với câu ngắn)
                print(f"[Micro] Whisper đoán '{event[1].get('src') if event[1] else '?'}' nhưng câu là tiếng Việt")
                event = ("text", text)
            if event:
                print(f"[Micro] -> {event[0]}: {event[1] if event[0] == 'text' else (event[1] or {}).get('text')}")
                if event[0] == "text" and text:
                    # Nói đúng ngôn ngữ của ứng dụng -> là lệnh. Google nghe tiếng Việt
                    # chính xác hơn Whisper base nên dùng câu của Google.
                    event = ("text", text)
                if event[0] == "text":
                    self.last_heard = event[1]
                elif event[1]:
                    self.last_heard = event[1]["text"]
                self.events.put(event)
            else:
                print("[Micro] Không nhận ra câu nào")
            return

        text = self._google(recognizer, audio)
        if text:
            print(f"[Micro] -> text: {text}")
            self.last_heard = text
            self.events.put(("text", text))
        else:
            print("[Micro] Không nhận ra câu nào")

    def _google(self, recognizer, audio):
        """Nhận dạng bằng Google, lấy nhiều phương án: nếu phương án đầu không phải lệnh mà một phương án
        khác là lệnh (vd. "thời tiết" bị nghe thành "thời tiếc"), chọn phương án là lệnh."""
        try:
            res = recognizer.recognize_google(audio, language=lang_info()["stt"], show_all=True)
        except self._sr.UnknownValueError:
            return None
        except self._sr.RequestError:
            self.status = "s_offline"
            return None
        self.status = "s_listening"
        alts = [a.get("transcript", "").strip() for a in (res or {}).get("alternative", [])] \
            if isinstance(res, dict) else []
        alts = [a for a in alts if a]
        if not alts:
            return None
        if parse(alts[0])[0] is None:
            for alt in alts[1:5]:
                if parse(alt)[0] is not None:
                    print(f"[Micro] Chọn phương án '{alt}' thay cho '{alts[0]}'")
                    return alt
        return alts[0]
