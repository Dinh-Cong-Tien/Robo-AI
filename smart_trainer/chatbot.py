"""Trò chuyện tự do với robot Bin bằng mô hình ngôn ngữ CHẠY NGAY TRÊN MÁY (miễn phí, không cần tài khoản).

Mô hình: Qwen2.5 Instruct (mã nguồn mở, nói được tiếng Việt / tiếng Anh), định dạng CTranslate2 int8 để
chạy nhanh trên CPU — cùng thư viện với Whisper phiên dịch. Đặt trong models/llm/:
    models/llm/Qwen2.5-1.5B-Instruct-ct2-int8   (mặc định, ~1,5 GB)
    models/llm/Qwen2.5-3B-Instruct-ct2-int8     (main.py --llm 3b: thông minh hơn, chậm gấp ~2 lần)
Không có mô hình thì Bin vẫn trả lời bằng câu có sẵn (smalltalk.py) và Wikipedia như cũ.

Khi bạn nói một câu không phải lệnh có sẵn ("kể chuyện cười đi", "AI là gì", "hôm nay mình buồn quá"),
câu đó + vài lượt trò chuyện gần nhất + bối cảnh (giờ, cử chỉ robot đang thấy) được đưa cho mô hình;
câu trả lời ngắn được hiện trong khung hội thoại và đọc to.
"""
import datetime
import os
import re
import threading

from i18n import get_lang

HERE = os.path.dirname(os.path.abspath(__file__))
LLM_DIR = os.path.join(HERE, "models", "llm")
MODELS = {"small": "Qwen2.5-1.5B-Instruct-ct2-int8",   # mặc định: đủ nhanh trên CPU laptop khi app đang chạy
          "3b": "Qwen2.5-3B-Instruct-ct2-int8"}       # thông minh hơn nhưng chậm gấp ~2 lần
MAX_TURNS = 4              # nhớ 4 lượt hỏi - đáp gần nhất (lời nhắc ngắn -> trả lời nhanh)
MAX_NEW_TOKENS = 80

# Lời dặn ngắn: máy chạy CPU nên mỗi token lời nhắc đều tốn thời gian
SYSTEM = {
    "vi": ("Bạn là Bin, robot hình người dễ thương, đang trò chuyện bằng giọng nói với bạn của mình. "
           "Xưng mình, gọi bạn. Trả lời tiếng Việt tự nhiên, ngắn gọn 1-2 câu, không ký hiệu, không emoji. "
           "Không chắc thì nói không chắc."),
    "en": ("You are Bin, a cute humanoid robot talking by voice with a friend. Answer in natural spoken "
           "English, 1-2 short sentences, no symbols, no emoji. If unsure, say so."),
}
WEEKDAYS = {"vi": ["thứ Hai", "thứ Ba", "thứ Tư", "thứ Năm", "thứ Sáu", "thứ Bảy", "Chủ nhật"],
            "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]}
CJK = re.compile(r"[\u3000-\u30ff\u3400-\u9fff\uac00-\ud7af\uff00-\uffef]")


def _find_models(prefer="small"):
    """Các mô hình đã tải đủ file: bản được chọn trước, bản còn lại để dự phòng."""
    need = ("model.bin", "config.json", "vocabulary.json", "tokenizer.json")
    order = [MODELS.get(prefer, MODELS["small"])] + [n for n in MODELS.values() if n != MODELS.get(prefer)]
    return [os.path.join(LLM_DIR, n) for n in order
            if all(os.path.exists(os.path.join(LLM_DIR, n, f)) for f in need)]


SENT_END = re.compile(r"[.!?…](\s|$)")


def clean(text):
    """Bỏ phần mô hình nhỏ đôi khi viết thừa: markdown, emoji, chữ Trung/Nhật/Hàn; xưng "mình"; tối đa 3 câu."""
    text = re.sub(r"[*_#`>|~]+", " ", text)
    text = re.sub(r"\bTôi\b", "Mình", re.sub(r"\btôi\b", "mình", text))
    text = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF]", "", text)
    text = re.sub(r"^\s*[-•]\s*", "", text, flags=re.M)
    sentences = re.split(r"(?<=[.!?…])\s+", " ".join(text.split()))
    sentences = [s for s in sentences if s and not CJK.search(s)]
    return " ".join(sentences[:3]).strip()


