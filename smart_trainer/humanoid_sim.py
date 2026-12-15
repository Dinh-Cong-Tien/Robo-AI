"""Robot hình người 3D (Unitree G1, MuJoCo) có bàn tay 5 ngón, bắt chước cơ thể người qua webcam.

- Mô hình: MuJoCo Menagerie `unitree_g1/g1_with_hands.xml` (models/g1, giấy phép BSD-3). Bàn tay 3 ngón
  gốc (Dex3) được thay bằng bàn tay 5 ngón như người (mỗi ngón 3 đốt, ngón cái xoay đối diện lòng bàn tay).
- Robot được điều khiển động học (đặt trực tiếp góc khớp, không mô phỏng ngã) nên luôn đứng vững.
- Chuyển động (retargeting) từ 33 điểm khớp 3D của MediaPipe Pose:
    * Thân: góc cúi / nghiêng / xoay của thân người -> 3 khớp eo của robot.
    * Tay, chân: hướng cánh tay trên / cẳng tay (đùi / cẳng chân) của người được nhân với độ dài
      chi của robot để ra vị trí khuỷu, cổ tay (gối, cổ chân) mong muốn; động học ngược
      (bình phương tối thiểu tắt dần trên Jacobian) tìm 4 góc khớp vai+khuỷu (hông+gối).
    * Bàn tay: ngón nào của người duỗi / gập (từ nhận diện bàn tay) -> ngón robot duỗi / gập.
- Đúng bên như người thật: bạn giơ tay trái thì robot giơ tay trái của nó (robot đứng đối diện bạn).
"""
import math
import os
import xml.etree.ElementTree as ET

import mujoco
import numpy as np

from pose_detector import head_angles
from pose_detector import (L_ANKLE, L_ELBOW, L_HIP, L_KNEE, L_SHOULDER, L_WRIST, R_ANKLE, R_ELBOW,
                           R_HIP, R_KNEE, R_SHOULDER, R_WRIST)

HERE = os.path.dirname(os.path.abspath(__file__))
G1_DIR = os.path.join(HERE, "models", "g1")
PELVIS_Z = 0.793

# Tư thế nghỉ: tay buông xuôi, khuỷu hơi gập
REST = {
    "left_shoulder_pitch_joint": 0.15, "left_shoulder_roll_joint": 0.15, "left_elbow_joint": 0.6,
    "right_shoulder_pitch_joint": 0.15, "right_shoulder_roll_joint": -0.15, "right_elbow_joint": 0.6,
    "left_hip_pitch_joint": -0.1, "left_knee_joint": 0.2, "left_ankle_pitch_joint": -0.1,
    "right_hip_pitch_joint": -0.1, "right_knee_joint": 0.2, "right_ankle_pitch_joint": -0.1,
}

# chi: (tên, khớp, thân gốc, thân giữa, thân cuối, điểm người: gốc, giữa, cuối)
#   Điểm 11/13/15 là tay nằm bên PHẢI ảnh (ảnh đã lật gương) -> tay TRÁI robot (cũng ở bên phải màn hình)
LIMBS = [
    ("left_arm", ["left_shoulder_pitch_joint", "left_shoulder_roll_joint", "left_shoulder_yaw_joint",
                  "left_elbow_joint"],
     "left_shoulder_roll_link", "left_elbow_link", "left_wrist_roll_link", (L_SHOULDER, L_ELBOW, L_WRIST)),
    ("right_arm", ["right_shoulder_pitch_joint", "right_shoulder_roll_joint", "right_shoulder_yaw_joint",
                   "right_elbow_joint"],
     "right_shoulder_roll_link", "right_elbow_link", "right_wrist_roll_link", (R_SHOULDER, R_ELBOW, R_WRIST)),
    ("left_leg", ["left_hip_pitch_joint", "left_hip_roll_joint", "left_hip_yaw_joint", "left_knee_joint"],
     "left_hip_roll_link", "left_knee_link", "left_ankle_pitch_link", (L_HIP, L_KNEE, L_ANKLE)),
    ("right_leg", ["right_hip_pitch_joint", "right_hip_roll_joint", "right_hip_yaw_joint", "right_knee_joint"],
     "right_hip_roll_link", "right_knee_link", "right_ankle_pitch_link", (R_HIP, R_KNEE, R_ANKLE)),
]

# ---------------------------------------------------------------- bàn tay 5 ngón
# Khung cổ tay G1: x dọc theo ngón tay, z ngang lòng bàn tay (phía ngón cái), lòng bàn tay hướng -y (tay trái)
# hoặc +y (tay phải). (tên, vị trí gốc z, độ dài 3 đốt)
HAND_FINGERS = [
    ("index", 0.026, (0.040, 0.026, 0.022)),
    ("middle", 0.009, (0.044, 0.029, 0.023)),
    ("ring", -0.009, (0.041, 0.027, 0.022)),
    ("pinky", -0.025, (0.032, 0.021, 0.019)),
]
THUMB = (0.034, 0.030, 0.025)
FINGER_NAMES = ["thumb", "index", "middle", "ring", "pinky"]
# góc gập tối đa của 3 khớp mỗi ngón (gốc, giữa, đầu)
CURL = {"finger": (1.45, 1.65, 1.2), "thumb": (0.9, 0.7, 1.1)}


