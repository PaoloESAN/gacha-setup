"""Pure-Python canonical bone-name mapping tables (zero ``bpy`` imports).

Centralizes Bip001 and UE5 Mannequin -> Rigify mappings so individual game
rig scripts no longer copy-paste 100+ line dictionaries.
"""

from __future__ import annotations

from typing import Dict, Iterable, Mapping, Optional, Tuple

SP_UE5_TO_BIP001_MAP: Mapping[str, str] = {
    "pelvis": "Bip001-Pelvis",
    "spine_01": "Bip001-Spine",
    "spine_02": "Bip001-Spine1",
    "spine_03": "Bip001-Spine2",
    "neck_01": "Bip001-Neck",
    "head": "Bip001-Head",
    # Legs
    "thigh_l": "Bip001-L-Thigh",
    "calf_l": "Bip001-L-Calf",
    "foot_l": "Bip001-L-Foot",
    "ball_l": "Bip001-L-Toe0",
    "thigh_r": "Bip001-R-Thigh",
    "calf_r": "Bip001-R-Calf",
    "foot_r": "Bip001-R-Foot",
    "ball_r": "Bip001-R-Toe0",
    # Arms
    "clavicle_l": "Bip001-L-Clavicle",
    "upperarm_l": "Bip001-L-UpperArm",
    "lowerarm_l": "Bip001-L-Forearm",
    "hand_l": "Bip001-L-Hand",
    "clavicle_r": "Bip001-R-Clavicle",
    "upperarm_r": "Bip001-R-UpperArm",
    "lowerarm_r": "Bip001-R-Forearm",
    "hand_r": "Bip001-R-Hand",
    # Fingers Left
    "thumb_01_l": "Bip001 L Finger0",
    "thumb_02_l": "Bip001 L Finger01",
    "thumb_03_l": "Bip001 L Finger02",
    "index_01_l": "Bip001 L Finger1",
    "index_02_l": "Bip001 L Finger11",
    "index_03_l": "Bip001 L Finger12",
    "middle_01_l": "Bip001 L Finger2",
    "middle_02_l": "Bip001 L Finger21",
    "middle_03_l": "Bip001 L Finger22",
    "ring_01_l": "Bip001 L Finger3",
    "ring_02_l": "Bip001 L Finger31",
    "ring_03_l": "Bip001 L Finger32",
    "pinky_01_l": "Bip001 L Finger4",
    "pinky_02_l": "Bip001 L Finger41",
    "pinky_03_l": "Bip001 L Finger42",
    # Fingers Right
    "thumb_01_r": "Bip001 R Finger0",
    "thumb_02_r": "Bip001 R Finger01",
    "thumb_03_r": "Bip001 R Finger02",
    "index_01_r": "Bip001 R Finger1",
    "index_02_r": "Bip001 R Finger11",
    "index_03_r": "Bip001 R Finger12",
    "middle_01_r": "Bip001 R Finger2",
    "middle_02_r": "Bip001 R Finger21",
    "middle_03_r": "Bip001 R Finger22",
    "ring_01_r": "Bip001 R Finger3",
    "ring_02_r": "Bip001 R Finger31",
    "ring_03_r": "Bip001 R Finger32",
    "pinky_01_r": "Bip001 R Finger4",
    "pinky_02_r": "Bip001 R Finger41",
    "pinky_03_r": "Bip001 R Finger42",
    # Eyes & Chest
    "eyeBall_l": "eye_L",
    "eyeBall_r": "eye_R",
    "chest_1_l": "Bn_l_breast_001",
    "chest_1_r": "Bn_r_breast_001",
}

