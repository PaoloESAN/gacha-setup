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
    def apply_rootshapes_colors(rig: Any) -> int:
        from setup_wizard.rigging.widget_packs import apply_rootshapes_colors

        return apply_rootshapes_colors(rig)

    @staticmethod
    def resolve_bone_color(bone_name: str) -> Optional[Tuple[float, float, float]]:
        from setup_wizard.rigging.widget_packs import resolve_rootshapes_bone_color

        return resolve_rootshapes_bone_color(bone_name)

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
        return final_rig


class CharacterAPI:
    """Public character-scoped discovery helpers (never sweep global bpy.data.materials)."""

    @staticmethod
    def resolve_active_armature(context: Any) -> Any:
        from setup_wizard.ui.character_settings_utils import resolve_settings_armature

        return resolve_settings_armature(context)

    @staticmethod
    def get_meshes(armature: Any) -> List[Any]:
        from setup_wizard.ui.character_settings_utils import _iter_rig_meshes

        return list(_iter_rig_meshes(armature))

    @staticmethod
    def get_materials(context: Any = None, armature: Any = None) -> List[Any]:
        from setup_wizard.ui.character_settings_utils import get_character_materials

        return list(get_character_materials(context=context, arm=armature))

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
    def ensure_node_trees_isolated(armature: Any, materials: Sequence[Any], force: bool = False) -> Any:
        from setup_wizard.ui.character_settings_utils import ensure_character_node_trees_isolated

        return ensure_character_node_trees_isolated(armature, materials, force=force)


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

    def unregister_all(self) -> Dict[str, int]:
        from setup_wizard import api as sw_api

        return sw_api.unregister_extension(self.extension_id, hub=self._target())


motion = MotionAPI()
rig = RigAPI()
character = CharacterAPI()
ui = UIAPI()
addons = AddonsAPI()


def scoped(extension_id: str, *, hub: Optional[RegistryHub] = None) -> ExtensionScope:
    """Create an ``ExtensionScope`` bound to ``extension_id`` for collision-safe registration."""
    return ExtensionScope(extension_id, hub=hub)