def _hand_xml(side):
    """XML bàn tay 5 ngón gắn vào {side}_wrist_yaw_link."""
    s = 1 if side == "right" else -1           # chiều gập của ngón (về phía lòng bàn tay)
    r = 0.0088
    parts = [f'<body name="{side}_hand" pos="0.048 0 0">',
             # lòng bàn tay: khối bo tròn (hộp + 2 trụ ở mép) + khớp đốt ngón tay
             '<geom type="box" size="0.040 0.012 0.030" pos="0.050 0 0" material="metal" class="visual"/>',
             '<geom type="capsule" fromto="0.012 0 0.030 0.088 0 0.030" size="0.012" material="metal" class="visual"/>',
             '<geom type="capsule" fromto="0.012 0 -0.030 0.088 0 -0.030" size="0.012" material="metal" class="visual"/>',
             '<geom type="capsule" fromto="0.090 0 -0.031 0.090 0 0.032" size="0.0115" material="hand_dark" class="visual"/>',
             f'<geom type="box" size="0.034 0.003 0.026" pos="0.052 {s * 0.0115} 0" material="hand_pad" class="visual"/>',
             '<geom type="cylinder" fromto="-0.004 0 0 0.012 0 0" size="0.026" material="hand_dark" class="visual"/>']
    for name, z, (l1, l2, l3) in HAND_FINGERS:
        parts.append(f'<body name="{side}_{name}_1" pos="0.092 0 {z}">'
                     f'<joint name="{side}_{name}_1" axis="0 0 {s}" range="-0.2 1.6"/>'
                     f'<geom type="capsule" fromto="0 0 0 {l1} 0 0" size="{r}" material="metal" class="visual"/>'
                     f'<body name="{side}_{name}_2" pos="{l1} 0 0">'
                     f'<joint name="{side}_{name}_2" axis="0 0 {s}" range="0 1.8"/>'
                     f'<geom type="capsule" fromto="0 0 0 {l2} 0 0" size="{r * 0.93}" material="metal" class="visual"/>'
                     f'<body name="{side}_{name}_3" pos="{l2} 0 0">'
                     f'<joint name="{side}_{name}_3" axis="0 0 {s}" range="0 1.4"/>'
                     f'<geom type="capsule" fromto="0 0 0 {l3 - r} 0 0" size="{r * 0.85}" material="metal" class="visual"/>'
                     f'<geom type="sphere" size="{r * 0.87}" pos="{l3 - r} 0 0" material="hand_dark" class="visual"/>'
                     '</body></body></body>')
    # ngón cái: mọc từ mép lòng bàn tay phía z+, chĩa chéo ra ngoài
    l1, l2, l3 = THUMB
    parts.append(f'<body name="{side}_thumb_1" pos="0.022 {s * 0.004} 0.034" euler="0 -0.75 0">'
                 f'<joint name="{side}_thumb_0" axis="0 1 0" range="-0.3 1.2"/>'
                 f'<joint name="{side}_thumb_1" axis="0 0 {s}" range="-0.2 1.2"/>'
                 f'<geom type="capsule" fromto="0 0 0 {l1} 0 0" size="{r * 1.12}" material="metal" class="visual"/>'
                 f'<body name="{side}_thumb_2" pos="{l1} 0 0">'
                 f'<joint name="{side}_thumb_2" axis="0 0 {s}" range="0 1.2"/>'
                 f'<geom type="capsule" fromto="0 0 0 {l2} 0 0" size="{r}" material="metal" class="visual"/>'
                 f'<body name="{side}_thumb_3" pos="{l2} 0 0">'
                 f'<joint name="{side}_thumb_3" axis="0 0 {s}" range="0 1.4"/>'
                 f'<geom type="capsule" fromto="0 0 0 {l3 - r} 0 0" size="{r * 0.9}" material="metal" class="visual"/>'
                 f'<geom type="sphere" size="{r * 0.92}" pos="{l3 - r} 0 0" material="hand_dark" class="visual"/>'
                 '</body></body></body>')
    parts.append("</body>")
    # hình học chỉ để hiển thị (khối lượng 0) nên mỗi đốt cần quán tính riêng
    body = "".join(parts).replace('">', '"><inertial pos="0.01 0 0" mass="0.01" diaginertia="1e-6 1e-6 1e-6"/>')
    return ET.fromstring(body)


NECK_Z = 0.31          # khớp cổ, trong hệ toạ độ thân (torso_link)
PITCH0 = 0.3           # góc "cúi" mặc định của đường tai -> mũi khi nhìn thẳng (tự hiệu chỉnh khi chạy)
T_CAM = np.array([[0, 0, -1], [1, 0, 0], [0, -1, 0]], dtype=float)   # MediaPipe -> robot (xem to_robot)


