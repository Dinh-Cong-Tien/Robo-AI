"""Hiểu lệnh nói tiếng Việt bằng từ khoá (bỏ dấu để khớp linh hoạt)."""
import re
import unicodedata

# (lệnh, [từ khoá không dấu, tiếng Việt + tiếng Anh]) — xét theo thứ tự, lệnh đầu tiên khớp được chọn
RULES = [
    ("translate_off", ["tat phien dich", "tat phien", "rung phien dich", "tat dich", "dung dich", "dung phien dich", "thoat phien dich",
                       "stop translating", "stop translation", "exit translation", "translation off"]),
    ("translate_on", ["phien dich", "che do dich", "bat dich", "dich giup", "translate", "translation",
                      "interpreter", "translation mode"]),
    ("quit", ["thoat", "tam biet", "ket thuc chuong trinh", "exit", "quit", "goodbye", "bye"]),
    ("lang_en", ["tieng anh", "english", "inh lit", "speak english"]),
    ("lang_vi", ["tieng viet", "vietnamese", "viet nam"]),
    ("posture", ["dang ngoi", "tu the ngoi", "theo doi ngoi", "che do ngoi", "ngoi thang", "posture", "sitting"]),
    ("calibrate", ["hieu chinh", "can chinh", "ghi nho", "dang chuan", "calibrate", "calibration"]),
    ("count", ["bao nhieu", "may lan", "ket qua hien tai", "ngoi the nao", "how many", "how am i doing", "count"]),
    ("reset", ["dat lai", "lam lai", "reset", "bat dau lai", "xoa", "start over", "restart"]),
    ("pause", ["tam dung", "dung lai", "nghi", "pause", "stop", "wait"]),
    ("resume", ["tiep tuc", "bat dau", "resume", "continue", "start", "go on"]),
    ("summary", ["tong ket", "ket qua", "bao cao", "summary", "results", "report"]),
    ("time", ["may gio", "thoi gian", "bao lau", "what time", "time"]),
    ("help", ["giup", "huong dan", "lam duoc gi", "lenh", "help", "what can you do", "commands"]),
    ("hello", ["xin chao", "chao", "bin oi", "hello", "hi", "hey"]),
]


def strip_accents(text):
    text = text.lower().replace("đ", "d")
    text = unicodedata.normalize("NFD", text)
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def parse(text):
    """Trả về (lệnh, tham số) hoặc (None, None)."""
    plain = strip_accents(text)
    for cmd, keys in RULES:
        if any(re.search(rf"\b{re.escape(strip_accents(k))}\b", plain) for k in keys):
            return cmd, None
    return None, None
