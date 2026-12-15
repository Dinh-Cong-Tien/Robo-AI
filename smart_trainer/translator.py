"""Phiên dịch giọng nói: nghe bất kỳ ngôn ngữ nào → tự nhận diện ngôn ngữ →
chuyển thành chữ → dịch sang ngôn ngữ của ứng dụng (mặc định tiếng Việt).

- Nhận dạng + nhận diện ngôn ngữ: Whisper (faster-whisper) chạy offline trên CPU.
  Lần đầu dùng sẽ tự tải mô hình (~145 MB với bản "base").
- Dịch: Google Translate (endpoint miễn phí), dự phòng MyMemory. Cần Internet.
"""
import os
import threading

import numpy as np
import requests

from i18n import get_lang

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

# Whisper hay "bịa" các câu này khi chỉ có tiếng ồn
HALLUCINATIONS = (
    "thank you for watching", "thanks for watching", "subscribe", "ご視聴ありがとうございました",
    "字幕", "Subtitles by", "감사합니다.", "Hãy subscribe", "cảm ơn các bạn đã theo dõi",
)

LANG_NAMES = {
    "vi": ("Tiếng Việt", "Vietnamese"), "en": ("Tiếng Anh", "English"), "ja": ("Tiếng Nhật", "Japanese"),
    "ko": ("Tiếng Hàn", "Korean"), "zh": ("Tiếng Trung", "Chinese"), "fr": ("Tiếng Pháp", "French"),
    "de": ("Tiếng Đức", "German"), "es": ("Tiếng Tây Ban Nha", "Spanish"), "ru": ("Tiếng Nga", "Russian"),
    "th": ("Tiếng Thái", "Thai"), "it": ("Tiếng Ý", "Italian"), "pt": ("Tiếng Bồ Đào Nha", "Portuguese"),
    "id": ("Tiếng Indonesia", "Indonesian"), "lo": ("Tiếng Lào", "Lao"), "km": ("Tiếng Khmer", "Khmer"),
    "hi": ("Tiếng Hindi", "Hindi"), "ar": ("Tiếng Ả Rập", "Arabic"), "ms": ("Tiếng Mã Lai", "Malay"),
}


def lang_name(code):
    names = LANG_NAMES.get(code)
    if not names:
        return code.upper()
    return names[0] if get_lang() == "vi" else names[1]


def translate_text(text, target, source="auto"):
    """Dịch văn bản. Trả về (bản dịch, mã ngôn ngữ nguồn)."""
    try:
        r = requests.get("https://translate.googleapis.com/translate_a/single",
                         params={"client": "gtx", "sl": source, "tl": target, "dt": "t", "q": text},
                         timeout=8)
        r.raise_for_status()
        data = r.json()
        out = "".join(part[0] for part in data[0] if part and part[0])
        if out:
            return out, data[2] if len(data) > 2 and isinstance(data[2], str) else source
    except Exception:
        pass
    # Dự phòng
    from deep_translator import MyMemoryTranslator
    src = {"auto": "en-GB", "vi": "vi-VN", "en": "en-GB", "ja": "ja-JP", "ko": "ko-KR", "zh": "zh-CN"}.get(
        source, source)
    tgt = {"vi": "vi-VN", "en": "en-GB"}.get(target, target)
    return MyMemoryTranslator(source=src, target=tgt).translate(text), source


class Interpreter:
    def __init__(self, model_size="base"):
        self.model_size = model_size
        self.enabled = False
        self.model = None
        self.status = "idle"        # idle | loading | ready | busy | error
        self._lock = threading.Lock()

    def load_async(self, on_ready=None):
        """Tải Whisper ở luồng nền (không làm đứng hình video)."""
        if self.model is not None or self.status == "loading":
            if self.model is not None and on_ready:
                on_ready(True)
            return

        def run():
            self.status = "loading"
            try:
                from faster_whisper import WhisperModel
                self.model = WhisperModel(self.model_size, device="cpu", compute_type="int8")
                self.status = "ready"
                ok = True
            except Exception as e:
                print(f"[Phiên dịch] Không tải được Whisper: {e}")
                self.status = "error"
                ok = False
            if on_ready:
                on_ready(ok)
        threading.Thread(target=run, daemon=True).start()

    def process(self, audio, on_heard=None):
        """audio: speech_recognition.AudioData. Trả về sự kiện cho ứng dụng:
            ("text", câu)              nếu người dùng nói đúng ngôn ngữ của ứng dụng (coi như lệnh)
            ("translation", {...})     nếu nói ngôn ngữ khác
            ("translate_error", None)  nếu dịch thất bại
            None                       nếu không nghe được gì"""
        if self.model is None:
            return None
        pcm = np.frombuffer(audio.get_raw_data(convert_rate=16000, convert_width=2), np.int16)
        samples = pcm.astype(np.float32) / 32768.0
        with self._lock:
            self.status = "busy"
            try:
                segments, info = self.model.transcribe(
                    samples, beam_size=1, vad_filter=True, condition_on_previous_text=False)
                segments = [s for s in segments if s.no_speech_prob < 0.6]
                text = "".join(s.text for s in segments).strip()
            finally:
                self.status = "ready"
        letters = sum(c.isalnum() for c in text)
        if letters < 3 or any(h.lower() in text.lower() for h in HALLUCINATIONS):
            return None
        if info.language != get_lang() and info.language_probability < 0.55:
            return None             # không chắc là ngôn ngữ gì -> thường là tiếng ồn, bỏ qua
        src = info.language
        target = get_lang()
        if src == target:
            return ("text", text)
        if on_heard:
            on_heard(src, text)     # hiện câu gốc lên màn hình ngay, trước khi dịch xong
        try:
            translated, _ = translate_text(text, target, source=src)
        except Exception as e:
            print(f"[Phiên dịch] Lỗi dịch: {e}")
            return ("translate_error", {"src": src, "text": text})
        return ("translation", {"src": src, "text": text, "translated": translated,
                                "confidence": info.language_probability})
