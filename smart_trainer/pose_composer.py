"""Ghép động tác robot từ câu nói tự do (tiếng Việt / tiếng Anh).

Thay vì một danh sách động tác cố định, câu được hiểu theo các thành phần:
    BỘ PHẬN   tay trái / tay phải / hai tay, chân, đầu, người (thân), cả thân
    HÀNH ĐỘNG giơ, hạ, dang, đưa, co, duỗi, đá, vẫy, lắc, xoay, cúi, nghiêng, đặt/chạm/che/ôm..., nằm, quỳ...
    HƯỚNG     lên, xuống, sang ngang, ra trước, ra sau, chéo, sang trái / phải
    ĐIỂM CHẠM đầu, trán, mặt, mắt, miệng, cằm, má, tai, cổ, vai, ngực, bụng, hông, eo, lưng, mông, đùi, gối, chân, sàn
    MỨC ĐỘ    một chút / thật cao, nhanh / chậm, N lần, N giây, giữ nguyên
và các hoạt động quen thuộc (chạy, bơi, bay, đấm bốc, đạp xe, chống đẩy, trồng cây chuối, giả làm con gà...).

"và", "," hoặc "đồng thời" -> làm CÙNG LÚC (nếu khác bộ phận); "rồi", "sau đó", "xong" -> làm LẦN LƯỢT.

parse(text) -> Plan(steps=[(thời lượng, hàm t -> spec)], label) hoặc None.
spec: {"arms": {"left"|"right": (cánh tay, cẳng tay, (ngón tay, lòng bàn tay) | None, độ co ngón)
                                  hoặc ("touch", điểm chạm, hướng khuỷu, độ co ngón, phía, lệch)},
       "joints": {tên khớp: góc}, "root": (nghiêng, ngả, xoay), "lift": m, "move": (x, y), "ground": 0/1}
Hướng trong hệ robot: x ra trước (về phía người xem), y sang TRÁI của robot, z lên trên.
"""
import math
import re
from dataclasses import dataclass, field

from commands import SEQUENCES, strip_accents

FINGERS = ("thumb", "index", "middle", "ring", "pinky")
OPEN = dict.fromkeys(FINGERS, 0.05)
FIST = dict.fromkeys(FINGERS, 1.0)
HALF = dict.fromkeys(FINGERS, 0.5)
POINT = dict(FIST, index=0.0)
FWD = (1, 0, 0)
TAU = 2 * math.pi
VI_MARKS = set("ăâđêôơưáàảãạấầẩẫậắằẳẵặéèẻẽẹếềểễệíìỉĩịóòỏõọốồổỗộớờởỡợúùủũụứừửữựýỳỷỹỵ")