def _rot(yaw, pitch, roll):
    cy, sy, cp, sp, cr, sr = (math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch),
                              math.cos(roll), math.sin(roll))
    rz = np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1]])
    ry = np.array([[cp, 0, sp], [0, 1, 0], [-sp, 0, cp]])
    rx = np.array([[1, 0, 0], [0, cr, -sr], [0, sr, cr]])
    return rz @ ry @ rx


def _replace_hands(xml):
    """Bỏ bàn tay 3 ngón gốc (mesh, khớp, bộ truyền động) và gắn bàn tay 5 ngón."""
    root = ET.fromstring(xml)
    asset = root.find("asset")
    for mesh in list(asset.findall("mesh")):
        if "_hand_" in mesh.get("file", ""):
            asset.remove(mesh)
    ET.SubElement(asset, "material", name="hand_dark", rgba="0.16 0.17 0.2 1", specular="0.4")
    ET.SubElement(asset, "material", name="hand_pad", rgba="0.3 0.32 0.36 1")
    for side in ("left", "right"):
        wrist = next(b for b in root.iter("body") if b.get("name") == f"{side}_wrist_yaw_link")
        for child in list(wrist):
            if (child.tag == "body" and "_hand_" in child.get("name", "")) or \
                    (child.tag == "geom" and "_hand_" in child.get("mesh", "")):
                wrist.remove(child)
        wrist.append(_hand_xml(side))
    act = root.find("actuator")
    if act is not None:
        for a in list(act):
            if "_hand_" in a.get("joint", ""):
                act.remove(a)
    # Đầu: tách khỏi thân, gắn vào 3 khớp cổ (quay, cúi/ngẩng, nghiêng) + đôi mắt phát sáng
    torso = next(b for b in root.iter("body") if b.get("name") == "torso_link")
    for child in list(torso):
        if child.tag == "geom" and child.get("mesh") == "head_link":
            torso.remove(child)
    torso.append(ET.fromstring(
        f'<body name="head" pos="0 0 {NECK_Z}">'
        '<inertial pos="0 0 0.08" mass="0.5" diaginertia="0.002 0.002 0.002"/>'
        '<joint name="neck_yaw" axis="0 0 1" range="-1.3 1.3"/>'
        '<joint name="neck_pitch" axis="0 1 0" range="-0.7 0.8"/>'
        '<joint name="neck_roll" axis="1 0 0" range="-0.6 0.6"/>'
        f'<geom pos="0.0039635 0 {-0.044 - NECK_Z}" class="visual" material="black" mesh="head_link"/>'
        '<geom type="capsule" fromto="0.071 0.016 0.095 0.071 0.042 0.093" size="0.0075" material="eye" class="visual"/>'
        '<geom type="capsule" fromto="0.071 -0.016 0.095 0.071 -0.042 0.093" size="0.0075" material="eye" class="visual"/>'
        '</body>'))
    ET.SubElement(asset, "material", name="eye", rgba="0.3 0.85 1 1", emission="1")
    for tag in ("keyframe", "sensor"):
        el = root.find(tag)
        if el is not None:
            root.remove(el)
    return ET.tostring(root, encoding="unicode")


def to_robot(p):
    """Toạ độ thế giới MediaPipe (x phải, y xuống, z ra xa camera) -> toạ độ robot quay mặt về người xem
    (x hướng ra người xem, y sang phải màn hình, z lên trên)."""
    return np.array([-p[2], p[0], -p[1]])


def _unit(v):
    n = np.linalg.norm(v)
    return v / n if n > 1e-6 else v


def build_model():
    with open(os.path.join(G1_DIR, "g1_with_hands.xml"), encoding="utf-8") as f:
        xml = f.read()
    assets = {}
    adir = os.path.join(G1_DIR, "assets")
    for name in os.listdir(adir):                    # nạp mesh qua bộ nhớ (đường dẫn có dấu tiếng Việt)
        if "_hand_" in name:
            continue
        with open(os.path.join(adir, name), "rb") as f:
            assets[name] = f.read()
    xml = _replace_hands(xml.replace('meshdir="assets"', ""))
    xml = xml.replace('<material name="metal" rgba="0.7 0.7 0.7 1"/>',
                      '<material name="metal" rgba="0.78 0.8 0.84 1" specular="0.6" shininess="0.6"/>')
    scene = """
  <visual>
    <global offwidth="1600" offheight="1000"/>
    <headlight diffuse="0.55 0.55 0.55" ambient="0.3 0.3 0.33" specular="0.3 0.3 0.3"/>
  </visual>
  <asset>
    <texture name="sky" type="skybox" builtin="gradient" rgb1="0.55 0.66 0.8" rgb2="0.12 0.15 0.22" width="512" height="512"/>
    <texture name="floor" type="2d" builtin="checker" mark="edge" rgb1="0.24 0.3 0.38" rgb2="0.18 0.23 0.3"
             markrgb="0.55 0.6 0.7" width="300" height="300"/>
    <material name="floor" texture="floor" texuniform="true" texrepeat="4 4"/>
    <material name="stage" rgba="0.12 0.14 0.18 1"/>
  </asset>
  <worldbody>
    <light pos="2 1 3.5" dir="-0.5 -0.2 -1" diffuse="0.6 0.6 0.6" castshadow="false"/>
    <light pos="-1 -2 3" dir="0.3 0.6 -1" diffuse="0.25 0.25 0.3" castshadow="false"/>
    <geom name="floor" type="plane" size="0 0 0.05" material="floor" contype="0" conaffinity="0"/>
    <geom type="cylinder" size="0.6 0.01" pos="0 0 0.01" material="stage" contype="0" conaffinity="0"/>
"""
    xml = xml.replace("<worldbody>", scene, 1)
    return mujoco.MjModel.from_xml_string(xml, assets)


