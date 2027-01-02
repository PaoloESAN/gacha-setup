"""Pure-Python declarative specifications for built-in and custom face-rig engines.

Developers can inspect every engine's expected shape keys, categories, and aliases
via ``setup_wizard.api.face_rig.list_engines()`` / ``get_spec(engine_id)`` and check
whether a mesh matches before building a rig.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple


@dataclass(frozen=True)
class FaceRigShapeKeySpec:
    """Specification for a single canonical shape key consumed by a face-rig engine."""

    canonical_name: str
    category: str  # "eyes" | "eyelids" | "brows" | "mouth" | "viseme" | "gaze" | "expression" | "vfx"
    required: bool = False
    aliases: Tuple[str, ...] = ()
    description: str = ""


@dataclass(frozen=True)
class FaceRigEngineSpec:
    """Immutable descriptor of a face-rig engine (built-in or extension-registered)."""

    id: str
    display_name: str
    description: str = ""
    games: Tuple[str, ...] = ()
    supports_arbitrary_shapekeys: bool = False
    shapekeys: Tuple[FaceRigShapeKeySpec, ...] = ()
    builder: Optional[Callable[..., bool]] = None
    builtin: bool = False


_SK = FaceRigShapeKeySpec

BUILTIN_FACE_RIG_SPECS: Tuple[FaceRigEngineSpec, ...] = (
    FaceRigEngineSpec(
        id="wuwa_on_model",
        display_name="WuWa On-Model Face Rig",
        description="On-face controls (eyebrows, fans, mouth, gaze & pupil scale) shared by WuWa, HI3, and PGR.",
        games=("WUTHERING_WAVES", "HONKAI_IMPACT_3RD", "PUNISHING_GRAY_RAVEN"),
        supports_arbitrary_shapekeys=False,
        shapekeys=(
            _SK("E_Close", "eyelids", required=True, aliases=("E_Close.L", "E_Close.R", "Eye_Wink01_L", "Eye_Wink01_R"), description="Eye blink / close."),
            _SK("B_Anger", "brows", required=False, aliases=("B_Anger.L", "B_Anger.R")),
            _SK("B_Happy", "brows", required=False, aliases=("B_Happy.L", "B_Happy.R")),
            _SK("B_Cheerful", "brows", required=False, aliases=("B_Cheerful.L", "B_Cheerful.R")),
            _SK("B_Sad", "brows", required=False, aliases=("B_Sad.L", "B_Sad.R")),
            _SK("B_Flat", "brows", required=False, aliases=("B_Flat.L", "B_Flat.R")),
            _SK("B_Inside_Add", "brows", required=False, aliases=("B_Inside_Add.L", "B_Inside_Add.R")),
            _SK("Aa", "viseme", required=True, aliases=("Mouth_A01", "M_A"), description="Primary open-mouth 'A' viseme."),
            _SK("M_OpenSmall", "mouth", required=False),
            _SK("M_Laugh", "mouth", required=False),
            _SK("M_Scared", "mouth", required=False),
            _SK("M_ScaredTooth", "mouth", required=False),
            _SK("M_Anger", "mouth", required=False),
            _SK("M_Trapezoid", "mouth", required=False),
            _SK("M_Nutcracker", "mouth", required=False),
            _SK("M_O", "viseme", required=False),
            _SK("M_A", "viseme", required=False),
            _SK("Insipid", "eyes", required=False, aliases=("Insipid.L", "Insipid.R")),
            _SK("Focus", "eyes", required=False, aliases=("Focus.L", "Focus.R")),
            _SK("Sad", "eyes", required=False, aliases=("Sad.L", "Sad.R")),
            _SK("Anger", "eyes", required=False, aliases=("Anger.L", "Anger.R")),
            _SK("Smile", "eyes", required=False, aliases=("Smile.L", "Smile.R")),
            _SK("Pupil_Up", "gaze", required=False, aliases=("Eye_Lookat_Top", "Eye_Lookat_Top_100")),
            _SK("Pupil_Down", "gaze", required=False, aliases=("Eye_Lookat_Bottom", "Eye_Lookat_Bottom_100")),
            _SK("Pupil_Left", "gaze", required=False, aliases=("Eye_Lookat_Left", "Eye_Lookat_Left_100")),
            _SK("Pupil_Right", "gaze", required=False, aliases=("Eye_Lookat_Right", "Eye_Lookat_Right_100")),
            _SK("Pupil_Scale", "gaze", required=False, aliases=("Pupil_Scale.L", "Pupil_Scale.R")),
        ),
        builtin=True,
    ),
    FaceRigEngineSpec(
        id="isaac_3d",
        display_name="Isaac 3D Face Rig",
        description="3D facial control rig based on isaacfacerig.blend (shared by HSR, AKE, and HNA).",
        games=("HONKAI_STAR_RAIL", "ARKNIGHTS_ENDFIELD", "HONKAI_NEXUS_ANIMA"),
        supports_arbitrary_shapekeys=False,
        shapekeys=(
            _SK("Eye_Blink", "eyelids", required=True, aliases=("Eye_Blink_L", "Eye_Blink_R", "Eye_Wink_L", "Eye_Wink_R", "Blink")),
            _SK("Eye_Smile", "eyelids", required=False, aliases=("Eye_Smile_L", "Eye_Smile_R")),
            _SK("Eye_Wide", "eyelids", required=False, aliases=("Eye_Wide_L", "Eye_Wide_R")),
            _SK("Eye_Look_Up", "gaze", required=False, aliases=("Eye_LookUp", "Pupil_Up")),
            _SK("Eye_Look_Down", "gaze", required=False, aliases=("Eye_LookDown", "Pupil_Down")),
            _SK("Eye_Look_Left", "gaze", required=False, aliases=("Eye_LookLeft", "Pupil_Left")),
            _SK("Eye_Look_Right", "gaze", required=False, aliases=("Eye_LookRight", "Pupil_Right")),
            _SK("Brow_Up", "brows", required=False, aliases=("Brow_Up_L", "Brow_Up_R")),
            _SK("Brow_Down", "brows", required=False, aliases=("Brow_Down_L", "Brow_Down_R")),
            _SK("Brow_Angry", "brows", required=False, aliases=("Brow_Angry_L", "Brow_Angry_R")),
            _SK("Brow_Sad", "brows", required=False, aliases=("Brow_Sad_L", "Brow_Sad_R")),
            _SK("Mouth_A", "viseme", required=True, aliases=("Mouth_A01", "Aa", "A")),
            _SK("Mouth_I", "viseme", required=False, aliases=("Mouth_I01", "I")),
            _SK("Mouth_U", "viseme", required=False, aliases=("Mouth_U01", "U")),
            _SK("Mouth_E", "viseme", required=False, aliases=("Mouth_E01", "E")),
            _SK("Mouth_O", "viseme", required=False, aliases=("Mouth_O01", "O")),
            _SK("Mouth_Smile", "mouth", required=False, aliases=("Smile", "Mouth_Happy")),
            _SK("Mouth_Frown", "mouth", required=False, aliases=("Frown", "Mouth_Sad")),
            _SK("Mouth_Angry", "mouth", required=False),
            _SK("Emote_Star", "expression", required=False, aliases=("Eye_Star",)),
            _SK("Emote_Heart", "expression", required=False, aliases=("Eye_Heart",)),
            _SK("Blush", "expression", required=False),
        ),
        builtin=True,
    ),
    FaceRigEngineSpec(
        id="shape_keys_panel",
        display_name="3D Shape Keys Panel",
        description=(
            "Procedural framed 3D slider & joystick panel beside the head. "
            "Supports any arbitrary shape-key list grouped into Brows, Eyes, Eyelids, "
            "Mouth, Visemes, Expressions, Emotions, Phonemes, 2D VFX, and Extras."
        ),
        games=("HONKAI_STAR_RAIL", "NEVERNESS_TO_EVERNESS", "ARKNIGHTS_ENDFIELD", "SILVER_PALACE"),
        supports_arbitrary_shapekeys=True,
        shapekeys=(
            _SK("Brows", "brows", required=False, description="Auto-grouped eyebrow shape keys."),
            _SK("Eyes", "eyes", required=False, description="Auto-grouped eye shape keys."),
            _SK("Eyelids", "eyelids", required=False, description="Auto-grouped blink/lid shape keys."),
            _SK("Mouth", "mouth", required=False, description="Auto-grouped mouth expression keys."),
            _SK("Visemes", "viseme", required=False, description="Auto-grouped lip-sync / phoneme keys."),
            _SK("Expressions", "expression", required=False, description="Auto-grouped emotion/expression keys."),
            _SK("2D VFX", "vfx", required=False, description="Auto-grouped blush, tears, and 2D facial VFX keys."),
        ),
        builtin=True,
    ),
    FaceRigEngineSpec(
        id="zzz_facerig",
        display_name="ZZZ Face Rig",
        description="Dedicated 3D face rig built from ZZZ_Facerig.blend for Zenless Zone Zero characters.",
        games=("ZENLESS_ZONE_ZERO",),
        supports_arbitrary_shapekeys=False,
        shapekeys=(
            _SK("Eye_Blink", "eyelids", required=True, aliases=("Eye_Blink_L", "Eye_Blink_R", "Blink")),
            _SK("Eye_Smile", "eyelids", required=False, aliases=("Eye_Smile_L", "Eye_Smile_R")),
            _SK("Eye_Look_Up", "gaze", required=False, aliases=("Pupil_Up",)),
            _SK("Eye_Look_Down", "gaze", required=False, aliases=("Pupil_Down",)),
            _SK("Eye_Look_Left", "gaze", required=False, aliases=("Pupil_Left",)),
            _SK("Eye_Look_Right", "gaze", required=False, aliases=("Pupil_Right",)),
            _SK("Brow_Angry", "brows", required=False, aliases=("Brow_Angry_L", "Brow_Angry_R")),
            _SK("Brow_Sad", "brows", required=False, aliases=("Brow_Sad_L", "Brow_Sad_R")),
            _SK("Brow_Happy", "brows", required=False, aliases=("Brow_Happy_L", "Brow_Happy_R")),
            _SK("Mouth_A", "viseme", required=True, aliases=("Aa", "A")),
            _SK("Mouth_I", "viseme", required=False, aliases=("I",)),
            _SK("Mouth_U", "viseme", required=False, aliases=("U",)),
            _SK("Mouth_E", "viseme", required=False, aliases=("E",)),
            _SK("Mouth_O", "viseme", required=False, aliases=("O",)),
            _SK("Mouth_Smile", "mouth", required=False),
            _SK("Mouth_Frown", "mouth", required=False),
        ),
        builtin=True,
    ),
    FaceRigEngineSpec(
        id="genshin_face_plate",
        display_name="Genshin Face Plate 2D",
        description="2D Face Plate rig + eye pivots + UV/shader expressions for Genshin Impact & Milastra.",
        games=("GENSHIN_IMPACT", "MILASTRA_WONDERLAND"),
        supports_arbitrary_shapekeys=False,
        shapekeys=(
            _SK("Blink", "eyelids", required=False, aliases=("Eye_Blink", "E_Close")),
            _SK("Mouth_A", "viseme", required=False, aliases=("Aa", "A")),
            _SK("Mouth_I", "viseme", required=False, aliases=("I",)),
            _SK("Mouth_U", "viseme", required=False, aliases=("U",)),
            _SK("Mouth_E", "viseme", required=False, aliases=("E",)),
            _SK("Mouth_O", "viseme", required=False, aliases=("O",)),
            _SK("Blush", "expression", required=False, description="Driven via Face shader / expression map."),
        ),
        builtin=True,
    ),
)


def check_shapekey_compatibility(
    available_keys: Iterable[str],
    spec: FaceRigEngineSpec,
    *,
    shapekey_map: Optional[Mapping[str, str]] = None,
) -> Dict[str, Any]:
    """Compare ``available_keys`` against a ``FaceRigEngineSpec`` (pure Python).

    ``shapekey_map`` maps canonical key names (e.g. ``"E_Close"``) to actual
    mesh shape-key names (e.g. ``"Blink_L"``).
    """
    keys_list = [str(k) for k in available_keys if k and str(k) != "Basis"]
    key_set = set(keys_list)
    key_low = {k.lower(): k for k in keys_list}
    sk_map = dict(shapekey_map or {})

    matched: List[str] = []
    missing_required: List[str] = []
    missing_optional: List[str] = []
    resolved_map: Dict[str, str] = {}

    if spec.supports_arbitrary_shapekeys:
        matched = list(keys_list)
        coverage = 100.0 if keys_list else 0.0
        return {
            "engine_id": spec.id,
            "matched": matched,
            "missing_required": [],
            "missing_optional": [],
            "coverage_pct": coverage,
            "supports_arbitrary_shapekeys": True,
            "resolved_map": {k: sk_map.get(k, k) for k in keys_list},
        }

    for entry in spec.shapekeys:
        canon = entry.canonical_name
        candidates: List[str] = []
        if canon in sk_map:
            candidates.append(sk_map[canon])
        candidates.append(canon)
        candidates.extend(entry.aliases)

        hit: Optional[str] = None
        for cand in candidates:
            if cand in key_set:
                hit = cand
                break
            low_hit = key_low.get(cand.lower())
            if low_hit is not None:
                hit = low_hit
                break

        if hit is not None:
            matched.append(canon)
            resolved_map[canon] = hit
        elif entry.required:
            missing_required.append(canon)
        else:
            missing_optional.append(canon)

    total = len(spec.shapekeys)
    coverage = round((len(matched) / total) * 100.0, 1) if total > 0 else 100.0
    return {
        "engine_id": spec.id,
        "matched": matched,
        "missing_required": missing_required,
        "missing_optional": missing_optional,
        "coverage_pct": coverage,
        "supports_arbitrary_shapekeys": False,
        "resolved_map": resolved_map,
    }
