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
from collections import deque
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
    ET.SubElement(asset, "material", name="hand_dark", rgba="1 0.72 0.82 1", specular="0.4")
    ET.SubElement(asset, "material", name="hand_pad", rgba="0.68 0.75 1 1")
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
        if child.tag == "geom" and child.get("mesh") in ("head_link", "logo_link"):   # bỏ đầu gốc + logo hãng
            torso.remove(child)
    torso.append(ET.fromstring(
        f'<body name="head" pos="0 0 {NECK_Z}">'
        '<inertial pos="0 0 0.08" mass="0.5" diaginertia="0.002 0.002 0.002"/>'
        '<joint name="neck_yaw" axis="0 0 1" range="-1.3 1.3"/>'
        '<joint name="neck_pitch" axis="0 1 0" range="-0.7 0.8"/>'
        '<joint name="neck_roll" axis="1 0 0" range="-0.6 0.6"/>'
        + CUTE_HEAD +
        '</body>'))
    torso.append(ET.fromstring(CUTE_CHEST))
    for name, rgba, extra in CUTE_MATERIALS:
        ET.SubElement(asset, "material", name=name, rgba=rgba, **extra)
    for tag in ("keyframe", "sensor"):
        el = root.find(tag)
        if el is not None:
            root.remove(el)
    return ET.tostring(root, encoding="unicode")


# ---- Ngoại hình "Bin": robot linh vật kiểu chibi (đầu tròn to, mắt to phát sáng, má hồng, ăng-ten) ----
# Chỉ thay phần nhìn thấy; khung xương / khớp G1 giữ nguyên nên độ chính xác bắt chước không đổi.
CUTE_MATERIALS = [
    ("shell", "0.97 0.97 0.99 1", {"specular": "0.5", "shininess": "0.7"}),     # vỏ trắng sữa
    ("visor", "0.10 0.11 0.20 1", {"specular": "0.9", "shininess": "0.95"}),   # mặt kính tối
    ("eye", "0.45 0.92 1 1", {"emission": "1"}),                               # mắt xanh phát sáng
    ("eye_hi", "1 1 1 1", {"emission": "1"}),                                  # đốm sáng trong mắt
    ("cheek", "1 0.55 0.68 1", {"emission": "0.35"}),                          # má hồng
    ("mouth", "1 0.6 0.75 1", {"emission": "0.8"}),
    ("accent", "1 0.72 0.82 1", {"specular": "0.4"}),                          # hồng pastel
    ("accent2", "0.66 0.74 1 1", {"specular": "0.4"}),                         # xanh lavender
]
CUTE_HEAD = (
    '<geom type="ellipsoid" size="0.118 0.128 0.112" pos="0.005 0 0.105" material="shell" class="visual"/>'
    # mặt kính: elip đồng tâm với vỏ, nhô ra phía trước -> viền mặt là một hình bầu dục gọn
    '<geom type="ellipsoid" size="0.125 0.106 0.086" pos="0.02 0 0.1" material="visor" class="visual"/>'
    '<geom name="eye_l" type="ellipsoid" size="0.01 0.022 0.03" pos="0.13 0.038 0.108" material="eye" class="visual"/>'
    '<geom name="eye_r" type="ellipsoid" size="0.01 0.022 0.03" pos="0.13 -0.038 0.108" material="eye" class="visual"/>'
    '<geom name="eyehi_l" type="sphere" size="0.007" pos="0.138 0.046 0.12" material="eye_hi" class="visual"/>'
    '<geom name="eyehi_r" type="sphere" size="0.007" pos="0.138 -0.030 0.12" material="eye_hi" class="visual"/>'
    '<geom type="ellipsoid" size="0.006 0.016 0.01" pos="0.1 0.071 0.07" material="cheek" class="visual"/>'
    '<geom type="ellipsoid" size="0.006 0.016 0.01" pos="0.1 -0.071 0.07" material="cheek" class="visual"/>'
    '<geom name="mouth" type="ellipsoid" size="0.006 0.013 0.0035" pos="0.131 0 0.072" material="mouth" class="visual"/>'
    # tai tròn hai bên + ăng-ten có quả cầu hồng
    '<geom type="cylinder" size="0.034 0.012" pos="0 0.128 0.105" euler="1.5708 0 0" material="accent2" class="visual"/>'
    '<geom type="cylinder" size="0.034 0.012" pos="0 -0.128 0.105" euler="1.5708 0 0" material="accent2" class="visual"/>'
    '<geom type="capsule" fromto="0 0 0.21 0.012 0 0.265" size="0.005" material="accent2" class="visual"/>'
    '<geom type="sphere" size="0.019" pos="0.013 0 0.272" material="accent" class="visual"/>'
)
CUTE_CHEST = (
    '<body name="chest_badge" pos="0.083 0 0.215">'
    '<geom type="cylinder" size="0.034 0.006" euler="0 1.5708 0" material="shell" class="visual"/>'
    # trái tim nhỏ phát sáng: 2 quả cầu + 1 khối vuông xoay 45°
    '<geom type="sphere" size="0.012" pos="0.004 0.0095 0.005" material="cheek" class="visual"/>'
    '<geom type="sphere" size="0.012" pos="0.004 -0.0095 0.005" material="cheek" class="visual"/>'
    '<geom type="box" size="0.008 0.0125 0.0125" pos="0.004 0 -0.006" euler="0.7854 0 0" material="cheek" class="visual"/>'
    '</body>')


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
    xml = xml.replace('<material name="metal" rgba="0.7 0.7 0.7 1"/>',
                      '<material name="metal" rgba="0.96 0.96 0.98 1" specular="0.5" shininess="0.7"/>')
    xml = xml.replace('<material name="black" rgba="0.2 0.2 0.2 1"/>',
                      '<material name="black" rgba="0.68 0.75 1 1" specular="0.4"/>')     # khớp: lavender
    xml = _replace_hands(xml.replace('meshdir="assets"', ""))
    scene = """
  <visual>
    <global offwidth="1600" offheight="1000"/>
    <headlight diffuse="0.55 0.55 0.55" ambient="0.36 0.35 0.4" specular="0.3 0.3 0.3"/>
    <map fogstart="1.5" fogend="9" haze="0.6"/>
    <rgba fog="0.84 0.8 0.94 1" haze="0.95 0.88 0.95 1"/>
  </visual>
  <asset>
    <texture name="sky" type="skybox" builtin="gradient" rgb1="0.98 0.86 0.92" rgb2="0.62 0.68 0.92" width="512" height="512"/>
    <texture name="floor" type="2d" builtin="checker" mark="edge" rgb1="0.86 0.84 0.95" rgb2="0.8 0.78 0.91"
             markrgb="0.97 0.95 1" width="300" height="300"/>
    <material name="floor" texture="floor" texuniform="true" texrepeat="4 4"/>
    <material name="stage" rgba="1 0.8 0.88 1"/>
  </asset>
  <worldbody>
    <light pos="2 1 3.5" dir="-0.5 -0.2 -1" diffuse="0.6 0.6 0.6" castshadow="false"/>
    <light pos="-1 -2 3" dir="0.3 0.6 -1" diffuse="0.25 0.25 0.3" castshadow="false"/>
    <geom name="floor" type="plane" size="0 0 0.05" material="floor" contype="0" conaffinity="0"/>
    <geom type="cylinder" size="0.6 0.01" pos="0 0 0.01" material="stage" contype="0" conaffinity="0"/>
"""
    xml = xml.replace("<worldbody>", scene, 1)
    return mujoco.MjModel.from_xml_string(xml, assets)


