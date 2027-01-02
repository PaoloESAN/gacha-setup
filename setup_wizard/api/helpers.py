"""Ergonomic, lazy-loaded public helper namespaces for Gacha Setup extensions.

This module is strictly pure-Python at import time (no top-level ``bpy`` import)
so unit tests and headless tooling can import ``setup_wizard.api`` outside Blender.
All Blender-dependent operations import their runtime modules lazily when invoked.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from setup_wizard.api.registries import RegistryHub, get_registry_hub
from setup_wizard.api.types import (
    GameDefinition,
    GameSettingsSchema,
    MaterialRule,
    RigConfig,
    RigProfileSpec,
    SettingsSectionSpec,
    ShaderDefaultOverride,
    ShaderDefinition,
    TextureResolverSpec,
    UtilityActionSpec,
    WidgetPackSpec,
)


# ---------------------------------------------------------------------------
# Pure-Python VPD (Vocaloid Pose Data) parser
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class VPDBonePose:
    """Single bone pose entry parsed from an MMD ``.vpd`` file."""

    name: str
    translation: Tuple[float, float, float]
    quaternion_xyzw: Tuple[float, float, float, float]


@dataclass(frozen=True)
class VPDPoseData:
    """Parsed contents of an MMD ``.vpd`` pose file."""

    source_model: str = ""
    bones: Dict[str, VPDBonePose] = field(default_factory=dict)
    morphs: Dict[str, float] = field(default_factory=dict)

    @property
    def has_ik_bones(self) -> bool:
        return any("ＩＫ" in name or "IK" in name for name in self.bones)


_VPD_BONE_RE = re.compile(
    r"Bone\d+\s*\{\s*([^\r\n}]+?)\s*[\r\n]+"
    r"\s*([-+0-9.eE]+)\s*,\s*([-+0-9.eE]+)\s*,\s*([-+0-9.eE]+)\s*;[^\r\n]*[\r\n]+"
    r"\s*([-+0-9.eE]+)\s*,\s*([-+0-9.eE]+)\s*,\s*([-+0-9.eE]+)\s*,\s*([-+0-9.eE]+)\s*;[^}]*\}",
    re.MULTILINE,
)
_VPD_MORPH_RE = re.compile(
    r"Morph\d+\s*\{\s*([^\r\n}]+?)\s*[\r\n]+\s*([-+0-9.eE]+)\s*;[^}]*\}",
    re.MULTILINE,
)
_VPD_MODEL_RE = re.compile(r"^\s*([^;\r\n]+\.osm)\s*;", re.MULTILINE | re.IGNORECASE)


def parse_vpd_text(text: str) -> VPDPoseData:
    """Parse Vocaloid Pose Data (``.vpd``) text into bone translations/quaternions and morphs."""
    source_model = ""
    m_model = _VPD_MODEL_RE.search(text)
    if m_model:
        source_model = m_model.group(1).strip()

    bones: Dict[str, VPDBonePose] = {}
    for m in _VPD_BONE_RE.finditer(text):
        bname = m.group(1).strip()
        tx, ty, tz = float(m.group(2)), float(m.group(3)), float(m.group(4))
        qx, qy, qz, qw = float(m.group(5)), float(m.group(6)), float(m.group(7)), float(m.group(8))
        bones[bname] = VPDBonePose(
            name=bname,
            translation=(tx, ty, tz),
            quaternion_xyzw=(qx, qy, qz, qw),
        )

    morphs: Dict[str, float] = {}
    for m in _VPD_MORPH_RE.finditer(text):
        mname = m.group(1).strip()
        morphs[mname] = float(m.group(2))

    return VPDPoseData(source_model=source_model, bones=bones, morphs=morphs)


def parse_vpd_file(filepath: str | Path) -> VPDPoseData:
    """Read and parse a ``.vpd`` file (auto-detecting Shift-JIS / CP932 / UTF-8)."""
    raw = Path(filepath).read_bytes()
    text: Optional[str] = None
    for encoding in ("utf-8-sig", "cp932", "shift_jis", "utf-8"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        text = raw.decode("cp932", errors="replace")
    return parse_vpd_text(text)


# ---------------------------------------------------------------------------
# Grouped public helper namespaces
# ---------------------------------------------------------------------------

class MotionAPI:
    """Public VMD/VPD motion, bone-mapping, FK/IK conversion, and morph helpers."""

    VPDBonePose = VPDBonePose
    VPDPoseData = VPDPoseData

    @staticmethod
    def parse_vpd_text(text: str) -> VPDPoseData:
        return parse_vpd_text(text)

    @staticmethod
    def parse_vpd_file(filepath: str | Path) -> VPDPoseData:
        return parse_vpd_file(filepath)

    @staticmethod
    def get_selected_armature(context: Any) -> Any:
        from setup_wizard.utilities.vmd_motion import selected_armature

        return selected_armature(context)

    @staticmethod
    def map_mmd_bones(rig: Any, bone_names: Iterable[str]) -> Dict[str, Any]:
        """Map Japanese MMD bone names to Rigify / FBX pose bones on ``rig``."""
        from setup_wizard.utilities.vmd_motion import bone_map

        motion_keys = bone_names if isinstance(bone_names, dict) else {str(n): True for n in bone_names}
        return bone_map(rig, motion_keys)

    @staticmethod
    def apply_vmd(
        context: Any,
        rig: Any,
        filepath: str,
        scale: float = 0.08,
        start: int = 1,
        facial: bool = True,
        face_only: bool = False,
        end_frame: int = 0,
        rig_mode: str = "FK",
    ) -> Tuple[int, int, int]:
        from setup_wizard.utilities.vmd_motion import apply_vmd

        return apply_vmd(
            context,
            rig,
            str(filepath),
            scale=scale,
            start=start,
            facial=facial,
            face_only=face_only,
            end_frame=end_frame,
            rig_mode=rig_mode,
        )

    @staticmethod
    def convert_fk_to_ik(context: Any, rig: Any, start: int, end: int, mapping: Dict[str, Any]) -> None:
        from setup_wizard.utilities.vmd_motion import convert_fk_to_ik

        convert_fk_to_ik(context, rig, start, end, mapping)

    @staticmethod
    def update_fk_ik_collections(rig: Any, rig_mode: str) -> None:
        from setup_wizard.utilities.vmd_motion import update_fk_ik_collections

        update_fk_ik_collections(rig, rig_mode)

    @staticmethod
    def import_morphs(context: Any, rig: Any, motion: Any, start: int, action_name: str) -> Any:
        from setup_wizard.utilities.vmd_motion import import_morphs

        return import_morphs(context, rig, motion, start, action_name)


class RigAPI:
    """Public unified Rigify configuration, bone-shape, color, and limb-control helpers."""

    @staticmethod
    def resolve_config(context: Any = None) -> RigConfig:
        from setup_wizard.rigging.config import resolve_active_rig_config

        return resolve_active_rig_config(context)

    @staticmethod
    def apply_config(
        rig: Any,
        config: Optional[RigConfig] = None,
        *,
        game_id: str = "",
        hub: Optional[RegistryHub] = None,
    ) -> Dict[str, int]:
        from setup_wizard.rigging.config import apply_rig_config_to_armature, resolve_active_rig_config

        cfg = config if config is not None else resolve_active_rig_config()
        return apply_rig_config_to_armature(rig, cfg, game_id=game_id, hub=hub)

    @staticmethod
    def apply_collection_visibility(rig: Any, visible_collections: Sequence[str]) -> int:
        from setup_wizard.rigging.config import apply_collection_visibility

        return apply_collection_visibility(rig, visible_collections)

    @staticmethod
    def apply_widget_pack(
        rig: Any,
        pack_id: str = "default_genshin",
        *,
        widget_overrides: Optional[Dict[str, Dict[str, Any]]] = None,
        hub: Optional[RegistryHub] = None,
    ) -> int:
        from setup_wizard.rigging.widget_packs import apply_widget_pack_to_rig

        return apply_widget_pack_to_rig(rig, pack_id, widget_overrides=widget_overrides, hub=hub)

    @staticmethod
    def apply_rootshapes(rig: Any, blend_path: Optional[str] = None) -> int:
        from setup_wizard.rigging.widget_packs import apply_rootshapes_pack

        return apply_rootshapes_pack(rig, blend_path=blend_path)

    @staticmethod
    def finalize_extension_rig(
        context: Any,
        rig: Any,
        *,
        character_name: str = "",
        game_id: str = "",
        meshes: Optional[Sequence[Any]] = None,
        helper_objects: Optional[Sequence[Any]] = None,
        helper_collections: Optional[Sequence[Any]] = None,
        light_direction_game_type: Optional[str] = None,
        add_shapekey_panel: bool = True,
        apply_widget_pack: bool = True,
        stick_display: bool = True,
        widget_scale: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Apply Gacha Setup's unified post-rigging standards to any extension rig.

        Standardizes custom or base extension rigs so they look and behave like built-in games:
          1. Stamps game metadata (``gacha_setup_game_type``, ``gacha_game_type``, ``gacha_game``).
          2. Sets ``display_type = 'STICK'`` and ``show_in_front = True`` for clean bone display.
          3. Applies Gacha Setup's unified ``WidgetPack`` (``RootShape.blend``) + active ``RigConfig``.
          4. Normalizes secondary/unclassified bone collections (``Others``, ``DEF``/``MCH``/``ORG`` hidden).
          5. Wires the ``Light Direction`` bone directly into the armature when a light empty exists.
          6. Builds the generic 3D Shape Keys Face Panel (HSR/NTE/AKE/SP style) if any mesh has shape keys.
          7. Cleans up the Outliner: one visible ``<character_name>`` collection containing ``rig`` +
             character meshes, plus one excluded ``WGTS_<character_name>`` subcollection holding all
             widget meshes and helper/lighting objects.
        """
        import bpy

        if rig is None or getattr(rig, "type", "") != "ARMATURE":
            return {"ok": False, "reason": "invalid_armature"}

        char_name = (character_name or rig.name.removesuffix("Rig")).strip() or rig.name
        if game_id:
            rig["gacha_setup_game_type"] = game_id
            rig["gacha_game_type"] = game_id
            rig["gacha_game"] = game_id

        # 1. Clean stick display + in-front visibility
        if stick_display:
            try:
                rig.data.display_type = "STICK"
            except Exception:
                pass
        rig.show_in_front = True

        # Discover meshes bound to rig if not explicitly provided
        if meshes is None:
            char_meshes = [
                o
                for o in bpy.data.objects
                if o.type == "MESH"
                and (
                    o.parent == rig
                    or any(m.type == "ARMATURE" and m.object == rig for m in o.modifiers)
                )
            ]
        else:
            char_meshes = [o for o in meshes if o is not None and getattr(o, "type", "") == "MESH"]

        # 2. Apply unified RootShape.blend WidgetPack + active RigConfig
        widgets_applied = 0
        if apply_widget_pack:
            try:
                from setup_wizard.rigging.config import (
                    apply_rig_config_to_armature,
                    resolve_active_rig_config,
                )
                from setup_wizard.rigging.widget_packs import apply_widget_pack_to_rig

                cfg = resolve_active_rig_config(context)
                widgets_applied = int(apply_widget_pack_to_rig(rig, cfg.widget_pack_id) or 0)
                apply_rig_config_to_armature(rig, cfg, game_id=game_id)
            except Exception as exc:
                print(f"[GACHA API] finalize_extension_rig widget/config notice: {exc}")

        if widget_scale is not None and widget_scale > 0:
            s = float(widget_scale)
            root_pb = rig.pose.bones.get("root")
            if root_pb is not None:
                try:
                    cur = root_pb.custom_shape_scale_xyz
                    root_pb.custom_shape_scale_xyz = (cur[0] * s, cur[1] * s, cur[2] * s)
                except Exception:
                    pass

        # 3. Wire Light Direction bone directly onto the armature (so artist controls light in Pose Mode)
        light_dir_wired = False
        try:
            from setup_wizard.character_rig_setup.light_direction_bone import (
                setup_light_direction_bone,
            )

            ld_game = light_direction_game_type or game_id or "GENSHIN_IMPACT"
            light_dir_wired = bool(setup_light_direction_bone(context, ld_game, rig_obj=rig))
        except Exception as exc:
            print(f"[GACHA API] finalize_extension_rig Light Direction notice: {exc}")

        # 4. Generic 3D Shape Keys Face Panel (HSR / NTE / AKE / SP style) if any mesh has shape keys
        shapekey_controls = 0
        if add_shapekey_panel:
            face_mesh = next(
                (
                    m
                    for m in char_meshes
                    if m.data
                    and getattr(m.data, "shape_keys", None)
                    and len(m.data.shape_keys.key_blocks) > 1
                ),
                None,
            )
            if face_mesh is not None:
                try:
                    from setup_wizard.character_rig_setup.nte_face_rig import nte_face_rig_main

                    shapekey_controls = int(nte_face_rig_main(armature=rig, faceobj=face_mesh) or 0)
                except Exception as exc:
                    print(f"[GACHA API] finalize_extension_rig Shape Keys Panel notice: {exc}")

        # 5. Normalize bone collections: merge "Other" -> "Others", keep hidden deform/misc bones out of pose layers
        rig_data = rig.data
        others_col = rig_data.collections.get("Others")
        other_singular = rig_data.collections.get("Other")
        if others_col is None and other_singular is not None:
            other_singular.name = "Others"
            others_col = other_singular
        elif others_col is None:
            others_col = rig_data.collections.new("Others")
        elif other_singular is not None and other_singular != others_col:
            for b in list(other_singular.bones):
                others_col.assign(b)
                other_singular.unassign(b)
            try:
                rig_data.collections.remove(other_singular)
            except Exception:
                pass
        others_col.is_visible = False

        hidden_prefixes = ("DEF-", "MCH-", "ORG-", "Bip001", "PelvisTwist", "UpperArmTwist", "ForearmTwist")
        for bone in rig_data.bones:
            if not bone.collections:
                others_col.assign(bone)
            elif any(bone.name.startswith(p) for p in hidden_prefixes):
                # Ensure internal deform/mechanism bones stay out of visible pose layers
                for col in list(bone.collections):
                    if col.name not in ("DEF", "MCH", "ORG", "DEF (Original)", "Others"):
                        col.unassign(bone)
                if not bone.collections:
                    others_col.assign(bone)

        for cname in ("DEF", "MCH", "ORG", "DEF (Original)", "Others", "Props"):
            c = rig_data.collections.get(cname)
            if c is not None:
                c.is_visible = False
        for cname in ("Head", "Torso", "Root", "Arm.L (IK)", "Arm.R (IK)", "Leg.L (IK)", "Leg.R (IK)", "Fingers"):
            c = rig_data.collections.get(cname)
            if c is not None:
                c.is_visible = True

        # 6. Clean Outliner: single <char_name> collection with rig+meshes + excluded WGTS_<char_name>
        main_col = bpy.data.collections.get(char_name)
        if main_col is None:
            main_col = next(
                (c for c in rig.users_collection if not c.name.upper().startswith("WGTS")),
                None,
            )
        if main_col is None:
            main_col = bpy.data.collections.new(char_name)
        if main_col.name != char_name:
            main_col.name = char_name
        if main_col.name not in context.scene.collection.children:
            try:
                context.scene.collection.children.link(main_col)
            except Exception:
                pass

        wgts_name = f"WGTS_{char_name}"
        wgts_col = bpy.data.collections.get(wgts_name)
        if wgts_col is None:
            wgts_col = bpy.data.collections.new(wgts_name)
        if wgts_col.name not in main_col.children:
            try:
                if wgts_col.name in context.scene.collection.children:
                    context.scene.collection.children.unlink(wgts_col)
            except Exception:
                pass
            try:
                main_col.children.link(wgts_col)
            except Exception:
                pass

        def _move_obj_only(obj: Any, dst_col: Any) -> None:
            if obj is None:
                return
            for old_c in list(obj.users_collection):
                if old_c != dst_col:
                    try:
                        old_c.objects.unlink(obj)
                    except Exception:
                        pass
            if obj.name not in dst_col.objects:
                try:
                    dst_col.objects.link(obj)
                except Exception:
                    pass

        # Put rig and all character meshes directly in main_col (meshes parented to rig)
        _move_obj_only(rig, main_col)
        for m in char_meshes:
            _move_obj_only(m, main_col)

        # Gather all widget objects referenced by rig + any explicit helper objects/collections -> wgts_col
        to_wgts = set()
        for pb in rig.pose.bones:
            if pb.custom_shape is not None:
                to_wgts.add(pb.custom_shape)
        for h in (helper_objects or ()):
            if h is not None and h != rig and h not in char_meshes:
                to_wgts.add(h)

        # Collect stray WGTS_* / helper collections created by Rigify, widget packs, or shaders
        cols_to_drain = list(helper_collections or ())
        for child_c in list(main_col.children):
            if child_c != wgts_col:
                cols_to_drain.append(child_c)
        for c in list(bpy.data.collections):
            if c == main_col or c == wgts_col:
                continue
            if c.name.startswith("WGTS_") and (rig.name in c.name or char_name in c.name or "Metarig_" in c.name):
                cols_to_drain.append(c)

        for hc in cols_to_drain:
            if hc is None or hc == main_col or hc == wgts_col:
                continue
            for obj in list(hc.all_objects):
                if obj != rig and obj not in char_meshes:
                    to_wgts.add(obj)

        for obj in to_wgts:
            _move_obj_only(obj, wgts_col)
            obj.hide_viewport = True
            obj.hide_render = True

        # Remove now-empty drained helper/sub-collections so Outliner stays spotless
        for hc in cols_to_drain:
            if hc is None or hc == main_col or hc == wgts_col:
                continue
            try:
                if len(hc.all_objects) == 0:
                    bpy.data.collections.remove(hc)
            except Exception:
                pass

        # Hide and exclude WGTS_<char_name> in ViewLayer (matching all built-in games)
        wgts_col.hide_viewport = True
        wgts_col.hide_render = True
        try:
            from setup_wizard.rigging.post_rigify_passes import disable_collection

            disable_collection(wgts_col.name)
        except Exception:
            pass

        return {
            "ok": True,
            "character_collection": main_col.name,
            "wgts_collection": wgts_col.name,
            "widgets_applied": widgets_applied,
            "light_direction_wired": light_dir_wired,
            "shapekey_controls": shapekey_controls,
        }

    @staticmethod
    def apply_rootshapes_colors(rig: Any) -> int:
        from setup_wizard.rigging.widget_packs import apply_rootshapes_colors

        return apply_rootshapes_colors(rig)

    @staticmethod
    def resolve_bone_color(bone_name: str) -> Optional[Tuple[float, float, float]]:
        from setup_wizard.rigging.widget_packs import resolve_rootshapes_bone_color

        return resolve_rootshapes_bone_color(bone_name)

    @staticmethod
    def list_widget_roles() -> Dict[str, Any]:
        """Return standard ``SW_WGT_<role>`` prefix and bone role mapping for custom WidgetPacks."""
        from setup_wizard.rigging.widget_packs import ROLE_BONE_PATTERNS, STANDARD_WIDGET_PREFIX

        return {
            "prefix": STANDARD_WIDGET_PREFIX,
            "roles": {k: list(v) for k, v in ROLE_BONE_PATTERNS.items()},
        }

    @staticmethod
    def set_limb_mode(
        rig: Any,
        *,
        arms: Optional[str] = None,
        legs: Optional[str] = None,
        arm_poles: Optional[bool] = None,
        leg_poles: Optional[bool] = None,
        arm_stretch: Optional[bool] = None,
        leg_stretch: Optional[bool] = None,
    ) -> int:
        """Toggle IK/FK ('IK'/'FK'), pole vectors, and stretch uniformly on any Gacha Rigify rig."""
        pose_bones = getattr(getattr(rig, "pose", None), "bones", None)
        if pose_bones is None:
            return 0
        updated = 0
        for side in ("L", "R"):
            arm_pb = pose_bones.get(f"upper_arm_parent.{side}")
            if arm_pb is not None:
                if arms is not None and "IK_FK" in arm_pb:
                    arm_pb["IK_FK"] = 0.0 if str(arms).upper() == "IK" else 1.0
                    updated += 1
                if arm_poles is not None and "pole_vector" in arm_pb:
                    arm_pb["pole_vector"] = bool(arm_poles)
                    updated += 1
                if arm_stretch is not None and "IK_Stretch" in arm_pb:
                    arm_pb["IK_Stretch"] = 1.0 if arm_stretch else 0.0
                    updated += 1
            leg_pb = pose_bones.get(f"thigh_parent.{side}")
            if leg_pb is not None:
                if legs is not None and "IK_FK" in leg_pb:
                    leg_pb["IK_FK"] = 0.0 if str(legs).upper() == "IK" else 1.0
                    updated += 1
                if leg_poles is not None and "pole_vector" in leg_pb:
                    leg_pb["pole_vector"] = bool(leg_poles)
                    updated += 1
                if leg_stretch is not None and "IK_Stretch" in leg_pb:
                    leg_pb["IK_Stretch"] = 1.0 if leg_stretch else 0.0
                    updated += 1
        return updated

    @staticmethod
    def setup_pole_targets(
        rig: Any,
        use_arm_ik_poles: Optional[bool] = None,
        use_leg_ik_poles: Optional[bool] = None,
    ) -> None:
        from setup_wizard.character_rig_setup.pole_targets import setup_pole_targets

        setup_pole_targets(rig, use_arm_ik_poles=use_arm_ik_poles, use_leg_ik_poles=use_leg_ik_poles)

    @staticmethod
    def enable_finger_ik(metarig: Any) -> Any:
        from setup_wizard.character_rig_setup.finger_ik import enable_finger_ik_controls

        return enable_finger_ik_controls(metarig)

    @staticmethod
    def isolate_widgets(rig: Any, char_name: Optional[str] = None, char_coll: Any = None) -> Any:
        from setup_wizard.character_rig_setup.wgts_isolation import isolate_wgts_for_character

        return isolate_wgts_for_character(rig, char_name, char_coll)

    @staticmethod
    def batch_load_blend_objects(blend_path: str, object_names: Optional[Sequence[str]] = None) -> Dict[str, Any]:
        from setup_wizard.rigging.widget_packs import batch_load_blend_objects

        return batch_load_blend_objects(blend_path, object_names=object_names)

    @staticmethod
    def batch_load_rootshape_collections(blend_path: str, collection_names: Sequence[str]) -> Dict[str, Any]:
        from setup_wizard.rigging.perf_helpers import batch_load_rootshape_collections

        return batch_load_rootshape_collections(blend_path, collection_names)

    @staticmethod
    def build_shapekey_slider_bones_batch(
        armature: Any,
        specs: Sequence[Any],
        parent_bone_name: Optional[str] = None,
    ) -> List[str]:
        from setup_wizard.rigging.perf_helpers import build_shapekey_slider_bones_batch

        return build_shapekey_slider_bones_batch(armature, specs, parent_bone_name=parent_bone_name)

    @staticmethod
    def merge_vertex_groups_fast(mesh: Any, src_name: str, dst_name: str, *, remove_src: bool = True) -> int:
        from setup_wizard.rigging.perf_helpers import merge_vertex_groups_fast

        return merge_vertex_groups_fast(mesh, src_name, dst_name, remove_src=remove_src)

    @staticmethod
    def compute_finger_curl_sign(
        *,
        master_head: Tuple[float, float, float],
        master_tail: Tuple[float, float, float],
        master_x_axis: Tuple[float, float, float],
        child_head: Tuple[float, float, float],
        child_tail: Tuple[float, float, float],
        palm_normal: Tuple[float, float, float],
    ) -> float:
        from setup_wizard.rigging.perf_helpers import compute_finger_curl_sign_analytical

        return compute_finger_curl_sign_analytical(
            master_head=master_head,
            master_tail=master_tail,
            master_x_axis=master_x_axis,
            child_head=child_head,
            child_tail=child_tail,
            palm_normal=palm_normal,
        )

    @staticmethod
    def create_pipeline(profile: RigProfileSpec, config: RigConfig, **kwargs: Any) -> Any:
        from setup_wizard.rigging.humanoid_pipeline import HumanoidRigPipeline

        return HumanoidRigPipeline(profile, config, **kwargs)

    @staticmethod
    def run_base_rig(
        context: Any,
        *,
        base_game_type: str = "NEVERNESS_TO_EVERNESS",
        armature: Any = None,
        stamp_game_id: str = "",
        skip_face_rig: bool = False,
        skip_lighting_panel: bool = False,
        skip_physics: bool = False,
        config: Optional[RigConfig] = None,
        on_after_rig: Optional[Any] = None,
        hub: Optional[RegistryHub] = None,
    ) -> Any:
        """Run a built-in base rigger cleanly for an extension game without monkey-patching.

        Allows third-party addons (e.g. Strinova) to target a specific armature, skip the
        base game's face rig / lighting panel / physics, stamp their own ``gacha_game`` ID,
        apply a ``RigConfig``, and run custom post-rig logic via ``on_after_rig(rig, context)``.
        """
        import bpy
        from setup_wizard.character_rig_setup.rig_ui_utils import find_target_armature
        from setup_wizard.ui.character_settings_utils import stamp_rig_game

        try:
            import addon_utils

            _loaded_default, loaded_state = addon_utils.check("rigify")
            if not loaded_state:
                bpy.ops.preferences.addon_enable(module="rigify")
        except Exception:
            pass

        target_name = getattr(armature, "name", "") if armature is not None else ""
        if armature is not None and hasattr(context, "view_layer"):
            try:
                for o in context.view_layer.objects:
                    o.select_set(False)
                context.view_layer.objects.active = armature
                armature.select_set(True)
            except Exception:
                pass

        bpy.ops.hoyoverse.rig_character(
            game_type=str(base_game_type),
            target_armature=str(target_name),
            skip_face_rig=bool(skip_face_rig),
            skip_lighting_panel=bool(skip_lighting_panel),
            skip_physics=bool(skip_physics),
            stamp_game_type=str(stamp_game_id or ""),
        )
        final_rig = find_target_armature(context)
        if final_rig is not None:
            if stamp_game_id:
                stamp_rig_game(final_rig, stamp_game_id)
            if config is not None:
                RigAPI.apply_config(final_rig, config, game_id=stamp_game_id or base_game_type, hub=hub)
            if callable(on_after_rig):
                on_after_rig(final_rig, context)
            try:
                from setup_wizard.api.events import emit_event
                emit_event(
                    "rig_generated",
                    armature=final_rig,
                    game_id=stamp_game_id or base_game_type,
                    context=context,
                )
            except Exception:
                pass
        return final_rig

    # Canonical control names -> ordered fallback bone names across Rigify & game rigs
    UNIVERSAL_CONTROL_ALIASES: Dict[str, Tuple[str, ...]] = {
        "root": ("root", "Root", "root.002", "c_pos"),
        "torso": ("torso", "Torso", "c_root_master.x", "Bip001 Pelvis", "Hips"),
        "hips": ("hips", "torso", "Hips", "pelvis", "Bip001 Pelvis"),
        "chest": ("chest", "spine_fk.002", "spine_fk.003", "UpperChest", "Chest", "Bip001 Spine2"),
        "spine": ("spine_fk.001", "spine_fk", "Spine", "Bip001 Spine"),
        "neck": ("neck", "Neck", "Bip001 Neck"),
        "head": ("head", "Head", "Bip001 Head"),
        "eyes": ("eyes", "CTRL_Eyes", "Eyes", "eye_target", "c_eye_target.x"),
        "eye.L": ("eye.L", "eye_L", "Eye_L", "c_eye.l"),
        "eye.R": ("eye.R", "eye_R", "Eye_R", "c_eye.r"),
        "shoulder.L": ("shoulder.L", "clavicle.L", "Shoulder_L", "Bip001 L Clavicle"),
        "shoulder.R": ("shoulder.R", "clavicle.R", "Shoulder_R", "Bip001 R Clavicle"),
        "upper_arm.L": ("upper_arm_fk.L", "upper_arm.L", "UpperArm_L", "Bip001 L UpperArm"),
        "upper_arm.R": ("upper_arm_fk.R", "upper_arm.R", "UpperArm_R", "Bip001 R UpperArm"),
        "forearm.L": ("forearm_fk.L", "forearm.L", "LowerArm_L", "Bip001 L Forearm"),
        "forearm.R": ("forearm_fk.R", "forearm.R", "LowerArm_R", "Bip001 R Forearm"),
        "hand.L": ("hand_ik.L", "hand_fk.L", "hand.L", "Hand_L", "Bip001 L Hand"),
        "hand.R": ("hand_ik.R", "hand_fk.R", "hand.R", "Hand_R", "Bip001 R Hand"),
        "hand_ik.L": ("hand_ik.L", "hand_ik_L", "c_hand_ik.l"),
        "hand_ik.R": ("hand_ik.R", "hand_ik_R", "c_hand_ik.r"),
        "hand_fk.L": ("hand_fk.L", "hand_fk_L", "c_hand_fk.l"),
        "hand_fk.R": ("hand_fk.R", "hand_fk_R", "c_hand_fk.r"),
        "arm_pole.L": ("upper_arm_ik_target.L", "arm_pole.L", "c_arms_pole.l"),
        "arm_pole.R": ("upper_arm_ik_target.R", "arm_pole.R", "c_arms_pole.r"),
        "thigh.L": ("thigh_fk.L", "thigh.L", "Thigh_L", "Bip001 L Thigh"),
        "thigh.R": ("thigh_fk.R", "thigh.R", "Thigh_R", "Bip001 R Thigh"),
        "shin.L": ("shin_fk.L", "shin.L", "Shin_L", "Calf_L", "Bip001 L Calf"),
        "shin.R": ("shin_fk.R", "shin.R", "Shin_R", "Calf_R", "Bip001 R Calf"),
        "foot.L": ("foot_ik.L", "foot_fk.L", "foot.L", "Foot_L", "Bip001 L Foot"),
        "foot.R": ("foot_ik.R", "foot_fk.R", "foot.R", "Foot_R", "Bip001 R Foot"),
        "foot_ik.L": ("foot_ik.L", "foot_ik_L", "c_foot_ik.l"),
        "foot_ik.R": ("foot_ik.R", "foot_ik_R", "c_foot_ik.r"),
        "foot_fk.L": ("foot_fk.L", "foot_fk_L", "c_foot_fk.l"),
        "foot_fk.R": ("foot_fk.R", "foot_fk_R", "c_foot_fk.r"),
        "toe.L": ("toe_fk.L", "toe_ik.L", "toe.L", "Toe_L", "Bip001 L Toe0"),
        "toe.R": ("toe_fk.R", "toe_ik.R", "toe.R", "Toe_R", "Bip001 R Toe0"),
        "leg_pole.L": ("thigh_ik_target.L", "leg_pole.L", "c_leg_pole.l"),
        "leg_pole.R": ("thigh_ik_target.R", "leg_pole.R", "c_leg_pole.r"),
    }

    UNIVERSAL_CONTROL_GROUPS: Dict[str, Tuple[str, ...]] = {
        "torso": ("root", "torso", "hips", "spine", "chest", "neck", "head"),
        "arms": (
            "shoulder.L", "shoulder.R",
            "upper_arm.L", "upper_arm.R",
            "forearm.L", "forearm.R",
            "hand.L", "hand.R",
            "arm_pole.L", "arm_pole.R",
        ),
        "legs": (
            "thigh.L", "thigh.R",
            "shin.L", "shin.R",
            "foot.L", "foot.R",
            "toe.L", "toe.R",
            "leg_pole.L", "leg_pole.R",
        ),
        "ik": (
            "hand_ik.L", "hand_ik.R", "arm_pole.L", "arm_pole.R",
            "foot_ik.L", "foot_ik.R", "leg_pole.L", "leg_pole.R",
        ),
        "fk": (
            "upper_arm.L", "upper_arm.R", "forearm.L", "forearm.R", "hand_fk.L", "hand_fk.R",
            "thigh.L", "thigh.R", "shin.L", "shin.R", "foot_fk.L", "foot_fk.R",
        ),
        "face": ("head", "eyes", "eye.L", "eye.R"),
    }

    @staticmethod
    def get_control(armature: Any, canonical_name: str) -> Any:
        """Resolve a universal pose-bone control (e.g. ``'hand.L'``, ``'head'``, ``'hips'``) on any rig."""
        if armature is None or not getattr(armature, "pose", None):
            return None
        pbones = armature.pose.bones
        raw = str(canonical_name or "").strip()
        if not raw:
            return None
        # 1. Canonical alias list
        candidates = RigAPI.UNIVERSAL_CONTROL_ALIASES.get(raw)
        if candidates:
            for cand in candidates:
                pb = pbones.get(cand)
                if pb is not None:
                    return pb
        # 2. Direct exact match
        pb = pbones.get(raw)
        if pb is not None:
            return pb
        # 3. Case-insensitive fallback
        low = raw.lower()
        for pb in pbones:
            if pb.name.lower() == low:
                return pb
        return None

    @staticmethod
    def get_controls(armature: Any, group: str = "all") -> Dict[str, Any]:
        """Return a mapping ``{control_name: PoseBone}`` for a universal control group.

        Supported groups: ``"all"``, ``"torso"``, ``"arms"``, ``"legs"``, ``"ik"``,
        ``"fk"``, ``"face"``, ``"fingers"``, ``"fingers.L"``, ``"fingers.R"``.
        """
        if armature is None or not getattr(armature, "pose", None):
            return {}
        grp = str(group or "all").strip().lower()
        result: Dict[str, Any] = {}

        if grp in ("fingers", "fingers.l", "fingers.r"):
            finger_prefixes = ("thumb", "f_index", "f_middle", "f_ring", "f_pinky", "palm")
            side_suffix = ".l" if grp == "fingers.l" else (".r" if grp == "fingers.r" else "")
            for pb in armature.pose.bones:
                low = pb.name.lower()
                if low.startswith(("def-", "org-", "mch-")):
                    continue
                if any(low.startswith(pref) for pref in finger_prefixes):
                    if not side_suffix or low.endswith(side_suffix):
                        result[pb.name] = pb
            return result

        if grp == "all":
            for canonical in RigAPI.UNIVERSAL_CONTROL_ALIASES:
                pb = RigAPI.get_control(armature, canonical)
                if pb is not None:
                    result[canonical] = pb
            return result

        names = RigAPI.UNIVERSAL_CONTROL_GROUPS.get(grp, ())
        for canonical in names:
            pb = RigAPI.get_control(armature, canonical)
            if pb is not None:
                result[canonical] = pb
        return result