def _smooth(x):
    return x * x * (3 - 2 * x)


def _hand_frame(fingers, palm=None, thumb=None, s=1):
    """Ma trận hướng bàn tay robot (hệ robot) từ hướng ngón tay + hướng lòng bàn tay (hoặc hướng ngón cái).
    Bàn tay trái (s=+1) có lòng bàn tay ở phía -y cục bộ, tay phải (s=-1) ở phía +y."""
    x = _unit(np.array(fingers, float))
    if thumb is not None:
        z = np.array(thumb, float)
        z = _unit(z - z.dot(x) * x)
        y = np.cross(z, x)
    else:
        y = -s * np.array(palm, float)
        y = _unit(y - y.dot(x) * x)
        z = np.cross(x, y)
    return np.column_stack([x, y, z])


OPEN = dict.fromkeys(FINGER_NAMES, 0.05)
FIST = dict.fromkeys(FINGER_NAMES, 1.0)
FWD = (1, 0, 0)                     # lòng bàn tay hướng về người xem


def _curls(**kw):
    out = dict(FIST)
    out.update(kw)
    return out


def _wave(t, s):
    a = 0.1 + 0.45 * math.sin(2 * math.pi * 2.0 * t)
    fore = (0.15, s * math.sin(a), math.cos(a))
    return {"arms": {"main": ((0.2, s * 0.9, -0.15), fore, (fore, FWD), OPEN)},
            "joints": {"neck_roll": -s * 0.15}}


def _thumb(up):
    def f(t, s):
        head = ({"neck_pitch": 0.12 + 0.18 * math.sin(2 * math.pi * 1.5 * t)} if up
                else {"neck_yaw": 0.35 * math.sin(2 * math.pi * 1.6 * t), "neck_pitch": 0.15})
        return {"arms": {"main": ((0.45, s * 0.3, -0.85), (0.85, -s * 0.15, 0.5),
                                  ((0.3, -s, 0.0), None, (0, 0, 1 if up else -1)), _curls(thumb=0.0))},
                "joints": head}
    return f


def _raised(curls, head=None):
    def f(t, s):
        return {"arms": {"main": ((0.35, s * 0.55, -0.15), (0.25, s * 0.1, 1), ((0.25, s * 0.1, 1), FWD), curls)},
                "joints": head or {"neck_roll": -s * 0.2}}
    return f


def _point_up(t, s):
    return {"arms": {"main": ((0.35, s * 0.35, 0.1), (0.15, 0, 1), ((0.15, 0, 1), FWD), _curls(index=0.0))},
            "joints": {"neck_pitch": -0.35}}


def _ok(t, s):
    return {"arms": {"main": ((0.4, s * 0.35, -0.75), (0.6, -s * 0.1, 0.8), ((0.6, -s * 0.1, 0.8), FWD),
                              {"thumb": 0.65, "index": 0.75, "middle": 0.05, "ring": 0.05, "pinky": 0.05})},
            "joints": {"neck_pitch": 0.1 + 0.12 * math.sin(2 * math.pi * 1.5 * t)}}


def _call(t, s):
    fore = (0.1, -s * 0.55, 0.85)
    return {"arms": {"main": ((0.05, s * 0.8, -0.4), fore, (fore, (0, -s, 0)), _curls(thumb=0.0, pinky=0.0))},
            "joints": {"neck_roll": s * 0.25}}


def _high_five(t, s):
    fore = (0.45, s * 0.05, 0.9)
    return {"arms": {"main": ((0.55, s * 0.35, 0.55), fore, (fore, FWD), OPEN)}}


def _fist_pump(t, s):
    k = 0.35 * math.sin(2 * math.pi * 2.0 * t)
    fore = (0.25 + k, 0, 1)
    return {"arms": {"main": ((0.3, s * 0.5, -0.45 + k), fore, None, FIST)}, "joints": {"neck_pitch": -0.1}}


def _cheer(t, s):
    k = 0.25 * math.sin(2 * math.pi * 2.0 * t)
    return {"arms": {"left": ((0.15, 0.7, 0.75), (0.1, 0.35 + k, 1), None, FIST),
                     "right": ((0.15, -0.7, 0.75), (0.1, -0.35 - k, 1), None, FIST)},
            "joints": {"neck_pitch": -0.25}}


def _nod(t, s):
    return {"joints": {"neck_pitch": 0.15 + 0.22 * math.sin(2 * math.pi * 1.6 * t)}}


def _shake(t, s):
    return {"joints": {"neck_yaw": 0.45 * math.sin(2 * math.pi * 1.6 * t)}}