def _sm(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def _hold(t, dur, ramp=0.6):
    """0 -> 1 -> giữ -> 0: động tác làm một lần trong `dur` giây rồi trở lại."""
    ramp = min(ramp, dur / 2.5)
    return _sm(t / ramp) * _sm((dur - t) / ramp)


def _lerp(a, b, k):
    return tuple(x + k * (y - x) for x, y in zip(a, b))


# --------------------------------------------------------------------------------------------- tư thế tay
def arm(direction, s, amp=1.0, curls=None):
    """Tay theo hướng: up, side, forward, back, down, diag_up, diag_down, fwd_up, flex, bent, point..."""
    o = curls or OPEN
    if direction == "up":
        u = (0.05, s * 0.22, 1) if amp >= 0.8 else (0.75, s * 0.2, 0.55)
        return u, u, (u, FWD), o
    if direction == "side":
        u = (0.0, s, 0.03) if amp >= 0.8 else (0.1, s * 0.75, -0.6)
        return u, u, (u, (0, 0, -1)), o
    if direction == "forward":
        u = (1, s * 0.12, 0.0) if amp >= 0.8 else (0.7, s * 0.12, -0.7)
        return u, (1, 0, 0.0), ((1, 0, 0.0), (0, 0, -1)), o
    if direction == "back":
        return (-0.55, s * 0.25, -0.8), (-0.5, s * 0.1, -0.85), None, o
    if direction == "down":
        return (0.02, s * 0.12, -1), (0.05, s * 0.04, -1), ((0.05, s * 0.04, -1), (0, -s, 0)), o
    if direction == "diag_up":
        u = (0.1, s * 0.75, 0.7)
        return u, u, (u, FWD), o
    if direction == "diag_down":
        u = (0.1, s * 0.75, -0.7)
        return u, u, (u, FWD), o
    if direction == "fwd_up":
        u = (0.7, s * 0.2, 0.7)
        return u, u, (u, (0, 0, -1)), o
    if direction == "flex":                       # khoe cơ bắp
        return (0.0, s, 0.05), (0.1, 0.0, 1), None, curls or FIST
    if direction == "bent":                       # gập khuỷu tay, cẳng tay ra trước
        return (0.15, s * 0.25, -1), (1, -s * 0.1, 0.2), None, curls or FIST
    if direction == "point_fwd":
        return (1, s * 0.12, 0.05), (1, 0, 0.05), ((1, 0, 0.05), (0, -s, 0)), POINT
    if direction == "point_side":
        return (0.1, s, 0.1), (0.1, s, 0.1), ((0.1, s, 0.1), (0, 0, -1)), POINT
    if direction == "point_up":
        return (0.35, s * 0.35, 0.1), (0.15, 0, 1), ((0.15, 0, 1), FWD), POINT
    raise ValueError(direction)


def touch(where, hint=(0.2, 1, -0.6), curls=None, mirror=1, off=(0.0, 0.0, 0.0)):
    return ("touch", where, hint, curls or OPEN, mirror, off)


def legs(side, hip=0.0, knee=0.0, ankle=0.0, roll=0.0, yaw=0.0):
    s = 1 if side == "left" else -1
    return {f"{side}_hip_pitch_joint": hip, f"{side}_knee_joint": knee, f"{side}_ankle_pitch_joint": ankle,
            f"{side}_hip_roll_joint": s * roll, f"{side}_hip_yaw_joint": s * yaw}


def both_legs(**kw):
    j = legs("left", **kw)
    j.update(legs("right", **kw))
    return j


SIDES = {"left": 1, "right": -1}
OTHER = {"left": "right", "right": "left"}


@dataclass
class Prim:
    """Một thành phần động tác: hàm t -> spec (một phần), thời lượng, các bộ phận dùng tới."""
    fn: object
    dur: float
    limbs: set
    osc: bool = False                  # động tác lặp (vẫy, lắc...) hay tư thế giữ yên
    say: str = ""


@dataclass
class Plan:
    steps: list = field(default_factory=list)       # [(thời lượng, hàm t -> spec)]
    label: str = ""
    full: bool = True


# ------------------------------------------------------------------------------------- tiện ích đọc câu
class Text:
    def __init__(self, raw):
        self.raw = raw
        self.acc = " " + re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", raw.lower())).strip() + " "
        self.plain = strip_accents(self.acc)
        self.has_marks = any(c in VI_MARKS for c in self.acc)

    def has(self, *pats):
        """Tìm cụm từ (có dấu); nếu câu gõ không dấu thì so không dấu."""
        for p in pats:
            if self.has_marks:
                if re.search(rf"(?<!\w){p}(?!\w)", self.acc):
                    return True
            elif re.search(rf"(?<!\w){strip_accents(p)}(?!\w)", self.plain):
                return True
        return False

    def hasp(self, *pats):
        """So không dấu (cho từ không bị nhầm nghĩa khi bỏ dấu)."""
        return any(re.search(rf"(?<!\w){p}(?!\w)", self.plain) for p in pats)


NUMS = {"một": 1, "hai": 2, "ba": 3, "bốn": 4, "tư": 4, "năm": 5, "sáu": 6, "bảy": 7, "tám": 8, "chín": 9,
        "mười": 10, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "ten": 10,
        "once": 1, "twice": 2}


def _count(x, unit):
    m = re.search(rf"(\d+|{'|'.join(NUMS)})\s+({unit})", x.acc)
    if m:
        n = m.group(1)
        return int(n) if n.isdigit() else NUMS[n]
    return None


def _arm_sides(x, default=("right",)):
    if x.has("hai tay", "2 tay", "cả hai tay", "hai cánh tay", "cả 2 tay", "hai bàn tay", "both hands", "both arms",
             "hands", "arms"):
        return ("left", "right")
    if x.has("tay trái", "cánh tay trái", "bàn tay trái", "tay bên trái", "left hand", "left arm"):
        return ("left",)
    if x.has("tay phải", "cánh tay phải", "bàn tay phải", "tay bên phải", "right hand", "right arm"):
        return ("right",)
    return default


def _leg_sides(x, default=("right",)):
    if x.has("hai chân", "2 chân", "cả hai chân", "both legs", "both feet", "legs"):
        return ("left", "right")
    if x.has("chân trái", "gối trái", "đầu gối trái", "left leg", "left foot", "left knee"):
        return ("left",)
    if x.has("chân phải", "gối phải", "đầu gối phải", "right leg", "right foot", "right knee"):
        return ("right",)
    return default


def _dir_side(x):
    """sang trái / sang phải (của robot) cho đầu, thân, chỉ tay, bước chân."""
    if x.has("sang trái", "qua trái", "bên trái", "phía trái", "về trái", "trái", "to the left", "left"):
        return "left"
    if x.has("sang phải", "qua phải", "bên phải", "phía phải", "về phải", "phải", "to the right", "right"):
        return "right"
    return None


# ------------------------------------------------------------------------------------- các nhóm động tác
def _touch_prims(x, amp, speed):
    verbs = ("đặt", "để", "chạm", "sờ", "chống", "ôm", "che", "bịt", "xoa", "gãi", "vỗ", "đập", "giữ", "áp",
             "đưa tay lên", "đưa tay vào", "đưa tay ra sau", "chấp tay", "touch", "put", "cover", "hold",
             "rub", "scratch", "pat", "hands on", "hand on")
    if not x.has(*verbs):
        return []
    targets = [
        ("knee", ("đầu gối", "gối", "knee", "knees")), ("back_head", ("sau gáy", "gáy", "sau đầu", "back of head")),
        ("forehead", ("trán", "forehead")), ("eyes", ("mắt", "eyes", "eye")), ("face", ("mặt", "face")),
        ("mouth", ("miệng", "môi", "mũi", "mouth", "nose", "lips")), ("chin", ("cằm", "chin")),
        ("cheek", ("má", "cheek", "cheeks")), ("ear", ("tai", "ear", "ears")), ("neck", ("cổ", "neck")),
        ("shoulder", ("vai", "shoulder", "shoulders")), ("chest", ("ngực", "tim", "chest", "heart")),
        ("belly", ("bụng", "belly", "stomach", "tummy")), ("hip", ("hông", "hips", "hip")),
        ("waist", ("eo", "waist")), ("back", ("lưng", "back")), ("bottom", ("mông", "bottom", "butt")),
        ("thigh", ("đùi", "thigh", "thighs")), ("foot", ("bàn chân", "mũi chân", "ngón chân", "chân", "toes", "feet", "foot")),
        ("floor", ("đất", "sàn", "sàn nhà", "floor", "ground")), ("head", ("đầu", "tóc", "head", "hair")),
    ]
    where = next((w for w, keys in targets if x.has(*keys)), None)
    if where is None:
        return []
    if where == "floor" and not x.has("chạm", "sờ", "touch", "đặt", "chống"):
        return []
    pair_default = where in ("hip", "waist", "face", "eyes", "ear", "cheek", "knee", "thigh", "floor", "back_head") \
        or x.has("ôm đầu", "ôm mặt", "ôm má")
    sides = _arm_sides(x, ("left", "right") if pair_default else ("right",))
    wig = 0.0
    if x.has("gãi", "xoa", "scratch", "rub"):
        wig = 0.02
    if x.has("vỗ", "đập", "pat"):
        wig = 0.035
    curls = HALF if x.has("gãi", "scratch") else OPEN
    hint = {"hip": (-0.6, 1, 0.1), "waist": (-0.5, 1, 0.0), "back": (-0.8, 1, -0.2), "bottom": (-0.6, 0.6, -0.5),
            "back_head": (0.0, 1, 0.5), "head": (0.1, 1, 0.4), "ear": (0.0, 1, 0.0), "forehead": (0.3, 1, -0.1),
            "shoulder": (0.6, 0.0, -0.8)}.get(where, (0.25, 1, -0.7))
    if x.has("chào kiểu quân đội", "salute"):
        hint = (0.0, 1, 0.3)
    low = where in ("knee", "foot", "floor", "thigh")
    bend = {"thigh": 0.25, "knee": 0.75, "foot": 1.25, "floor": 1.35}.get(where, 0.0)

    def fn(t, sides=sides, where=where):
        arms = {}
        for side in sides:
            ph = TAU * 3.0 * speed * t + (0 if side == "left" else math.pi)
            off = (wig * abs(math.sin(ph)) if wig > 0.03 else 0.0, wig * math.sin(ph), wig * math.cos(ph)) \
                if wig else (0.0, 0.0, 0.0)
            mirror = 1
            if where == "ear" and len(sides) == 1 and x.has("tai bên kia", "tai đối diện"):
                mirror = -1
            arms[side] = touch(where, hint, curls, mirror, off)
        spec = {"arms": arms}
        if low:
            b = bend * amp
            spec["root"] = (0.0, b, 0.0)
            spec["joints"] = dict(both_legs(hip=-b, knee=0.0, ankle=0.0), waist_pitch_joint=0.35 if where == "floor" else 0.2,
                                  neck_pitch=-0.3)
        return spec

    limbs = {f"arm_{s}" for s in sides} | ({"root", "leg_left", "leg_right", "torso"} if low else set())
    return [Prim(fn, 3.0, limbs, osc=bool(wig))]


def _leg_prims(x, amp, speed):
    out = []
    sides = _leg_sides(x)
    S = sides[0]
    if x.has("quỳ một chân", "quỳ 1 chân", "kneel on one knee", "one knee"):
        f = OTHER[S]

        def fn(t, k=S, f=f):
            j = legs(k, hip=0.15, knee=1.75, ankle=0.5)
            j.update(legs(f, hip=-1.45, knee=1.55, ankle=-0.15))
            return {"joints": j, "ground": 1, "arms": {"left": arm("down", 1), "right": arm("down", -1)}}
        return [Prim(fn, 3.5, {"leg_left", "leg_right", "root"})]
    if x.has("quỳ", "quỳ xuống", "quỳ gối", "kneel"):
        return [Prim(lambda t: {"joints": both_legs(hip=0.05, knee=1.7, ankle=0.5), "ground": 1},
                     3.5, {"leg_left", "leg_right", "root"})]
    if x.has("ngồi bệt", "ngồi xuống đất", "ngồi xuống sàn", "ngồi duỗi chân", "sit on the floor"):
        return [Prim(lambda t: {"joints": dict(both_legs(hip=-1.5, knee=0.1, ankle=0.2), waist_pitch_joint=0.1),
                                "ground": 1, "arms": {"left": arm("back", 1), "right": arm("back", -1)}},
                     3.5, {"leg_left", "leg_right", "root", "arm_left", "arm_right"})]
    if x.has("ngồi xếp bằng", "xếp bằng", "ngồi thiền", "thiền", "cross legged", "meditate"):
        def fn(t):
            j = both_legs(hip=-1.45, knee=2.3, ankle=0.0, roll=0.9, yaw=0.5)
            return {"joints": j, "ground": 1,
                    "arms": {"left": touch("knee", (0.1, 1, -0.3)), "right": touch("knee", (0.1, 1, -0.3))}}
        return [Prim(fn, 4.0, {"leg_left", "leg_right", "root", "arm_left", "arm_right"})]
    if x.has("ngồi xổm", "ngồi xuống", "ngồi đi", "squat", "sit down", "ngồi"):
        if x.has("ngồi"):
            deep = 1.0 if not x.has("một chút", "nhẹ", "hơi") else 0.5
            if x.has("khuỵu", "nửa"):
                deep = 0.5
            return [Prim(lambda t, d=deep: {"joints": dict(both_legs(hip=-1.35 * d, knee=2.1 * d, ankle=-0.75 * d,
                                                                      roll=0.12 * d), waist_pitch_joint=0.3 * d)},
                         3.0, {"leg_left", "leg_right"})]
    if x.has("khuỵu gối", "khuỵu chân", "chùng gối", "hạ thấp người", "bend your knees", "half squat"):
        return [Prim(lambda t: {"joints": both_legs(hip=-0.65, knee=1.1, ankle=-0.5)}, 3.0, {"leg_left", "leg_right"})]
    if x.has("nhún", "nhún nhảy", "bounce"):
        return [Prim(lambda t: {"joints": both_legs(hip=-0.35 * (0.5 - 0.5 * math.cos(TAU * 2 * speed * t)),
                                                    knee=0.6 * (0.5 - 0.5 * math.cos(TAU * 2 * speed * t)),
                                                    ankle=-0.3 * (0.5 - 0.5 * math.cos(TAU * 2 * speed * t)))},
                     3.5, {"leg_left", "leg_right"}, osc=True)]
    if x.has("kiễng chân", "nhón chân", "kiễng", "nhón gót", "đứng kiễng", "tiptoe", "tip toe"):
        return [Prim(lambda t: {"joints": both_legs(ankle=0.5), "lift": 0.05}, 3.0, {"leg_left", "leg_right", "root"})]
    if x.has("dạng chân", "dang chân", "dang hai chân", "đứng dạng", "spread your legs"):
        return [Prim(lambda t: {"joints": both_legs(roll=0.32 * amp, ankle=0.0)}, 3.0, {"leg_left", "leg_right"})]
    if x.has("chụm chân", "khép chân", "feet together"):
        return [Prim(lambda t: {"joints": both_legs(roll=-0.05)}, 2.5, {"leg_left", "leg_right"})]
    if x.has("bắt chéo chân", "chéo chân", "cross your legs"):
        return [Prim(lambda t, s=S: {"joints": legs(s, roll=-0.3, yaw=0.2, hip=-0.1)}, 3.0, {f"leg_{S}"})]
    if x.has("bước lên trước", "bước tới", "chùng chân", "lunge", "bước một bước"):
        def fn(t, f=S):
            j = legs(f, hip=-1.0, knee=1.2, ankle=-0.25)
            j.update(legs(OTHER[f], hip=0.45, knee=0.35, ankle=0.15))
            return {"joints": j}
        return [Prim(fn, 3.0, {"leg_left", "leg_right"})]
    if x.has("dậm chân", "giậm chân", "dẫm chân", "stomp"):
        def fn(t, sides=sides):
            j = {}
            for i, s in enumerate(sides if len(sides) == 2 else sides):
                k = max(0.0, math.sin(TAU * 1.6 * speed * t + i * math.pi))
                j.update(legs(s, hip=-0.7 * k, knee=1.2 * k, ankle=-0.4 * k))
            return {"joints": j}
        return [Prim(fn, 3.5, {f"leg_{s}" for s in sides}, osc=True)]
    if x.has("lắc chân", "rung chân", "đung đưa chân", "shake your leg"):
        return [Prim(lambda t, s=S: {"joints": legs(s, hip=-0.5 + 0.35 * math.sin(TAU * 2.5 * speed * t), knee=0.5,
                                                    ankle=0.1)}, 3.0, {f"leg_{S}"}, osc=True)]
    if x.has("đá", "kick"):
        def fn(t, s=S):
            k = 0.55 + 0.45 * math.sin(TAU * 1.2 * speed * t - math.pi / 2)
            return {"joints": dict(legs(s, hip=-1.3 * k * amp, knee=0.3 * (1 - k), ankle=0.2 * k), waist_pitch_joint=-0.1 * k),
                    "arms": {"left": arm("side", 1, 0.5), "right": arm("side", -1, 0.5)}}
        return [Prim(fn, 3.0, {f"leg_{S}", "torso"}, osc=True)]
    leg_word = x.has("chân", "gối", "đầu gối", "leg", "knee", "foot")
    if leg_word and x.has("co", "nhấc", "nâng", "gập", "giơ", "đưa", "duỗi", "đứng", "raise", "lift", "bend", "stretch",
                          "stand on"):
        if x.has("sang ngang", "ngang", "sang bên", "sang hai bên", "to the side", "sideways"):
            fn = (lambda t, s=S: {"joints": legs(s, roll=0.65 * amp, ankle=0.0), "ground": 0})
        elif x.has("ra sau", "về sau", "phía sau", "backward", "behind"):
            fn = (lambda t, s=S: {"joints": dict(legs(s, hip=0.6 * amp, knee=0.35, ankle=0.2), waist_pitch_joint=0.15)})
        elif x.has("duỗi", "thẳng", "ra trước", "phía trước", "forward", "straight"):
            fn = (lambda t, s=S: {"joints": legs(s, hip=-1.0 * amp, knee=0.05, ankle=0.2)})
        else:                                     # co chân / co gối / đứng một chân
            fn = (lambda t, s=S: {"joints": legs(s, hip=-1.5 * amp, knee=1.9, ankle=-0.3)})
        arms = {}
        if x.has("đứng một chân", "đứng 1 chân", "stand on one leg"):
            arms = {"left": arm("side", 1), "right": arm("side", -1)}
        out.append(Prim(lambda t, fn=fn, arms=arms: dict(fn(t), arms=arms) if arms else fn(t), 3.0,
                        {f"leg_{S}"} | ({"arm_left", "arm_right"} if arms else set())))
    return out


def _head_prims(x, amp, speed):
    if not x.has("đầu", "cổ", "mặt", "head", "neck", "face", "nhìn", "look"):
        return []
    if x.has("đầu gối"):
        return []
    side = _dir_side(x)
    s = SIDES.get(side or "left")
    j = None
    osc = False
    if x.has("gật", "nod"):
        return [Prim(lambda t: {"joints": {"neck_pitch": 0.15 + 0.25 * math.sin(TAU * 1.6 * speed * t)}}, 3.0,
                     {"head"}, osc=True)]
    if x.has("lắc đầu", "shake your head", "shake head"):
        return [Prim(lambda t: {"joints": {"neck_yaw": 0.5 * math.sin(TAU * 1.6 * speed * t)}}, 3.0, {"head"}, osc=True)]
    if x.has("xoay đầu", "xoay cổ", "lắc lư đầu", "roll your head", "xoay tròn đầu"):
        return [Prim(lambda t: {"joints": {"neck_pitch": 0.3 * math.sin(TAU * 0.8 * speed * t),
                                           "neck_roll": 0.3 * math.cos(TAU * 0.8 * speed * t)}}, 4.0, {"head"}, osc=True)]
    if x.has("cúi đầu", "cúi mặt", "gục đầu", "nhìn xuống", "look down", "bow your head"):
        j = {"neck_pitch": 0.5 * amp}
    elif x.has("ngẩng", "ngửa", "nhìn lên", "ngước", "look up"):
        j = {"neck_pitch": -0.5 * amp}
    elif x.has("nghiêng đầu", "nghiêng cổ", "tilt"):
        j = {"neck_roll": -s * 0.4 * amp}
    elif x.has("quay đầu", "quay mặt", "xoay mặt", "ngoảnh", "nhìn sang", "nhìn qua", "turn your head", "look"):
        j = {"neck_yaw": s * 0.95 * amp}
    if j is None:
        return []
    return [Prim(lambda t, j=j: {"joints": j}, 2.8, {"head"}, osc=osc)]


def _torso_prims(x, amp, speed):
    side = _dir_side(x)
    s = SIDES.get(side or "left")
    if x.has("xoay vòng", "quay một vòng", "quay 1 vòng", "xoay một vòng", "xoay 1 vòng", "quay tròn", "xoay tròn",
             "quay vòng", "spin", "turn around", "xoay người một vòng"):
        n = _count(x, "vòng") or 1
        dur = 2.2 * n / speed + 0.6

        def fn(t, n=n, dur=dur, s=s):
            k = _sm(min(1.0, t / (dur - 0.3)))
            return {"root": (0.0, 0.0, s * TAU * n * k)}
        return [Prim(fn, dur, {"root"})]
    if x.has("quay lưng", "quay ra sau", "quay người ra sau", "turn your back"):
        return [Prim(lambda t: {"root": (0.0, 0.0, math.pi * _sm(t / 1.0))}, 3.5, {"root"})]
    if x.has("lắc hông", "lắc mông", "uốn éo", "lắc eo", "lắc người", "lắc lư", "đung đưa", "sway", "shake your hips",
             "wiggle"):
        def fn(t):
            k = math.sin(TAU * 1.5 * speed * t)
            return {"joints": {"waist_roll_joint": -0.2 * k, "neck_roll": 0.1 * k}, "move": (0.0, 0.035 * k)}
        return [Prim(fn, 3.5, {"torso", "root"}, osc=True)]
    if x.has("vặn mình", "vặn người", "xoay eo", "twist"):
        return [Prim(lambda t: {"joints": {"waist_yaw_joint": 0.8 * math.sin(TAU * 0.8 * speed * t)}}, 3.5,
                     {"torso"}, osc=True)]
    if x.has("cúi người", "cúi xuống", "gập người", "khom lưng", "khom người", "cúi gập", "bend over", "bend down",
             "lean forward", "cúi"):
        if x.has("cúi đầu", "cúi mặt"):
            return []
        b = 0.95 * amp
        return [Prim(lambda t, b=b: {"root": (0.0, b, 0.0),
                                     "joints": dict(both_legs(hip=-b), waist_pitch_joint=0.3 * amp, neck_pitch=-0.35)},
                     3.0, {"root", "torso", "leg_left", "leg_right"})]
    if x.has("ngả người ra sau", "ưỡn người", "ngửa người", "uốn người ra sau", "ngả ra sau", "lean back", "bend backward"):
        return [Prim(lambda t: {"root": (0.0, -0.25 * amp, 0.0),
                                "joints": dict(both_legs(hip=0.25 * amp, knee=0.2, ankle=-0.1),
                                               waist_pitch_joint=-0.45 * amp, neck_pitch=-0.3)},
                     3.0, {"root", "torso", "leg_left", "leg_right"})]
    if x.has("nghiêng người", "nghiêng mình", "nghiêng sang", "lean", "nghiêng thân"):
        s2 = SIDES.get(side or "right")
        return [Prim(lambda t, s=s2: {"joints": {"waist_roll_joint": -s * 0.48 * amp, "neck_roll": -s * 0.2}},
                     3.0, {"torso"})]
    if x.has("quay người", "xoay người", "quay sang", "xoay sang", "turn left", "turn right", "turn"):
        s2 = SIDES.get(side or "left")
        return [Prim(lambda t, s=s2: {"joints": {"waist_yaw_joint": s * 1.0 * amp, "neck_yaw": s * 0.45}}, 3.0,
                     {"torso", "head"})]
    return []


def _body_prims(x, amp, speed):
    """Tư thế cả thân: nằm, chống đẩy, trồng cây chuối, lộn nhào, bật nhảy, đi, chạy, bước tới/lùi..."""
    side = _dir_side(x)
    down = {"left": arm("down", 1), "right": arm("down", -1)}
    if x.has("nằm sấp", "lie on your stomach", "lie face down"):
        return [Prim(lambda t: {"root": (0.0, math.pi / 2, 0.0), "joints": {"neck_pitch": -0.5},
                                "arms": {"left": arm("forward", 1), "right": arm("forward", -1)}, "ground": 1},
                     4.0, {"root", "arm_left", "arm_right", "head"})]
    if x.has("nằm nghiêng", "lie on your side"):
        s = SIDES.get(side or "left")
        return [Prim(lambda t, s=s: {"root": (-s * math.pi / 2, 0.0, 0.0), "ground": 1,
                                     "arms": {"left": touch("cheek", mirror=1) if s > 0 else arm("down", 1),
                                              "right": arm("down", -1) if s > 0 else touch("cheek", mirror=1)},
                                     "joints": both_legs(hip=-0.4, knee=0.6)},
                     4.0, {"root", "arm_left", "arm_right", "leg_left", "leg_right"})]
    if x.has("nằm", "nằm xuống", "nằm ngửa", "nằm ra", "lie down", "lay down", "đi ngủ", "ngủ", "sleep"):
        if x.has("nằm") or x.has("lie down", "lay down"):
            return [Prim(lambda t: {"root": (0.0, -math.pi / 2, 0.0), "ground": 1, "joints": {"neck_pitch": 0.3},
                                    "arms": {"left": arm("diag_down", 1), "right": arm("diag_down", -1)}},
                         4.5, {"root", "arm_left", "arm_right", "head"})]
    if x.has("chống đẩy", "hít đất", "push up", "pushup", "push ups"):
        n = _count(x, "cái|lần|times") or 3

        def fn(t, n=n):
            k = 0.5 - 0.5 * math.cos(TAU * t * 0.75 * speed) if t > 0.8 else 0.0
            a = {s: ((0.05 + 0.5 * k, 0.25 * SIDES[s] + 0.35 * k * SIDES[s], -1), (-0.1 - 0.5 * k, 0.0, -1), None, OPEN)
                 for s in ("left", "right")}
            return {"root": (0.0, 1.38, 0.0), "arms": a, "ground": 1, "joints": dict(both_legs(ankle=0.5), neck_pitch=-0.4)}
        return [Prim(fn, 0.8 + n / 0.75 / speed, {"root", "arm_left", "arm_right", "leg_left", "leg_right", "head"},
                     osc=True)]
    if x.has("trồng cây chuối", "chổng ngược", "lộn ngược", "handstand"):
        up = {"left": ((0.0, 0.25, -1), (0.0, 0.1, -1), None, OPEN), "right": ((0.0, -0.25, -1), (0.0, -0.1, -1), None, OPEN)}

        def fn(t):
            k = _sm(t / 1.2)
            return {"root": (0.0, math.pi * k, 0.0), "arms": up, "ground": 1,
                    "joints": both_legs(roll=0.15 * math.sin(TAU * 0.7 * t))}
        return [Prim(fn, 4.5, {"root", "arm_left", "arm_right", "leg_left", "leg_right"})]
    if x.has("lộn nhào", "nhào lộn", "lộn vòng", "santo", "somersault", "flip", "backflip", "lộn ngược ra sau"):
        back = -1 if x.has("ra sau", "backflip", "về sau") else 1

        def fn(t, back=back):
            k = _sm((t - 0.5) / 1.3)
            c = math.sin(math.pi * min(1.0, max(0.0, (t - 0.5) / 1.3)))
            return {"root": (0.0, back * TAU * k, 0.0), "lift": 0.25 * c, "ground": 1,
                    "joints": both_legs(hip=-1.6 * c, knee=2.2 * c, ankle=-0.3 * c),
                    "arms": {"left": touch("knee") if c > 0.4 else arm("up", 1),
                             "right": touch("knee") if c > 0.4 else arm("up", -1)}}
        return [Prim(fn, 2.8, {"root", "arm_left", "arm_right", "leg_left", "leg_right"})]
    if x.has("nhào lộn ngang", "lộn ngang", "cartwheel", "bánh xe"):
        def fn(t):
            k = _sm((t - 0.3) / 2.0)
            return {"root": (TAU * k, 0.0, 0.0), "ground": 1, "joints": both_legs(roll=0.5),
                    "arms": {"left": arm("diag_up", 1), "right": arm("diag_up", -1)}}
        return [Prim(fn, 2.8, {"root", "arm_left", "arm_right", "leg_left", "leg_right"})]
    if x.has("bật nhảy", "nhảy lên", "nhảy cao", "nhảy tại chỗ", "nhảy bật", "nhảy lò cò", "jump", "hop"):
        n = _count(x, "lần|cái|times") or (3 if x.has("tại chỗ", "lò cò", "hop") else 1)
        one = x.has("lò cò", "hop", "một chân")

        def fn(t, n=n, one=one):
            p = (t * 1.1 * speed) % 1.0 if t * 1.1 * speed < n else 1.0
            c = max(0.0, math.sin(math.pi * (p - 0.35) / 0.4)) if 0.35 < p < 0.75 else 0.0
            squat = 0.0 if c > 0 else math.sin(math.pi * min(p / 0.35, 1.0)) if p < 0.35 else \
                0.5 * math.sin(math.pi * min((p - 0.75) / 0.25, 1.0))
            j = both_legs(hip=-0.9 * squat, knee=1.5 * squat, ankle=-0.6 * squat)
            if one:
                j.update(legs("left", hip=-1.0, knee=1.8, ankle=-0.2))
            ar = {"left": arm("diag_up", 1), "right": arm("diag_up", -1)} if c > 0 else \
                {"left": arm("back", 1), "right": arm("back", -1)}
            return {"joints": j, "lift": (0.12 if one else 0.2) * c * amp, "arms": ar}
        return [Prim(fn, 0.5 + n / 1.1 / speed, {"root", "arm_left", "arm_right", "leg_left", "leg_right"}, osc=True)]
    move = None
    if x.has("tiến lên", "đi tới", "bước tới", "đi lên phía trước", "tiến tới", "lại gần", "đến đây", "move forward",
             "come here", "come closer", "walk forward"):
        move = (0.35, 0.0)
    elif x.has("lùi lại", "lùi ra", "đi lùi", "bước lùi", "lùi", "move back", "step back", "walk backward"):
        move = (-0.35, 0.0)
    elif x.has("bước sang", "đi sang", "dịch sang", "đi ngang", "step to the", "move to the") and side:
        move = (0.0, 0.3 * SIDES[side])
    running = x.has("chạy", "run", "jog", "running")
    if move or running or x.has("đi bộ", "bước đi", "đi tại chỗ", "dậm chân tại chỗ", "đi đều", "diễu hành", "walk",
                                "march", "đi đi", "đi vòng"):
        f = (2.0 if running else 1.1) * speed
        lift_leg = 1.25 if running else 0.8
        mv = move or (0.0, 0.0)

        def fn(t, f=f, mv=mv, running=running, lift_leg=lift_leg):
            ph = TAU * f * t
            ul, ur = max(0.0, math.sin(ph)), max(0.0, -math.sin(ph))
            a = (0.55 if running else 0.4) * math.sin(ph)
            j = legs("left", hip=-lift_leg * ul, knee=(2.0 if running else 1.4) * ul, ankle=-0.5 * ul)
            j.update(legs("right", hip=-lift_leg * ur, knee=(2.0 if running else 1.4) * ur, ankle=-0.5 * ur))
            if running:
                ar = {"left": ((-a, 0.2, -1), (1, 0.0, 0.3), None, FIST), "right": ((a, -0.2, -1), (1, 0.0, 0.3), None, FIST)}
                j["waist_pitch_joint"] = 0.15
            else:
                ar = {"left": ((-a, 0.15, -1), (0.3 - a, 0.05, -1), None, FIST),
                      "right": ((a, -0.15, -1), (0.3 + a, -0.05, -1), None, FIST)}
            k = _hold(t, 4.5, 1.2)
            return {"joints": j, "arms": ar, "move": (mv[0] * k, mv[1] * k),
                    "lift": 0.03 * abs(math.sin(ph)) if running else 0.0}
        return [Prim(fn, 4.5, {"root", "arm_left", "arm_right", "leg_left", "leg_right", "torso"}, osc=True)]
    if x.has("đứng nghiêm", "đứng thẳng", "đứng lên", "đứng dậy", "đứng yên", "stand up", "stand straight", "attention"):
        return [Prim(lambda t: {"joints": dict(both_legs(), waist_pitch_joint=0.0, waist_roll_joint=0.0,
                                               waist_yaw_joint=0.0, neck_pitch=-0.05), "arms": down},
                     2.0, {"leg_left", "leg_right", "torso", "arm_left", "arm_right"})]
    return []


ARM_VERBS = ("giơ", "đưa", "nâng", "dang", "giang", "duỗi", "hạ", "buông", "vẫy", "vung", "đánh tay", "lắc tay",
             "xoay", "quay tay", "đấm", "chỉ", "co tay", "gập tay", "gập khuỷu", "khoe", "nắm", "xòe", "mở", "vỗ cánh",
             "đập cánh", "dơ", "raise", "lift", "put", "wave", "swing", "punch", "point", "spread", "stretch",
             "lower", "flap", "circle", "open", "close", "clench", "make a fist")


def _arm_prims(x, amp, speed):
    if not (x.has("tay", "cánh tay", "hand", "hands", "arm", "arms") or x.has("đấm", "punch", "vỗ cánh", "dang",
                                                                            "giang", "chỉ", "point", "khoe cơ")):
        return []
    if not x.has(*ARM_VERBS):
        return []
    sides = _arm_sides(x)
    curls = FIST if x.has("nắm tay", "nắm chặt", "nắm lại", "fist") else None
    if x.has("xòe", "mở bàn tay", "mở tay", "open your hand"):
        curls = OPEN
    if x.has("dang", "giang", "spread"):
        sides = _arm_sides(x, ("left", "right"))
    prims = []

    def static(direction):
        def fn(t, direction=direction):
            return {"arms": {s: arm(direction, SIDES[s], amp, curls) for s in sides}}
        return Prim(fn, 3.0, {f"arm_{s}" for s in sides})

    def osc(make, dur=3.5):
        def fn(t):
            return {"arms": {s: make(t, SIDES[s], i) for i, s in enumerate(sides)}}
        return Prim(fn, dur, {f"arm_{s}" for s in sides}, osc=True)

    f = speed
    if x.has("vẫy", "wave"):
        if x.has("vẫy chào", "vẫy tay chào"):
            pass

        def mk(t, s, i):
            a = 0.1 + 0.45 * math.sin(TAU * 2.0 * f * t)
            fo = (0.15, s * math.sin(a), math.cos(a))
            return (0.2, s * 0.9, -0.15), fo, (fo, FWD), OPEN
        prims.append(osc(mk))
    elif x.has("vỗ cánh", "đập cánh", "flap"):
        prims.append(osc(lambda t, s, i: ((0.05, s, 0.5 * math.sin(TAU * 1.5 * f * t)),
                                          (0.05, s, 0.6 * math.sin(TAU * 1.5 * f * t - 0.5)), None, OPEN)))
    elif x.has("đấm", "punch", "boxing"):
        def mk(t, s, i):
            k = max(0.0, math.sin(TAU * 1.5 * f * t + i * math.pi))
            u = _lerp((0.25, s * 0.4, -1), (1, s * 0.1, 0.05), k)
            fo = _lerp((1, -s * 0.25, 0.7), (1, 0.0, 0.05), k)
            return u, fo, None, FIST
        prims.append(osc(mk))
    elif x.has("xoay tay", "xoay cánh tay", "quay tay", "quay cánh tay", "xoay vòng tay", "arm circles", "circle"):
        def mk(t, s, i):
            ph = TAU * 0.9 * f * t
            u = (math.sin(ph), s * 0.3, -math.cos(ph))
            return u, u, None, OPEN
        prims.append(osc(mk, 4.0))
    elif x.has("vung tay", "đánh tay", "đung đưa tay", "lắc tay", "swing"):
        prims.append(osc(lambda t, s, i: ((0.7 * math.sin(TAU * 1.0 * f * t + i * math.pi), s * 0.15, -1),
                                          (0.7 * math.sin(TAU * 1.0 * f * t + i * math.pi) + 0.2, 0.0, -1), None, OPEN)))
    elif x.has("chỉ", "point"):
        sd = _dir_side(x)
        if x.has("lên trời", "chỉ lên", "lên trên", "point up"):
            prims.append(static("point_up"))
        elif sd and not x.has("tay trái", "tay phải"):
            prims.append(Prim(lambda t, sd=sd: {"arms": {sd: arm("point_side", SIDES[sd])},
                                                "joints": {"neck_yaw": SIDES[sd] * 0.6}}, 3.0, {f"arm_{sd}", "head"}))
        elif x.has("sang ngang", "sang bên", "ra ngoài"):
            prims.append(static("point_side"))
        else:
            prims.append(static("point_fwd"))
    elif x.has("khoe cơ", "gồng", "co tay", "gập tay", "gập khuỷu", "flex", "bend your arm", "co cánh tay"):
        prims.append(static("flex" if x.has("khoe", "gồng", "flex") else "bent"))
    else:
        if x.has("chéo lên", "lên chéo"):
            d = "diag_up"
        elif x.has("chéo xuống", "xuống chéo", "chéo"):
            d = "diag_down"
        elif x.has("ra sau", "về sau", "phía sau", "sau lưng", "backward", "behind"):
            d = "back"
        elif x.has("ra trước", "về trước", "phía trước", "thẳng trước", "lên trước", "ra phía trước", "forward",
                   "in front", "trước mặt", "ra đằng trước"):
            d = "fwd_up" if x.has("lên") and not x.has("lên trước") else "forward"
        elif x.has("ngang", "sang hai bên", "sang bên", "dang", "giang", "sideways", "to the side", "out", "spread",
                   "hai bên"):
            d = "side"
        elif x.has("xuống", "hạ", "buông", "down", "lower"):
            d = "down"
        elif x.has("lên", "cao", "giơ", "dơ", "up", "raise", "nâng"):
            d = "up"
        elif curls is not None:
            prims.append(Prim(lambda t: {"arms": {s: arm("bent", SIDES[s], 1, curls) for s in sides}}, 3.0,
                              {f"arm_{s}" for s in sides}))
            return prims
        else:
            return []
        prims.append(static(d))
    return prims


# ------------------------------------------------------------------- hoạt động / con vật / cảm xúc
def _act(name, fn, dur, limbs, osc=True):
    return Prim(fn, dur, set(limbs), osc=osc, say=name)


ALL = ("arm_left", "arm_right", "leg_left", "leg_right", "head", "torso", "root")


def _activity_prims(x, amp, speed):
    f = speed
    if x.has("bơi", "swim"):
        def fn(t):
            ph = TAU * 0.8 * f * t
            a = {s: ((math.sin(ph + i * math.pi), 0.3 * SIDES[s], -math.cos(ph + i * math.pi)),
                     (math.sin(ph + i * math.pi + 0.3), 0.15 * SIDES[s], -math.cos(ph + i * math.pi + 0.3)), None, OPEN)
                 for i, s in enumerate(("left", "right"))}
            return {"arms": a, "root": (0.0, 0.25, 0.0), "joints": dict(both_legs(hip=-0.25), neck_pitch=-0.3,
                                                                        waist_roll_joint=0.15 * math.sin(ph))}
        return [_act("bơi", fn, 5.0, ALL)]
    if x.has("bay", "máy bay", "chim", "con chim", "đại bàng", "fly", "airplane", "bird", "plane"):
        if x.has("máy bay", "airplane", "plane"):
            def fn(t):
                k = math.sin(TAU * 0.5 * f * t)
                return {"arms": {"left": arm("side", 1), "right": arm("side", -1)},
                        "root": (0.25 * k, 0.15, 0.0), "joints": legs("left", hip=0.6, knee=0.1)}
            return [_act("máy bay", fn, 4.5, ALL)]
        def fn(t):
            k = math.sin(TAU * 1.3 * f * t)
            return {"arms": {s: ((0.05, SIDES[s], 0.55 * k), (0.05, SIDES[s], 0.6 * k), None, OPEN) for s in SIDES},
                    "lift": 0.04 * (0.5 + 0.5 * k), "joints": both_legs(ankle=0.4)}
        return [_act("bay", fn, 4.5, ALL)]
    if x.has("đấm bốc", "đánh boxing", "boxing", "đánh nhau", "đánh võ", "kungfu", "kung fu", "võ", "karate", "fight"):
        def fn(t):
            out = []
            for i, s in enumerate(("left", "right")):
                k = max(0.0, math.sin(TAU * 1.4 * f * t + i * math.pi))
                sg = SIDES[s]
                out.append((s, (_lerp((0.25, sg * 0.4, -1), (1, sg * 0.05, 0.1), k),
                                _lerp((1, -sg * 0.3, 0.8), (1, 0.0, 0.1), k), None, FIST)))
            j = legs("left", hip=-0.6, knee=0.9, ankle=-0.35)
            j.update(legs("right", hip=-0.1, knee=0.6, ankle=-0.2))
            j["waist_yaw_joint"] = 0.3 * math.sin(TAU * 1.4 * f * t)
            return {"arms": dict(out), "joints": j}
        return [_act("đấm bốc", fn, 4.0, ALL)]
    if x.has("đạp xe", "cycle", "bike", "bicycle"):
        def fn(t):
            ph = TAU * 1.2 * f * t
            j = legs("left", hip=-1.3 + 0.45 * math.sin(ph), knee=1.4 + 0.5 * math.sin(ph), ankle=-0.2)
            j.update(legs("right", hip=-1.3 - 0.45 * math.sin(ph), knee=1.4 - 0.5 * math.sin(ph), ankle=-0.2))
            j["waist_pitch_joint"] = 0.25
            return {"arms": {"left": arm("forward", 1, 0.5, FIST), "right": arm("forward", -1, 0.5, FIST)},
                    "joints": j, "ground": 1}
        return [_act("đạp xe", fn, 4.5, ALL)]
    if x.has("nhảy dây", "jump rope", "skipping"):
        def fn(t):
            p = (t * 1.6 * f) % 1.0
            c = max(0.0, math.sin(math.pi * p))
            ph = TAU * 1.6 * f * t
            a = {s: ((math.sin(ph) * 0.6, SIDES[s] * 0.6, -0.8), (math.sin(ph) * 0.6 + 0.4, SIDES[s] * 0.4, -0.6), None, FIST)
                 for s in SIDES}
            return {"arms": a, "lift": 0.08 * c, "joints": both_legs(hip=-0.2 * c, knee=0.4 * c, ankle=0.3)}
        return [_act("nhảy dây", fn, 4.0, ALL)]
    if x.has("lái xe", "lái ô tô", "lái oto", "cầm lái", "drive", "driving"):
        def fn(t):
            k = 0.35 * math.sin(TAU * 0.5 * f * t)
            return {"arms": {"left": ((0.9, 0.35, -0.3), (0.7, -0.4 + k, 0.3 + k), None, FIST),
                             "right": ((0.9, -0.35, -0.3), (0.7, 0.4 + k, 0.3 - k), None, FIST)},
                    "joints": both_legs(hip=-1.35, knee=1.5, ankle=0.0)}
        return [_act("lái xe", fn, 4.0, ALL)]
    if x.has("chèo thuyền", "chèo", "row", "rowing"):
        def fn(t):
            k = 0.5 + 0.5 * math.sin(TAU * 0.8 * f * t)
            return {"arms": {s: (_lerp((1, SIDES[s] * 0.2, -0.1), (-0.2, SIDES[s] * 0.3, -1), k),
                                 _lerp((1, 0.0, 0.0), (1, -SIDES[s] * 0.2, 0.3), k), None, FIST) for s in SIDES},
                    "root": (0.0, 0.45 * (1 - k) - 0.1, 0.0),
                    "joints": dict(both_legs(hip=-1.45 - 0.45 * (1 - k) + 0.1, knee=0.3, ankle=0.2), waist_pitch_joint=0.1)}
        return [_act("chèo thuyền", fn, 4.5, ALL)]
    if x.has("bắn súng", "bắn cung", "giương cung", "shoot", "gun", "bow and arrow"):
        if x.has("cung", "bow and arrow", "archery"):
            return [_act("bắn cung", lambda t: {"arms": {"left": arm("side", 1, 1, FIST),
                                                         "right": touch("chin", (0.0, 1, 0.2), FIST, -1)},
                                                "joints": {"neck_yaw": 0.9}}, 3.5, ("arm_left", "arm_right", "head"),
                         osc=False)]
        return [_act("bắn súng", lambda t: {"arms": {"left": arm("point_fwd", 1), "right": arm("point_fwd", -1)},
                                            "lift": 0.0, "joints": dict(legs("left", hip=-0.5, knee=0.7, ankle=-0.3),
                                                                        neck_pitch=0.1)},
                     3.0, ("arm_left", "arm_right", "leg_left", "head"), osc=False)]
    if x.has("chào kiểu quân đội", "chào cờ", "chào nghiêm", "salute"):
        return [_act("chào", lambda t: {"arms": {"right": touch("forehead", (0.2, 1, 0.3), OPEN), "left": arm("down", 1)},
                                        "joints": dict(both_legs(), neck_pitch=-0.1)},
                     3.0, ("arm_left", "arm_right", "leg_left", "leg_right", "head"), osc=False)]
    if x.has("ném", "quăng", "tung", "throw"):
        def fn(t):
            k = _sm((t - 0.9) / 0.35)
            u = _lerp((-0.4, -0.5, 0.75), (1, -0.15, 0.3), k)
            return {"arms": {"right": (u, _lerp((-0.3, 0.0, 1), (1, 0.0, -0.1), k), None, FIST if k < 0.6 else OPEN),
                             "left": arm("forward", 1, 0.5)},
                    "joints": {"waist_yaw_joint": 0.5 - 1.0 * k, "neck_yaw": 0.0}}
        return [_act("ném", fn, 2.6, ("arm_left", "arm_right", "torso"), osc=False)]
    if x.has("khóc", "cry", "buồn", "sad"):
        def fn(t):
            k = 0.06 * math.sin(TAU * 3 * t)
            return {"arms": {"left": touch("eyes", curls=HALF, off=(0, 0, k)), "right": touch("eyes", curls=HALF, off=(0, 0, k))},
                    "joints": {"neck_pitch": 0.35, "neck_roll": 0.1 * math.sin(TAU * 1.5 * t)}}
        return [_act("khóc", fn, 3.5, ("arm_left", "arm_right", "head"))]
    if x.has("cười lớn", "cười to", "cười", "laugh", "haha", "vui"):
        def fn(t):
            k = math.sin(TAU * 2.5 * t)
            return {"arms": {"left": touch("belly"), "right": touch("belly", off=(0, 0, 0.04))},
                    "joints": {"neck_pitch": -0.3 + 0.1 * k, "waist_pitch_joint": 0.1 + 0.08 * k}}
        return [_act("cười", fn, 3.0, ("arm_left", "arm_right", "head", "torso"))]
    if x.has("giận", "tức giận", "cáu", "angry", "mad"):
        def fn(t):
            k = max(0.0, math.sin(TAU * 1.5 * t))
            j = legs("right", hip=-0.7 * k, knee=1.2 * k, ankle=-0.4 * k)
            j.update({"neck_pitch": 0.2, "neck_yaw": 0.15 * math.sin(TAU * 2 * t)})
            return {"arms": {"left": touch("hip"), "right": touch("hip")}, "joints": j}
        return [_act("giận", fn, 3.5, ("arm_left", "arm_right", "leg_right", "head"))]
    if x.has("sợ", "sợ hãi", "hoảng", "scared", "afraid"):
        def fn(t):
            k = 0.025 * math.sin(TAU * 6 * t)
            return {"arms": {"left": touch("face", off=(0, k, 0)), "right": touch("face", off=(0, k, 0))},
                    "joints": dict(both_legs(hip=-0.6, knee=1.0, ankle=-0.45), neck_pitch=0.3)}
        return [_act("sợ", fn, 3.5, ALL)]
    if x.has("xấu hổ", "ngại", "mắc cỡ", "shy", "e thẹn"):
        return [_act("xấu hổ", lambda t: {"arms": {"left": touch("cheek"), "right": touch("cheek")},
                                          "joints": {"neck_pitch": 0.3, "neck_roll": 0.25 * math.sin(TAU * 0.7 * t),
                                                     "waist_yaw_joint": 0.2 * math.sin(TAU * 0.7 * t)}},
                     3.5, ("arm_left", "arm_right", "head", "torso"))]
    if x.has("buồn ngủ", "ngáp", "yawn", "sleepy", "mệt"):
        return [_act("ngáp", lambda t: {"arms": {"right": touch("mouth"), "left": arm("up", 1)},
                                        "joints": {"neck_pitch": -0.25, "neck_roll": 0.15}}, 3.0,
                     ("arm_left", "arm_right", "head"), osc=False)]
    if x.has("ăn", "eat", "eating"):
        return [_act("ăn", lambda t: {"arms": {"right": touch("mouth", curls=HALF, off=(0.06 * (0.5 + 0.5 * math.sin(TAU * 1.2 * t)), 0, 0)),
                                               "left": arm("bent", 1, 1, HALF)}}, 3.5, ("arm_left", "arm_right"))]
    if x.has("uống nước", "uống", "drink"):
        return [_act("uống nước", lambda t: {"arms": {"right": touch("mouth", (0.3, 1, -0.3), HALF)},
                                             "joints": {"neck_pitch": -0.35}}, 3.0, ("arm_right", "head"), osc=False)]
    if x.has("đánh răng", "brush your teeth", "brush teeth"):
        return [_act("đánh răng", lambda t: {"arms": {"right": touch("mouth", curls=FIST, off=(0, 0.035 * math.sin(TAU * 4 * t), 0))}},
                     3.5, ("arm_right",))]
    if x.has("chải tóc", "chải đầu", "comb"):
        return [_act("chải tóc", lambda t: {"arms": {"right": touch("head", curls=FIST, off=(0.04 * math.sin(TAU * 1.5 * t), 0, 0))},
                                            "joints": {"neck_roll": -0.15}}, 3.5, ("arm_right", "head"))]
    if x.has("gọi điện", "nghe điện thoại", "phone"):
        return [_act("nghe điện thoại", lambda t: {"arms": {"right": touch("ear", curls=dict(FIST, thumb=0.0, pinky=0.0))},
                                                   "joints": {"neck_roll": -0.2}}, 3.0, ("arm_right", "head"), osc=False)]
    if x.has("đàn guitar", "guitar", "đàn ghi ta", "chơi đàn"):
        return [_act("đàn guitar", lambda t: {"arms": {"left": ((0.6, 0.6, -0.3), (0.5, 0.8, 0.3), None, HALF),
                                                       "right": ((0.5, -0.3, -0.8), (0.5, 0.6, -0.2 + 0.25 * math.sin(TAU * 3 * t)), None, HALF)},
                                              "joints": {"neck_pitch": 0.3, "neck_roll": -0.2}}, 3.5, ("arm_left", "arm_right", "head"))]
    if x.has("đánh trống", "drum", "drums"):
        return [_act("đánh trống", lambda t: {"arms": {s: ((0.3, SIDES[s] * 0.35, -1),
                                                           (1, 0.0, 0.5 * math.sin(TAU * 2.5 * t + i * math.pi)), None, FIST)
                                                       for i, s in enumerate(("left", "right"))}}, 3.5, ("arm_left", "arm_right"))]
    if x.has("nâng tạ", "tập tạ", "cử tạ", "lift weights", "dumbbell"):
        def fn(t):
            k = 0.5 + 0.5 * math.sin(TAU * 0.8 * f * t)
            return {"arms": {s: ((0.15, SIDES[s] * 0.25, -1), (math.cos(k * 2.2) * 1, 0.0, math.sin(k * 2.2) * 1), None, FIST)
                             for s in SIDES}}
        return [_act("nâng tạ", fn, 4.0, ("arm_left", "arm_right"))]
    if x.has("leo", "trèo", "climb"):
        def fn(t):
            ph = TAU * 0.9 * f * t
            a = {s: ((0.25, SIDES[s] * 0.25, 0.6 + 0.4 * math.sin(ph + i * math.pi)), (0.15, 0.0, 1), None, FIST)
                 for i, s in enumerate(("left", "right"))}
            j = legs("left", hip=-1.2 * max(0, math.sin(ph + math.pi)), knee=1.6 * max(0, math.sin(ph + math.pi)))
            j.update(legs("right", hip=-1.2 * max(0, math.sin(ph)), knee=1.6 * max(0, math.sin(ph))))
            j["neck_pitch"] = -0.4
            return {"arms": a, "joints": j}
        return [_act("leo", fn, 4.5, ALL)]
    if x.has("quét nhà", "quét", "lau nhà", "sweep"):
        def fn(t):
            k = math.sin(TAU * 0.9 * t)
            return {"arms": {"left": ((0.6, 0.1 + 0.4 * k, -0.8), (0.8, -0.2 + 0.3 * k, -0.6), None, FIST),
                             "right": ((0.5, -0.1 + 0.4 * k, -0.6), (0.8, 0.2 + 0.3 * k, -0.2), None, FIST)},
                    "joints": {"waist_pitch_joint": 0.3, "waist_yaw_joint": 0.3 * k, "neck_pitch": 0.3}}
        return [_act("quét nhà", fn, 4.0, ("arm_left", "arm_right", "torso", "head"))]
    if x.has("con gà", "gà", "chicken"):
        def fn(t):
            k = math.sin(TAU * 2.2 * t)
            return {"arms": {s: ((0.0, SIDES[s] * 0.8, -0.6 + 0.3 * k), (0.6, -SIDES[s] * 0.6, 0.0), None, FIST)
                             for s in SIDES},
                    "joints": dict(both_legs(hip=-0.5, knee=0.8, ankle=-0.35), neck_pitch=0.25 + 0.25 * k)}
        return [_act("con gà", fn, 4.0, ALL)]
    if x.has("con khỉ", "khỉ", "monkey"):
        def fn(t):
            k = 0.03 * math.sin(TAU * 4 * t)
            return {"arms": {"right": touch("head", curls=HALF, off=(k, 0, 0)), "left": touch("waist", (0.3, 1, -0.2), HALF, -1, (0, k, 0))},
                    "joints": dict(both_legs(hip=-0.6, knee=1.0, ankle=-0.45, roll=0.25), neck_roll=0.25),
                    "lift": 0.03 * abs(math.sin(TAU * 1.5 * t))}
        return [_act("con khỉ", fn, 4.0, ALL)]
    if x.has("con thỏ", "thỏ", "rabbit", "bunny"):
        def fn(t):
            p = (t * 1.3) % 1.0
            c = max(0.0, math.sin(TAU * p)) if p < 0.5 else 0.0
            return {"arms": {s: ((0.05, SIDES[s] * 0.7, 0.75), (0.05, -SIDES[s] * 0.3, 1), None, dict(FIST, index=0.0, middle=0.0))
                             for s in SIDES},
                    "lift": 0.12 * c, "joints": both_legs(hip=-0.4 * (1 - c), knee=0.7 * (1 - c), ankle=-0.3 * (1 - c))}
        return [_act("con thỏ", fn, 4.0, ALL)]
    if x.has("con voi", "voi", "elephant"):
        return [_act("con voi", lambda t: {"arms": {"right": ((0.6, -0.05, -0.8), (0.5 + 0.4 * math.sin(TAU * 0.8 * t), 0.3 * math.sin(TAU * 0.8 * t), -0.7), None, OPEN),
                                                    "left": touch("ear", mirror=1)},
                                           "joints": {"neck_pitch": 0.3, "waist_pitch_joint": 0.2}}, 4.0, ("arm_left", "arm_right", "head", "torso"))]
    if x.has("con mèo", "mèo", "cat"):
        return [_act("con mèo", lambda t: {"arms": {s: ((0.6, SIDES[s] * 0.25, -0.3), (0.3, 0.0, 1), None, dict(HALF, thumb=0.6))
                                                    for s in SIDES},
                                           "joints": {"neck_roll": 0.25 * math.sin(TAU * 0.8 * t)}}, 3.5, ("arm_left", "arm_right", "head"))]
    if x.has("khủng long", "dinosaur", "con hổ", "con cọp", "sư tử", "tiger", "lion", "con gấu", "gấu", "bear", "quái vật", "monster"):
        def fn(t):
            k = max(0.0, math.sin(TAU * 0.9 * t))
            j = legs("left", hip=-0.7 * k, knee=1.1 * k, ankle=-0.3 * k)
            j.update(dict(neck_pitch=-0.3, waist_pitch_joint=0.2))
            return {"arms": {s: ((0.8, SIDES[s] * 0.4, 0.3), (0.6, 0.0, -0.4), None, dict(HALF, thumb=0.7)) for s in SIDES},
                    "joints": j}
        return [_act("làm quái thú", fn, 4.0, ALL)]
    if x.has("siêu nhân", "superman", "người nhện", "spiderman"):
        return [_act("siêu nhân", lambda t: {"arms": {"right": arm("fwd_up", -1, 1, FIST), "left": touch("hip")},
                                             "joints": dict(legs("left", hip=-0.9, knee=1.1, ankle=-0.3), neck_pitch=-0.2)},
                     3.0, ("arm_left", "arm_right", "leg_left", "head"), osc=False)]
    if x.has("tư thế cây", "yoga", "tree pose"):
        return [_act("tư thế cây yoga", lambda t: {"arms": {"left": arm("up", 1), "right": arm("up", -1)},
                                                   "joints": legs("left", hip=-0.6, knee=2.2, ankle=0.2, roll=0.9, yaw=0.5)},
                     4.0, ("arm_left", "arm_right", "leg_left"), osc=False)]
    if x.has("ba lê", "ballet", "múa ba lê"):
        def fn(t):
            k = _sm(t / 1.0)
            return {"arms": {"left": ((0.1, 0.5, 0.85), (0.1, -0.6, 0.6), None, OPEN), "right": arm("side", -1)},
                    "joints": dict(legs("right", hip=0.5 * k, knee=0.1), **{"left_ankle_pitch_joint": 0.5}),
                    "root": (0.0, 0.0, TAU * _sm((t - 1.2) / 1.6)), "lift": 0.04}
        return [_act("múa ba lê", fn, 4.0, ALL)]
    if x.has("nhảy robot", "robot dance"):
        def fn(t):
            p = int(t * 2.0) % 4
            poses = [("up", "down"), ("side", "side"), ("bent", "up"), ("forward", "bent")]
            l, r = poses[p]
            return {"arms": {"left": arm(l, 1), "right": arm(r, -1)},
                    "joints": {"neck_yaw": (-0.5, 0.0, 0.5, 0.0)[p], "waist_yaw_joint": (0.0, 0.4, 0.0, -0.4)[p]}}
        return [_act("nhảy robot", fn, 4.0, ("arm_left", "arm_right", "head", "torso"))]
    if x.has("lắc vòng", "hula hoop", "hula"):
        def fn(t):
            ph = TAU * 1.5 * t
            return {"arms": {"left": arm("up", 1), "right": arm("up", -1)},
                    "move": (0.03 * math.cos(ph), 0.03 * math.sin(ph)),
                    "joints": {"waist_roll_joint": -0.15 * math.sin(ph), "waist_pitch_joint": -0.1 * math.cos(ph)}}
        return [_act("lắc vòng", fn, 4.0, ("arm_left", "arm_right", "torso", "root"))]
    if x.has("hít thở", "thở sâu", "hít sâu", "breathe", "deep breath"):
        def fn(t):
            k = 0.5 - 0.5 * math.cos(TAU * t / 4.0)
            u = _lerp((0.02, 0.12, -1), (0.05, 0.25, 1), k)
            return {"arms": {"left": (u, u, None, OPEN), "right": ((u[0], -u[1], u[2]), (u[0], -u[1], u[2]), None, OPEN)},
                    "joints": {"neck_pitch": -0.2 * k}, "lift": 0.0}
        return [_act("hít thở sâu", fn, 4.2, ("arm_left", "arm_right", "head"))]
    return []


def _exercise_plan(x):
    """'tập thể dục', 'khởi động': một bài ngắn nhiều bước."""
    if not x.has("tập thể dục", "thể dục", "khởi động", "giãn cơ", "exercise", "workout", "warm up", "aerobic"):
        return None
    seq = ["giơ hai tay lên cao", "dang hai tay sang ngang", "cúi người", "ngồi xuống", "đứng lên",
           "nghiêng người sang trái", "nghiêng người sang phải", "nhảy lên"]
    return [p for c in seq for p in _clause_prims(Text(c), 1.0, 1.0)]


DETECTORS = (_activity_prims, _body_prims, _touch_prims, _leg_prims, _torso_prims, _head_prims, _arm_prims)


def _clause_prims(x, amp, speed):
    out, used = [], set()
    for det in DETECTORS:
        for p in det(x, amp, speed):
            if p.limbs & used:
                continue
            out.append(p)
            used |= p.limbs
        if out and det is _activity_prims:
            break
    return out


# --------------------------------------------------------------------------- động tác có sẵn (cũ) -> Prim
NAMED = {"heart", "thumbs_up", "thumbs_down", "victory", "ok", "call", "ily", "namaste", "clap", "cross_arms",
         "peekaboo", "shrug", "think", "bow", "dance", "hug", "wave", "hands_on_head", "point_up", "fist_pump",
         "nod", "shake", "cheer"}


def _canned_prims(x):
    from commands import _ACTION_KEYS, _side
    for key, act in _ACTION_KEYS:
        if re.search(rf"(?<!\w){key}(?!\w)", x.plain):
            if act not in NAMED:
                return [], act
            side = _side(x.plain) or "right"
            names = SEQUENCES.get(act, [act])
            prims = []
            for nm in names:
                nm2, sd = nm.split("@")[0], (OTHER[side] if nm.endswith("@other") else side)
                prims.append(_anim_prim(nm2, sd))
            return prims, act
    return [], None


def _anim_prim(name, side):
    from humanoid_sim import ANIMS
    dur, f = ANIMS[name]
    s = 1 if side == "left" else -1

    def fn(t, f=f, s=s, side=side):
        spec = dict(f(t, s))
        arms = {}
        for k, v in spec.get("arms", {}).items():
            arms[side if k == "main" else OTHER[side] if k == "other" else k] = v
        spec["arms"] = arms
        return spec
    probe = fn(0.5)
    limbs = {f"arm_{k}" for k in probe.get("arms", {})}
    for j in probe.get("joints", {}):
        limbs.add("head" if j.startswith("neck") else "torso" if j.startswith("waist") else
                  "leg_left" if j.startswith("left") else "leg_right")
    if probe.get("lift"):
        limbs.add("root")
    return Prim(fn, dur, limbs, osc=True)


# ------------------------------------------------------------------------------------------- ghép câu
SEQ_SPLIT = r"\b(?:rồi|sau đó|xong rồi|xong|tiếp theo|tiếp đó|cuối cùng|kế đến|sau cùng|then|after that|and then|next)\b"
PAR_SPLIT = r"\s*(?:,|\bvà\b|\bđồng thời\b|\bcùng lúc\b|\btrong khi\b|\bvừa\b|\bwhile\b|\band\b|\bwith\b)\s*"
FILLER = r"^(?:bin ơi|bin à|bin|này|ê|hey|ok|okay|robot ơi|bạn ơi|bạn|cậu|em|hãy|thử|làm ơn|please|can you|could you|" \
         r"cho mình xem|cho tôi xem|mình muốn|tôi muốn|bạn có thể|có thể|giúp mình|giúp tôi)\s+"


def _clean_label(raw):
    s = raw.strip().lower()
    for _ in range(4):
        s2 = re.sub(FILLER, "", s)
        if s2 == s:
            break
        s = s2
    s = re.sub(r"\s+(?:đi|nhé|nha|nào|xem|đi nào|giúp mình|giúp tôi|cho mình xem|cho mình|được không|please)\s*[.!?]*$",
               "", s)
    s = re.sub(r"\b(mình|tôi|tao)\b", "bạn", s) if re.search(r"\bôm (mình|tôi)\b", s) else s
    return s.strip(" .!?,")


def _is_question(x):
    if x.raw.strip().endswith("?"):
        return True
    return x.has("có biết", "biết không", "được không", "có thể nào", "là gì", "tại sao", "vì sao", "như thế nào",
                 "bao giờ", "khi nào", "ở đâu", "can you swim") and not x.has("hãy", "thử", "đi")


def _merge(specs):
    out = {"arms": {}, "joints": {}}
    root = [0.0, 0.0, 0.0]
    move = [0.0, 0.0]
    for sp in specs:
        out["arms"].update(sp.get("arms", {}))
        out["joints"].update(sp.get("joints", {}))
        for i, v in enumerate(sp.get("root", (0, 0, 0))):
            root[i] += v
        for i, v in enumerate(sp.get("move", (0, 0))):
            move[i] += v
        out["lift"] = max(out.get("lift", 0.0), sp.get("lift", 0.0))
        out["ground"] = max(out.get("ground", 0), sp.get("ground", 0))
    out["root"], out["move"] = tuple(root), tuple(move)
    return out


def _step(prims, reps, secs, hold, speed):
    dur = max(p.dur for p in prims)
    if any(p.osc for p in prims) and reps and not secs:
        dur = max(dur, 0.8 + reps * 0.7 / speed)
    if secs:
        dur = secs
    elif hold:
        dur = max(dur, 5.0)
    fns = [p.fn for p in prims]
    return (dur, lambda t, fns=fns: _merge([f(t) for f in fns]))


NEUTRAL = (1.0, lambda t: {"arms": {"left": arm("down", 1), "right": arm("down", -1)},
                           "joints": dict(both_legs(), neck_pitch=0.0)})


START_WORDS = set(PHYS_VERBS_START := (
    "giơ", "dơ", "đưa", "nâng", "dang", "giang", "duỗi", "hạ", "buông", "vẫy", "vung", "đánh", "lắc", "xoay", "quay",
    "đấm", "chỉ", "co", "gập", "khoe", "gồng", "nắm", "xòe", "mở", "vỗ", "đập", "đặt", "để", "chạm", "sờ", "chống",
    "ôm", "che", "bịt", "xoa", "gãi", "giữ", "áp", "đá", "kiễng", "nhón", "dạng", "chụm", "khép", "bắt", "bước",
    "tiến", "lùi", "dậm", "giậm", "dẫm", "rung", "đung", "nhún", "khuỵu", "chùng", "ngồi", "đứng", "quỳ", "nằm",
    "cúi", "khom", "ngả", "ưỡn", "ngửa", "uốn", "nghiêng", "vặn", "ngẩng", "ngước", "gật", "ngoảnh", "nhìn", "nhảy",
    "bật", "chạy", "đi", "bơi", "bay", "leo", "trèo", "bò", "lăn", "lộn", "nhào", "trồng", "chổng", "ném", "quăng",
    "tung", "đạp", "chèo", "lái", "bắn", "giương", "chào", "khóc", "cười", "ngáp", "ăn", "uống", "chải", "tập",
    "hít", "thở", "vươn", "múa", "diễn", "biểu", "giả", "làm", "bắt", "thiền", "xếp", "hôn", "gõ", "vỗ", "bóp",
    "kéo", "đẩy", "cầm", "quét", "lau", "nhấc", "nhắm", "há", "phồng", "thè", "vuốt", "khoanh", "chắp", "bắn",
    "hoan", "cổ", "cố", "high", "con", "siêu", "tư", "động", "nghe", "gọi", "đàn", "chơi", "nhắm"))
LEAD = ("bin ơi", "bin à", "bin", "này", "ê", "robot ơi", "bạn ơi", "bạn", "cậu", "em", "hãy", "thử", "làm ơn",
        "giúp mình", "giúp tôi", "cho mình xem", "cho tôi xem", "mình muốn bạn", "tôi muốn bạn", "bây giờ", "giờ",
        "nào", "ok", "okay", "rồi", "tiếp theo", "giờ thì", "còn bây giờ", "hey")


def _is_command(x):
    """Câu ra lệnh: bắt đầu (sau lời gọi) bằng một động từ động tác, hoặc có dấu hiệu ra lệnh rõ ràng."""
    if not x.has_marks and all(ord(c) < 128 for c in x.acc):
        return True                                   # tiếng Anh: câu mệnh lệnh bắt đầu bằng động từ
    s = x.acc.strip()
    for _ in range(4):
        for w in sorted(LEAD, key=len, reverse=True):
            if s.startswith(w + " "):
                s = s[len(w) + 1:].strip()
                break
        else:
            break
    first = s.split(" ")[0] if s else ""
    return first in START_WORDS or x.has("làm động tác", "bắt chước", "giả làm", "giả vờ", "làm như")


def parse(text):
    """Câu nói -> Plan (các bước tư thế) hoặc None nếu không phải câu ra lệnh động tác."""
    x = Text(text)
    if _is_question(x) or len(x.plain.split()) > 30 or not _is_command(x):
        return None
    ex = _exercise_plan(x)
    if ex:
        return Plan([(p.dur, p.fn) for p in ex], _clean_label(text))
    steps, used_any = [], False
    for part in re.split(SEQ_SPLIT, x.acc):
        part = part.strip()
        if not part:
            continue
        group = []                                   # các động tác làm CÙNG LÚC
        for sub in re.split(PAR_SPLIT, part):
            if not sub.strip():
                continue
            xs = Text(sub)
            amp = 0.5 if xs.has("một chút", "một tí", "nhẹ", "nhẹ nhàng", "hơi", "a little", "slightly") else \
                1.15 if xs.has("thật cao", "hết cỡ", "thật mạnh", "mạnh", "thật xa", "high") else 1.0
            speed = 1.6 if xs.has("nhanh", "fast", "quickly") else 0.6 if xs.has("chậm", "từ từ", "slowly", "slow") else 1.0
            prims = _clause_prims(xs, amp, speed)
            canned, act = _canned_prims(xs)
            if canned and (not prims or act in NAMED and not any(p.say for p in prims)):
                prims = canned if not prims else canned + [p for p in prims
                                                           if not (p.limbs & set().union(*[c.limbs for c in canned]))]
            if not prims:
                continue
            group.append((prims, xs))
        if not group:
            continue
        # gom các nhóm không đụng bộ phận vào cùng một bước; đụng nhau thì làm lần lượt
        cur, cur_limbs, cur_x = [], set(), None
        for prims, xs in group:
            limbs = set().union(*[p.limbs for p in prims])
            seq_canned = len(prims) > 1 and all(p.say == "" and p.osc for p in prims) and \
                any(n == "dance" for n in [_canned_prims(xs)[1]])
            if seq_canned:
                for p in prims:
                    steps.append(_step([p], None, None, False, 1.0))
                used_any = True
                continue
            if cur and limbs & cur_limbs:
                steps += _expand(cur, cur_x)
                cur, cur_limbs = [], set()
            cur += prims
            cur_limbs |= limbs
            cur_x = xs if cur_x is None else Text(cur_x.raw + " " + xs.raw)
        if cur:
            steps += _expand(cur, cur_x)
        used_any = True
    if not used_any or not steps:
        return None
    return Plan(steps, _clean_label(text))


def _expand(prims, x):
    reps = _count(x, "lần|cái|nhịp|times|reps")
    m = re.search(r"(\d+)\s*(giây|s\b|seconds)", x.acc)
    secs = min(float(m.group(1)), 15.0) if m else None
    hold = x.has("giữ", "giữ nguyên", "giữ yên", "đứng yên", "hold")
    speed = 1.6 if x.has("nhanh", "fast") else 0.6 if x.has("chậm", "từ từ", "slow") else 1.0
    if reps and reps > 1 and not any(p.osc for p in prims):
        out = []
        for _ in range(min(reps, 10)):
            out.append(_step(prims, None, 1.4, False, speed))
            out.append(NEUTRAL)
        return out
    return [_step(prims, reps, secs, hold, speed)]


# ---------------------------------------------------------------- nhận ra câu "ra lệnh động tác" chưa hiểu
ACTION_CUES = ("hãy", "thử", "làm động tác", "động tác", "tư thế", "bắt chước", "giả vờ", "giả làm", "làm như",
               "làm giống", "diễn", "biểu diễn", "múa", "tập", "pretend", "act like", "do a", "show me", "imitate",
               "perform", "làm con", "làm người")
PHYS_VERBS = ("chạy", "bơi", "bay", "leo", "bò", "lăn", "nhào", "lộn", "trượt", "ném", "bắt", "kéo", "đẩy", "đạp",
              "chèo", "bắn", "chém", "múa", "nhảy", "lắc", "xoay", "quay", "uốn", "cúi", "ngồi", "nằm", "đứng", "quỳ",
              "giơ", "đá", "đấm", "vỗ", "vẫy", "ôm", "chạm", "gập", "duỗi", "vươn", "nghiêng", "ngửa", "dang", "co",
              "bước", "đi", "trườn", "phi", "cưỡi", "tung", "hứng", "vung", "đánh", "chặt", "cắt", "vặn", "rung")


STRONG_CUES = ("làm động tác", "động tác", "tư thế", "bắt chước", "giả vờ", "giả làm", "làm như", "làm giống",
               "biểu diễn", "múa", "pretend", "act like", "imitate", "do the")


def strong_action(text):
    """Câu chắc chắn là yêu cầu làm động tác ("làm động tác chào mặt trời") dù có chữ trùng lệnh khác."""
    x = Text(text)
    return not _is_question(x) and x.has(*STRONG_CUES)


def looks_like_action(text):
    """Câu có vẻ là lệnh làm động tác (để nhờ AI dịch ra các bước) chứ không phải trò chuyện."""
    x = Text(text)
    if _is_question(x):
        return False
    if x.has(*ACTION_CUES):
        return True
    words = x.acc.split()
    first = [w for w in words[:4] if w not in ("bin", "ơi", "bạn", "em", "cậu", "robot", "ê", "này")]
    tail = x.has("đi", "xem", "nào", "đi nào", "thử xem", "cho mình xem")
    return bool(first) and first[0] in PHYS_VERBS and (tail or len(words) <= 6)


LLM_SYSTEM = (
    "Bạn điều khiển một robot hình người. Hãy đổi yêu cầu động tác thành các lệnh ngắn mà robot hiểu, "
    "nối các bước bằng 'rồi', làm cùng lúc thì nối bằng 'và'. Chỉ dùng các lệnh như: "
    "giơ tay trái/tay phải/hai tay lên cao | sang ngang | ra trước | ra sau | xuống; vẫy tay; vỗ tay; đấm; "
    "xoay tay; vỗ cánh; nắm tay; đặt tay lên đầu/trán/miệng/má/tai/vai/ngực/bụng/hông/gối; che mặt; "
    "co chân trái/phải; đá chân; đưa chân ra sau; dạng chân; kiễng chân; dậm chân; ngồi xuống; quỳ; ngồi bệt; "
    "nằm xuống; nằm sấp; chống đẩy; cúi người; ngả người ra sau; nghiêng người sang trái/phải; "
    "quay người sang trái/phải; xoay một vòng; cúi đầu; ngẩng đầu; quay đầu sang trái/phải; gật đầu; lắc đầu; "
    "nhảy lên; đi bộ; chạy; tiến lên; lùi lại; lắc hông; nhún. "
    "Chỉ trả lời các lệnh, không giải thích. Nếu không thể làm được, trả lời: KHÔNG."
)
LLM_SHOTS = [
    ("giả làm cái cây trước gió", "giơ hai tay lên cao và lắc hông"),
    ("làm động tác chào mặt trời", "giơ hai tay lên cao rồi ngả người ra sau rồi cúi người rồi đứng lên"),
    ("ăn mừng bàn thắng", "giơ hai tay lên cao và nhảy lên rồi chạy"),
    ("làm như đang tìm đồ đánh rơi", "cúi người và quay đầu sang trái rồi quay đầu sang phải"),
]


def llm_messages(text):
    msgs = [{"role": "system", "content": LLM_SYSTEM}]
    for q, a in LLM_SHOTS:
        msgs += [{"role": "user", "content": q}, {"role": "assistant", "content": a}]
    msgs.append({"role": "user", "content": text})
    return msgs