def _rot_error(cur, want):
    """Vector góc-trục (radian) xoay cur -> want, trong hệ thế giới. Đúng cả khi lệch gần 180°
    (công thức tích có hướng cũ cho ra 0 ở 180° nên bàn tay bị kẹt úp ngược)."""
    R = want @ cur.T
    c = np.clip((np.trace(R) - 1) / 2, -1.0, 1.0)
    angle = math.acos(c)
    if angle < 1e-6:
        return np.zeros(3)
    if angle < math.pi - 1e-3:
        axis = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]]) / (2 * math.sin(angle))
    else:
        B = (R + np.eye(3)) / 2
        k = int(np.argmax(np.diag(B)))
        axis = B[:, k] / math.sqrt(max(B[k, k], 1e-9))
    return axis * angle


# các điểm trên thân dùng để đặt robot lên sàn khi nằm / quỳ / ngồi bệt: (thân, bán kính)
GROUND_PTS = [("pelvis", 0.09), ("torso_link", 0.11), ("head", -0.02), ("left_knee_link", 0.05),
              ("right_knee_link", 0.05), ("left_elbow_link", 0.04), ("right_elbow_link", 0.04),
              ("left_hand", 0.03), ("right_hand", 0.03), ("left_shoulder_roll_link", 0.06),
              ("right_shoulder_roll_link", 0.06), ("left_hip_yaw_link", 0.06), ("right_hip_yaw_link", 0.06)]


def _quat_rpy(roll, pitch, yaw):
    """Quaternion (w, x, y, z) từ góc xoay quanh x (nghiêng), y (ngả trước/sau), z (xoay)."""
    cr, sr = math.cos(roll / 2), math.sin(roll / 2)
    cp, sp = math.cos(pitch / 2), math.sin(pitch / 2)
    cy, sy = math.cos(yaw / 2), math.sin(yaw / 2)
    return np.array([cr * cp * cy + sr * sp * sy, sr * cp * cy - cr * sp * sy,
                     cr * sp * cy + sr * cp * sy, cr * cp * sy - sr * sp * cy])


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


def _clap(t, s):
    k = 0.5 + 0.5 * math.sin(2 * math.pi * 2.5 * t)          # 0 = hai tay chạm nhau, 1 = mở ra
    return {"arms": {"left": ((0.4, 0.2, -0.9), (0.75, -0.85 + 0.5 * k, 0.3), ((0.7, -0.3, 0.6), (0, -1, 0)), OPEN),
                     "right": ((0.4, -0.2, -0.9), (0.75, 0.85 - 0.5 * k, 0.3), ((0.7, 0.3, 0.6), (0, 1, 0)), OPEN)},
            "joints": {"neck_pitch": -0.1}}


def _heart(t, s):
    return {"arms": {"left": ((0.1, 0.6, 0.8), (0.1, -0.85, 0.5), None, dict.fromkeys(FINGER_NAMES, 0.45)),
                     "right": ((0.1, -0.6, 0.8), (0.1, 0.85, 0.5), None, dict.fromkeys(FINGER_NAMES, 0.45))},
            "joints": {"neck_roll": 0.12 * math.sin(2 * math.pi * 1.0 * t)}}


def _think(t, s):
    return {"arms": {"main": ((0.35, s * 0.2, -0.9), (0.5, -s * 0.35, 0.8), ((0.3, -s * 0.3, 0.9), (0, -s, 0)),
                              _curls(index=0.2, thumb=0.3))},
            "joints": {"neck_roll": s * 0.25, "neck_pitch": -0.15, "neck_yaw": s * 0.2}}


def _shrug(t, s):
    return {"arms": {"left": ((0.2, 0.2, -1), (0.7, 0.55, 0.15), ((0.7, 0.55, 0.15), (0, 0, 1)), OPEN),
                     "right": ((0.2, -0.2, -1), (0.7, -0.55, 0.15), ((0.7, -0.55, 0.15), (0, 0, 1)), OPEN)},
            "joints": {"neck_roll": 0.25, "neck_pitch": -0.05}}