class CharacterAPI:
    """Public character-scoped discovery helpers (never sweep global bpy.data.materials)."""

    @staticmethod
    def resolve_active_armature(context: Any) -> Any:
        from setup_wizard.ui.character_settings_utils import resolve_settings_armature

        return resolve_settings_armature(context)

    @staticmethod
    def get_meshes(armature: Any) -> List[Any]:
        from setup_wizard.materials.scope import _is_helper_obj
        from setup_wizard.ui.character_settings_utils import _iter_rig_meshes

        return [m for m in _iter_rig_meshes(armature) if not _is_helper_obj(m)]

    @staticmethod
    def get_materials(context: Any = None, armature: Any = None) -> List[Any]:
        from setup_wizard.ui.character_settings_utils import get_character_materials

        # Allow calling either get_materials(armature) or get_materials(context, armature)
        if armature is None and context is not None and hasattr(context, "type") and not hasattr(context, "scene"):
            armature = context
            context = None
        _arm, mats = get_character_materials(context=context, arm=armature)
        return list(mats or ())

    @staticmethod
    def detect_game(armature: Any) -> Optional[str]:
        from setup_wizard.ui.character_settings_utils import detect_armature_game

        return detect_armature_game(armature)

    @staticmethod
    def resolve_name(armature: Any, fallback: Optional[str] = None) -> str:
        from setup_wizard.ui.character_settings_utils import resolve_character_name

        return resolve_character_name(armature, fallback=fallback)

    @staticmethod
    def stamp_game(armature: Any, game_name: str, char_name: Optional[str] = None) -> None:
        from setup_wizard.ui.character_settings_utils import stamp_rig_game

        stamp_rig_game(armature, game_name, char_name=char_name)

    @staticmethod
    def ensure_node_trees_isolated(
        armature: Any,
        materials: Optional[Sequence[Any]] = None,
        force: bool = False,
    ) -> Any:
        from setup_wizard.ui.character_settings_utils import ensure_character_node_trees_isolated

        mats = list(materials) if materials is not None else CharacterAPI.get_materials(armature)
        return ensure_character_node_trees_isolated(armature, mats, force=force)

    @staticmethod
    def apply_physics(context: Any, rig: Any = None) -> Any:
        import bpy

        if rig is not None:
            bpy.context.view_layer.objects.active = rig
        return bpy.ops.hoyoverse.apply_hair_clothes_physics()

    @staticmethod
    def remove_physics(context: Any, rig: Any = None) -> Any:
        import bpy

        if rig is not None:
            bpy.context.view_layer.objects.active = rig
        return bpy.ops.hoyoverse.remove_hair_clothes_physics()