class ChatBot:
    def __init__(self, enabled=True, prefer="small"):
        self.status = "off"            # off | missing | loading | ready | busy | error
        self.turns = []                # [(người dùng, Bin)]
        self.name = None
        self._lock = threading.Lock()
        self._gen = self._tok = None
        if not enabled:
            return
        paths = _find_models(prefer)
        if not paths:
            self.status = "missing"
            print(f"[AI] Chưa có mô hình trò chuyện trong {LLM_DIR} — Bin dùng câu trả lời có sẵn.")
            return
        self.status = "loading"
        threading.Thread(target=self._load_any, args=(paths,), daemon=True).start()

    def _load_any(self, paths):
        for path in paths:                     # bản lớn bị lỗi (vd. tải chưa xong) thì dùng bản nhỏ hơn
            if self._load(path):
                return
        self.status = "error"

    def _load(self, path):
        self.name = os.path.basename(path).split("-Instruct")[0]
        try:
            import ctranslate2
            from tokenizers import Tokenizer
            threads = max(2, min(8, (os.cpu_count() or 4) - 2))
            self._gen = ctranslate2.Generator(path, device="cpu", compute_type="int8", intra_threads=threads)
            with open(os.path.join(path, "tokenizer.json"), encoding="utf-8") as fh:
                self._tok = Tokenizer.from_str(fh.read())
            self.status = "ready"
            print(f"[AI] Đã nạp mô hình trò chuyện {self.name} (chạy trên máy)")
            return True
        except Exception as e:
            print(f"[AI] Không nạp được {self.name}: {e}")
            return False

    @property
    def available(self):
        return self.status in ("ready", "busy", "loading")

    def reset(self):
        with self._lock:
            self.turns = []

    def _prompt(self, text, context):
        lang = "en" if get_lang() == "en" else "vi"
        now = datetime.datetime.now()
        info = (f"Bây giờ là {now:%H:%M}, {WEEKDAYS[lang][now.weekday()]} ngày {now:%d/%m/%Y}." if lang == "vi"
                else f"It is now {now:%H:%M}, {WEEKDAYS[lang][now.weekday()]} {now:%d/%m/%Y}.")
        if context:
            info += (" Bạn ấy: " if lang == "vi" else " The user: ") + context + "."
        parts = [f"<|im_start|>system\n{SYSTEM[lang]}\n{info}<|im_end|>\n"]
        for user, bot in self.turns[-MAX_TURNS:]:
            parts.append(f"<|im_start|>user\n{user}<|im_end|>\n<|im_start|>assistant\n{bot}<|im_end|>\n")
        parts.append(f"<|im_start|>user\n{text}<|im_end|>\n<|im_start|>assistant\n")
        return "".join(parts)

    def _stream(self, prompt, temperature, on_sentence):
        """Tạo câu trả lời từng token; mỗi khi xong một câu thì gọi on_sentence(câu) để Bin nói ngay."""
        tokens = self._tok.encode(prompt, add_special_tokens=False).tokens
        ids, done = [], ""
        steps = self._gen.generate_tokens(tokens, max_length=MAX_NEW_TOKENS, sampling_topk=20, sampling_topp=0.9,
                                          sampling_temperature=temperature, repetition_penalty=1.08,
                                          end_token=["<|im_end|>", "<|endoftext|>"])
        for step in steps:
            ids.append(step.token_id)
            text = self._tok.decode(ids, skip_special_tokens=True)
            rest = text[len(done):]
            m = SENT_END.search(rest)
            if not m and not done and len(rest.split()) >= 9:     # câu đầu dài: nói luôn vế đầu tới dấu phẩy
                m = re.search(r",\s", rest)
            if m and on_sentence and len(rest[:m.end()].split()) >= 3:
                sentence = clean(rest[:m.end()])
                done = text[:len(done) + m.end()]
                if sentence:
                    on_sentence(sentence)
                if len(SENT_END.findall(done)) >= 3:        # đủ 3 câu thì dừng
                    break
        return self._tok.decode(ids, skip_special_tokens=True), done

    def complete(self, messages, max_tokens=60):
        """Sinh văn bản cho một đoạn hội thoại tự soạn (không lưu lịch sử), vd. dịch yêu cầu động tác
        thành các lệnh đơn giản. Trả về (chuỗi, mã lỗi) như reply()."""
        if self.status == "loading":
            return None, "loading"
        if self.status not in ("ready", "busy"):
            return None, "missing" if self.status in ("missing", "off") else "error"
        prompt = "".join(f"<|im_start|>{m['role']}\n{m['content']}<|im_end|>\n" for m in messages)
        prompt += "<|im_start|>assistant\n"
        with self._lock:
            self.status = "busy"
            try:
                tokens = self._tok.encode(prompt, add_special_tokens=False).tokens
                res = self._gen.generate_batch([tokens], max_length=max_tokens, sampling_topk=1,
                                               end_token=["<|im_end|>", "<|endoftext|>"],
                                               include_prompt_in_result=False)
                out = self._tok.decode(res[0].sequences_ids[0], skip_special_tokens=True).strip()
            except Exception as e:
                print(f"[AI] Lỗi: {e}")
                return None, "error"
            finally:
                self.status = "ready"
        return out, None

    def reply(self, text, context="", on_sentence=None):
        """Trả về (câu trả lời đầy đủ, mã lỗi). Mã lỗi: None, "loading", "missing", "error".
        on_sentence(câu): gọi ngay khi mỗi câu viết xong, để đọc to sớm thay vì chờ cả đoạn."""
        if self.status == "loading":
            return None, "loading"
        if self.status not in ("ready", "busy"):
            return None, "missing" if self.status in ("missing", "off") else "error"
        with self._lock:
            self.status = "busy"
            try:
                prompt = self._prompt(text, context)
                full, spoken = self._stream(prompt, 0.6, on_sentence)
                answer = clean(full)
                if not answer:                         # lỡ ra toàn chữ lạ: thử lại, ít ngẫu nhiên hơn
                    full, spoken = self._stream(prompt, 0.2, on_sentence)
                    answer = clean(full)
                tail = clean(full[len(spoken):])        # phần cuối chưa có dấu chấm câu
                if on_sentence and tail and len(SENT_END.findall(spoken)) < 3:
                    on_sentence(tail)
            except Exception as e:
                print(f"[AI] Lỗi khi tạo câu trả lời: {e}")
                self.status = "ready"
                return None, "error"
            self.status = "ready"
            if not answer:
                return None, "error"
            self.turns.append((text, answer))
            del self.turns[:-MAX_TURNS]
            return answer, None