def _peekaboo(t, s):
    o = 0.35 if 1.2 < t < 1.9 else 0.0                      # che mắt rồi hé ra "ú òa"
    return {"arms": {"left": ((0.45, 0.3, -0.8), (0.55, -0.75 + o, 0.6), ((0.2, -0.2, 1), (-1, 0, 0)), OPEN),
                     "right": ((0.45, -0.3, -0.8), (0.55, 0.75 - o, 0.6), ((0.2, 0.2, 1), (-1, 0, 0)), OPEN)},
            "joints": {"neck_pitch": 0.15}}


def _hands_on_head(t, s):
    return {"arms": {"left": ((0.05, 0.85, 0.5), (0.05, -1, 0.2), None, OPEN),
                     "right": ((0.05, -0.85, 0.5), (0.05, 1, 0.2), None, OPEN)},
            "joints": {"neck_yaw": 0.3 * math.sin(2 * math.pi * 1.2 * t)}}


def _cross_arms(t, s):
    return {"arms": {"left": ((0.35, 0.25, -0.9), (0.45, -0.9, 0.05), ((0.3, -0.9, 0.1), (0, 0, -1)), FIST),
                     "right": ((0.35, -0.25, -0.9), (0.55, 0.85, 0.15), ((0.3, 0.9, 0.2), (0, 0, -1)), FIST)},
            "joints": {"neck_pitch": -0.1, "neck_roll": -0.12}}


# ---- động tác toàn thân (ra lệnh bằng giọng nói: "ngồi xuống", "dang tay", "nhảy lên", "đi bộ"...) ----
ARMS_DOWN = {"left": ((0.02, 0.12, -1), (0.05, 0.04, -1), ((0.05, 0.04, -1), (0, -1, 0)), OPEN),
             "right": ((0.02, -0.12, -1), (0.05, -0.04, -1), ((0.05, -0.04, -1), (0, 1, 0)), OPEN)}
ARMS_OUT = {"left": ((0.05, 1, -0.25), (0.05, 1, -0.1), ((0.05, 1, -0.1), (0, 0, -1)), OPEN),
            "right": ((0.05, -1, -0.25), (0.05, -1, -0.1), ((0.05, -1, -0.1), (0, 0, -1)), OPEN)}


def _legs(side, hip, knee, ankle, roll=0.0):
    return {f"{side}_hip_pitch_joint": hip, f"{side}_knee_joint": knee, f"{side}_ankle_pitch_joint": ankle,
            f"{side}_hip_roll_joint": roll}


def _hold(t, dur, down=0.7):
    """0 -> 1 (xuống) -> giữ -> 0 (về): dùng cho động tác làm một lần rồi trở lại."""
    if t < down:
        return _smooth(t / down)
    if t < dur - down:
        return 1.0
    return _smooth(max(0.0, (dur - t) / down))


def _squat(t, s):
    b = _hold(t, 3.4, 0.9)
    j = {"waist_pitch_joint": 0.3 * b, "neck_pitch": -0.1 * b}
    j.update(_legs("left", -1.35 * b, 2.1 * b, -0.75 * b, 0.12 * b))
    j.update(_legs("right", -1.35 * b, 2.1 * b, -0.75 * b, -0.12 * b))
    return {"arms": {"left": ((0.95, 0.25, 0.05), (1, 0.05, 0.05), ((1, 0.05, 0.05), (0, 0, -1)), OPEN),
                     "right": ((0.95, -0.25, 0.05), (1, -0.05, 0.05), ((1, -0.05, 0.05), (0, 0, -1)), OPEN)},
            "joints": j}


def _attention(t, s):
    j = {"neck_pitch": -0.05, "waist_pitch_joint": 0.0, "waist_roll_joint": 0.0, "waist_yaw_joint": 0.0}
    j.update(_legs("left", 0, 0, 0))
    j.update(_legs("right", 0, 0, 0))
    return {"arms": ARMS_DOWN, "joints": j}


def _t_pose(t, s):
    return {"arms": {"left": ((0, 1, 0.05), (0, 1, 0.05), ((0, 1, 0.05), (0, 0, -1)), OPEN),
                     "right": ((0, -1, 0.05), (0, -1, 0.05), ((0, -1, 0.05), (0, 0, -1)), OPEN)},
            "joints": {"neck_pitch": -0.05}}


def _arms_forward(t, s):
    return {"arms": {"left": ((1, 0.15, 0), (1, 0, 0), ((1, 0, 0), (0, 0, -1)), OPEN),
                     "right": ((1, -0.15, 0), (1, 0, 0), ((1, 0, 0), (0, 0, -1)), OPEN)}}


def _hug(t, s):
    k = 0.15 * math.sin(2 * math.pi * 0.8 * t)
    return {"arms": {"left": ((0.8, 0.5, -0.1), (0.55, -0.8 - k, 0.05), None, OPEN),
                     "right": ((0.8, -0.5, -0.1), (0.55, 0.8 + k, 0.05), None, OPEN)},
            "joints": {"neck_roll": 0.15, "neck_pitch": 0.1}}


def _turn(t, s):
    b = _hold(t, 3.0, 0.8)
    return {"joints": {"waist_yaw_joint": s * 1.0 * b, "neck_yaw": s * 0.5 * b}}


def _side_bend(t, s):
    b = _hold(t, 3.0, 0.8)
    return {"arms": {"other": ((0.05, -s * 0.3, 1), (0.05, s * 0.75, 0.6), None, OPEN),
                     "main": ((0.05, s * 0.2, -1), (0.05, s * 0.1, -1), None, OPEN)},
            "joints": {"waist_roll_joint": -s * 0.45 * b, "neck_roll": -s * 0.2 * b}}