class MaterialsAPI:
    """Public material classification, texture slot detection, and shader contract helpers."""

    @staticmethod
    def list_standard_slots() -> List[Any]:
        from setup_wizard.materials.contracts import list_standard_slots

        return list_standard_slots()

    @staticmethod
    def get_shader_contract(shader_id: str, *, hub: Optional[RegistryHub] = None) -> Optional[Dict[str, Any]]:
        target = hub or get_registry_hub()
        sdef = target.shaders.get(shader_id)
        if sdef is None:
            return None
        from setup_wizard.materials.contracts import get_node_name_for_slot

        return {
            "id": sdef.id,
            "game_id": sdef.game_id,
            "display_name": sdef.display_name,
            "required_slots": tuple(sdef.required_slots),
            "optional_slots": tuple(sdef.optional_slots),
            "slot_to_node": {
                s: get_node_name_for_slot(s, sdef.slot_to_node)
                for s in (*sdef.required_slots, *sdef.optional_slots)
            },
            "slot_to_socket": {k: tuple(v) for k, v in sdef.slot_to_socket.items()},
            "role_templates": dict(sdef.role_templates),
        }

    @staticmethod
    def classify_material(
        game_id: str,
        shader_id: str,
        material_name: str,
        *,
        mesh_name: str = "",
        parsed_json: Any = None,
        hub: Optional[RegistryHub] = None,
    ) -> Any:
        from setup_wizard.materials.classifier import MaterialClassifier

        return MaterialClassifier(hub=hub).classify(
            game_id, shader_id, material_name, mesh_name=mesh_name, parsed_json=parsed_json
        )

    @staticmethod
    def detect_textures(
        directory: str | Path,
        *,
        game_id: str = "",
        shader_id: str = "",
        material_name: str = "",
        parsed_json: Any = None,
        mesh_name: str = "",
        hub: Optional[RegistryHub] = None,
    ) -> Dict[str, Path]:
        from setup_wizard.materials.texture_binder import TextureResolverEngine, index_texture_directory

        image_index = index_texture_directory(directory)
        return TextureResolverEngine(hub=hub).resolve_for_material(
            game_id,
            shader_id,
            material_name or Path(directory).name,
            image_index,
            parsed_json=parsed_json,
            mesh_name=mesh_name,
        )

    @staticmethod
    def bind_textures(
        material: Any,
        resolved_paths: Dict[str, Path],
        *,
        shader_id: str = "",
        node_map: Optional[Dict[str, str]] = None,
        socket_map: Optional[Dict[str, Tuple[str, ...]]] = None,
        hub: Optional[RegistryHub] = None,
    ) -> int:
        from setup_wizard.materials.texture_binder import bind_textures_to_material

        eff_node_map: Dict[str, str] = {}
        eff_socket_map: Dict[str, Tuple[str, ...]] = {}
        if shader_id:
            sdef = (hub or get_registry_hub()).shaders.get(shader_id)
            if sdef is not None:
                eff_node_map.update(sdef.slot_to_node)
                eff_socket_map.update(sdef.slot_to_socket)
        if node_map:
            eff_node_map.update(node_map)
        if socket_map:
            eff_socket_map.update(socket_map)
        return bind_textures_to_material(
            material,
            resolved_paths,
            node_map=eff_node_map or None,
            socket_map=eff_socket_map or None,
        )

    @staticmethod
    def validate_shader(
        material_or_blend: Any,
        shader_def: Any = None,
        *,
        required_slots: Optional[Sequence[str]] = None,
        optional_slots: Optional[Sequence[str]] = None,
    ) -> Any:
        from setup_wizard.materials.contracts import inspect_shader_blend, validate_shader_material

        if isinstance(material_or_blend, (str, Path)):
            return inspect_shader_blend(material_or_blend, shader_def=shader_def)
        return validate_shader_material(
            material_or_blend,
            shader_def=shader_def,
            required_slots=required_slots,
            optional_slots=optional_slots,
        )

    @staticmethod
    def safe_ueformat_import():
        """Context manager guarding UEFormat against FModel list-rooted material JSONs."""
        try:
            from setup_wizard.operators.genshin_import_character_model import _safe_ueformat_material_json
            return _safe_ueformat_material_json()
        except Exception:
            from contextlib import nullcontext
            return nullcontext()

    @staticmethod
    def get_preferred_extension_default_shader(
        game_id: str,
        *,
        hub: Optional[RegistryHub] = None,
        blender_version: Optional[Tuple[int, ...]] = None,
    ) -> Optional[Any]:
        """Return the last-registered compatible extension shader with ``prefer_as_default=True``.

        When multiple extensions register ``prefer_as_default=True`` for the same game,
        the most recently registered one wins (last-registered prevails).
        """
        target_hub = hub or get_registry_hub()
        game = str(game_id or "").strip().upper()
        winner = None
        for sdef in target_hub.shaders_for_game(game):
            if sdef.builtin or not getattr(sdef, "user_selectable", True):
                continue
            if not getattr(sdef, "prefer_as_default", False):
                continue
            if not sdef.is_compatible_with_blender(blender_version):
                continue
            winner = sdef
        return winner

    @staticmethod
    def resolve_effective_extension_shader_id(
        game_id: str,
        explicit_override: str = "",
        *,
        preferred_shader_id: Optional[str] = None,
        store: Any = None,
        hub: Optional[RegistryHub] = None,
        blender_version: Optional[Tuple[int, ...]] = None,
    ) -> Optional[str]:
        """Resolve which non-builtin extension shader (if any) should be applied for ``game_id``.

        Precedence:
        1. ``explicit_override == "BUILTIN"`` -> ``None`` (user forced built-in shader for this run).
        2. Explicit non-builtin shader ID in ``explicit_override`` (not in ``DEFAULT``/``NONE``/built-in enum tokens).
        3. Built-in enum tokens (``NEW``/``OLD``/``LEGACY``/``KYTHERA``): only a universal multishader (``"*"``)
           or explicit ``preferred_shader_id`` universal shader applies.
        4. ``DEFAULT`` / ``""`` / ``NONE``: uses ``preferred_shader_id`` (if passed) or
           ``UserConfigStore.get_preferred_shader(game_id)`` (which checks universal ``"*"`` first, then per-game),
           and if still unset falls back to the last-registered compatible extension shader with
           ``prefer_as_default=True``.
        """
        target_hub = hub or get_registry_hub()
        game = str(game_id or "").strip().upper()
        ov = str(explicit_override or "").strip()

        if ov == "BUILTIN":
            return None

        builtin_enum_tokens = {"NEW", "OLD", "LEGACY", "KYTHERA"}
        candidate = ""
        if ov and ov not in ("DEFAULT", "NONE") and ov not in builtin_enum_tokens:
            candidate = ov
        elif ov in builtin_enum_tokens:
            # User explicitly chose a built-in GI/ZZZ/SP variant; only apply universal multishader if set.
            if preferred_shader_id:
                ps = target_hub.shaders.get(str(preferred_shader_id).strip())
                if ps is not None and not ps.builtin and ps.is_universal:
                    candidate = ps.id
            if not candidate:
                try:
                    from setup_wizard.core.user_store import UserConfigStore
                    u = (store or UserConfigStore()).get_universal_shader_override() or ""
                    candidate = str(u).strip()
                except Exception:
                    candidate = ""
        else:
            if preferred_shader_id:
                candidate = str(preferred_shader_id).strip()
            else:
                try:
                    from setup_wizard.core.user_store import UserConfigStore
                    candidate = str((store or UserConfigStore()).get_preferred_shader(game) or "").strip()
                except Exception:
                    candidate = ""
            cand_sdef = target_hub.shaders.get(candidate) if candidate else None
            if not candidate or cand_sdef is None or cand_sdef.builtin:
                pref_ext = MaterialsAPI.get_preferred_extension_default_shader(
                    game, hub=target_hub, blender_version=blender_version
                )
                if pref_ext is not None:
                    candidate = pref_ext.id

        if not candidate:
            return None
        sdef = target_hub.shaders.get(candidate)
        if sdef is None or sdef.builtin:
            return None
        if game and not sdef.applies_to_game(game):
            return None
        if not sdef.is_compatible_with_blender(blender_version):
            return None
        return sdef.id

    @staticmethod
    def apply_shader_to_character(
        context: Any,
        armature: Any,
        shader_id: str,
        *,
        game_id: Optional[str] = None,
        textures_dir: Optional[str | Path] = None,
        hub: Optional[RegistryHub] = None,
    ) -> Dict[str, Any]:
        import bpy

        target_hub = hub or get_registry_hub()
        sdef = target_hub.shaders.get(shader_id)
        if sdef is None:
            raise ValueError(f"Unknown shader_id: '{shader_id}'")

        # Resolve the character's actual game_id (crucial for universal multishaders with game_id="*")
        effective_game_id = str(game_id or "").strip().upper()
        if not effective_game_id:
            try:
                from setup_wizard.ui.character_settings_utils import detect_armature_game
                effective_game_id = str(detect_armature_game(armature) or "").strip().upper()
            except Exception:
                effective_game_id = ""
        if not effective_game_id and not sdef.is_universal:
            effective_game_id = str(sdef.game_id or "").strip().upper()

        from setup_wizard.materials.scope import _is_helper_obj

        meshes = [m for m in CharacterAPI.get_meshes(armature) if not _is_helper_obj(m)]
        if not meshes:
            return {"shader_id": shader_id, "materials_replaced": 0, "materials": {}, "textures_bound": 0}

        # Load template materials from ShaderDefinition.blend_path when provided
        loaded_templates: Dict[str, Any] = {}
        temp_loaded_mats: List[Any] = []
        blend_file = Path(sdef.blend_path) if sdef.blend_path else None
        if blend_file and blend_file.is_file():
            wanted_names = set(sdef.role_templates.values()) if sdef.role_templates else set()
            with bpy.data.libraries.load(str(blend_file), link=False) as (data_from, data_to):
                if wanted_names:
                    data_to.materials = [n for n in data_from.materials if n in wanted_names]
                else:
                    data_to.materials = list(data_from.materials)
            for m in (data_to.materials or ()):
                if m is None:
                    continue
                base_name = m.name.split(".")[0] if m.name not in wanted_names and m.name.split(".")[0] in wanted_names else m.name
                loaded_templates[base_name] = m
                temp_loaded_mats.append(m)

        default_template = (
            loaded_templates.get(sdef.role_templates.get("body", ""))
            if sdef.role_templates
            else None
        ) or (next(iter(loaded_templates.values()), None) if loaded_templates else None)

        def _extract_images_by_slot(mat_obj: Any) -> Dict[str, Any]:
            """Extract already-loaded bpy.data.images from a material via links AND canonical slot tokens."""
            from setup_wizard.materials.contracts import STANDARD_TEXTURE_SLOTS

            found: Dict[str, Any] = {}
            nt = getattr(mat_obj, "node_tree", None) if getattr(mat_obj, "use_nodes", False) else None
            if nt is None:
                return found
            # Pass 1: Trace active links from Principled BSDF / Shader inputs (works for ANY FBX/GLTF filename!)
            for node in nt.nodes:
                if getattr(node, "type", "") != "TEX_IMAGE" or getattr(node, "image", None) is None:
                    continue
                img = node.image
                for out_sock in getattr(node, "outputs", ()):
                    for lk in getattr(out_sock, "links", ()):
                        to_node = lk.to_node
                        to_sock_low = str(getattr(lk.to_socket, "name", "") or "").lower()
                        to_type = getattr(to_node, "type", "")
                        if to_type == "NORMAL_MAP" or "normal" in to_sock_low or "bump" in to_sock_low:
                            found.setdefault("normal", img)
                        elif "emission" in to_sock_low:
                            found.setdefault("emission", img)
                        elif any(k in to_sock_low for k in ("base color", "basecolor", "diffuse", "albedo")):
                            found.setdefault("diffuse", img)
                        elif any(k in to_sock_low for k in ("lightmap", "metallic", "roughness", "mask")):
                            found.setdefault("lightmap", img)
            # Pass 2: Canonical node/image token matching for anything not wired to Principled BSDF
            for node in nt.nodes:
                if getattr(node, "type", "") != "TEX_IMAGE":
                    continue
                img = getattr(node, "image", None)
                if img is None:
                    continue
                haystack = f"{node.name} {node.label} {img.name}".lower()
                for slot_id, spec in STANDARD_TEXTURE_SLOTS.items():
                    if slot_id in found:
                        continue
                    if any(tok.lower() in haystack for tok in spec.tokens) or slot_id in haystack:
                        found[slot_id] = img
                        break
            return found

        replaced_map: Dict[Any, Tuple[Any, str, str, Dict[str, Any]]] = {}
        materials_replaced = 0
        classified: Dict[str, str] = {}

        for mesh_obj in meshes:
            if not getattr(mesh_obj, "data", None) or not getattr(mesh_obj.data, "materials", None):
                continue
            for idx, orig_mat in enumerate(list(mesh_obj.data.materials)):
                if orig_mat is None:
                    continue
                if orig_mat in replaced_map:
                    new_mat, _, _, _ = replaced_map[orig_mat]
                    mesh_obj.data.materials[idx] = new_mat
                    continue

                orig_name = orig_mat.name
                orig_low = orig_name.lower()
                if any(tok in orig_low for tok in ("outline", "color wheel", "color_wheel", "colorwheel", "lighting panel", "light panel", "wgt")):
                    continue
                carried_imgs = _extract_images_by_slot(orig_mat)
                match = MaterialsAPI.classify_material(
                    effective_game_id or sdef.game_id, shader_id, orig_name, hub=target_hub
                )
                role = match.role
                tmpl_name = sdef.role_templates.get(role, "") if sdef.role_templates else ""
                tmpl = loaded_templates.get(tmpl_name) or default_template

                if tmpl is not None:
                    new_mat = tmpl.copy()
                    new_mat.name = f"{sdef.material_prefix}{orig_name}" if sdef.material_prefix else f"{orig_name}_{shader_id}"
                    mesh_obj.data.materials[idx] = new_mat
                    materials_replaced += 1
                else:
                    new_mat = orig_mat

                replaced_map[orig_mat] = (new_mat, orig_name, role, carried_imgs)
                classified[new_mat.name] = role

        # Clean up temporary template originals that have zero users
        for tmpl_mat in temp_loaded_mats:
            try:
                if tmpl_mat.users == 0:
                    bpy.data.materials.remove(tmpl_mat)
            except Exception:
                pass

        # Ensure node trees are isolated on this character (pass None so helper resolves meshes)
        try:
            CharacterAPI.ensure_node_trees_isolated(armature)
        except Exception:
            pass

        # Carry over already-loaded images from the replaced game material FIRST
        # (preserves exact JSON-resolved per-material textures like NTE _1_d vs _2_d),
        # then fall back to directory detection for any still-unbound slots.
        from setup_wizard.materials.contracts import STANDARD_TEXTURE_SLOTS, get_node_name_for_slot

        bound_total = 0
        for new_mat, orig_name, _role, carried_imgs in replaced_map.values():
            nt = getattr(new_mat, "node_tree", None) if getattr(new_mat, "use_nodes", False) else None
            bound_slots: set[str] = set()
            if nt is not None and carried_imgs:
                for slot_id, img in carried_imgs.items():
                    node_name = get_node_name_for_slot(slot_id, sdef.slot_to_node or None)
                    node = nt.nodes.get(node_name)
                    if node is None:
                        node = nt.nodes.get(f"SW_{slot_id.capitalize()}")
                    if node is not None and getattr(node, "type", "") == "TEX_IMAGE" and node.image is None:
                        node.image = img
                        spec = STANDARD_TEXTURE_SLOTS.get(slot_id)
                        if spec is not None:
                            try:
                                img.colorspace_settings.name = spec.default_colorspace
                            except Exception:
                                pass
                        bound_slots.add(slot_id)
                        bound_total += 1

            if textures_dir is not None:
                resolved = MaterialsAPI.detect_textures(
                    textures_dir,
                    game_id=effective_game_id or sdef.game_id,
                    shader_id=shader_id,
                    material_name=orig_name,
                    hub=target_hub,
                )
                remaining = {k: v for k, v in resolved.items() if k not in bound_slots}
                if remaining:
                    bound_total += MaterialsAPI.bind_textures(
                        new_mat, remaining, shader_id=shader_id, hub=target_hub
                    )

        # Stamp active shader ID on the armature for O(1) SettingsSectionSpec(shader_ids=...) filtering
        try:
            armature["gacha_active_shader_id"] = str(shader_id)
            if getattr(armature, "data", None) is not None:
                armature.data["gacha_active_shader_id"] = str(shader_id)
        except Exception:
            pass

        # Invoke optional shader-specific game adapter hook (e.g., procedural shaders or multishader mapping)
        if callable(getattr(sdef, "on_apply_shader", None)):
            applied_mats = [entry[0] for entry in replaced_map.values()]
            sdef.on_apply_shader(
                armature=armature,
                meshes=meshes,
                materials=applied_mats,
                game_id=effective_game_id,
                context=context,
                textures_dir=str(textures_dir) if textures_dir is not None else None,
            )

        result = {
            "shader_id": shader_id,
            "game_id": effective_game_id,
            "materials_replaced": materials_replaced,
            "materials": classified,
            "textures_bound": bound_total,
        }
        try:
            from setup_wizard.api.events import emit_event
            emit_event(
                "materials_applied",
                armature=armature,
                meshes=meshes,
                shader_id=shader_id,
                game_id=effective_game_id,
                result=result,
                context=context,
            )
        except Exception:
            pass
        return result

    BASE_TOON_SHADER_ID = "gacha_base_toon"

    @staticmethod
    def apply_base_toon(
        context: Any,
        armature: Any,
        *,
        game_id: Optional[str] = None,
        textures_dir: Optional[str | Path] = None,
        meshes: Optional[Sequence[Any]] = None,
        material_jsons: Optional[Dict[str, Dict[str, Any]]] = None,
        texture_map_by_material: Optional[Dict[str, Dict[str, str | Path]]] = None,
        isolate_node_trees: bool = True,
        add_outlines: bool = False,
        outline_thickness: float = 0.0022,
        outline_distance_scale: bool = True,
        outline_color_mode: str = "auto",
        outline_colors: Optional[Dict[str, Sequence[float]]] = None,
        hub: Optional[RegistryHub] = None,
    ) -> Dict[str, Any]:
        """Apply the built-in universal ``Gacha Base Toon`` (Light Direction only) shader suite.

        Designed so extension developers never have to author a custom shader from scratch:
          - Automatically classifies every material (using name + optional ``material_jsons``)
            into the 7 specialized toon templates: Body, Skin, Face (auto-SDF or body-matched),
            Hair (angel-ring highlight), Eyes, Metal (stylized chrome), and Glass/VFX.
          - Binds textures from ``texture_map_by_material`` (per-material slot -> path),
            carried-over images, or ``textures_dir`` auto-detection.
          - Wires ``GBT - Light Vectors`` GN so the rig's ``Light Direction`` bone controls lighting.
          - Exposes live controls automatically in ``Character Settings -> Gacha Base Toon``.
        """
        import bpy
        from setup_wizard.materials.contracts import STANDARD_TEXTURE_SLOTS
        from setup_wizard.materials.gacha_base_toon import (
            BASE_TOON_BLEND_PATH,
            BASE_TOON_ROLE_TEMPLATES,
            BASE_TOON_SHADER_ID,
            BASE_TOON_SLOT_TO_NODE,
            apply_gacha_base_toon_adapter,
            classify_base_toon_role,
        )
        from setup_wizard.materials.scope import _is_helper_obj

        if not BASE_TOON_BLEND_PATH.is_file():
            raise FileNotFoundError(f"Gacha Base Toon blend missing: {BASE_TOON_BLEND_PATH}")

        target_hub = hub or get_registry_hub()
        effective_game = str(game_id or "").strip().upper()
        if not effective_game and armature is not None:
            effective_game = str(
                armature.get("gacha_setup_game_type")
                or armature.get("gacha_game_type")
                or armature.get("gacha_game")
                or ""
            ).strip().upper()

        target_meshes = (
            [m for m in meshes if m is not None and getattr(m, "type", "") == "MESH"]
            if meshes is not None
            else [m for m in CharacterAPI.get_meshes(armature) if not _is_helper_obj(m)]
        )
        if not target_meshes:
            return {"shader_id": BASE_TOON_SHADER_ID, "materials_replaced": 0, "textures_bound": 0, "materials": {}}

        wanted_tmpls = set(BASE_TOON_ROLE_TEMPLATES.values())
        loaded_templates: Dict[str, Any] = {}
        temp_mats: List[Any] = []
        with bpy.data.libraries.load(str(BASE_TOON_BLEND_PATH), link=False) as (data_from, data_to):
            data_to.materials = [n for n in data_from.materials if n in wanted_tmpls]
        for m in (data_to.materials or ()):
            if m is None:
                continue
            base = m.name.split(".")[0] if m.name not in wanted_tmpls and m.name.split(".")[0] in wanted_tmpls else m.name
            loaded_templates[base] = m
            temp_mats.append(m)

        default_tmpl = loaded_templates.get("GBT - Body") or next(iter(loaded_templates.values()), None)

        def _load_img(path_val: Any, colorspace: str) -> Any:
            p = Path(path_val).resolve()
            if not p.is_file():
                return None
            resolved = str(p)
            for img in bpy.data.images:
                try:
                    if img.filepath and str(Path(bpy.path.abspath(img.filepath)).resolve()) == resolved:
                        return img
                except Exception:
                    continue
            img = bpy.data.images.load(resolved, check_existing=True)
            try:
                img.colorspace_settings.name = colorspace
            except Exception:
                pass
            return img

        def _extract_existing_imgs(mat_obj: Any) -> Dict[str, Any]:
            found: Dict[str, Any] = {}
            nt = getattr(mat_obj, "node_tree", None) if getattr(mat_obj, "use_nodes", False) else None
            if nt is None:
                return found
            # Pass 1: Trace active Principled BSDF / Shader links (preserves arbitrary FBX filenames like 16.png, 1.png, Pistol.png!)
            for nd in nt.nodes:
                if getattr(nd, "type", "") != "TEX_IMAGE" or nd.image is None:
                    continue
                for out_sock in getattr(nd, "outputs", ()):
                    for lk in getattr(out_sock, "links", ()):
                        to_node = lk.to_node
                        to_sock_low = str(getattr(lk.to_socket, "name", "") or "").lower()
                        to_type = getattr(to_node, "type", "")
                        if to_type == "NORMAL_MAP" or "normal" in to_sock_low or "bump" in to_sock_low:
                            found.setdefault("normal", nd.image)
                        elif "emission" in to_sock_low:
                            found.setdefault("emission", nd.image)
                        elif any(k in to_sock_low for k in ("base color", "basecolor", "diffuse", "albedo")):
                            found.setdefault("diffuse", nd.image)
                        elif any(k in to_sock_low for k in ("lightmap", "metallic", "roughness", "mask")):
                            found.setdefault("lightmap", nd.image)
            # Pass 2: Canonical node/image token matching
            for nd in nt.nodes:
                if getattr(nd, "type", "") != "TEX_IMAGE" or nd.image is None:
                    continue
                hay = f"{nd.name} {nd.label} {nd.image.name}".lower()
                for slot_id, spec in STANDARD_TEXTURE_SLOTS.items():
                    if slot_id in found:
                        continue
                    if any(tok.lower() in hay for tok in spec.tokens) or slot_id in hay:
                        found[slot_id] = nd.image
                        break
            return found

        replaced: Dict[Any, Tuple[Any, str, str, Dict[str, Any]]] = {}
        classified: Dict[str, str] = {}
        mats_replaced = 0

        for mesh_obj in target_meshes:
            if not getattr(mesh_obj, "data", None) or not mesh_obj.data.materials:
                continue
            for idx, orig_mat in enumerate(list(mesh_obj.data.materials)):
                if orig_mat is None:
                    continue
                if orig_mat in replaced:
                    mesh_obj.data.materials[idx] = replaced[orig_mat][0]
                    continue
                orig_name = orig_mat.name
                low = orig_name.lower()
                if any(tok in low for tok in ("outline", "color wheel", "lighting panel", "wgt")):
                    continue

                mjson = None
                if material_jsons:
                    mjson = material_jsons.get(low) or material_jsons.get(low.split(".")[0])
                role = classify_base_toon_role(orig_name, mjson)
                tmpl_name = BASE_TOON_ROLE_TEMPLATES.get(role, "GBT - Body")
                tmpl = loaded_templates.get(tmpl_name) or default_tmpl
                carried = _extract_existing_imgs(orig_mat)

                if tmpl is not None:
                    new_mat = tmpl.copy()
                    new_mat.name = f"GBT_{orig_name}"
                    mesh_obj.data.materials[idx] = new_mat
                    mats_replaced += 1
                else:
                    new_mat = orig_mat
                replaced[orig_mat] = (new_mat, orig_name, role, carried)
                classified[new_mat.name] = role

        for tm in temp_mats:
            try:
                if tm.users == 0:
                    bpy.data.materials.remove(tm)
            except Exception:
                pass

        if isolate_node_trees and armature is not None:
            try:
                CharacterAPI.ensure_node_trees_isolated(armature)
            except Exception:
                pass

        bound_total = 0
        applied_mats: List[Any] = []
        for new_mat, orig_name, _role, carried in replaced.values():
            applied_mats.append(new_mat)
            nt = getattr(new_mat, "node_tree", None) if getattr(new_mat, "use_nodes", False) else None
            if nt is None:
                continue
            bound_slots: set[str] = set()

            # 1. Explicit per-material texture map (e.g. parsed from custom JSONs)
            explicit_map = None
            if texture_map_by_material:
                explicit_map = (
                    texture_map_by_material.get(orig_name)
                    or texture_map_by_material.get(orig_name.lower())
                    or texture_map_by_material.get(orig_name.split(".")[0].lower())
                )
            if explicit_map:
                for slot_id, tpath in explicit_map.items():
                    node_name = BASE_TOON_SLOT_TO_NODE.get(slot_id, f"SW_{slot_id.capitalize()}")
                    nd = nt.nodes.get(node_name)
                    if nd is None or getattr(nd, "type", "") != "TEX_IMAGE":
                        continue
                    spec = STANDARD_TEXTURE_SLOTS.get(slot_id)
                    cs = spec.default_colorspace if spec else ("sRGB" if slot_id in ("diffuse", "emission") else "Non-Color")
                    img = _load_img(tpath, cs)
                    if img is not None:
                        nd.image = img
                        bound_slots.add(slot_id)
                        bound_total += 1

            # 2. Carried-over images from replaced materials
            for slot_id, img in carried.items():
                if slot_id in bound_slots:
                    continue
                node_name = BASE_TOON_SLOT_TO_NODE.get(slot_id, f"SW_{slot_id.capitalize()}")
                nd = nt.nodes.get(node_name)
                if nd is not None and getattr(nd, "type", "") == "TEX_IMAGE" and nd.image is None:
                    nd.image = img
                    bound_slots.add(slot_id)
                    bound_total += 1

            # 3. Part-aware directory auto-detection fallback (only when explicit JSON map didn't specify textures)
            if textures_dir is not None and not explicit_map:
                from setup_wizard.materials.gacha_base_toon import resolve_base_toon_textures

                detected = resolve_base_toon_textures(
                    textures_dir,
                    orig_name,
                    game_id=effective_game,
                )
                for slot_id, tpath in detected.items():
                    if slot_id in bound_slots:
                        continue
                    node_name = BASE_TOON_SLOT_TO_NODE.get(slot_id, f"SW_{slot_id.capitalize()}")
                    nd = nt.nodes.get(node_name)
                    if nd is None or getattr(nd, "type", "") != "TEX_IMAGE" or nd.image is not None:
                        continue
                    spec = STANDARD_TEXTURE_SLOTS.get(slot_id)
                    cs = spec.default_colorspace if spec else ("sRGB" if slot_id in ("diffuse", "emission") else "Non-Color")
                    img = _load_img(tpath, cs)
                    if img is not None:
                        nd.image = img
                        bound_slots.add(slot_id)
                        bound_total += 1

        if armature is not None:
            try:
                armature["gacha_active_shader_id"] = BASE_TOON_SHADER_ID
                if getattr(armature, "data", None) is not None:
                    armature.data["gacha_active_shader_id"] = BASE_TOON_SHADER_ID
            except Exception:
                pass

        adapter_res = apply_gacha_base_toon_adapter(
            armature=armature,
            meshes=target_meshes,
            materials=applied_mats,
            game_id=effective_game,
            context=context,
            material_jsons=material_jsons,
        )

        outlines_res: Dict[str, Any] = {}
        if add_outlines:
            outlines_res = MaterialsAPI.apply_base_toon_outlines(
                context,
                armature,
                meshes=target_meshes,
                thickness=outline_thickness,
                use_distance_scale=outline_distance_scale,
                outline_color_mode=outline_color_mode,
                outline_colors=outline_colors,
                material_jsons=material_jsons,
                materials_dir=textures_dir,
            )

        return {
            "shader_id": BASE_TOON_SHADER_ID,
            "game_id": effective_game,
            "materials_replaced": mats_replaced,
            "textures_bound": bound_total,
            "materials": classified,
            **adapter_res,
            **({"outlines": outlines_res} if outlines_res else {}),
        }

    @staticmethod
    def apply_base_toon_outlines(
        context: Any,
        armature: Any,
        *,
        meshes: Optional[Sequence[Any]] = None,
        thickness: float = 0.0022,
        face_thickness_scale: float = 0.60,
        hair_thickness_scale: float = 0.80,
        use_distance_scale: bool = True,
        use_vertex_color: bool = True,
        outline_color_mode: str = "auto",
        outline_colors: Optional[Dict[str, Sequence[float]]] = None,
        material_jsons: Optional[Dict[str, Dict[str, Any]]] = None,
        materials_dir: Optional[str | Path] = None,
        camera: Any = None,
        exclude_roles: Sequence[str] = ("glass", "eye", "outline"),
    ) -> Dict[str, Any]:
        """Attach ``GBT - Outline`` Geometry Nodes inverted-hull outlines (EEVEE & Cycles safe).

        Supports both **Base Texture auto-matching** (darkened ``SW_Diffuse`` per pixel) and
        **Custom / JSON per-material outline colors** (``_OutlineColor`` from Unity/Genshin/HSR/HI3
        or UE/flat JSONs, or explicit ``outline_colors={"face": (r,g,b,1), ...}``):
          - ``outline_color_mode="auto"`` (default): base texture on body/cloth/hair + JSON/custom color on face.
          - ``outline_color_mode="texture"``: base texture on all parts (except explicit ``outline_colors``).
          - ``outline_color_mode="custom"``: JSON/custom color on all parts that define one.
        """
        from setup_wizard.materials.gacha_base_toon import apply_base_toon_outlines

        return apply_base_toon_outlines(
            context,
            armature,
            meshes=meshes,
            thickness=thickness,
            face_thickness_scale=face_thickness_scale,
            hair_thickness_scale=hair_thickness_scale,
            use_distance_scale=use_distance_scale,
            use_vertex_color=use_vertex_color,
            outline_color_mode=outline_color_mode,
            outline_colors=outline_colors,
            material_jsons=material_jsons,
            materials_dir=materials_dir,
            camera=camera,
            exclude_roles=exclude_roles,
        )


