"""Trả lời câu hỏi của người dùng.

- Ngày / thứ / giờ: lấy từ đồng hồ máy tính.
- Thời tiết: tra trên Internet (wttr.in, theo vị trí mạng của máy).
- Câu hỏi kiến thức ("Hà Nội là gì", "Albert Einstein là ai"...): tra Wikipedia
  tiếng Việt (hoặc tiếng Anh) rồi đọc 1-2 câu tóm tắt.

Các hàm ở đây có thể chậm (gọi mạng) nên App gọi chúng trong luồng nền.
"""
import datetime
import re

import requests

from commands import strip_accents
from i18n import get_lang, t

HEADERS = {"User-Agent": "RoboAI-student-project/1.0"}
WEEKDAYS = {"vi": ["thứ Hai", "thứ Ba", "thứ Tư", "thứ Năm", "thứ Sáu", "thứ Bảy", "Chủ nhật"],
            "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]}
MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
             "October", "November", "December"]

# Cụm từ để hỏi, bỏ đi để lấy chủ đề cần tra (so khớp trên chuỗi không dấu)
QUESTION_WORDS = [
    "cho minh biet", "cho toi biet", "ban co biet", "bin oi", "hay noi ve", "noi cho minh", "giai thich",
    "la gi", "la ai", "la cai gi", "o dau", "nghia la gi", "the nao", "ra sao", "nhu the nao",
    "tell me about", "what is", "what are", "who is", "who was", "where is", "explain",
]
TRAILING = {"khong", "vay", "nhe", "a", "ha", "nhi", "the"}   # từ đệm cuối câu


def today_answer():
    now = datetime.datetime.now()
    if get_lang() == "vi":
        return f"Hôm nay là {WEEKDAYS['vi'][now.weekday()]}, ngày {now.day} tháng {now.month} năm {now.year}."
    return f"Today is {WEEKDAYS['en'][now.weekday()]}, {MONTHS_EN[now.month - 1]} {now.day}, {now.year}."


def weather_answer():
    lang = get_lang()
    try:
        r = requests.get("https://wttr.in/", params={"format": "j1", "lang": lang}, headers=HEADERS, timeout=8)
        r.raise_for_status()
        data = r.json()
        cur = data["current_condition"][0]
        desc = (cur.get(f"lang_{lang}") or cur.get("weatherDesc"))[0]["value"]
        area = data.get("nearest_area", [{}])[0].get("areaName", [{"value": ""}])[0]["value"]
        return t("weather", place=area, desc=desc.lower() if lang == "vi" else desc,
                 temp=cur["temp_C"], feels=cur["FeelsLikeC"], hum=cur["humidity"])
    except Exception as e:
        print(f"[Hỏi đáp] Lỗi thời tiết: {e}")
        return t("web_error")


def _topic(question):
    plain = " " + strip_accents(question) + " "
    words = question.split()
    plain_words = strip_accents(question).split()
    drop = set()
    for qw in QUESTION_WORDS:
        n = len(qw.split())
        for i in range(len(plain_words) - n + 1):
            if " ".join(plain_words[i:i + n]) == qw:
                drop.update(range(i, i + n))
    kept = [w for i, w in enumerate(words) if i not in drop]
    while kept and strip_accents(re.sub(r"[?!.,]", "", kept[-1])) in TRAILING:
        kept.pop()
    topic = re.sub(r"[?!.,]", "", " ".join(kept)).strip()
    return topic if topic else plain.strip()


def wiki_answer(question):
    lang = get_lang()
    topic = _topic(question)
    if len(topic) < 2:
        return None
    base = f"https://{lang}.wikipedia.org"
    try:
        r = requests.get(f"{base}/w/api.php", headers=HEADERS, timeout=8, params={
            "action": "query", "list": "search", "srsearch": topic, "srlimit": 1, "format": "json"})
        r.raise_for_status()
        hits = r.json()["query"]["search"]
        if not hits:
            return t("web_not_found", q=topic)
        title = hits[0]["title"]
        r = requests.get(f"{base}/api/rest_v1/page/summary/{requests.utils.quote(title)}",
                         headers=HEADERS, timeout=8)
        r.raise_for_status()
        extract = r.json().get("extract", "").strip()
        if not extract:
            return t("web_not_found", q=topic)
        extract = re.sub(r"\s*\([^()]*\)", "", extract)          # bỏ phần trong ngoặc cho dễ nghe
        sentences = re.split(r"(?<=[.!?])\s+", extract)
        answer = sentences[0]
        if len(sentences) > 1 and len(answer) + len(sentences[1]) < 220:
            answer += " " + sentences[1]
        if len(answer) > 240:                                     # câu quá dài: cắt ở dấu phẩy / dấu cách
            cut = max(answer.rfind(",", 0, 240), answer.rfind(" ", 0, 240))
            answer = answer[:cut].rstrip(",") + "."
        return answer
    except Exception as e:
        print(f"[Hỏi đáp] Lỗi tra cứu: {e}")
        return t("web_error")


def looks_like_question(text):
    """Câu đủ dài để coi là câu hỏi (tránh tra cứu tiếng ồn / từ đơn lẻ)."""
    return len(text.split()) >= 3