def _walk(t, s):
    ph = 2 * math.pi * 1.1 * t
    up_l, up_r = max(0.0, math.sin(ph)), max(0.0, -math.sin(ph))
    a = 0.45 * math.sin(ph)
    j = {}
    j.update(_legs("left", -0.8 * up_l, 1.4 * up_l, -0.55 * up_l))
    j.update(_legs("right", -0.8 * up_r, 1.4 * up_r, -0.55 * up_r))
    return {"arms": {"left": ((-a, 0.15, -1), (0.3 - a, 0.05, -1), None, FIST),     # tay vung ngược chân
                     "right": ((a, -0.15, -1), (0.3 + a, -0.05, -1), None, FIST)},
            "joints": j}


def _jump(t, s):
    if t < 0.6:                                   # nhún xuống lấy đà
        c, lift = _smooth(t / 0.6), 0.0
    elif t < 1.1:                                 # bật lên
        c, lift = 0.0, 0.2 * math.sin(math.pi * (t - 0.6) / 0.5)
    elif t < 1.5:                                 # tiếp đất, nhún nhẹ
        c, lift = 0.6 * math.sin(math.pi * (t - 1.1) / 0.4), 0.0
    else:
        c, lift = 0.0, 0.0
    air = lift > 0.01
    j = {"waist_pitch_joint": 0.25 * c}
    j.update(_legs("left", -0.9 * c, 1.5 * c, -0.6 * c))
    j.update(_legs("right", -0.9 * c, 1.5 * c, -0.6 * c))
    arms = ({"left": ((0.15, 0.6, 0.8), (0.1, 0.3, 1), None, OPEN), "right": ((0.15, -0.6, 0.8), (0.1, -0.3, 1), None, OPEN)}
            if air else {"left": ((-0.4, 0.2, -1), (-0.2, 0.05, -1), None, OPEN),
                         "right": ((-0.4, -0.2, -1), (-0.2, -0.05, -1), None, OPEN)})
    return {"arms": arms, "joints": j, "lift": lift}


def _kick(t, s):
    side = "left" if s > 0 else "right"
    k = _hold(t, 2.4, 0.5)
    k *= 0.75 + 0.25 * math.sin(2 * math.pi * 1.5 * t)
    j = _legs(side, -1.25 * k, 0.25 * k, 0.2 * k)
    j["waist_pitch_joint"] = -0.1 * k
    return {"arms": ARMS_OUT, "joints": j}


def _knee_up(t, s):
    side = "left" if s > 0 else "right"
    k = _hold(t, 3.0, 0.6)
    j = _legs(side, -1.5 * k, 1.9 * k, -0.3 * k)
    return {"arms": ARMS_OUT, "joints": j}


def _stretch(t, s):
    b = _hold(t, 3.0, 0.8)
    return {"arms": {"left": ((0.05, 0.25, 1), (0.05, 0.1, 1), ((0.05, 0.1, 1), (-1, 0, 0)), OPEN),
                     "right": ((0.05, -0.25, 1), (0.05, -0.1, 1), ((0.05, -0.1, 1), (-1, 0, 0)), OPEN)},
            "joints": {"waist_pitch_joint": -0.15 * b, "neck_pitch": -0.35 * b}}


def _point_side(t, s):
    return {"arms": {"main": ((0.1, s, 0.1), (0.1, s, 0.1), ((0.1, s, 0.1), (0, 0, -1)), _curls(index=0.0))},
            "joints": {"neck_yaw": s * 0.6}}