class FaceRigAPI:
    """Public face-rig engine catalog, shape-key compatibility checker, and builder API."""

    @staticmethod
    def list_engines(*, hub: Optional[RegistryHub] = None) -> List[Any]:
        return (hub or get_registry_hub()).face_rig_engines.values()

    @staticmethod
    def list_isaac_bone_roles() -> Dict[str, str]:
        from setup_wizard.rigging.face.isaac_3d import list_isaac_bone_roles

        return list_isaac_bone_roles()

    @staticmethod
    def resolve_isaac_bone_map(bone_map: Optional[Dict[str, str]]) -> Dict[str, str]:
        from setup_wizard.rigging.face.isaac_3d import resolve_isaac_bone_map

        return resolve_isaac_bone_map(bone_map)

    @staticmethod
    def attach_isaac_3d(
        context: Any,
        rig: Any,
        *,
        head_bone: Optional[str] = None,
        bone_map: Optional[Dict[str, str]] = None,
        bind_mode: str = "constraint",
        clear_dumb_face_bones: bool = False,
        blend_path: Optional[str] = None,
    ) -> Dict[str, Any]:
        from setup_wizard.rigging.face.isaac_3d import attach_isaac_3d_face_rig

        return attach_isaac_3d_face_rig(
            context,
            rig,
            head_bone=head_bone,
            bone_map=bone_map,
            bind_mode=bind_mode,
            clear_dumb_face_bones=clear_dumb_face_bones,
            blend_path=blend_path,
        )

    @staticmethod
    def get_spec(engine_id: str, *, hub: Optional[RegistryHub] = None) -> Any:
        return (hub or get_registry_hub()).face_rig_engines.get(engine_id)

    @staticmethod
    def check_mesh_compatibility(
        mesh_or_keys: Any,
        engine_id: str,
        *,
        shapekey_map: Optional[Dict[str, str]] = None,
        hub: Optional[RegistryHub] = None,
    ) -> Dict[str, Any]:
        from setup_wizard.rigging.face.specs import check_shapekey_compatibility

        spec = (hub or get_registry_hub()).face_rig_engines.get(engine_id)
        if spec is None:
            raise ValueError(f"Unknown face-rig engine: '{engine_id}'")
        if hasattr(mesh_or_keys, "data") and getattr(mesh_or_keys.data, "shape_keys", None) is not None:
            keys = list(mesh_or_keys.data.shape_keys.key_blocks.keys())
        elif isinstance(mesh_or_keys, (list, tuple, set)):
            keys = list(mesh_or_keys)
        else:
            keys = list(mesh_or_keys) if mesh_or_keys is not None else []
        return check_shapekey_compatibility(keys, spec, shapekey_map=shapekey_map)

    @staticmethod
    def build(
        context: Any,
        rig: Any,
        engine_id: str,
        *,
        face_mesh: Any = None,
        head_bone: Optional[str] = None,
        shapekey_map: Optional[Dict[str, str]] = None,
        hub: Optional[RegistryHub] = None,
        **options: Any,
    ) -> bool:
        from setup_wizard.rigging.face.engines import build_face_rig

        return build_face_rig(
            context,
            rig,
            engine_id,
            face_mesh=face_mesh,
            head_bone=head_bone,
            shapekey_map=shapekey_map,
            hub=hub,
            **options,
        )

    @staticmethod
    def build_shapekey_panel(
        context: Any,
        rig: Any,
        face_mesh: Any,
        *,
        head_bone: Optional[str] = None,
        groups: Optional[List[Dict[str, Any]]] = None,
        **options: Any,
    ) -> bool:
        from setup_wizard.rigging.face.engines import build_shapekey_panel

        return build_shapekey_panel(
            context,
            rig,
            face_mesh,
            head_bone=head_bone,
            groups=groups,
            **options,
        )