def _bow_amount(t, dur):
    down, hold = 0.8, 0.9
    if t < down:
        return _smooth(t / down)
    if t < down + hold:
        return 1.0
    return _smooth(max(0.0, 1 - (t - down - hold) / (dur - down - hold)))


def _bow(t, s):
    b = _bow_amount(t, 2.8)
    return {"arms": {"left": ((0.15, 0.05, -1), (0.25, 0, -1), ((0.25, 0, -1), (0, -1, 0)), OPEN),
                     "right": ((0.15, -0.05, -1), (0.25, 0, -1), ((0.25, 0, -1), (0, 1, 0)), OPEN)},
            "joints": {"waist_pitch_joint": 0.5 * b, "neck_pitch": 0.4 * b,
                       "left_hip_pitch_joint": -0.45 * b, "right_hip_pitch_joint": -0.45 * b,
                       "left_ankle_pitch_joint": 0.45 * b, "right_ankle_pitch_joint": 0.45 * b}}


def _namaste(t, s):
    b = _bow_amount(t, 3.0)
    return {"arms": {"left": ((0.3, 0.3, -0.9), (0.55, -0.85, 0.05), ((0.25, 0, 1), (0, -1, 0)), OPEN),
                     "right": ((0.3, -0.3, -0.9), (0.55, 0.85, 0.05), ((0.25, 0, 1), (0, 1, 0)), OPEN)},
            "joints": {"waist_pitch_joint": 0.3 * b, "neck_pitch": 0.35 * b,
                       "left_hip_pitch_joint": -0.25 * b, "right_hip_pitch_joint": -0.25 * b,
                       "left_ankle_pitch_joint": 0.25 * b, "right_ankle_pitch_joint": 0.25 * b}}


# tên động tác -> (thời lượng giây, hàm tạo tư thế theo thời gian t và bên tay s)
ANIMS = {
    "wave": (2.8, _wave), "thumbs_up": (2.4, _thumb(True)), "thumbs_down": (2.4, _thumb(False)),
    "victory": (2.4, _raised(_curls(index=0.0, middle=0.0))),
    "ily": (2.4, _raised(_curls(thumb=0.0, index=0.0, pinky=0.0))),
    "point_up": (2.2, _point_up), "ok": (2.2, _ok), "call": (2.4, _call), "high_five": (2.0, _high_five),
    "fist_pump": (2.2, _fist_pump), "cheer": (2.6, _cheer), "nod": (1.8, _nod), "shake": (1.8, _shake),
    "bow": (2.8, _bow), "namaste": (3.0, _namaste),
}


