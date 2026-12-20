"""Global Settings dialog (accessible directly beneath the addon logo) and helper operators.

Configures:
- Rig Defaults (WidgetPack, pole vectors, IK/FK, stretch, IK/pole parent, head/neck follow,
  finger IK, auto shoulders, wrist twist, lighting panel, hair/clothes physics, and
  default active bone collections).
- Shader Defaults (per-game preferred shader + locked user default overrides).
- Extensions (active external/local extensions, open folder, reload packs).
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Tuple

from setup_wizard.api.registries import get_registry_hub
from setup_wizard.api.types import RigConfig, ShaderDefaultOverride
from setup_wizard.core.user_store import UserConfigStore
from setup_wizard.extensions.loader import ExtensionLoader, get_default_extensions_dir

STANDARD_COLLECTION_TOGGLES: Tuple[Tuple[str, str], ...] = (
    ("coll_face", "Face"),
    ("coll_torso_ik", "Torso (IK)"),
    ("coll_torso_tweak", "Torso (Tweak)"),
    ("coll_fingers", "Fingers"),
    ("coll_arm_l_ik", "Arm.L (IK)"),
    ("coll_arm_l_fk", "Arm.L (FK)"),
    ("coll_arm_r_ik", "Arm.R (IK)"),
    ("coll_arm_r_fk", "Arm.R (FK)"),
    ("coll_leg_l_ik", "Leg.L (IK)"),
    ("coll_leg_l_fk", "Leg.L (FK)"),
    ("coll_leg_r_ik", "Leg.R (IK)"),
    ("coll_leg_r_fk", "Leg.R (FK)"),
    ("coll_hair", "Hair"),
    ("coll_clothes", "Clothes"),
    ("coll_weapon", "Weapon"),
    ("coll_root", "Root"),
    ("coll_lighting", "Lighting"),
    ("coll_other", "Other"),
)


def rig_config_to_dialog_fields(cfg: RigConfig) -> Dict[str, Any]:
    """Convert a ``RigConfig`` into flat dialog field values (pure Python)."""
    visible = set(cfg.default_visible_collections)
    fields: Dict[str, Any] = {
        "widget_pack_id": cfg.widget_pack_id,
        "use_arm_ik_poles": bool(cfg.use_arm_ik_poles),
        "use_leg_ik_poles": bool(cfg.use_leg_ik_poles),
        "arm_ik_fk_default": float(cfg.arm_ik_fk_default),
        "leg_ik_fk_default": float(cfg.leg_ik_fk_default),
        "allow_arm_ik_stretch": bool(cfg.allow_arm_ik_stretch),
        "allow_leg_ik_stretch": bool(cfg.allow_leg_ik_stretch),
        "arm_ik_parent": int(cfg.arm_ik_parent),
        "leg_ik_parent": int(cfg.leg_ik_parent),
        "pole_parent": int(cfg.pole_parent),
        "head_follow_default": float(cfg.head_follow_default),
        "neck_follow_default": float(cfg.neck_follow_default),
        "use_head_tracker": bool(cfg.use_head_tracker),
        "enable_finger_ik": bool(cfg.enable_finger_ik),
        "enable_auto_shoulders": bool(cfg.enable_auto_shoulders),
        "auto_shoulder_strength": float(cfg.auto_shoulder_strength),
        "enable_wrist_twist": bool(cfg.enable_wrist_twist),
        "add_children_of_constraints": bool(cfg.add_children_of_constraints),
        "set_up_lighting_panel": bool(cfg.set_up_lighting_panel),
        "enable_hair_clothes_physics": bool(cfg.enable_hair_clothes_physics),
        "hair_physics_influence": float(cfg.hair_physics_influence),
        "clothes_physics_influence": float(cfg.clothes_physics_influence),
    }
    for prop_name, coll_name in STANDARD_COLLECTION_TOGGLES:
        fields[prop_name] = coll_name in visible
    return fields


def dialog_fields_to_rig_config(
    fields: Mapping[str, Any],
    *,
    existing_widget_overrides: Mapping[str, Dict[str, Any]] | None = None,
) -> RigConfig:
    """Convert flat dialog field values back into a ``RigConfig`` (pure Python)."""
    visible: List[str] = [
        coll_name for prop_name, coll_name in STANDARD_COLLECTION_TOGGLES if bool(fields.get(prop_name, False))
    ]
    return RigConfig(
        widget_pack_id=str(fields.get("widget_pack_id", "default_genshin") or "default_genshin"),
        use_arm_ik_poles=bool(fields.get("use_arm_ik_poles", False)),
        use_leg_ik_poles=bool(fields.get("use_leg_ik_poles", False)),
        arm_ik_fk_default=float(fields.get("arm_ik_fk_default", 0.0)),
        leg_ik_fk_default=float(fields.get("leg_ik_fk_default", 0.0)),
        allow_arm_ik_stretch=bool(fields.get("allow_arm_ik_stretch", False)),
        allow_leg_ik_stretch=bool(fields.get("allow_leg_ik_stretch", False)),
        arm_ik_parent=int(fields.get("arm_ik_parent", 1)),
        leg_ik_parent=int(fields.get("leg_ik_parent", 1)),
        pole_parent=int(fields.get("pole_parent", 1)),
        head_follow_default=float(fields.get("head_follow_default", 1.0)),
        neck_follow_default=float(fields.get("neck_follow_default", 1.0)),
        use_head_tracker=bool(fields.get("use_head_tracker", False)),
        enable_finger_ik=bool(fields.get("enable_finger_ik", True)),
        enable_auto_shoulders=bool(fields.get("enable_auto_shoulders", True)),
        auto_shoulder_strength=float(fields.get("auto_shoulder_strength", 0.4)),
        enable_wrist_twist=bool(fields.get("enable_wrist_twist", True)),
        add_children_of_constraints=bool(fields.get("add_children_of_constraints", True)),
        set_up_lighting_panel=bool(fields.get("set_up_lighting_panel", True)),
        enable_hair_clothes_physics=bool(fields.get("enable_hair_clothes_physics", False)),
        hair_physics_influence=float(fields.get("hair_physics_influence", 0.7)),
        clothes_physics_influence=float(fields.get("clothes_physics_influence", 0.4)),
        default_visible_collections=tuple(visible),
        widget_overrides={k: dict(v) for k, v in (existing_widget_overrides or {}).items()},
    )


try:
    import bpy
    from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, StringProperty
    from bpy.types import Operator
except ImportError:
    bpy = None

if bpy is not None:
    _WIDGET_PACK_ENUM_CACHE: List[Tuple[str, str, str]] = []
    _SHADER_ENUM_CACHE: List[Tuple[str, str, str]] = []

    def _widget_pack_items(self, context):
        global _WIDGET_PACK_ENUM_CACHE
        hub = get_registry_hub()
        items = [
            (wp.id, wp.display_name, f"Widget Pack: {wp.id}")
            for wp in hub.widget_packs.values()
        ]
        if not items:
            items = [("default_genshin", "Genshin Default (RootShape)", "Default Genshin bone shapes")]
        _WIDGET_PACK_ENUM_CACHE = items
        return _WIDGET_PACK_ENUM_CACHE

    def _shader_items_for_selected_game(self, context):
        global _SHADER_ENUM_CACHE
        hub = get_registry_hub()
        game_id = getattr(context.scene, "game_type_dropdown", "GENSHIN_IMPACT") if context and context.scene else "GENSHIN_IMPACT"
        items = [
            (s.id, s.display_name, f"{s.game_id}: {s.display_name}")
            for s in hub.shaders_for_game(game_id)
        ]
        if not items:
            items = [("default", "Default", "Default shader")]
        _SHADER_ENUM_CACHE = items
        return _SHADER_ENUM_CACHE

    class GACHA_OT_OpenGlobalSettings(Operator):
        """Configure default rig options, active bone collections, widget packs, shader defaults, and extensions"""

        bl_idname = "gacha.open_global_settings"
        bl_label = "Gacha Setup Settings"
        bl_options = {"REGISTER"}

        active_tab: EnumProperty(
            name="Section",
            items=[
                ("RIG", "Rig Defaults", "Default Rigify options, bone shapes, and visible collections"),
                ("SHADERS", "Shader Defaults", "Preferred shader and protected user default overrides"),
                ("EXTENSIONS", "Extensions", "Manage external addons and local extension packs"),
            ],
            default="RIG",
        )
        widget_pack_id: EnumProperty(
            name="Bone Shapes",
            description="Unified bone-shape WidgetPack applied to all humanoid rigs",
            items=_widget_pack_items,
        )
        use_arm_ik_poles: BoolProperty(name="Arm Pole Vectors", default=False)
        use_leg_ik_poles: BoolProperty(name="Leg Pole Vectors", default=False)
        arm_ik_fk_default: FloatProperty(name="Arm IK/FK (0=IK, 1=FK)", min=0.0, max=1.0, default=0.0, subtype="FACTOR")
        leg_ik_fk_default: FloatProperty(name="Leg IK/FK (0=IK, 1=FK)", min=0.0, max=1.0, default=0.0, subtype="FACTOR")
        allow_arm_ik_stretch: BoolProperty(name="Arm IK Stretch", default=False)
        allow_leg_ik_stretch: BoolProperty(name="Leg IK Stretch", default=False)
        arm_ik_parent: IntProperty(name="Arm IK Parent", min=1, max=6, default=1)
        leg_ik_parent: IntProperty(name="Leg IK Parent", min=1, max=6, default=1)
        pole_parent: IntProperty(name="Pole Parent", min=1, max=6, default=1)
        head_follow_default: FloatProperty(name="Head Follow", min=0.0, max=1.0, default=1.0, subtype="FACTOR")
        neck_follow_default: FloatProperty(name="Neck Follow", min=0.0, max=1.0, default=1.0, subtype="FACTOR")
        use_head_tracker: BoolProperty(name="Use Head Tracker", default=False)
        enable_finger_ik: BoolProperty(name="Enable Finger IK", default=True)
        enable_auto_shoulders: BoolProperty(name="Auto Shoulders", default=True)
        auto_shoulder_strength: FloatProperty(name="Shoulder Strength", min=0.0, max=1.0, default=0.4, subtype="FACTOR")
        enable_wrist_twist: BoolProperty(name="Wrist Twist", default=True)
        add_children_of_constraints: BoolProperty(name="Child Of Constraints", default=True)
        set_up_lighting_panel: BoolProperty(name="Set Up Lighting Panel", default=True)
        enable_hair_clothes_physics: BoolProperty(name="Hair & Clothes Physics", default=False)
        hair_physics_influence: FloatProperty(name="Hair Influence", min=0.0, max=1.0, default=0.7, subtype="FACTOR")
        clothes_physics_influence: FloatProperty(name="Clothes Influence", min=0.0, max=1.0, default=0.4, subtype="FACTOR")

        # Default visible bone collection toggles
        coll_face: BoolProperty(name="Face", default=True)
        coll_torso_ik: BoolProperty(name="Torso (IK)", default=True)
        coll_torso_tweak: BoolProperty(name="Torso (Tweak)", default=False)
        coll_fingers: BoolProperty(name="Fingers", default=True)
        coll_arm_l_ik: BoolProperty(name="Arm.L (IK)", default=True)
        coll_arm_l_fk: BoolProperty(name="Arm.L (FK)", default=False)
        coll_arm_r_ik: BoolProperty(name="Arm.R (IK)", default=True)
        coll_arm_r_fk: BoolProperty(name="Arm.R (FK)", default=False)
        coll_leg_l_ik: BoolProperty(name="Leg.L (IK)", default=True)
        coll_leg_l_fk: BoolProperty(name="Leg.L (FK)", default=False)
        coll_leg_r_ik: BoolProperty(name="Leg.R (IK)", default=True)
        coll_leg_r_fk: BoolProperty(name="Leg.R (FK)", default=False)
        coll_hair: BoolProperty(name="Hair", default=False)
        coll_clothes: BoolProperty(name="Clothes", default=False)
        coll_weapon: BoolProperty(name="Weapon", default=False)
        coll_root: BoolProperty(name="Root", default=True)
        coll_lighting: BoolProperty(name="Lighting", default=True)
        coll_other: BoolProperty(name="Other", default=False)

        preferred_shader_id: EnumProperty(
            name="Default Shader",
            description="Select default shader for the currently selected game",
            items=_shader_items_for_selected_game,
        )

        def invoke(self, context, event):
            store = UserConfigStore()
            cfg = store.load_rig_config()
            for key, val in rig_config_to_dialog_fields(cfg).items():
                if hasattr(self, key):
                    try:
                        setattr(self, key, val)
                    except Exception:
                        pass
            game_id = getattr(context.scene, "game_type_dropdown", "GENSHIN_IMPACT")
            pref = store.get_preferred_shader(game_id)
            if pref:
                try:
                    self.preferred_shader_id = pref
                except Exception:
                    pass
            return context.window_manager.invoke_props_dialog(self, width=480)

        def execute(self, context):
            store = UserConfigStore()
            existing = store.load_rig_config()
            fields = {
                key: getattr(self, key)
                for key in rig_config_to_dialog_fields(existing)
                if hasattr(self, key)
            }
            new_cfg = dialog_fields_to_rig_config(fields, existing_widget_overrides=existing.widget_overrides)
            store.save_rig_config(new_cfg)

            game_id = getattr(context.scene, "game_type_dropdown", "GENSHIN_IMPACT")
            if self.preferred_shader_id and self.preferred_shader_id != "default":
                store.set_preferred_shader(game_id, self.preferred_shader_id)

            self.report({"INFO"}, "Saved Gacha Setup global defaults.")
            return {"FINISHED"}

        def draw(self, context):
            layout = self.layout
            layout.row(align=True).prop(self, "active_tab", expand=True)
            layout.separator(factor=0.5)

            if self.active_tab == "RIG":
                box_shapes = layout.box()
                box_shapes.label(text="Bone Shapes & Rig Behavior", icon="BONE_DATA")
                box_shapes.prop(self, "widget_pack_id")

                row_poles = box_shapes.row(align=True)
                row_poles.prop(self, "use_arm_ik_poles")
                row_poles.prop(self, "use_leg_ik_poles")

                row_ikfk = box_shapes.row(align=True)
                row_ikfk.prop(self, "arm_ik_fk_default", slider=True)
                row_ikfk.prop(self, "leg_ik_fk_default", slider=True)

                row_stretch = box_shapes.row(align=True)
                row_stretch.prop(self, "allow_arm_ik_stretch")
                row_stretch.prop(self, "allow_leg_ik_stretch")

                row_parents = box_shapes.row(align=True)
                row_parents.prop(self, "arm_ik_parent")
                row_parents.prop(self, "leg_ik_parent")
                row_parents.prop(self, "pole_parent")

                row_head = box_shapes.row(align=True)
                row_head.prop(self, "head_follow_default", slider=True)
                row_head.prop(self, "neck_follow_default", slider=True)
                box_shapes.prop(self, "use_head_tracker")

                row_feat = box_shapes.row(align=True)
                row_feat.prop(self, "enable_finger_ik")
                row_feat.prop(self, "enable_auto_shoulders")
                row_feat.prop(self, "enable_wrist_twist")
                if self.enable_auto_shoulders:
                    box_shapes.prop(self, "auto_shoulder_strength", slider=True)

                row_misc = box_shapes.row(align=True)
                row_misc.prop(self, "add_children_of_constraints")
                row_misc.prop(self, "set_up_lighting_panel")

                box_phys = layout.box()
                box_phys.prop(self, "enable_hair_clothes_physics")
                if self.enable_hair_clothes_physics:
                    row_phys = box_phys.row(align=True)
                    row_phys.prop(self, "hair_physics_influence", slider=True)
                    row_phys.prop(self, "clothes_physics_influence", slider=True)

                box_colls = layout.box()
                box_colls.label(text="Default Visible Bone Collections", icon="OUTLINER_COLLECTION")
                grid = box_colls.grid_flow(columns=3, align=True)
                for prop_name, _coll_name in STANDARD_COLLECTION_TOGGLES:
                    grid.prop(self, prop_name)

                layout.operator("gacha.reset_rig_defaults", text="Reset Rig Defaults", icon="LOOP_BACK")

            elif self.active_tab == "SHADERS":
                game_id = getattr(context.scene, "game_type_dropdown", "GENSHIN_IMPACT")
                box_shd = layout.box()
                box_shd.label(text=f"Active Game: {game_id}", icon="SHADING_RENDERED")
                box_shd.prop(self, "preferred_shader_id")
                box_shd.label(text="Overrides are saved outside the addon dir.", icon="INFO")

                store = UserConfigStore()
                locked = [ov for ov in store.load_shader_defaults() if ov.locked]
                box_locks = layout.box()
                box_locks.label(text=f"Locked User Overrides ({len(locked)})", icon="LOCKED")
                for ov in locked[:8]:
                    box_locks.label(text=f"{ov.game_id} / {ov.target_socket} = {ov.value}")
                if not locked:
                    box_locks.label(text="No locked overrides saved yet.")

            else:
                hub = get_registry_hub()
                box_ext = layout.box()
                box_ext.label(text="Extensions & Local Packs", icon="PLUGIN")
                row_btn = box_ext.row(align=True)
                row_btn.operator("gacha.open_extensions_folder", text="Open Folder", icon="FILE_FOLDER")
                row_btn.operator("gacha.reload_extensions", text="Reload Extensions", icon="FILE_REFRESH")

                exts = hub.list_extensions()
                if exts:
                    for eid in exts:
                        box_ext.label(text=eid, icon="CHECKMARK")
                else:
                    box_ext.label(text="No external extensions loaded.")

    class GACHA_OT_ResetRigDefaults(Operator):
        """Reset saved RigConfig back to built-in defaults (Genshin bone shapes)"""

        bl_idname = "gacha.reset_rig_defaults"
        bl_label = "Reset Rig Defaults"

        def execute(self, context):
            UserConfigStore().save_rig_config(RigConfig())
            self.report({"INFO"}, "Rig defaults reset to built-in Genshin defaults.")
            return {"FINISHED"}

    class GACHA_OT_OpenExtensionsFolder(Operator):
        """Create (if needed) and open the local extensions folder"""

        bl_idname = "gacha.open_extensions_folder"
        bl_label = "Open Extensions Folder"

        def execute(self, context):
            ext_dir = get_default_extensions_dir()
            ext_dir.mkdir(parents=True, exist_ok=True)
            bpy.ops.wm.path_open(filepath=str(ext_dir))
            return {"FINISHED"}

    class GACHA_OT_ReloadExtensions(Operator):
        """Reload all local extension packs from the user extensions directory"""

        bl_idname = "gacha.reload_extensions"
        bl_label = "Reload Extensions"

        def execute(self, context):
            loader = ExtensionLoader()
            statuses = loader.reload_all()
            ok = sum(1 for s in statuses if s.loaded)
            failed = len(statuses) - ok
            self.report({"INFO"}, f"Reloaded extensions: {ok} loaded, {failed} failed.")
            return {"FINISHED"}

    class GACHA_OT_SaveShaderDefaultLock(Operator):
        """Save a protected (locked=True) shader default override to user_config/shader_defaults.json"""

        bl_idname = "gacha.save_shader_default_lock"
        bl_label = "Lock Shader Default"

        game_id: StringProperty(name="Game ID", default="GENSHIN_IMPACT")
        shader_id: StringProperty(name="Shader ID", default="")
        target_socket: StringProperty(name="Target Socket", default="")
        value_json: StringProperty(name="Value (JSON)", default="0.0")
        locked: BoolProperty(name="Locked", default=True)

        def execute(self, context):
            import json

            if not self.target_socket:
                self.report({"ERROR"}, "target_socket is required.")
                return {"CANCELLED"}
            try:
                val = json.loads(self.value_json)
            except Exception:
                val = self.value_json

            store = UserConfigStore()
            ov_id = f"user_{self.game_id}_{self.shader_id}_{self.target_socket}".lower().replace(" ", "_")
            existing = [ov for ov in store.load_shader_defaults() if ov.id != ov_id]
            existing.append(
                ShaderDefaultOverride(
                    id=ov_id,
                    game_id=self.game_id.upper(),
                    shader_id=self.shader_id,
                    target_socket=self.target_socket,
                    value=val,
                    locked=bool(self.locked),
                    priority=100,
                    source="user",
                )
            )
            store.save_shader_defaults(existing)
            self.report({"INFO"}, f"Saved locked default for '{self.target_socket}'.")
            return {"FINISHED"}

    CLASSES = (
        GACHA_OT_OpenGlobalSettings,
        GACHA_OT_ResetRigDefaults,
        GACHA_OT_OpenExtensionsFolder,
        GACHA_OT_ReloadExtensions,
        GACHA_OT_SaveShaderDefaultLock,
    )

    def register():
        for cls in CLASSES:
            bpy.utils.register_class(cls)

    def unregister():
        for cls in reversed(CLASSES):
            try:
                bpy.utils.unregister_class(cls)
            except Exception:
                pass