class UIAPI:
    """Public Character Settings UI helpers (zero-lag direct keyframeable sockets)."""

    @staticmethod
    def find_unlinked_socket(node_tree: Any, socket_name: str, *, node_names: Optional[Sequence[str]] = None) -> Any:
        from setup_wizard.ui.settings_engine.bindings import find_unlinked_socket

        return find_unlinked_socket(node_tree, socket_name, node_names=node_names)

    @staticmethod
    def draw_animatable_socket(layout: Any, socket: Any, *, text: Optional[str] = None, slider: bool = False) -> Any:
        from setup_wizard.ui.settings_engine.bindings import draw_animatable_socket

        return draw_animatable_socket(layout, socket, text=text, slider=slider)

    @staticmethod
    def draw_animatable_sockets(layout: Any, node_tree: Any, specs: Sequence[Any]) -> int:
        from setup_wizard.ui.settings_engine.bindings import draw_animatable_sockets

        return draw_animatable_sockets(layout, node_tree, specs)

    @staticmethod
    def is_category_visible(category_id: str) -> bool:
        from setup_wizard.ui.settings_engine.bindings import is_settings_category_visible

        return is_settings_category_visible(category_id)


class AddonsAPI:
    """Public transient optional-addon helpers (e.g. MMD Tools, UEFormat)."""

    @staticmethod
    def find_addon(module_name: str) -> Optional[str]:
        from setup_wizard.utils.optional_addons import find_addon

        return find_addon(module_name)

    @staticmethod
    def temporary_addon(module_name: str) -> Any:
        from setup_wizard.utils.optional_addons import temporary_addon

        return temporary_addon(module_name)


