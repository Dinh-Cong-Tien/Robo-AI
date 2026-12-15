"""Trả lời câu hỏi của người dùng.

- Ngày / thứ / giờ: lấy từ đồng hồ máy tính.
- Thời tiết: Open-Meteo (miễn phí): hiểu địa điểm ("ở Hà Nội") và ngày ("ngày mai", "thứ bảy"); không nói
  địa điểm thì dùng vị trí mạng của máy.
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


# ---------------------------------------------------------------- thời tiết
# Open-Meteo: miễn phí, không cần khoá; hiểu tên địa danh tiếng Việt ("Hà Nội", "Đà Lạt"...).
GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

# Các từ trong câu hỏi thời tiết không phải tên địa danh (so khớp không dấu, cụm dài trước)
WEATHER_FILLER = sorted([
    "du bao thoi tiet", "du bao", "thoi tiet", "nhiet do", "bao nhieu do", "co mua khong", "co mua", "troi mua",
    "troi nang", "mua khong", "nang khong", "lanh khong", "nong khong", "the nao", "ra sao", "nhu the nao",
    "nhu nao", "hom nay", "ngay mai", "ngay kia", "ngay mot", "mai", "mot", "toi nay", "sang mai", "chieu nay",
    "cuoi tuan", "tuan nay", "bin oi", "bin", "oi", "cho minh biet", "cho toi biet", "cho minh hoi", "minh hoi",
    "xem giup", "xem", "giup minh", "di", "nhe", "vay", "a", "khong", "o", "tai", "cua", "thanh pho", "tp", "tinh",
    "weather", "forecast", "temperature", "today", "tomorrow", "in", "at", "for", "the", "what", "whats",
    "what's", "is", "will", "be", "it", "how", "like", "rain", "tonight", "this", "weekend", "hows", "how's",
    "thu hai", "thu ba", "thu tu", "thu nam", "thu sau", "thu bay", "chu nhat", "thu 2", "thu 3", "thu 4",
    "thu 5", "thu 6", "thu 7",
], key=lambda x: -len(x.split()))
PLACE_ALIASES = {"sai gon": "Hồ Chí Minh", "sg": "Hồ Chí Minh", "hcm": "Hồ Chí Minh", "ho chi minh": "Hồ Chí Minh",
                 "ha noi": "Hà Nội", "hn": "Hà Nội", "da lat": "Đà Lạt", "hue": "Huế", "da nang": "Đà Nẵng"}
WEEKDAY_WORDS = {"thu hai": 0, "thu 2": 0, "thu ba": 1, "thu 3": 1, "thu tu": 2, "thu 4": 2, "thu nam": 3,
                 "thu 5": 3, "thu sau": 4, "thu 6": 4, "thu bay": 5, "thu 7": 5, "chu nhat": 6, "cuoi tuan": 5,
                 "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5,
                 "sunday": 6, "weekend": 5}
# Mã thời tiết WMO -> mô tả
WMO = {0: ("trời quang", "clear sky"), 1: ("trời ít mây", "mainly clear"), 2: ("có mây", "partly cloudy"),
       3: ("nhiều mây, âm u", "overcast"), 45: ("có sương mù", "foggy"), 48: ("sương mù đóng băng", "icy fog"),
       51: ("mưa phùn nhẹ", "light drizzle"), 53: ("mưa phùn", "drizzle"), 55: ("mưa phùn dày", "dense drizzle"),
       56: ("mưa phùn lạnh", "freezing drizzle"), 57: ("mưa phùn lạnh", "freezing drizzle"),
       61: ("mưa nhỏ", "light rain"), 63: ("mưa vừa", "moderate rain"), 65: ("mưa to", "heavy rain"),
       66: ("mưa lạnh", "freezing rain"), 67: ("mưa lạnh to", "heavy freezing rain"),
       71: ("tuyết rơi nhẹ", "light snow"), 73: ("tuyết rơi", "snow"), 75: ("tuyết rơi dày", "heavy snow"),
       77: ("có hạt tuyết", "snow grains"), 80: ("mưa rào nhẹ", "light showers"), 81: ("mưa rào", "showers"),
       82: ("mưa rào rất to", "violent showers"), 85: ("mưa tuyết", "snow showers"),
       86: ("mưa tuyết to", "heavy snow showers"), 95: ("có dông", "thunderstorm"),
       96: ("dông kèm mưa đá", "thunderstorm with hail"), 99: ("dông kèm mưa đá to", "thunderstorm with heavy hail")}


def parse_weather_query(text):
    """Tách (địa điểm hoặc None, số ngày tính từ hôm nay) từ câu hỏi thời tiết.
    vd. "dự báo thời tiết ngày mai ở Hà Nội" -> ("Hà Nội", 1)."""
    words = re.sub(r"[?!.,]", " ", text).split()
    plain = [strip_accents(w) for w in words]
    joined = " " + " ".join(plain) + " "
    day = 0
    if " ngay kia " in joined or " ngay mot " in joined or re.search(r" mot( |$)", joined):
        day = 2
    elif " mai " in joined or " tomorrow " in joined:
        day = 1
    else:
        for key, wd in WEEKDAY_WORDS.items():
            if f" {key} " in joined:
                day = (wd - datetime.date.today().weekday()) % 7
                break
    drop = set()
    for phrase in WEATHER_FILLER:
        n = len(phrase.split())
        for k in range(len(plain) - n + 1):
            if " ".join(plain[k:k + n]) == phrase and not drop.intersection(range(k, k + n)):
                drop.update(range(k, k + n))
    place = " ".join(w for k, w in enumerate(words) if k not in drop).strip()
    if len(strip_accents(place)) < 2:
        return None, day
    return PLACE_ALIASES.get(strip_accents(place), place), day


def _geocode(place, lang):
    r = requests.get(GEO_URL, params={"name": place, "count": 5, "language": "vi" if lang == "vi" else "en"},
                     headers=HEADERS, timeout=8)
    r.raise_for_status()
    results = r.json().get("results") or []
    if not results:
        return None
    # ưu tiên nơi đông dân nhất ở Việt Nam, rồi đông dân nhất nói chung
    results.sort(key=lambda x: (x.get("country_code") == "VN", x.get("population") or 0), reverse=True)
    best = results[0]
    return best["latitude"], best["longitude"], best["name"].replace("Ð", "Đ")


def _my_location():
    """Vị trí gần đúng theo mạng của máy (khi câu hỏi không nói địa điểm)."""
    r = requests.get("https://wttr.in/", params={"format": "j1"}, headers=HEADERS, timeout=8)
    r.raise_for_status()
    area = r.json()["nearest_area"][0]
    return float(area["latitude"]), float(area["longitude"]), t("weather_here")


def weather_answer(text=""):
    """Trả lời câu hỏi thời tiết: hiểu địa điểm ("ở Hà Nội") và ngày ("hôm nay", "ngày mai", "thứ bảy")."""
    lang = get_lang()
    li = 0 if lang == "vi" else 1
    place, day = parse_weather_query(text)
    try:
        loc = _geocode(place, lang) if place else _my_location()
        if loc is None:
            return t("weather_no_place", place=place)
        lat, lon, name = loc
        r = requests.get(FORECAST_URL, headers=HEADERS, timeout=8, params={
            "latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 7,
            "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"})
        r.raise_for_status()
        data = r.json()
        d = data["daily"]
        desc = WMO.get(d["weather_code"][day], ("", ""))[li]
        rain = d["precipitation_probability_max"][day]
        lo, hi = round(d["temperature_2m_min"][day]), round(d["temperature_2m_max"][day])
        if day == 0:
            cur = data["current"]
            now_desc = WMO.get(cur["weather_code"], ("", ""))[li]
            return t("weather_today", place=name, desc=now_desc, temp=round(cur["temperature_2m"]),
                     feels=round(cur["apparent_temperature"]), lo=lo, hi=hi, rain=rain)
        date = datetime.date.fromisoformat(d["time"][day])
        when = (t("weather_tomorrow") if day == 1 else
                (f"{WEEKDAYS['vi'][date.weekday()]} ngày {date.day}/{date.month}" if lang == "vi"
                 else f"{WEEKDAYS['en'][date.weekday()]} {MONTHS_EN[date.month - 1]} {date.day}"))
        answer = t("weather_day", when=when, place=name, desc=desc, lo=lo, hi=hi, rain=rain)
        return answer[:1].upper() + answer[1:]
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
