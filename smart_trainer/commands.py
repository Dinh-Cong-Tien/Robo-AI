"""Hiểu lệnh nói tiếng Việt bằng từ khoá (bỏ dấu để khớp linh hoạt)."""
import re
import unicodedata

# (lệnh, [từ khoá không dấu, tiếng Việt + tiếng Anh]) — xét theo thứ tự, lệnh đầu tiên khớp được chọn
RULES = [
    ("translate_off", ["tat phien dich", "tat phien", "rung phien dich", "tat dich", "dung dich", "dung phien dich", "thoat phien dich",
                       "stop translating", "stop translation", "exit translation", "translation off"]),
    ("translate_on", ["phien dich", "che do dich", "bat dich", "dich giup", "translate", "translation",
                      "interpreter", "translation mode"]),
    ("quit", ["thoat", "thoat chuong trinh", "ket thuc chuong trinh", "tat ung dung", "exit", "quit"]),
    ("lang_en", ["tieng anh", "english", "inh lit", "speak english"]),
    ("lang_vi", ["tieng viet", "vietnamese"]),
    ("date", ["thu may", "ngay bao nhieu", "ngay may", "hom nay la ngay", "hom nay ngay", "what day",
              "what date", "today's date", "what is the date"]),
    ("weather", ["thoi tiet", "du bao", "nhiet do", "troi mua", "troi nang", "co mua khong", "mua khong",
                 "lanh khong", "nong khong", "weather", "temperature", "forecast", "will it rain"]),
    ("look", ["dang lam gi", "lam gi day", "ban thay gi", "ban thay toi", "ban thay minh", "nhin xem",
              "nhin minh", "nhin toi", "what am i doing", "what do you see", "look at me"]),
    ("gesture", ["cu chi", "nhan dien tay", "gesture", "gestures"]),
    ("count", ["bao nhieu cu chi", "ket qua hien tai", "nhan dien duoc", "how many", "how am i doing", "count"]),
    ("mode_mimic", ["che do bat chuoc", "chi bat chuoc", "bat chuoc thoi", "tat phan hoi", "mimic mode"]),
    ("mode_react", ["che do phan hoi", "bat phan hoi", "dap lai di", "react mode"]),
    ("reset", ["dat lai", "lam lai", "reset", "bat dau lai", "xoa", "start over", "restart"]),
    ("pause", ["tam dung", "dung lai", "nghi", "pause", "stop", "wait"]),
    ("resume", ["tiep tuc", "bat dau", "resume", "continue", "start", "go on"]),
    ("summary", ["tong ket", "ket qua", "bao cao", "summary", "results", "report"]),
    ("time", ["may gio", "thoi gian", "bao lau", "what time", "time"]),
    ("help", ["giup", "huong dan", "lam duoc gi", "lenh", "help", "what can you do", "commands"]),
    ("hello", ["xin chao", "chao", "bin oi", "hello", "hi", "hey", "alo", "a lo", "alu", "a lu", "allo",
               "bin", "e bin", "oi", "nghe khong", "co do khong"]),
]


def strip_accents(text):
    text = text.lower().replace("đ", "d")
    text = unicodedata.normalize("NFD", text)
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


QUESTION_MARKERS = ["la gi", "la ai", "o dau", "khi nao", "bao nhieu", "tai sao", "vi sao", "nhu the nao",
                    "the nao", "cai gi", "what", "who", "where", "when", "why", "how"]
# Lệnh vẫn ưu tiên kể cả khi câu có dạng câu hỏi
ALWAYS_COMMAND = {"translate_off", "translate_on", "quit", "date", "weather", "time"}


def is_question(text):
    plain = strip_accents(text)
    return len(plain.split()) >= 3 and any(re.search(rf"\b{m}\b", plain) for m in QUESTION_MARKERS)


def parse(text):
    """Trả về (lệnh, tham số) hoặc (None, None)."""
    plain = strip_accents(text)
    for cmd, keys in RULES:
        if any(re.search(rf"\b{re.escape(strip_accents(k))}\b", plain) for k in keys):
            return cmd, None
    return None, None