class ExtensionScope:
    """Extension-bound facade that tags every registration with ``extension_id`` automatically."""

    def __init__(self, extension_id: str, *, hub: Optional[RegistryHub] = None) -> None:
        if not extension_id or not isinstance(extension_id, str):
            raise ValueError("extension_id must be a non-empty string")
        self.extension_id = extension_id
        self.hub = hub

    def _target(self) -> RegistryHub:
        return self.hub or get_registry_hub()

    def register_game(self, game: GameDefinition) -> GameDefinition:
        from setup_wizard import api as sw_api

        return sw_api.register_game(game, extension_id=self.extension_id, hub=self._target())

    def register_shader(self, shader: ShaderDefinition) -> ShaderDefinition:
        from setup_wizard import api as sw_api

        return sw_api.register_shader(shader, extension_id=self.extension_id, hub=self._target())

    def register_material_rule(self, rule: MaterialRule) -> MaterialRule:
        from setup_wizard import api as sw_api

        return sw_api.register_material_rule(rule, extension_id=self.extension_id, hub=self._target())

    def register_texture_resolver(self, spec: TextureResolverSpec) -> TextureResolverSpec:
        from setup_wizard import api as sw_api

        return sw_api.register_texture_resolver(spec, extension_id=self.extension_id, hub=self._target())

    def register_rig_profile(self, profile: RigProfileSpec) -> RigProfileSpec:
        from setup_wizard import api as sw_api

        return sw_api.register_rig_profile(profile, extension_id=self.extension_id, hub=self._target())

    def register_rig_modifier(self, modifier: object) -> object:
        from setup_wizard import api as sw_api

        return sw_api.register_rig_modifier(modifier, extension_id=self.extension_id, hub=self._target())

    def register_widget_pack(self, pack: WidgetPackSpec) -> WidgetPackSpec:
        from setup_wizard import api as sw_api

        return sw_api.register_widget_pack(pack, extension_id=self.extension_id, hub=self._target())

    def register_character_profile(self, profile: object) -> object:
        from setup_wizard import api as sw_api

        return sw_api.register_character_profile(profile, extension_id=self.extension_id, hub=self._target())

    def register_settings_schema(self, schema: GameSettingsSchema) -> GameSettingsSchema:
        from setup_wizard import api as sw_api

        return sw_api.register_settings_schema(schema, extension_id=self.extension_id, hub=self._target())

    def register_settings_section(self, section: SettingsSectionSpec) -> SettingsSectionSpec:
        from setup_wizard import api as sw_api

        return sw_api.register_settings_section(section, extension_id=self.extension_id, hub=self._target())

    def register_shader_default_override(self, override: ShaderDefaultOverride) -> ShaderDefaultOverride:
        from setup_wizard import api as sw_api

        return sw_api.register_shader_default_override(override, extension_id=self.extension_id, hub=self._target())

    def register_utility(self, utility: UtilityActionSpec) -> UtilityActionSpec:
        from setup_wizard import api as sw_api

        return sw_api.register_utility(utility, extension_id=self.extension_id, hub=self._target())

    def register_face_rig_engine(self, spec: object) -> object:
        from setup_wizard import api as sw_api

        return sw_api.register_face_rig_engine(spec, extension_id=self.extension_id, hub=self._target())

    def register_extension_updater(self, source: object) -> object:
        from setup_wizard import api as sw_api

        return sw_api.register_extension_updater(source, extension_id=self.extension_id, hub=self._target())

    def register_lights_plus_extension(self, spec: object) -> object:
        from setup_wizard import api as sw_api

        return sw_api.register_lights_plus_extension(spec, extension_id=self.extension_id, hub=self._target())

    def register_ui_slot(self, spec: object) -> object:
        from setup_wizard import api as sw_api

        return sw_api.register_ui_slot(spec, extension_id=self.extension_id, hub=self._target())

    def on(self, event_name: str, callback: Callable[..., Any]) -> Callable[..., Any]:
        """Subscribe to a Gacha Setup lifecycle event (auto-cleaned on ``unregister_all()``)."""
        from setup_wizard.api.events import on_event

        return on_event(event_name, callback, extension_id=self.extension_id)

    def off(self, event_name: str, callback: Callable[..., Any]) -> int:
        """Unsubscribe a callback previously registered with ``scope.on()``."""
        from setup_wizard.api.events import off_event

        return off_event(event_name, callback, extension_id=self.extension_id)

    def unregister_all(self) -> Dict[str, int]:
        from setup_wizard import api as sw_api

        return sw_api.unregister_extension(self.extension_id, hub=self._target())


