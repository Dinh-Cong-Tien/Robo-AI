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
ALWAYS_COMMAND = {"translate_off", "translate_on", "quit", "date", "weather", "time", "action", "action_ai"}

# ---------------------------------------------------------------- lệnh động tác bằng giọng nói
# "vẫy tay", "giơ tay trái", "cúi chào", "bắn tim", "vẫy tay rồi cúi chào"... -> robot làm động tác đó.
# (động tác, [từ khoá không dấu]) — so khớp cụm dài trước
ACTIONS = [
    ("wave", ["vay tay", "vay chao", "vay vay", "wave", "waving"]),
    ("bow", ["cui chao", "cui dau chao", "cui nguoi", "cui dau", "bow"]),
    ("namaste", ["chap tay", "namaste"]),
    ("clap", ["vo tay", "clap", "clap your hands"]),
    ("heart", ["ban tim", "tha tim", "lam hinh trai tim", "make a heart", "heart sign"]),
    ("thumbs_up", ["gio ngon cai", "ngon cai len", "like di", "gio like", "thumbs up"]),
    ("thumbs_down", ["ngon cai xuong", "dislike", "thumbs down"]),
    ("victory", ["chu v", "hinh chu v", "victory", "peace sign"]),
    ("point_up", ["chi len", "chi tay len", "gio ngon tro", "point up"]),
    ("ok", ["ky hieu ok", "dau ok", "ra dau ok", "ok sign"]),
    ("call", ["goi dien di", "lam dong tac goi dien", "nghe dien thoai", "call me sign"]),
    ("ily", ["i love you bang tay", "ky hieu i love you", "i love you sign"]),
    ("cheer", ["gio hai tay", "gio ca hai tay", "hoan ho", "cheer", "raise both hands"]),
    ("high_five", ["gio tay", "dap tay", "high five", "raise your hand", "raise hand"]),
    ("fist_pump", ["co len", "gio nam dam", "nam tay", "fist pump"]),
    ("nod", ["gat dau", "nod"]),
    ("shake", ["lac dau", "shake your head"]),
    ("think", ["suy nghi di", "lam bo suy nghi", "chong cam", "think pose"]),
    ("shrug", ["nhun vai", "shrug"]),
    ("peekaboo", ["u oa", "che mat", "peekaboo", "peek a boo"]),
    ("hands_on_head", ["tay len dau", "dat tay len dau", "om dau di", "hai tay om dau", "hands on head"]),
    ("cross_arms", ["khoanh tay", "cross your arms", "fold your arms", "cross arms"]),
    ("dance", ["nhay", "nhay mua", "nhay di", "dance"]),
    # toàn thân
    ("squat", ["ngoi xuong", "ngoi xom", "ngoi di", "squat", "sit down"]),
    ("attention", ["dung len", "dung day", "dung thang", "dung nghiem", "stand up", "stand straight"]),
    ("t_pose", ["dang tay", "dang hai tay", "dang tay ra", "giang tay", "gang tay ra", "spread your arms",
                "t pose"]),
    ("arms_forward", ["dua tay ra truoc", "gio tay ra truoc", "duoi tay ra truoc", "dua hai tay ra truoc",
                      "arms forward"]),
    ("hug", ["om minh", "om mot cai", "om di", "om nhau", "hug", "hug me"]),
    ("turn", ["quay nguoi", "xoay nguoi", "quay sang", "xoay sang", "quay trai", "quay phai", "quay lai",
              "turn around", "turn left", "turn right"]),
    ("side_bend", ["nghieng nguoi", "nghieng sang", "uon nguoi", "lean left", "lean right", "bend sideways"]),
    ("walk", ["di bo", "buoc di", "di tai cho", "dam chan", "di thu", "walk", "march"]),
    ("jump", ["nhay len", "bat nhay", "nhay cao", "jump"]),
    ("kick", ["da chan", "da bong", "kick"]),
    ("knee_up", ["co chan", "gio chan", "nhac chan", "dung mot chan", "co goi", "raise your leg", "knee up"]),
    ("stretch", ["vuon vai", "vuon nguoi", "stretch"]),
    ("point_side", ["chi sang", "chi qua", "chi ve ben", "point left", "point right"]),
]
# động tác ghép từ nhiều động tác có sẵn
SEQUENCES = {"dance": ["cheer", "clap", "fist_pump", "fist_pump@other", "cheer"]}
_ACTION_KEYS = sorted(((k, a) for a, ks in ACTIONS for k in ks), key=lambda x: -len(x[0].split()))
_SPLIT = re.compile(r"\b(?:roi|sau do|xong roi|xong|tiep theo|va|then|and)\b")


def _side(plain):
    """Tay nào: chỉ tính "trái/phải" khi đi với "tay"/"bên" (tránh nhầm "phải" = "cần phải")."""
    if re.search(r"\b(tay|ben|chan|sang|qua|quay|xoay|phia|nghieng) trai\b|\bleft\b", plain):
        return "left"
    if re.search(r"\b(tay|ben|chan|sang|qua|quay|xoay|phia|nghieng) phai\b|\bright\b", plain):
        return "right"
    return None                                # không nói tay nào


def is_question(text):
    plain = strip_accents(text)
    return len(plain.split()) >= 3 and any(re.search(rf"\b{m}\b", plain) for m in QUESTION_MARKERS)


def parse(text):
    """Trả về (lệnh, tham số) hoặc (None, None). Lệnh động tác: ("action", [(động tác, tay)])."""
    import pose_composer
    plain = strip_accents(text)
    plan = pose_composer.parse(text)
    if plan:                                   # "vẫy tay chào" là lệnh động tác, không chỉ là lời chào
        return "action", plan
    if pose_composer.strong_action(text):      # "làm động tác chào mặt trời" không phải lời chào
        return "action_ai", text
    for cmd, keys in RULES:
        if any(re.search(rf"\b{re.escape(strip_accents(k))}\b", plain) for k in keys):
            return cmd, None
    if pose_composer.looks_like_action(text):  # động tác lạ: nhờ AI trên máy dịch ra các bước đơn giản
        return "action_ai", text
    return None, None