class HumanoidSim:
    def __init__(self, width=1120, height=800):
        self.m = build_model()
        self.d = mujoco.MjData(self.m)
        self.dik = mujoco.MjData(self.m)                 # bản nháp cho IK
        self.renderer = mujoco.Renderer(self.m, height, width)
        self.cam = mujoco.MjvCamera()
        self.cam.lookat[:] = (0.0, 0.0, 0.82)
        self.cam.distance = 2.9
        self.cam.azimuth = 180          # nhìn từ phía trước robot
        self.cam.elevation = -8

        self.jq = {}                    # tên khớp -> chỉ số qpos
        self.jv = {}                    # tên khớp -> chỉ số dof
        self.jrange = {}
        for j in range(self.m.njnt):
            name = mujoco.mj_id2name(self.m, mujoco.mjtObj.mjOBJ_JOINT, j)
            if name and self.m.jnt_type[j] != mujoco.mjtJoint.mjJNT_FREE:
                self.jq[name] = self.m.jnt_qposadr[j]
                self.jv[name] = self.m.jnt_dofadr[j]
                self.jrange[name] = self.m.jnt_range[j].copy()
        self.body = lambda n: mujoco.mj_name2id(self.m, mujoco.mjtObj.mjOBJ_BODY, n)
        self.feet = [self.body("left_ankle_roll_link"), self.body("right_ankle_roll_link")]

        self.rest = np.zeros(self.m.nq)
        self.rest[2], self.rest[3] = PELVIS_Z, 1.0
        for n, v in REST.items():
            self.rest[self.jq[n]] = v
        self.d.qpos[:] = self.rest
        self.goal = self.rest.copy()
        self.status = "idle"            # idle | mimic
        self.tracked = set()            # các chi đang được bắt chước
        self._t = 0.0
        mujoco.mj_kinematics(self.m, self.d)
        self.lengths = {}
        for name, _, b0, b1, b2, _ in LIMBS:
            p0, p1, p2 = (self.d.xpos[self.body(b)] for b in (b0, b1, b2))
            self.lengths[name] = (np.linalg.norm(p1 - p0), np.linalg.norm(p2 - p1))
        self.foot_z = min(self.d.xpos[f][2] for f in self.feet)
        self._jacr = np.zeros((3, self.m.nv))
        self._pitch_samples = []
        self.pitch0 = PITCH0
        self.head = None                # (yaw, pitch, roll) của đầu người, để hiển thị
        self.hand_rot = {"left": None, "right": None}
        self.anim = None
        self._jacp = np.zeros((3, self.m.nv))
        # điểm xuất phát cho IK mỗi chi: (pitch, roll, yaw, gập khuỷu/gối)
        arm = [(-1.4, 0.2, 0.0, 0.2), (-1.4, 0.3, 1.3, 0.3), (-1.4, 0.3, -1.3, 0.3), (0.0, 1.4, 0.0, 0.2),
               (-2.6, 0.3, 0.0, 0.2), (0.2, 0.2, 0.0, 1.2)]
        self.seeds = {"left_arm": arm, "right_arm": [(p, -r, -y, e) for p, r, y, e in arm],
                      "left_leg": [(-0.2, 0.0, 0.0, 0.3), (-1.2, 0.1, 0.0, 1.8)],
                      "right_leg": [(-0.2, 0.0, 0.0, 0.3), (-1.2, -0.1, 0.0, 1.8)]}
        self._jacp2 = np.zeros((3, self.m.nv))

    # ------------------------------------------------------------------ bắt chước
    def _set(self, q, name, value):
        lo, hi = self.jrange[name]
        q[self.jq[name]] = float(np.clip(value, lo, hi))

    def _waist(self, q, P):
        hips = (P[L_HIP] + P[R_HIP]) / 2
        shoulders = (P[L_SHOULDER] + P[R_SHOULDER]) / 2
        up = _unit(shoulders - hips)
        # xoay quanh trục y một góc +θ đưa trục z của thân về phía +x (cúi về phía người xem)
        self._set(q, "waist_pitch_joint", math.atan2(up[0], up[2]))
        # xoay quanh trục x một góc +θ đưa trục z của thân về phía -y
        self._set(q, "waist_roll_joint", math.atan2(-up[1], up[2]))
        line = P[L_SHOULDER] - P[R_SHOULDER]           # vai trái robot - vai phải robot (hướng +y)
        hline = P[L_HIP] - P[R_HIP]
        yaw = math.atan2(-line[0], line[1]) - math.atan2(-hline[0], hline[1])
        self._set(q, "waist_yaw_joint", yaw)

    def _solve(self, q, joints, seed, targets, rot, reg, iters):
        """IK một chi từ một điểm xuất phát.
        targets: [(body id, vị trí đích, trọng số)]; rot: (body id, ma trận hướng đích, trọng số) hoặc None;
        reg: {chỉ số khớp: (góc ưa thích, trọng số)} — kéo nhẹ về tư thế tự nhiên (vd. không vặn xoắn tay).
        Trả về (sai số, góc khớp)."""
        d = self.dik                                    # dữ liệu riêng cho IK, không đụng tư thế đang hiển thị
        ids = [self.jv[j] for j in joints]
        qids = [self.jq[j] for j in joints]
        d.qpos[:] = q
        d.qpos[qids] = seed
        err = 1e9
        n = len(joints)
        for _ in range(iters):
            mujoco.mj_kinematics(self.m, d)
            mujoco.mj_comPos(self.m, d)
            es, Js = [], []
            for bid, target, w in targets:
                es.append(w * (target - d.xpos[bid]))
                mujoco.mj_jacBody(self.m, d, self._jacp, None, bid)
                Js.append(w * self._jacp[:, ids])
            if rot is not None:
                bid, want, w = rot
                cur = d.xmat[bid].reshape(3, 3)
                es.append(w * 0.5 * sum(np.cross(cur[:, i], want[:, i]) for i in range(3)))
                mujoco.mj_jacBody(self.m, d, None, self._jacr, bid)
                Js.append(w * self._jacr[:, ids])
            err = float(np.linalg.norm(np.concatenate(es)))
            for k, (pref, w) in reg.items():
                row = np.zeros((1, n))
                row[0, k] = w
                Js.append(row)
                es.append(np.array([w * (pref - d.qpos[qids[k]])]))
            if err < 0.008:
                break
            e = np.concatenate(es)
            J = np.vstack(Js)
            dq = J.T @ np.linalg.solve(J @ J.T + 0.005 * np.eye(len(e)), e)
            for k, j in enumerate(joints):
                lo, hi = self.jrange[j]
                d.qpos[qids[k]] = np.clip(d.qpos[qids[k]] + np.clip(dq[k], -0.35, 0.35), lo, hi)
        return err, d.qpos[qids].copy()

    def _limb_ik(self, q, limb, P, iters=14, rot_robot=None, warm=False):
        name, joints, b0, b1, b2, (i0, i1, i2) = limb
        l1, l2 = self.lengths[name]
        d = self.dik
        d.qpos[:] = q
        mujoco.mj_kinematics(self.m, d)
        base = d.xpos[self.body(b0)].copy()
        t1 = base + l1 * _unit(P[i1] - P[i0])
        t2 = t1 + l2 * _unit(P[i2] - P[i1])
        targets = [(self.body(b1), t1, 0.7), (self.body(b2), t2, 1.0)]
        rot, reg, extra = None, {}, []
        if "arm" in name:
            side = name.split("_")[0]
            # tay giải chung với 3 khớp cổ tay để bàn tay đúng hướng mà không bị vặn ngược
            extra = [f"{side}_wrist_roll_joint", f"{side}_wrist_pitch_joint", f"{side}_wrist_yaw_joint"]
            joints = joints + extra
            reg = {2: (0.0, 0.08), 4: (0.0, 0.05), 5: (0.0, 0.05), 6: (0.0, 0.05)}
            if rot_robot is not None:
                rot = (self.body(f"{side}_hand"), rot_robot, 0.3)
            elif self.hand_rot.get(side) is not None:
                rot = (self.body(f"{side}_hand"), T_CAM @ self.hand_rot[side], 0.15)
            else:
                reg.update({4: (0.0, 0.15), 5: (0.0, 0.15), 6: (0.0, 0.15)})
        qids = [self.jq[j] for j in joints]
        current = q[qids].copy()
        # thử vài điểm xuất phát để tránh kẹt ở cực tiểu cục bộ; ưu tiên nghiệm gần tư thế hiện tại
        seeds = [current] + [np.concatenate([np.array(sd), np.zeros(len(extra))]) for sd in self.seeds[name]]
        best = None
        for k, seed in enumerate(seeds):
            err, sol = self._solve(q, joints, seed, targets, rot, reg, iters if k == 0 else iters // 2)
            if k == 0 and (err < 0.03 or (warm and err < 0.08)):
                best = (err, sol)
                break
            score = err + 0.02 * float(np.linalg.norm(sol - current))
            if best is None or score < best[0]:
                best = (score, sol)
        if best[0] > 0.03 and len(seeds) > 1:            # tinh chỉnh nghiệm tốt nhất
            _, sol = self._solve(q, joints, best[1], targets, rot, reg, iters)
            best = (0, sol)
        q[qids] = best[1]

    def mimic(self, pose, arm_vis=0.35, leg_vis=0.6):
        """Cập nhật tư thế đích từ Pose (có toạ độ 3D)."""
        if pose is None or pose.world is None or not pose.visible(L_SHOULDER, R_SHOULDER, min_vis=0.5):
            self.idle()
            return
        P = {i: to_robot(p) for i, p in pose.world.items()}
        q = self.goal.copy()
        q[:7] = self.rest[:7]
        self.tracked = set()
        if pose.visible(L_HIP, R_HIP, min_vis=0.4):
            self._waist(q, P)
        for limb in LIMBS:
            ids = limb[5]
            need = arm_vis if "arm" in limb[0] else leg_vis
            if pose.visible(*ids, min_vis=need):
                self._limb_ik(q, limb, P)
                self.tracked.add(limb[0])
            else:                                       # không thấy chi này -> về tư thế nghỉ
                for j in limb[1]:
                    q[self.jq[j]] = 0.8 * q[self.jq[j]] + 0.2 * self.rest[self.jq[j]]
        self._head(q, pose)
        # bàn chân luôn song song mặt đất
        for side in ("left", "right"):
            hp, kn = q[self.jq[f"{side}_hip_pitch_joint"]], q[self.jq[f"{side}_knee_joint"]]
            self._set(q, f"{side}_ankle_pitch_joint", -(hp + kn))
        self.goal = q
        self.status = "mimic"

    def _head(self, q, pose):
        """Đầu robot quay / cúi / nghiêng theo đầu người."""
        names = ("neck_yaw", "neck_pitch", "neck_roll")
        ang = head_angles(pose)
        self.head = ang
        if ang is None:
            for n in names:
                q[self.jq[n]] *= 0.85
            return
        yaw, pitch, roll = ang
        if len(self._pitch_samples) < 40:              # tự hiệu chỉnh tư thế nhìn thẳng của từng người
            self._pitch_samples.append(pitch)
            if len(self._pitch_samples) >= 10:
                self.pitch0 = float(np.clip(np.median(self._pitch_samples), 0.0, 0.6))
        want = _rot(yaw, pitch - self.pitch0, roll)
        d = self.dik
        d.qpos[:] = q
        mujoco.mj_kinematics(self.m, d)
        rel = d.xmat[self.body("torso_link")].reshape(3, 3).T @ want
        n_pitch = math.asin(max(-1.0, min(1.0, -rel[2, 0])))
        n_yaw = math.atan2(rel[1, 0], rel[0, 0])
        n_roll = math.atan2(rel[2, 1], rel[2, 2])
        for n, v in zip(names, (n_yaw, n_pitch, n_roll)):
            self._set(q, n, v)
        self.tracked.add("head")

    def _finger_targets(self, side, curls):
        """{chỉ số qpos: góc} cho 5 ngón; curls: dict ngón -> 0 (duỗi) .. 1 (nắm), None = hơi thả lỏng."""
        out = {}
        for finger in FINGER_NAMES:
            c = 0.12 if curls is None else float(np.clip(curls.get(finger, 0.12), 0.0, 1.0))
            if finger == "thumb":
                a0, a1, a2 = CURL["thumb"]
                out[self.jq[f"{side}_thumb_0"]] = 0.2 + 0.9 * c     # xoay ngón cái vào lòng bàn tay
                out[self.jq[f"{side}_thumb_1"]] = a0 * c
                out[self.jq[f"{side}_thumb_2"]] = a1 * c
                out[self.jq[f"{side}_thumb_3"]] = a2 * c
            else:
                for k, amax in enumerate(CURL["finger"], 1):
                    out[self.jq[f"{side}_{finger}_{k}"]] = amax * c
        return out

    def set_hand(self, side, curls, rot=None):
        """side: "left"/"right" (tay robot); curls: dict ngón -> mức gập 0 (duỗi) .. 1 (nắm), hoặc None;
        rot: hướng bàn tay người (ma trận 3x3 trong hệ camera MediaPipe) hoặc None."""
        self.hand_rot[side] = rot                       # dùng trong lần mimic() kế tiếp
        for k, v in self._finger_targets(side, curls).items():
            self.goal[k] = v

    # ------------------------------------------------------------------ động tác đáp lại
    def play(self, name, side="right"):
        """Robot làm một động tác đáp lại (vẫy tay chào lại, cúi chào, giơ like...) trong vài giây,
        đè lên phần bắt chước ở những khớp mà động tác dùng tới."""
        if name not in ANIMS or (self.anim and self.anim["name"] == name):
            return                                      # đang làm đúng động tác này rồi thì làm tiếp
        self.anim = {"name": name, "side": side, "t0": self._t, "dur": ANIMS[name][0], "prev": None}

    @property
    def anim_name(self):
        return self.anim["name"] if self.anim else None

    def _anim_target(self):
        """Tư thế đích của động tác đang làm + hệ số hoà trộn (0..1)."""
        a = self.anim
        t = self._t - a["t0"]
        dur = a["dur"]
        if t >= dur:
            self.anim = None
            return None, 0.0
        env = _smooth(min(t / 0.35, 1.0)) * _smooth(min((dur - t) / 0.35, 1.0))
        spec = ANIMS[a["name"]][1](t, 1 if a["side"] == "left" else -1)
        tgt = self.goal.copy()
        prev = a["prev"]
        for arm_side, (upper, fore, hand, curls) in spec.get("arms", {}).items():
            side = a["side"] if arm_side == "main" else ("right" if a["side"] == "left" else "left") \
                if arm_side == "other" else arm_side
            limb = next(lb for lb in LIMBS if lb[0] == f"{side}_arm")
            i0, i1, i2 = limb[5]
            u, f = np.array(upper, float), np.array(fore, float)
            P = {i0: np.zeros(3), i1: u, i2: u + f}
            rot = _hand_frame(*hand, 1 if side == "left" else -1) if hand else None
            if prev is not None:                         # khởi đầu từ nghiệm khung trước -> nhanh, không giật
                for j in limb[1] + [f"{side}_wrist_{w}_joint" for w in ("roll", "pitch", "yaw")]:
                    tgt[self.jq[j]] = prev[self.jq[j]]
            self._limb_ik(tgt, limb, P, iters=6 if prev is not None else 10, rot_robot=rot, warm=prev is not None)
            for k, v in self._finger_targets(side, curls).items():
                tgt[k] = v
        a["prev"] = tgt.copy()
        for n, v in spec.get("joints", {}).items():
            self._set(tgt, n, v)
        return tgt, env

    def idle(self):
        self.status = "idle"
        self.tracked = set()
        g = self.rest.copy()
        g[7:] = 0.9 * self.goal[7:] + 0.1 * self.rest[7:]
        self.goal = g

    # ------------------------------------------------------------------ cập nhật + vẽ
    def step(self, dt):
        self._t += dt
        q = self.d.qpos
        a = min(1.0, dt * 12.0)                        # làm mượt chuyển động
        goal = self.goal
        if self.anim:
            tgt, env = self._anim_target()
            if tgt is not None:
                goal = self.goal + env * (tgt - self.goal)
        q[7:] += a * (goal[7:] - q[7:])
        q[3:7] = self.rest[3:7]
        q[0:2] = 0.0
        if self.status == "idle" and not self.anim:     # "thở" nhẹ khi đứng chờ
            q[self.jq["waist_pitch_joint"]] = 0.03 * math.sin(self._t * 1.5)
        mujoco.mj_kinematics(self.m, self.d)
        # giữ bàn chân chạm đất (khi ngồi xổm thì hạ người xuống)
        low = min(self.d.xpos[f][2] for f in self.feet)
        q[2] += self.foot_z - low
        mujoco.mj_kinematics(self.m, self.d)
        self._auto_camera(dt)

    def _auto_camera(self, dt):
        legs = "left_leg" in self.tracked or "right_leg" in self.tracked
        full = legs or self.status == "idle"
        dist, z = (2.9, 0.82) if full else (1.9, 1.02)
        k = min(1.0, dt * 2.0)
        self.cam.distance += k * (dist - self.cam.distance)
        self.cam.lookat[2] += k * (z - self.cam.lookat[2])

    def render(self):
        mujoco.mj_camlight(self.m, self.d)             # cập nhật vị trí đèn (mj_kinematics không làm)
        self.renderer.update_scene(self.d, self.cam)
        return self.renderer.render()

    def close(self):
        self.renderer.close()