def _normalize_operator_idname(op_id: str) -> str:
    """Convert Blender's internal ``PREFIX_OT_name`` idname into ``prefix.name``."""
    raw = str(op_id or "").strip()
    if not raw or "." in raw:
        return raw
    if "_OT_" in raw:
        prefix, suffix = raw.split("_OT_", 1)
        return f"{prefix.lower()}.{suffix}"
    return raw


class IsolationAPI:
    """Helpers for running extension game setups in Gacha Setup's mandatory isolated background worker."""

    @staticmethod
    def is_in_worker() -> bool:
        """Return True when executing inside the isolated background Blender worker."""
        import os
        return os.environ.get("GACHA_SETUP_IN_ISOLATED_WORKER") == "1"

    @staticmethod
    def should_launch_isolated() -> bool:
        """Return True when an extension wizard operator should delegate to the isolated worker."""
        if IsolationAPI.is_in_worker():
            return False
        try:
            from setup_wizard.services.isolation import isolation_service

            return bool(isolation_service.is_isolated_mode_enabled())
        except Exception:
            return True

    @staticmethod
    def launch_job(
        context: Any,
        *,
        game_id: str,
        character_directory: str = "",
        selected_model_file: str = "",
        wizard_operator: str = "",
        operator: Any = None,
        operator_kwargs: Optional[Mapping[str, Any]] = None,
        scene_props: Optional[Mapping[str, Any]] = None,
        extra_job_data: Optional[Mapping[str, Any]] = None,
    ) -> Any:
        """Launch an isolated background setup job for an extension game.

        Automatically handles background execution, progress UI, script-editor log,
        saved ``.blend`` library output (``<Saved .blend Folder>/<short_name>/``),
        and ``Select Character`` caching.
        """
        from setup_wizard.services.isolation import isolation_service

        op_name = _normalize_operator_idname(
            wizard_operator or getattr(operator, "bl_idname", "")
        )
        extra: Dict[str, Any] = dict(extra_job_data or {})
        if op_name:
            extra["wizard_operator"] = op_name
        if operator_kwargs:
            extra["operator_kwargs"] = dict(operator_kwargs)
        if scene_props:
            extra["scene_props"] = dict(scene_props)
        return isolation_service.launch_job(
            context,
            operator=operator,
            character_dir=character_directory,
            selected_model_file=selected_model_file,
            game_type=game_id,
            high_level_step_name=op_name,
            extra_job_data=extra or None,
        )

    @staticmethod
    def run_isolated_setup(
        context: Any,
        *,
        game_id: str,
        run_fn: Callable[[], Any],
        character_directory: str = "",
        selected_model_file: str = "",
        wizard_operator: str = "",
        operator: Any = None,
        operator_kwargs: Optional[Mapping[str, Any]] = None,
        scene_props: Optional[Mapping[str, Any]] = None,
        extra_job_data: Optional[Mapping[str, Any]] = None,
    ) -> Any:
        """Preferred one-call entry point for extension ``wizard_operator.execute()``.

        Always prioritizes isolated background execution when invoked from the main
        Blender session, and executes ``run_fn()`` directly once inside the worker.
        """
        if IsolationAPI.should_launch_isolated():
            op_kwargs = dict(operator_kwargs or {})
            if character_directory and "directory" not in op_kwargs:
                op_kwargs["directory"] = str(character_directory)
            if selected_model_file and "filepath" not in op_kwargs:
                op_kwargs["filepath"] = str(selected_model_file)
            return IsolationAPI.launch_job(
                context,
                game_id=game_id,
                character_directory=str(character_directory or ""),
                selected_model_file=str(selected_model_file or ""),
                wizard_operator=wizard_operator,
                operator=operator,
                operator_kwargs=op_kwargs,
                scene_props=scene_props,
                extra_job_data=extra_job_data,
            )
        result = run_fn()
        if isinstance(result, set):
            return result
        return {"FINISHED"}


motion = MotionAPI()
rig = RigAPI()
character = CharacterAPI()
materials = MaterialsAPI()
face_rig = FaceRigAPI()
ui = UIAPI()
addons = AddonsAPI()
isolation = IsolationAPI()


def scoped(extension_id: str, *, hub: Optional[RegistryHub] = None) -> ExtensionScope:
    """Create an ``ExtensionScope`` bound to ``extension_id`` for collision-safe registration."""
    return ExtensionScope(extension_id, hub=hub)
