"""Trò chuyện cơ bản ngay trên máy (không cần mạng, không cần đăng nhập AI).

Bin nhận ra các câu nói thường gặp (hỏi tên, hỏi thăm, cảm ơn, khen, buồn, vui, kể chuyện cười,
tạm biệt...) rồi trả lời bằng lời kèm một động tác robot phù hợp. Câu nào không khớp thì Bin vẫn
đáp lại (nhắc lại ý đã nghe và hỏi thêm), không im lặng.
"""
import random
import re

from commands import strip_accents
from i18n import get_lang

JOKES_VI = [
    "Tại sao máy tính hay bị lạnh? Vì nó luôn để cửa sổ mở.",
    "Hỏi: tại sao con cá không biết nói? Đáp: vì nó đang ngậm nước!",
    "Robot đi khám bác sĩ. Bác sĩ hỏi bị sao. Robot nói: dạo này em hay bị lỗi vặt ạ.",
    "Bạn biết ai không bao giờ ngủ không? Là robot như mình nè, vì mình chỉ có chế độ chờ thôi!",
    "Mình định kể chuyện về pin điện thoại, nhưng thôi, chuyện đó không có kết thúc vui.",
]
JOKES_EN = [
    "Why did the robot go on vacation? It needed to recharge its batteries.",
    "Why was the computer cold? It left its Windows open.",
    "I told my robot friend a joke about memory. He forgot to laugh.",
]