# tên động tác -> (thời lượng giây, hàm tạo tư thế theo thời gian t và bên tay s)
ANIMS = {
    "wave": (2.8, _wave), "thumbs_up": (2.4, _thumb(True)), "thumbs_down": (2.4, _thumb(False)),
    "victory": (2.4, _raised(_curls(index=0.0, middle=0.0))),
    "ily": (2.4, _raised(_curls(thumb=0.0, index=0.0, pinky=0.0))),
    "point_up": (2.2, _point_up), "ok": (2.2, _ok), "call": (2.4, _call), "high_five": (2.0, _high_five),
    "fist_pump": (2.2, _fist_pump), "cheer": (2.6, _cheer), "nod": (1.8, _nod), "shake": (1.8, _shake),
    "bow": (2.8, _bow), "namaste": (3.0, _namaste),
    "clap": (2.6, _clap), "heart": (2.8, _heart), "think": (2.8, _think), "shrug": (2.4, _shrug),
    "peekaboo": (3.0, _peekaboo), "hands_on_head": (2.6, _hands_on_head), "cross_arms": (2.6, _cross_arms),
    "squat": (3.4, _squat), "attention": (1.8, _attention), "t_pose": (2.8, _t_pose),
    "arms_forward": (2.6, _arms_forward), "hug": (3.0, _hug), "turn": (3.0, _turn), "side_bend": (3.0, _side_bend),
    "walk": (4.5, _walk), "jump": (2.2, _jump), "kick": (2.4, _kick), "knee_up": (3.0, _knee_up),
    "stretch": (3.0, _stretch), "point_side": (2.4, _point_side),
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
        self.hist = deque(maxlen=90)                   # (thời điểm, tư thế bắt chước, chi đang thấy) ~3-6 giây
        self.talking = False                           # Bin đang nói -> đầu gật gù nhẹ
        self.speaking = False                          # Bin đang nói -> miệng mấp máy (chỉ khuôn mặt)
        gid = lambda n: mujoco.mj_name2id(self.m, mujoco.mjtObj.mjOBJ_GEOM, n)
        self._face = {n: (gid(n), self.m.geom_size[gid(n)].copy())
                      for n in ("eye_l", "eye_r", "eyehi_l", "eyehi_r", "mouth")}
        self._next_blink = 3.0
        self._jacp = np.zeros((3, self.m.nv))
        # điểm xuất phát cho IK mỗi chi: (pitch, roll, yaw, gập khuỷu/gối)
        arm = [(-1.4, 0.2, 0.0, 0.2), (-1.4, 0.3, 1.3, 0.3), (-1.4, 0.3, -1.3, 0.3), (0.0, 1.4, 0.0, 0.2),
               (-2.6, 0.3, 0.0, 0.2), (0.2, 0.2, 0.0, 1.2)]
        self.seeds = {"left_arm": arm, "right_arm": [(p, -r, -y, e) for p, r, y, e in arm],
                      "left_leg": [(-0.2, 0.0, 0.0, 0.3), (-1.2, 0.1, 0.0, 1.8)],
                      "right_leg": [(-0.2, 0.0, 0.0, 0.3), (-1.2, -0.1, 0.0, 1.8)]}
        self._jacp2 = np.zeros((3, self.m.nv))
        self._build_arm_library()

    def _build_arm_library(self, n=1500):
        """Thư viện tư thế tay dựng sẵn: lấy mẫu ngẫu nhiên góc vai + khuỷu trong giới hạn khớp, ghi lại hướng
        cánh tay trên / cẳng tay (trong hệ thân robot). Khi bắt chước, IK xuất phát từ vài tư thế gần nhất trong
        thư viện nên không bị kẹt ở nghiệm sai (trước đây lệch trung bình ~40°, nay vài độ)."""
        rng = np.random.default_rng(7)
        d = self.dik
        self.arm_lib = {}
        torso = self.body("torso_link")
        for limb in LIMBS[:2]:
            name, joints, b0, b1, b2, _ = limb
            lo = np.array([self.jrange[j][0] for j in joints])
            hi = np.array([self.jrange[j][1] for j in joints])
            Q = rng.uniform(lo, hi, size=(n, len(joints)))
            qids = [self.jq[j] for j in joints]
            U, F = np.zeros((n, 3)), np.zeros((n, 3))
            for k in range(n):
                d.qpos[:] = self.rest
                d.qpos[qids] = Q[k]
                mujoco.mj_kinematics(self.m, d)
                R = d.xmat[torso].reshape(3, 3)
                p0, p1, p2 = (d.xpos[self.body(b)] for b in (b0, b1, b2))
                U[k] = R.T @ _unit(p1 - p0)
                F[k] = R.T @ _unit(p2 - p1)
            self.arm_lib[name] = (Q, U, F)

    def _lib_seeds(self, name, u, f, q, count=3):
        """Các tư thế trong thư viện có hướng cánh tay trên + cẳng tay gần (u, f) nhất (u, f trong hệ thế giới)."""
        d = self.dik
        d.qpos[:] = q
        mujoco.mj_kinematics(self.m, d)
        R = d.xmat[self.body("torso_link")].reshape(3, 3)
        Q, U, F = self.arm_lib[name]
        cost = (U @ (R.T @ u)) + (F @ (R.T @ f))       # càng lớn càng giống
        return Q[np.argsort(-cost)[:count]]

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

    def _waist_from_shoulders(self, q, P):
        """Không thấy hông: nghiêng thân (roll) theo độ nghiêng đường hai vai, xoay thân (yaw) theo độ lệch
        sâu giữa hai vai (coi như hông hướng thẳng camera)."""
        line = P[L_SHOULDER] - P[R_SHOULDER]
        self._set(q, "waist_roll_joint", math.atan2(line[2], line[1]))
        self._set(q, "waist_yaw_joint", math.atan2(-line[0], line[1]))
        self._set(q, "waist_pitch_joint", 0.0)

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
                es.append(w * _rot_error(cur, want))
                mujoco.mj_jacBody(self.m, d, None, self._jacr, bid)
                Js.append(w * self._jacr[:, ids])
            err = float(np.linalg.norm(np.concatenate(es)))
            for k, (pref, w) in reg.items():
                row = np.zeros((1, n))
                row[0, k] = w
                Js.append(row)
                es.append(np.array([w * (pref - d.qpos[qids[k]])]))
            if err < 0.02:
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
        u, f = _unit(P[i1] - P[i0]), _unit(P[i2] - P[i1])
        t1 = base + l1 * u
        t2 = t1 + l2 * f
        # trọng số chia cho độ dài đoạn -> sai số tính theo GÓC (radian), không thiên vị đoạn ngắn (cẳng tay 10 cm)
        targets = [(self.body(b1), t1, 1.0 / l1), (self.body(b2), t2, 1.0 / l2)]
        rot, reg, extra = None, {}, []
        if "arm" in name:
            side = name.split("_")[0]
            # tay giải chung với 3 khớp cổ tay để bàn tay đúng hướng mà không bị vặn ngược
            extra = [f"{side}_wrist_roll_joint", f"{side}_wrist_pitch_joint", f"{side}_wrist_yaw_joint"]
            joints = joints + extra
            reg = {2: (0.0, 0.08), 4: (0.0, 0.05), 5: (0.0, 0.05), 6: (0.0, 0.05)}
            if rot_robot is not None:
                rot = (self.body(f"{side}_hand"), rot_robot, 0.6)
            elif self.hand_rot.get(side) is not None:
                rot = (self.body(f"{side}_hand"), T_CAM @ self.hand_rot[side], 0.5)
            else:
                reg.update({4: (0.0, 0.15), 5: (0.0, 0.15), 6: (0.0, 0.15)})
        qids = [self.jq[j] for j in joints]
        current = q[qids].copy()
        # thử vài điểm xuất phát để tránh kẹt ở cực tiểu cục bộ; ưu tiên nghiệm gần tư thế hiện tại
        if name in self.arm_lib:
            lib = self._lib_seeds(name, u, f, q)
            seeds = [current] + [np.concatenate([sd, current[4:]]) for sd in lib]
            if rot is not None:                          # thử thêm các hướng xoay cổ tay / cánh tay (úp <-> ngửa)
                for droll in (-1.6, 1.6):
                    sd = current.copy()
                    sd[4] = np.clip(sd[4] + droll, *self.jrange[joints[4]])
                    seeds.append(sd)
                for dyaw in (-1.6, 1.6):
                    sd = current.copy()
                    sd[2] = np.clip(sd[2] + dyaw, *self.jrange[joints[2]])
                    seeds.append(sd)
        else:
            seeds = [current] + [np.concatenate([np.array(sd), np.zeros(len(extra))]) for sd in self.seeds[name]]
        best = None
        for k, seed in enumerate(seeds):
            err, sol = self._solve(q, joints, seed, targets, rot, reg, iters)
            if k == 0 and (err < 0.06 or (warm and err < 0.12)):     # ~3° (hoặc ~7° khi đang chạy động tác)
                best = (err, sol)
                break
            score = err + 0.05 * float(np.linalg.norm(sol[:4] - current[:4]))   # ưu tiên nghiệm gần tư thế hiện tại
            if best is None or score < best[0]:
                best = (score, sol, err)
        if len(best) == 3 and best[2] > 0.06:             # tinh chỉnh thêm nghiệm tốt nhất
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
        else:                                           # ngồi sát camera, không thấy hông: dùng đường hai vai
            self._waist_from_shoulders(q, P)
        for limb in LIMBS:
            ids = limb[5]
            if "arm" in limb[0]:
                # ngồi sát camera, khuỷu tay hay ra ngoài khung hình: chỉ cần thấy vai + cổ tay,
                # vị trí khuỷu lấy theo ước lượng 3D của MediaPipe (vẫn đúng hình dáng tay)
                seen = pose.visible(ids[0], min_vis=0.5) and pose.visible(ids[2], min_vis=arm_vis)
            else:
                seen = pose.visible(*ids, min_vis=leg_vis)
            if seen:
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
        self.hist.append((self._t, q.copy(), set(self.tracked)))   # để "vẫy lại" đúng cách người vừa vẫy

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

    def play_steps(self, steps, label="custom"):
        """Chuỗi tư thế bất kỳ do pose_composer ghép từ câu nói: steps = [(thời lượng, hàm t -> spec)].
        Các bước nối tiếp nhau và chuyển mượt (0.45 s) sang bước sau, không quay về tư thế người dùng giữa chừng."""
        if not steps:
            return
        self.anim = {"name": label, "side": "right", "t0": self._t, "dur": sum(d for d, _ in steps),
                     "steps": steps, "prev": None, "prevs": {}, "full": True}

    def _arm_ids(self, side):
        limb = next(lb for lb in LIMBS if lb[0] == f"{side}_arm")
        names = limb[1] + [f"{side}_wrist_{w}_joint" for w in ("roll", "pitch", "yaw")]
        ids = [self.jq[n] for n in names]
        ids += [k for k in self._finger_targets(side, None)]
        return ids

    def play_echo(self, side, window=1.8, dur=3.0):
        """Vẫy tay lại ĐÚNG CÁCH người vừa vẫy: phát lại chuyển động tay (đã bắt chước) của ~1,8 giây
        gần nhất — cùng tay, cùng độ cao, cùng biên độ, cùng tốc độ, cùng dáng bàn tay — lặp qua lại vài lần.
        Không đủ dữ liệu (tay ra ngoài khung hình) thì dùng động tác vẫy có sẵn."""
        frames = [(t, q) for t, q, tr in self.hist if self._t - t <= window and f"{side}_arm" in tr]
        ids = self._arm_ids(side)
        if len(frames) >= 8:
            seq = np.array([q[ids] for _, q in frames])
            ts = np.array([t for t, _ in frames]) - frames[0][0]
            if np.ptp(seq[:, :4], axis=0).max() > 0.12 and ts[-1] > 0.5:   # tay thật sự chuyển động
                self.anim = {"name": "wave", "echo": True, "side": side, "t0": self._t, "dur": dur,
                             "ids": ids, "seq": seq, "ts": ts, "prev": None}
                return True
        self.anim = None
        self.play("wave", side)
        return False

    def _echo_target(self, a, t):
        """Lặp chuyển động đã ghi theo kiểu qua - lại (ping-pong) để không bị giật khi quay về đầu."""
        ts, seq = a["ts"], a["seq"]
        span = ts[-1]
        u = t % (2 * span)
        u = u if u <= span else 2 * span - u
        tgt = self.goal.copy()
        tgt[a["ids"]] = [np.interp(u, ts, seq[:, k]) for k in range(seq.shape[1])]
        return tgt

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
        if a.get("echo"):
            return self._echo_target(a, t), env
        if "steps" not in a:
            spec = ANIMS[a["name"]][1](t, 1 if a["side"] == "left" else -1)
            tgt, self._extra = self._spec_target(spec, a["side"], a)
            return tgt, env
        # chuỗi tư thế: tìm bước hiện tại, gần cuối bước thì hoà dần sang bước kế tiếp
        steps, t0 = a["steps"], 0.0
        for i, (d, fn) in enumerate(steps):
            if t < t0 + d or i == len(steps) - 1:
                break
            t0 += d
        tl = t - t0
        holder = a["prevs"].setdefault(i, {"prev": None})
        tgt, extra = self._spec_target(fn(tl), "right", holder)
        blend = 0.45
        if i + 1 < len(steps) and tl > d - blend:
            w = _smooth((tl - (d - blend)) / blend)
            nh = a["prevs"].setdefault(i + 1, {"prev": None})
            tgt2, extra2 = self._spec_target(steps[i + 1][1](0.0), "right", nh)
            tgt = tgt + w * (tgt2 - tgt)
            extra = {k: (1 - w) * np.asarray(extra.get(k, 0.0)) + w * np.asarray(extra2.get(k, 0.0))
                     for k in set(extra) | set(extra2)}
        self._extra = extra
        return tgt, env

    # điểm chạm trên cơ thể robot: (thân, toạ độ trong hệ của thân đó, hướng ngón tay, hướng lòng bàn tay)
    # s = +1 tay trái / -1 tay phải; toạ độ hệ robot: x ra trước, y sang trái, z lên trên
    TOUCH = {
        "head":      ("head", (0.0, 0.0, 0.2), (0.0, -1, 0.15), (0, 0, -1)),
        "back_head": ("head", (-0.12, 0.0, 0.13), (0.0, -1, 0.0), (1, 0, 0)),
        "forehead":  ("head", (0.11, 0.0, 0.17), (0.0, -1, 0.0), (-1, 0, 0)),
        "face":      ("head", (0.15, 0.0, 0.1), (0.0, -0.35, 1), (-1, 0, 0)),
        "eyes":      ("head", (0.15, 0.0, 0.11), (0.0, -1, 0.2), (-1, 0, 0)),
        "mouth":     ("head", (0.14, 0.0, 0.05), (0.0, -1, 0.1), (-1, 0, 0)),
        "chin":      ("head", (0.12, 0.0, 0.0), (0.0, -0.4, 1), (-1, 0, 0)),
        "cheek":     ("head", (0.07, 0.11, 0.07), (0.0, 0.0, 1), (0, -1, 0)),
        "ear":       ("head", (0.0, 0.135, 0.11), (0.0, 0.0, 1), (0, -1, 0)),
        "neck":      ("torso_link", (0.07, 0.0, 0.3), (0.0, -1, 0.0), (-1, 0, 0)),
        "chest":     ("torso_link", (0.13, 0.0, 0.2), (0.0, -1, 0.2), (-1, 0, 0)),
        "belly":     ("torso_link", (0.13, 0.0, 0.05), (0.0, -1, 0.0), (-1, 0, 0)),
        "hip":       ("pelvis", (0.0, 0.15, 0.04), (0.2, -0.3, -1), (0, -1, 0)),
        "waist":     ("torso_link", (0.0, 0.12, 0.02), (0.6, -0.3, -1), (0, -1, 0)),
        "back":      ("torso_link", (-0.13, 0.0, 0.1), (0.0, -1, 0.0), (1, 0, 0)),
        "bottom":    ("pelvis", (-0.13, 0.07, -0.06), (0.0, -0.3, -1), (1, 0, 0)),
        "shoulder":  ("other_shoulder", (0.05, 0.0, 0.05), (-0.2, 0.0, -1), (0, 0, -1)),
        "thigh":     ("knee", (0.06, 0.0, 0.2), (0.3, 0.0, -1), (-1, 0, 0)),
        "knee":      ("knee", (0.09, 0.0, 0.0), (0.3, 0.0, -1), (-1, 0, 0)),
        "foot":      ("ankle", (0.12, 0.0, 0.03), (1, 0.0, -0.3), (0, 0, -1)),
        "floor":     ("ankle", (0.25, 0.0, -0.02), (0.5, 0.0, -1), (0, 0, -1)),
    }

    def _touch_dirs(self, d, side, where, hint, mirror_y, extra_off=(0.0, 0.0, 0.0)):
        """Hướng cánh tay + cẳng tay để lòng bàn tay chạm điểm `where` (giải tay 2 đoạn bằng hình học)."""
        s = 1 if side == "left" else -1
        body, off, fing, palm = self.TOUCH[where]
        ms = s * mirror_y                                   # bên của điểm chạm (tai trái / tai phải...)
        other = "right" if side == "left" else "left"
        if body == "other_shoulder":
            bname = f"{other}_shoulder_roll_link"
        elif body == "knee":
            bname = f"{side}_knee_link"
        elif body == "ankle":
            bname = f"{side}_ankle_roll_link"
        else:
            bname = body
        bid = self.body(bname)
        R = d.xmat[bid].reshape(3, 3)
        o = np.array(off, float) * (1, ms, 1) + np.array(extra_off, float)
        P = d.xpos[bid] + R @ o
        fr = R @ (np.array(fing, float) * (1, ms if fing[1] else 1, 1))
        if body in ("head", "torso_link") and abs(fing[1]) > 0.5:
            fr = R @ (np.array(fing, float) * (1, s, 1))           # ngón tay hướng vào giữa người
        pr = R @ np.array(palm, float) * (1, 1, 1)
        if where in ("ear", "cheek", "hip", "waist"):
            pr = R @ (np.array(palm, float) * (1, ms, 1))
        fr = _unit(fr)
        W = P - 0.11 * fr                                   # cổ tay lùi lại ~ nửa bàn tay
        S = d.xpos[self.body(f"{side}_shoulder_roll_link")]
        l1, l2 = self.lengths[f"{side}_arm"]
        v = W - S
        dist = float(np.clip(np.linalg.norm(v), abs(l1 - l2) + 1e-3, l1 + l2 - 1e-3))
        n = _unit(v)
        a = (l1 * l1 - l2 * l2 + dist * dist) / (2 * dist)
        h = math.sqrt(max(l1 * l1 - a * a, 0.0))
        hv = np.array(hint, float) * (1, s, 1)
        hv = hv - hv.dot(n) * n
        hv = _unit(hv) if np.linalg.norm(hv) > 1e-6 else _unit(np.cross(n, (0, 0, 1)))
        E = S + a * n + h * hv
        return E - S, (S + n * dist) - E, (fr, pr)

    def _spec_target(self, spec, side0, holder):
        """spec (tay/khớp/thân) -> vector khớp đích; trả thêm các giá trị cho cả thân (xoay, nhấc, dời)."""
        tgt = self.goal.copy()
        prev = holder["prev"]
        for n, v in spec.get("joints", {}).items():         # khớp thân/chân/cổ trước -> vị trí vai đúng khi cúi
            self._set(tgt, n, v)
        arms = spec.get("arms", {})
        d = None
        for arm_side, arm in arms.items():
            side = side0 if arm_side == "main" else ("right" if side0 == "left" else "left") \
                if arm_side == "other" else arm_side
            limb = next(lb for lb in LIMBS if lb[0] == f"{side}_arm")
            i0, i1, i2 = limb[5]
            if arm[0] == "touch":
                _, where, hint, curls, mirror, eoff = arm
                if d is None:
                    d = self.dik
                    d.qpos[:] = tgt
                    mujoco.mj_kinematics(self.m, d)
                u, f, (fr, pr) = self._touch_dirs(d, side, where, hint, mirror, eoff)
                rot = _hand_frame(fr, pr, s=1 if side == "left" else -1)
            else:
                upper, fore, hand, curls = arm
                u, f = np.array(upper, float), np.array(fore, float)
                rot = _hand_frame(*hand, 1 if side == "left" else -1) if hand else None
            P = {i0: np.zeros(3), i1: u, i2: u + f}
            if prev is not None:                         # khởi đầu từ nghiệm khung trước -> nhanh, không giật
                for j in limb[1] + [f"{side}_wrist_{w}_joint" for w in ("roll", "pitch", "yaw")]:
                    tgt[self.jq[j]] = prev[self.jq[j]]
            self._limb_ik(tgt, limb, P, iters=6 if prev is not None else 10, rot_robot=rot, warm=prev is not None)
            for k, v in self._finger_targets(side, curls).items():
                tgt[k] = v
            d = None
        holder["prev"] = tgt.copy()
        for n, v in spec.get("joints", {}).items():
            self._set(tgt, n, v)
        extra = {"lift": spec.get("lift", 0.0), "root": np.array(spec.get("root", (0.0, 0.0, 0.0)), float),
                 "move": np.array(spec.get("move", (0.0, 0.0)), float), "ground": float(spec.get("ground", 0.0))}
        return tgt, extra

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
        self._extra, extra, env = {}, {}, 0.0
        if self.anim:
            tgt, env = self._anim_target()
            if tgt is not None:
                goal = self.goal + env * (tgt - self.goal)
                extra = self._extra
        q[7:] += a * (goal[7:] - q[7:])
        roll, pitch, yaw = env * np.asarray(extra.get("root", (0.0, 0.0, 0.0)), float)
        if roll or pitch or yaw:                        # nằm / quỳ rạp / xoay vòng: xoay cả thân robot
            q[3:7] = _quat_rpy(roll, pitch, yaw)
        else:
            q[3:7] = self.rest[3:7]
        q[0:2] = env * np.asarray(extra.get("move", (0.0, 0.0)), float)
        lift = env * float(extra.get("lift", 0.0))
        ground_all = env * float(extra.get("ground", 0.0)) > 0.5 or abs(roll) + abs(pitch) > 0.05
        if self.talking and not self.anim:              # đang nói: đầu gật gù nhẹ như khi trò chuyện
            q[self.jq["neck_pitch"]] += 0.06 * math.sin(self._t * 7.0) * min(1.0, dt * 12)
            q[self.jq["neck_roll"]] += 0.03 * math.sin(self._t * 3.1) * min(1.0, dt * 12)
        if self.status == "idle" and not self.anim:     # "thở" nhẹ khi đứng chờ
            q[self.jq["waist_pitch_joint"]] = 0.03 * math.sin(self._t * 1.5)
        self._face_anim()
        mujoco.mj_kinematics(self.m, self.d)
        # giữ bàn chân chạm đất (khi ngồi xổm thì hạ người xuống)
        low = min(self.d.xpos[f][2] for f in self.feet) - self.foot_z
        if ground_all:                                  # nằm, quỳ, ngồi bệt: điểm thấp nhất của cả thân chạm sàn
            low = min([low] + [self.d.xpos[self.body(b)][2] - r for b, r in GROUND_PTS])
        q[2] += -low + lift
        mujoco.mj_kinematics(self.m, self.d)
        self._auto_camera(dt)

    def _face_anim(self):
        """Mắt chớp mỗi 3-6 giây, miệng mấp máy khi Bin nói. Chỉ đổi khuôn mặt, không cử động tay chân."""
        t = self._t
        if t > self._next_blink + 0.16:
            self._next_blink = t + 3.0 + 3.0 * ((t * 7.31) % 1.0)
        dtb = t - self._next_blink
        open_ = 1.0 if dtb < 0 else max(0.08, abs(dtb - 0.08) / 0.08)
        for n in ("eye_l", "eye_r"):
            g, base = self._face[n]
            self.m.geom_size[g, 2] = base[2] * open_
        for n in ("eyehi_l", "eyehi_r"):
            g, base = self._face[n]
            self.m.geom_size[g, 0] = base[0] * (1.0 if open_ > 0.6 else 0.0001)
        g, base = self._face["mouth"]
        self.m.geom_size[g, 2] = base[2] * ((1.0 + 2.2 * abs(math.sin(t * 11.0))) if self.speaking else 1.0)

    def _auto_camera(self, dt):
        legs = "left_leg" in self.tracked or "right_leg" in self.tracked
        full = legs or self.status == "idle" or bool(self.anim and self.anim.get("full"))
        dist, z = (2.9, 0.82) if full else (1.9, 1.02)
        k = min(1.0, dt * 2.0)
        self.cam.distance += k * (dist - self.cam.distance)
        self.cam.lookat[2] += k * (z - self.cam.lookat[2])

    def render(self):
        mujoco.mj_camlight(self.m, self.d)             # cập nhật vị trí đèn (mj_kinematics không làm)
        self.renderer.update_scene(self.d, self.cam)
        self.renderer.scene.flags[mujoco.mjtRndFlag.mjRND_FOG] = 1      # sương pastel ở phía xa
        return self.renderer.render()

    def close(self):
        self.renderer.close()