BIP001_CORE_SUFFIX_MAP: Mapping[str, str] = {
    "Pelvis": "spine",
    "Spine": "spine.001",
    "Spine1": "spine.002",
    "Spine2": "spine.003",
    "Neck": "spine.004",
    "Head": "spine.006",
    "Clavicle": "shoulder",
    "UpperArm": "upper_arm",
    "Forearm": "forearm",
    "Hand": "hand",
    "Thigh": "thigh",
    "Calf": "shin",
    "Foot": "foot",
    "Toe0": "toe",
    "Finger0": "thumb.01",
    "Finger01": "thumb.02",
    "Finger02": "thumb.03",
    "Finger1": "f_index.01",
    "Finger11": "f_index.02",
    "Finger12": "f_index.03",
    "Finger2": "f_middle.01",
    "Finger21": "f_middle.02",
    "Finger22": "f_middle.03",
    "Finger3": "f_ring.01",
    "Finger31": "f_ring.02",
    "Finger32": "f_ring.03",
    "Finger4": "f_pinky.01",
    "Finger41": "f_pinky.02",
    "Finger42": "f_pinky.03",
}

_SIDED_SUFFIXES: Tuple[str, ...] = (
    "Clavicle", "UpperArm", "Forearm", "Hand",
    "Thigh", "Calf", "Foot", "Toe0",
    "Finger0", "Finger01", "Finger02",
    "Finger1", "Finger11", "Finger12",
    "Finger2", "Finger21", "Finger22",
    "Finger3", "Finger31", "Finger32",
    "Finger4", "Finger41", "Finger42",
)

_CENTER_SUFFIXES: Tuple[str, ...] = (
    "Pelvis", "Spine", "Spine1", "Spine2", "Neck", "Head",
)

_BIP_DELIMS: Tuple[Tuple[str, str], ...] = (
    ("_", "_"),
    (" ", " "),
    ("-", "-"),
    ("", ""),
    (" ", ""),
)


def _detect_alternate_thumb_digit(bone_names_low: set[str]) -> Optional[str]:
    has_finger0 = any(
        f"bip001{d1}{s}{d2}finger0" in bone_names_low
        for s in ("l", "r")
        for d1, d2 in _BIP_DELIMS
    )
    if has_finger0:
        return None
    if any("finger5" in n for n in bone_names_low):
        return "5"
    if any("finger6" in n for n in bone_names_low):
        return "6"
    return None


def resolve_bip001_map(
    bone_names: Optional[Iterable[str]] = None,
    *,
    prefix: str = "",
    include_toes: bool = True,
    dynamic_thumb: bool = True,
) -> Dict[str, str]:
    """Build a Bip001 -> Rigify mapping across standard delimiter variants.

    When ``bone_names`` is provided, only entries present in ``bone_names`` are
    returned, and when ``dynamic_thumb`` is True, missing ``Finger0`` thumbs
    automatically fall back to ``Finger5`` (HI3 Sparkle) or ``Finger6`` (HI3
    Bronya HoTr).
    """
    present = set(bone_names) if bone_names is not None else None
    present_low = {n.lower() for n in present} if present is not None else set()

    alt_thumb = _detect_alternate_thumb_digit(present_low) if (dynamic_thumb and present is not None) else None

    full_map: Dict[str, str] = {}

    for suffix in _CENTER_SUFFIXES:
        target = f"{prefix}{BIP001_CORE_SUFFIX_MAP[suffix]}"
        for d1, _ in _BIP_DELIMS:
            src = f"Bip001{d1}{suffix}"
            if src not in full_map:
                full_map[src] = target

    for suffix in _SIDED_SUFFIXES:
        if suffix == "Toe0" and not include_toes:
            continue
        base_target = BIP001_CORE_SUFFIX_MAP[suffix]
        for side in ("L", "R"):
            target = f"{prefix}{base_target}.{side}"
            for d1, d2 in _BIP_DELIMS:
                src = f"Bip001{d1}{side}{d2}{suffix}"
                if src not in full_map:
                    full_map[src] = target

    if alt_thumb is not None:
        for side in ("L", "R"):
            for d1, d2 in _BIP_DELIMS:
                full_map[f"Bip001{d1}{side}{d2}Finger{alt_thumb}"] = f"{prefix}thumb.01.{side}"
                full_map[f"Bip001{d1}{side}{d2}Finger{alt_thumb}1"] = f"{prefix}thumb.02.{side}"
                full_map[f"Bip001{d1}{side}{d2}Finger{alt_thumb}2"] = f"{prefix}thumb.03.{side}"

    if present is None:
        return full_map
    return {src: dst for src, dst in full_map.items() if src in present}