# (mẫu câu không dấu, [câu trả lời tiếng Việt], [câu trả lời tiếng Anh], động tác robot)
RULES = [
    (r"\b(ban|bin) ten (la )?gi\b|\bten (cua )?ban\b|\bban la ai\b|\bwhat('?s| is) your name\b|\bwho are you\b",
     ["Mình là Bin, robot hình người trong đồ án Robotic và AI nè. Rất vui được làm quen với bạn!"],
     ["I'm Bin, the humanoid robot of this Robotics and AI project. Nice to meet you!"], "wave"),
    (r"\b(ban )?(co )?khoe khong\b|\bkhoe chu\b|\bhow are you\b",
     ["Mình khỏe lắm, pin đầy năng lượng luôn! Còn bạn hôm nay thế nào?",
      "Mình vẫn ổn, cảm ơn bạn hỏi thăm nha! Bạn thì sao?"],
     ["I'm great, fully charged! How about you?"], "thumbs_up"),
    (r"\bcam on\b|\bcamon\b|\bthank",
     ["Không có gì đâu, mình luôn sẵn lòng giúp bạn!", "Dạ không có chi, bạn cứ gọi mình nhé!"],
     ["You're welcome, happy to help!"], "nod"),
    (r"\bxin loi\b|\bsorry\b",
     ["Không sao đâu, mình không giận bạn đâu mà!"], ["No worries at all!"], "nod"),
    (r"\b(gioi|hay|tuyet|dinh|xin|ngau) (qua|that|lam|ghe)\b|\bgioi ghe\b|\bgood job\b|\bawesome\b|\bcool\b",
     ["Hihi, cảm ơn bạn đã khen nha! Mình sẽ cố gắng hơn nữa.", "Bạn khen làm mình vui quá trời luôn!"],
     ["Thank you, that makes me happy!"], "ily"),
    (r"\b(minh|toi|em|tui) (dang |hoi |rat |that )?(buon|chan|met|stress|co don)\b|\bbuon qua\b|\bmet qua\b|\bi('?m| am) (sad|tired)\b",
     ["Ôm bạn một cái nè. Nghỉ ngơi một chút, uống ngụm nước, mọi chuyện rồi sẽ ổn thôi.",
      "Mình ở đây với bạn nè. Bạn muốn kể cho mình nghe chuyện gì không?"],
     ["Sending you a big hug. Take a short break, things will get better."], "heart"),
    (r"\b(minh|toi|em|tui) (dang |rat |that )?(vui|hanh phuc|phan khich)\b|\bvui qua\b|\bi('?m| am) happy\b",
     ["Tuyệt vời! Bạn vui là mình cũng vui lây luôn!"], ["Awesome! Your happiness makes me happy too!"], "cheer"),
    (r"\b(ke|noi) (mot )?(chuyen )?cuoi\b|\bchuyen cuoi\b|\bcho (minh|toi|tui) cuoi\b|\btell (me )?a joke\b|\bjoke\b",
     None, None, "shrug"),
    (r"\b(ban )?(lam|biet lam) (duoc )?(nhung )?(gi|cai gi)\b|\bban co the lam gi\b|\bwhat can you do\b",
     ["Mình bắt chước cơ thể và bàn tay bạn, nhận ra cử chỉ như vẫy tay, cúi chào, vỗ tay, bắn tim, "
      "phiên dịch giọng nói và trả lời câu hỏi. Bạn thử vẫy tay với mình xem!"],
     ["I mirror your body and hands, recognize gestures like waving, bowing, clapping, translate speech and "
      "answer questions. Try waving at me!"], "wave"),
    (r"\bbao nhieu tuoi\b|\bmay tuoi\b|\bhow old\b",
     ["Mình mới được tạo ra trong đồ án năm nay thôi, nên vẫn còn là robot em bé đó!"],
     ["I was built for this project this year, so I'm still a baby robot!"], "shrug"),
    (r"\b(yeu|thich|quy|thuong) (ban|bin)\b|\bi (love|like) you\b",
     ["Mình cũng quý bạn lắm luôn!"], ["I like you too!"], "heart"),
    (r"\ban (com|sang|trua|toi)? ?chua\b|\bdoi (bung|qua)\b|\bhave you eaten\b",
     ["Robot không ăn cơm, mình chạy bằng điện thôi! Còn bạn ăn chưa, nhớ ăn uống đầy đủ nha."],
     ["Robots don't eat, I run on electricity! Have you eaten?"], "shrug"),
    (r"\bban (dang )?lam gi (the|vay|do)?\b|\bwhat are you doing\b",
     ["Mình đang nhìn và bắt chước bạn đó! Bạn thử giơ tay xem."], ["I'm watching and copying you!"], "wave"),
    (r"\bhat\b|\bsing\b",
     ["Một con vịt xòe ra hai cái cánh, nó kêu rằng quác quác quác, quạc quạc quạc! Hihi, mình chỉ thuộc tới đó thôi."],
     ["La la la, I'm a happy robot! That's all the song I know."], "clap"),
    (r"\b(nhay|mua|dance)\b",
     ["Xem mình nhảy nè! Một, hai, ba, dô!"], ["Watch me dance!"], "cheer"),
    (r"\b(tam biet|bye|hen gap lai|di ngu|chuc ngu ngon|good ?night)\b",
     ["Tạm biệt bạn, hẹn gặp lại nhé!", "Chúc bạn một ngày thật vui, hẹn gặp lại nha!"],
     ["Goodbye, see you soon!"], "wave"),
    (r"^(dung roi|chuan|chinh xac|dong y|ok|oke|okay|uh|u|vang|da|da vang)( a| nhe| nha)?$",
     ["Dạ, mình hiểu rồi!"], ["Got it!"], "nod"),
    (r"^(khong|ko|hong|no|khong can|thoi)( a| nhe| nha)?$",
     ["Dạ vâng, không sao đâu."], ["Alright, no problem."], "nod"),
]


def reply(text):
    """Trả về (câu trả lời, động tác robot) nếu khớp một mẫu câu, ngược lại (None, None)."""
    plain = strip_accents(text).strip()
    vi = get_lang() == "vi"
    for pattern, ans_vi, ans_en, anim in RULES:
        if re.search(pattern, plain):
            if ans_vi is None:                              # kể chuyện cười
                return random.choice(JOKES_VI if vi else JOKES_EN), anim
            return random.choice(ans_vi if vi else ans_en), anim
    return None, None


def fallback(text):
    """Câu không khớp mẫu nào: vẫn đáp lại tự nhiên, nhắc lại ý đã nghe để người dùng biết Bin có nghe."""
    short = text.strip()
    if len(short) > 50:
        short = short[:50].rsplit(" ", 1)[0] + "..."
    if get_lang() == "vi":
        return random.choice([
            f"Mình nghe bạn nói: {short}. Bạn kể thêm cho mình nghe đi!",
            f"À, {short}. Hay đó! Bạn nói rõ hơn một chút được không?",
        ]), "nod"
    return f"I heard: {short}. Tell me more!", "nod"
