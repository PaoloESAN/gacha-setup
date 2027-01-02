"""Per-character settings and lighting controls for Silver Palace (SP) in the Item tab."""

import math
import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty
from bpy.types import Operator, Panel

from setup_wizard.domain.game_types import GameType
from setup_wizard.ui.character_settings_utils import (
    ensure_character_node_trees_isolated,
    get_character_materials,
    is_game_armature,
    resolve_settings_armature,
    _iter_rig_meshes,
)
from setup_wizard.sp_shader import special_parts
from setup_wizard.utilities.new_lights import draw_lights_plus


SP_PRESETS = (
    ("0", "Default", "Default Silver Palace Lighting"),
    ("1", "Sunrise", "Warm Sunrise Tone"),
    ("2", "Day", "Bright Daylight"),
    ("3", "Sunset", "Golden Sunset Tone"),
    ("4", "Night", "Cool Victorian Night Tone"),
    ("5", "Rainy", "Soft Overcast / Rainy Tone"),
    ("6", "Custom", "Custom Colors"),
)

# (Ambient, Light, Shadow, Rim Lit, Rim Shadow)
SP_PRESET_COLORS = {
    "0": (
        (1.0, 1.0, 1.0, 1.0),
        (1.0, 1.0, 1.0, 1.0),
        (0.76, 0.72, 0.80, 1.0),
        (1.0, 0.96, 0.92, 1.0),
        (0.74, 0.70, 0.82, 1.0),
    ),
    "1": (
        (1.0, 0.90, 0.84, 1.0),
        (1.0, 0.88, 0.76, 1.0),
        (0.76, 0.70, 0.84, 1.0),
        (1.0, 0.84, 0.68, 1.0),
        (0.80, 0.72, 0.88, 1.0),
    ),
    "2": (
        (1.0, 1.0, 1.0, 1.0),
        (1.04, 1.02, 0.98, 1.0),
        (0.84, 0.88, 0.96, 1.0),
        (1.0, 1.0, 0.96, 1.0),
        (0.84, 0.90, 0.98, 1.0),
    ),
    "3": (
        (0.96, 0.78, 0.68, 1.0),
        (1.0, 0.74, 0.56, 1.0),
        (0.62, 0.50, 0.70, 1.0),
        (1.0, 0.70, 0.48, 1.0),
        (0.66, 0.52, 0.76, 1.0),
    ),
    "4": (
        (0.68, 0.76, 0.94, 1.0),
        (0.76, 0.84, 1.0, 1.0),
        (0.44, 0.50, 0.72, 1.0),
        (0.68, 0.82, 1.0, 1.0),
        (0.46, 0.56, 0.82, 1.0),
    ),
    "5": (
        (0.86, 0.90, 0.96, 1.0),
        (0.88, 0.92, 0.96, 1.0),
        (0.68, 0.74, 0.84, 1.0),
        (0.84, 0.90, 0.96, 1.0),
        (0.66, 0.74, 0.86, 1.0),
    ),
}

_is_syncing_sp_props = False


def _redraw_view3d():
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                area.tag_redraw()


def _global_nodes(materials):
    return [
        node
        for mat in materials
        if mat and mat.use_nodes and mat.node_tree
        for node in mat.node_tree.nodes
        if node.type == "GROUP"
        and node.node_tree
        and "global material properties" in node.node_tree.name.lower()
    ]


def _get_gmp_output(tree):
    if not tree:
        return None
    return tree.nodes.get("Global Properties") or tree.nodes.get("Group Output")


def prepare_sp_character_settings(arm, materials):
    if not arm or not materials:
        return None
    from ..sp_shader.integration import controller
    if controller(materials):
        return None
    ensure_character_node_trees_isolated(arm, materials)
    nodes = _global_nodes(materials)
    if not nodes:
        return None
    tree = nodes[0].node_tree
    for n in nodes:
        n.node_tree = tree
    return tree


def _apply_sp_preset(tree, preset_key):
    colors = SP_PRESET_COLORS.get(str(preset_key))
    if not colors or not tree:
        return
    out = _get_gmp_output(tree)
    if not out:
        return
    socket_names = ("Ambient Colour", "Light Colour", "Shadow Colour", "Rim Lit", "Rim Shadow")
    for s_name, col in zip(socket_names, colors):
        sock = out.inputs.get(s_name)
        if sock and not sock.is_linked:
            sock.default_value = col
    tree.update_tag()


def _on_sp_lighting_control_type_update(self, context):
    if _is_syncing_sp_props:
        return
    arm = resolve_settings_armature(context)
    if not arm:
        return
    ctrl_type = getattr(self, "sp_lighting_control_type", "PANEL")
    arm["sp_lighting_control_type"] = ctrl_type
    _, mats = get_character_materials(context, arm)
    tree = prepare_sp_character_settings(arm, mats)
    try:
        from setup_wizard.character_rig_setup.lighting_panel_setup import (
            connect_nte_lighting_panel,
            disconnect_nte_lighting_panel,
            set_lighting_panel_visibility,
        )
        if ctrl_type == "PANEL":
            connect_nte_lighting_panel(target_materials=mats or None)
            set_lighting_panel_visibility(arm, True)
        else:
            disconnect_nte_lighting_panel(target_materials=mats or None)
            set_lighting_panel_visibility(arm, False)
            if tree and getattr(self, "sp_lighting_preset", "0") != "6":
                _apply_sp_preset(tree, self.sp_lighting_preset)
    except Exception as exc:
        print(f"[SP SETTINGS] Lighting control switch notice: {exc}")
    _redraw_view3d()


def _on_sp_preset_update(self, context):
    if _is_syncing_sp_props:
        return
    arm = resolve_settings_armature(context)
    if not arm:
        return
    arm["sp_lighting_preset"] = str(self.sp_lighting_preset)
    _, mats = get_character_materials(context, arm)
    tree = prepare_sp_character_settings(arm, mats)
    if tree and self.sp_lighting_preset != "6":
        _apply_sp_preset(tree, self.sp_lighting_preset)
    _redraw_view3d()


def _get_gn_outline_thickness(mod):
    if mod.type == "SOLIDIFY":
        return float(mod.thickness)
    ng = getattr(mod, "node_group", None)
    if ng and hasattr(ng, "interface"):
        for item in ng.interface.items_tree:
            if getattr(item, "item_type", "") == "SOCKET" and getattr(item, "in_out", "") == "INPUT" and item.name == "Outline Thickness":
                ident = getattr(item, "identifier", "")
                if not ident:
                    break
                if hasattr(mod, "properties") and hasattr(mod.properties, "inputs"):
                    sock = getattr(mod.properties.inputs, ident, None)
                    if sock is not None and hasattr(sock, "value"):
                        try:
                            return float(sock.value)
                        except Exception:
                            pass
                try:
                    return float(mod[ident])
                except Exception:
                    pass
    return 0.0005


def _set_gn_outline_thickness(mod, value):
    if mod.type == "SOLIDIFY":
        mod.thickness = float(value)
        return
    ng = getattr(mod, "node_group", None)
    if ng and hasattr(ng, "interface"):
        for item in ng.interface.items_tree:
            if getattr(item, "item_type", "") == "SOCKET" and getattr(item, "in_out", "") == "INPUT" and item.name == "Outline Thickness":
                ident = getattr(item, "identifier", "")
                if not ident:
                    return
                if hasattr(mod, "properties") and hasattr(mod.properties, "inputs"):
                    sock = getattr(mod.properties.inputs, ident, None)
                    if sock and hasattr(sock, "value"):
                        try:
                            sock.value = float(value)
                            return
                        except Exception:
                            pass
                try:
                    mod[ident] = float(value)
                except Exception:
                    pass
                return


def _get_outline_thickness(self):
    """Display friendly 0.50..2.00 scale in UI (maps 1:1 to 0.0005..0.0020m in Geometry Nodes)."""
    for mesh in _iter_rig_meshes(self):
        mod = mesh.modifiers.get("SP Outlines")
        if mod:
            return _get_gn_outline_thickness(mod) * 1000.0
    return 0.5


def _set_outline_thickness(self, value):
    """Convert UI 0.50..2.00 scale to 0.0005..0.0020m on all SP Outlines modifiers."""
    v = max(0.0, float(value)) * 0.001
    for mesh in _iter_rig_meshes(self):
        mod = mesh.modifiers.get("SP Outlines")
        if mod:
            _set_gn_outline_thickness(mod, v)
            mesh.update_tag()
    _redraw_view3d()


def _on_sp_outlines_toggle(self, context):
    arm = resolve_settings_armature(context)
    if not arm:
        return
    enabled = bool(self.sp_enable_outlines)
    for mesh in _iter_rig_meshes(arm):
        mod = mesh.modifiers.get("SP Outlines")
        if mod:
            mod.show_viewport = enabled
            mod.show_render = enabled
    _redraw_view3d()


def _sync_sp_scene_props(scene, arm):
    global _is_syncing_sp_props
    if not arm or not scene:
        return
    _is_syncing_sp_props = True
    try:
        saved_ct = arm.get("sp_lighting_control_type")
        if saved_ct in ("PANEL", "THIS_PANEL") and getattr(scene, "sp_lighting_control_type", None) != saved_ct:
            scene.sp_lighting_control_type = saved_ct
        saved_pr = arm.get("sp_lighting_preset")
        if saved_pr in SP_PRESET_COLORS or saved_pr == "6":
            if getattr(scene, "sp_lighting_preset", None) != saved_pr:
                scene.sp_lighting_preset = saved_pr
    finally:
        _is_syncing_sp_props = False


# New shader materials read the local controller, independently of the legacy scene enum.
SP_HOURS = (16., 6.2, 12., 18.3, 23.)
SP_LOCAL_PRESETS = [
    (key, name, description, i)
    for i, ((key, name, _), description) in enumerate(zip(SP_PRESETS, (
        "16:00 · clear", "06:12 · sunrise", "12:00 · day", "18:18 · sunset",
        "23:00 · night", "Rain at the current hour", "Adjust the hour and rain manually",
    )))
]


def _local_mode(ctrl):
    if ctrl.get("_sp_custom_time") or ctrl.get("SP_Daylight") != 1.:
        return 6
    rain = ctrl.get("SP_Rain", 0.)
    if rain == 1.:
        return 5
    if rain == 0.:
        return next((i for i, h in enumerate(SP_HOURS)
                     if abs(ctrl.get("SP_Hour", -1.) - h) < .0001), 6)
    return 6


def _set_local_mode(ctrl, mode):
    if not all(key in ctrl for key in ("SP_Daylight", "SP_Hour", "SP_Rain")):
        return
    ctrl["_sp_custom_time"] = mode == 6
    ctrl["SP_Daylight"] = 1.
    if mode < len(SP_HOURS):
        ctrl["SP_Hour"] = SP_HOURS[mode]
        ctrl["SP_Rain"] = 0.
    elif mode == 5:
        ctrl["SP_Rain"] = 1.
    ctrl.update_tag()
    _redraw_view3d()


class SP_OT_UpdateEyes(Operator):
    """Update corneal reflections on this character without replacing its materials"""
    bl_idname = "silver_palace.update_eyes"
    bl_label = "Update Eye Reflections"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        from ..sp_shader import cornea
        arm = resolve_settings_armature(context)
        ctrl = arm.get("_sp_control") if arm else None
        if not ctrl or not cornea.install(ctrl):
            self.report({"WARNING"}, "No compatible SP Eyes group found for this character")
            return {"CANCELLED"}
        ctrl.update_tag()
        _redraw_view3d()
        return {"FINISHED"}


class SP_OT_AddBlush(Operator):
    """Add animatable blush to the selected SP character without resetting its lighting"""
    bl_idname = "silver_palace.add_blush"
    bl_label = "Add Blush"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        from ..sp_shader import blush
        arm = resolve_settings_armature(context)
        ctrl = arm.get("_sp_control") if arm else None
        if not ctrl or not blush.install(ctrl):
            self.report({"WARNING"}, "Select a Silver Palace character that uses the New shader")
            return {"CANCELLED"}
        ctrl.update_tag()
        _redraw_view3d()
        return {"FINISHED"}


class SP_OT_UpdateShadows(Operator):
    """Match Material Preview to the scene and update this character’s shadows and neck shading"""
    bl_idname = "silver_palace.update_shadows"
    bl_label = "Update Shadows & Neck"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        from ..sp_shader.integration import source_meshes
        from ..sp_shader.shadows import configure_goo, configure_preview, configure_sun, setup_neck
        arm = resolve_settings_armature(context)
        ctrl = arm.get("_sp_control") if arm else None
        if not ctrl:
            return {"CANCELLED"}
        sun = ctrl.get("_sp_sun")
        if sun:
            configure_sun(sun.data)
        configure_preview(context.scene, context.screen)
        configure_goo(context.scene, arm)
        meshes = list(source_meshes(context, arm))
        count = setup_neck(ctrl, meshes)
        from ..sp_shader.boots import apply
        for mat in {s.material for o in meshes for s in o.material_slots}:
            if mat and mat.get("_sp_control") == ctrl:
                apply(mat)
        if not count:
            self.report({"WARNING"}, "Preview updated. No matching SP face and skin boundary found")
        else:
            self.report({"INFO"}, f"Shadows updated. Blended {count} face vertices")
        _redraw_view3d()
        return {"FINISHED"}


class SP_OT_TimePreset(Operator):
    """Set the local time without changing rain or surface wetness"""
    bl_idname = "silver_palace.time_preset"
    bl_label = "Set Silver Palace Time"
    bl_options = {"REGISTER", "UNDO"}

    hour: FloatProperty(name="Hour", min=0.0, max=24.0, default=16.0)

    def execute(self, context):
        arm = resolve_settings_armature(context)
        ctrl = arm.get("_sp_control") if arm else None
        if not ctrl:
            return {"CANCELLED"}
        ctrl["SP_Daylight"] = 1.0
        ctrl["_sp_custom_time"] = False
        ctrl["SP_Hour"] = self.hour
        ctrl.update_tag()
        _redraw_view3d()
        return {"FINISHED"}


def _outlines(arm):
    for mesh in _iter_rig_meshes(arm):
        mod = mesh.modifiers.get("SP Outlines")
        if mod:
            yield mod


def _get_visible(arm):
    return any(mod.show_render for mod in _outlines(arm))


def _set_visible(arm, value):
    for mod in _outlines(arm):
        mod.show_render = mod.show_viewport = value
    _redraw_view3d()


def _get_outlines_viewport(arm):
    return any(mod.show_viewport for mod in _outlines(arm))


def _set_outlines_viewport(arm, value):
    for mod in _outlines(arm):
        mod.show_viewport = value
    _redraw_view3d()


def _get_rain_enabled(arm):
    from ..sp_shader.optimize import is_rain_enabled
    return is_rain_enabled(arm)


def _set_rain_enabled(arm, value):
    from ..sp_shader.optimize import set_rain_enabled
    set_rain_enabled(arm, bool(value))
    _redraw_view3d()


def _get_hair_shadows(arm):
    from ..sp_shader.shadows import face_hair_shadows
    return face_hair_shadows(arm) is not False


def _set_hair_shadows(arm, value):
    from ..sp_shader.shadows import set_face_hair_shadows
    set_face_hair_shadows(arm, value)
    _redraw_view3d()


def _draw_sp_shader(layout, arm, ctrl, is_anim):
    def slider(box, prop, text):
        box.prop(ctrl, f'["SP_{prop}"]', text=text, slider=True)

    col = layout.column()
    col.enabled = not is_anim

    light = col.box()
    light.label(text="Lighting Mode", icon="LIGHT_SUN")
    light.prop(ctrl, "sp_local_lighting_mode", text="")
    slider(light, "Daylight", "Outdoor Lighting")
    row = light.row()
    row.enabled = ctrl["SP_Daylight"] > 0
    slider(row, "Hour", "Hour")
    slider(light, "Exposure", "Exposure")
    slider(light, "Rim_Gain", "Rim Light")
    slider(light, "Key_Intensity", "Key Light")
    slider(light, "Ambient", "Ambient Light")

    if "SP_Blush" in ctrl:
        face = col.box()
        face.label(text="Face", icon="FACESEL")
        slider(face, "Blush", "Blush")
        face.prop(ctrl, '["SP_Blush_Color"]', text="Tint")
        slider(face, "Blush_Size", "Size")
        slider(face, "Blush_Nose", "Nose")

    if "SP_Eye_Reflection" in ctrl and "SP_Eye_Catchlights" in ctrl:
        eyes = col.box()
        eyes.label(text="Eyes", icon="HIDE_OFF")
        slider(eyes, "Eye_Reflection", "Eye Reflections")
        slider(eyes, "Eye_Catchlights", "Catchlights")

    weather = col.box()
    weather.label(text="Weather", icon="WORLD")
    weather.prop(arm, "sp_rain_enabled", text="Enable Rain / Wetness Shader")
    w_col = weather.column(align=True)
    w_col.enabled = ctrl["SP_Daylight"] > 0 and arm.sp_rain_enabled
    slider(w_col, "Rain", "Rain")
    slider(w_col, "Residual_Wetness", "Residual Wetness")
    slider(w_col, "Drops", "Droplets")
    if ctrl["SP_Daylight"] <= 0:
        col.label(text="Enable outdoor lighting for rain", icon="INFO")

    hair = col.box()
    hair.label(text="Hair", icon="CURVES")
    hair.prop(ctrl, '["SP_Hair_Transparency"]', text="Hair Transparency")
    row = hair.row()
    row.enabled = bool(ctrl["SP_Hair_Transparency"])
    slider(row, "Fringe", "Fringe Fade")

    if any(_outlines(arm)):
        outline = col.box()
        outline.prop(arm, "sp_outlines_visible", text="Outlines")
        if arm.sp_outlines_visible:
            outline.prop(arm, "sp_outlines_viewport", text="Show in Viewport")
            outline.prop(arm, "sp_outline_thickness", text="Thickness", slider=True)
            slider(outline, "Power_State", "Power Tint")

    if "SP_Silk" in ctrl:
        slider(col, "Silk", "Silk")
    if "SP_Effect_Speed" in ctrl:
        effects = col.box()
        effects.label(text="Animated Effects", icon="LIGHT")
        for key, label in (("Fire", "Fire"), ("Glow", "Orbs & Energy")):
            if f"SP_{key}_On" in ctrl:
                effects.prop(ctrl, f'["SP_{key}_On"]', text=label)
                row = effects.row()
                row.enabled = bool(ctrl[f"SP_{key}_On"])
                slider(row, key, label + " Strength")
        slider(effects, "Effect_Speed", "Animation Speed")
    elif "SP_Fire" in ctrl:
        slider(col, "Fire", "Embers")
    for key in special_parts.shown(ctrl):
        slider(col, "Show_" + key, key)
    col.operator("silver_palace.reset_character_settings", icon="LOOP_BACK")


class SP_OT_ResetCharacterSettings(Operator):
    bl_idname = "silver_palace.reset_character_settings"
    bl_label = "Reset SP Settings"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        arm = resolve_settings_armature(context)
        if not arm:
            return {"CANCELLED"}
        ctrl = arm.get("_sp_control")
        if ctrl:
            from ..sp_shader.control import initialize
            initialize(ctrl, ctrl["_sp_character"], reset=True)
            ctrl["_sp_custom_time"] = False
            if "SP_Eye_Reflection" in ctrl:
                from ..sp_shader import cornea
                cornea.initialize(ctrl, reset=True)
            if "SP_Blush" in ctrl:
                from ..sp_shader import blush
                blush.initialize(ctrl, reset=True)
            if ctrl.get("_sp_sun"):
                ctrl["_sp_sun"].data.angle = math.radians(3)
            for key in ("SP_Fire", "SP_Silk"):
                if key in ctrl:
                    ctrl[key] = 1.0
            from ..sp_shader import glow
            glow.initialize(ctrl, [key for key in glow.PROPS if key in ctrl], reset=True)
            ctrl.update_tag()
            arm.sp_outlines_visible = True
            arm.sp_face_hair_shadows = True
            arm.sp_outline_thickness = 0.5
            _redraw_view3d()
            return {"FINISHED"}
        _, mats = get_character_materials(context, arm)
        tree = prepare_sp_character_settings(arm, mats)
        if tree:
            _apply_sp_preset(tree, "0")
            out = _get_gmp_output(tree)
            if out:
                defaults = {
                    "Use Fresnel": 0.0,
                    "Fresnel Color": (1.0, 1.0, 1.0, 1.0),
                    "Fresnel Strength": 0.35,
                    "Rim Intensity": 0.0,
                    "Rim Color": (1.0, 1.0, 1.0, 1.0),
                    "Shadow Smoothness": 0.045,
                    "Specular Intensity": 1.0,
                    "Saturation": 1.05,
                    "Brightness": 1.0,
                    "Outline Color": (0.03, 0.025, 0.035, 1.0),
                    "Outline Tint Strength": 0.82,
                }
                for k, v in defaults.items():
                    sock = out.inputs.get(k)
                    if sock and not sock.is_linked:
                        sock.default_value = v
        context.scene.sp_lighting_preset = "0"
        context.scene.sp_enable_outlines = True
        arm.sp_outline_thickness = 0.5
        return {"FINISHED"}


def _draw_sockets(layout, node, names):
    if not node:
        return
    for name in names:
        sock = node.inputs.get(name)
        if sock and not sock.is_linked:
            layout.prop(sock, "default_value", text=name, slider=(sock.type == "VALUE"))


def draw_sp_character_settings(layout, context):
    """Read-only UI draw (NEVER mutate ID/scene data inside Panel.draw!)."""
    scene = context.scene
    arm, mats = get_character_materials(context)
    if not arm:
        return

    nodes = _global_nodes(mats)
    tree = nodes[0].node_tree if nodes else None
    out = _get_gmp_output(tree) if tree else None

    # 0. Animate Mode (fast playback: lightweight materials, no outlines)
    from setup_wizard.ui.settings_engine.bindings import (
        draw_animate_mode_button,
        draw_hair_clothes_physics_section,
        is_settings_category_visible,
    )
    is_anim = draw_animate_mode_button(layout, context, arm)

    ctrl = arm.get("_sp_control")
    if ctrl:
        if is_settings_category_visible("lighting") or is_settings_category_visible("shader") or is_settings_category_visible("face"):
            _draw_sp_shader(layout, arm, ctrl, is_anim)
        if is_settings_category_visible("lighting"):
            draw_lights_plus(layout, context)
        draw_hair_clothes_physics_section(layout, context)
        return

    # 1. Lighting Type (Light Panel vs This Panel) & Lighting Mode Presets
    from setup_wizard.character_rig_setup.lighting_panel_setup import armature_has_lighting_panel
    has_lp = bool(arm and armature_has_lighting_panel(arm))
    is_lp_mode = False

    if has_lp:
        col_type = layout.column(align=False)
        col_type.label(text="Lighting Type:")
        row_btn = col_type.row(align=True)
        row_btn.prop(scene, "sp_lighting_control_type", expand=True)
        is_lp_mode = getattr(scene, "sp_lighting_control_type", "PANEL") == "PANEL"

    if tree and out and not is_lp_mode:
        col_light = layout.column(align=True)
        col_light.label(text="Lighting Mode:")
        col_light.prop(scene, "sp_lighting_preset", text="")
        if getattr(scene, "sp_lighting_preset", "0") == "6":
            box_col = col_light.box()
            box_col.label(text="Custom Colors", icon="COLOR")
            _draw_sockets(
                box_col.column(align=True),
                out,
                ("Ambient Colour", "Light Colour", "Shadow Colour", "Rim Lit", "Rim Shadow"),
            )

    # 2. Lights+
    try:
        draw_lights_plus(layout, context)
    except Exception:
        pass

    # 3. Rim Light, Fresnel & Outlines (clean NTE/WuWa layout)
    if tree and out:
        box_rim = layout.box()
        box_rim.label(text="Rim Light", icon="LIGHT_SUN")
        col_rim = box_rim.column(align=True)
        _draw_sockets(col_rim, out, ("Rim Color",))
        col_rim.prop(tree, "sp_rim_intensity", text="Rim Intensity", slider=True)
        if not is_lp_mode:
            _draw_sockets(col_rim, out, ("Rim Lit", "Rim Shadow"))

        box_fresnel = layout.box()
        box_fresnel.label(text="Fresnel", icon="SHADING_RENDERED")
        box_fresnel.prop(tree, "sp_use_fresnel", text="Use Fresnel")
        if getattr(tree, "sp_use_fresnel", False):
            col_fres = box_fresnel.column(align=True)
            _draw_sockets(col_fres, out, ("Fresnel Color",))
            col_fres.prop(tree, "sp_fresnel_strength", text="Fresnel Strength", slider=True)

        box_ol = layout.box()
        box_ol.label(text="Outlines", icon="STROKE")
        col_ol = box_ol.column(align=True)
        _draw_sockets(col_ol, out, ("Outline Color",))
        col_ol.prop(arm, "sp_outline_thickness", text="Outline Thickness", slider=True)

    # 4. Hair & Clothes Physics
    try:
        from setup_wizard.ui.hi3_character_settings import _draw_physics
        _draw_physics(layout, context)
    except Exception:
        pass


class SP_PT_CharacterSettings(Panel):
    bl_label = "Character Settings"
    bl_idname = "SP_PT_Rig_Character_Settings_Main"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Item"
    bl_order = 1

    @classmethod
    def poll(cls, context):
        return bool(is_game_armature(context, GameType.SILVER_PALACE.name))

    def draw(self, context):
        layout = self.layout
        from setup_wizard.ui.character_settings_tabs import draw_character_settings_tabs
        if draw_character_settings_tabs(layout, context):
            return
        draw_sp_character_settings(layout, context)


def _get_sp_socket_float(tree, name, default=0.0):
    out = _get_gmp_output(tree)
    sock = out.inputs.get(name) if out else None
    if sock is not None and hasattr(sock, "default_value"):
        return float(sock.default_value)
    return float(default)


def _set_sp_socket_float(tree, name, value):
    out = _get_gmp_output(tree)
    sock = out.inputs.get(name) if out else None
    if sock is not None and not sock.is_linked and hasattr(sock, "default_value"):
        sock.default_value = float(value)
        tree.update_tag()
        _redraw_view3d()


def _get_sp_rim_intensity(self):
    return _get_sp_socket_float(self, "Rim Intensity", 0.0)


def _set_sp_rim_intensity(self, value):
    _set_sp_socket_float(self, "Rim Intensity", value)


def _get_sp_use_fresnel(self):
    return _get_sp_socket_float(self, "Use Fresnel", 0.0) > 0.5


def _set_sp_use_fresnel(self, value):
    _set_sp_socket_float(self, "Use Fresnel", 1.0 if value else 0.0)


def _get_sp_fresnel_strength(self):
    return _get_sp_socket_float(self, "Fresnel Strength", 0.35)


def _set_sp_fresnel_strength(self, value):
    _set_sp_socket_float(self, "Fresnel Strength", value)


_SP_SHADER_ITEMS_CACHE = []


def _sp_shader_enum_items(self, context):
    global _SP_SHADER_ITEMS_CACHE
    base_items = [
        ('NEW', 'Quality', "ShikiKaizer_'s Silver Palace shader"),
        ('OLD', 'Performance', "Zutomi and Gladius Tyrfing's Silver Palace shader"),
    ]
    ext_items = []
    preferred_id = None
    try:
        from setup_wizard.api.registries import get_registry_hub
        from setup_wizard.api.helpers import MaterialsAPI
        pref_sdef = MaterialsAPI.get_preferred_extension_default_shader("SILVER_PALACE")
        preferred_id = pref_sdef.id if pref_sdef is not None else None
        for sdef in get_registry_hub().shaders_for_game("SILVER_PALACE"):
            if sdef.builtin or not getattr(sdef, "user_selectable", True) or sdef.id in ("sp_quality", "sp_performance"):
                continue
            if not sdef.is_compatible_with_blender():
                continue
            author = str((sdef.metadata or {}).get("author") or "").strip()
            desc = f"{sdef.display_name} by {author}" if author else sdef.display_name
            ext_items.append((sdef.id, sdef.display_name, desc))
    except Exception:
        pass
    if preferred_id:
        first = [it for it in ext_items if it[0] == preferred_id]
        rest = [it for it in ext_items if it[0] != preferred_id]
        items = first + base_items + rest
    else:
        items = base_items + ext_items
    _SP_SHADER_ITEMS_CACHE = items
    return items


def draw_sp_shader_choice(layout, scene):
    """Same menu as Genshin and ZZZ. Shown when Quality shader or extension shaders are available."""
    from setup_wizard.utils.sp_shader_selection import new_shader_available
    has_ext = False
    try:
        from setup_wizard.api.registries import get_registry_hub
        has_ext = any(not s.builtin and getattr(s, "user_selectable", True) for s in get_registry_hub().shaders_for_game("SILVER_PALACE"))
    except Exception:
        pass
    if not hasattr(scene, "sp_shader_type") or (not new_shader_available() and not has_ext):
        return False
    layout.prop(scene, "sp_shader_type", text="Shader")
    sel = scene.sp_shader_type
    if sel == 'NEW':
        credit = "Made by ShikiKaizer_"
    elif sel == 'OLD':
        credit = "Made by Zutomi, Gladius Tyrfing"
    else:
        credit = ""
        try:
            from setup_wizard.api.registries import get_registry_hub
            sdef = get_registry_hub().shaders.get(sel)
            if sdef is not None:
                author = str((sdef.metadata or {}).get("author") or "").strip()
                credit = f"Made by {author}" if author else sdef.display_name
        except Exception:
            pass
    if credit:
        row = layout.row(align=True)
        row.alignment = 'RIGHT'
        row.label(text=credit)
    return True


def register():
    bpy.types.Scene.sp_shader_type = EnumProperty(
        name="Shader",
        description="Silver Palace shader used when setting up a character",
        items=_sp_shader_enum_items,
    )
    bpy.types.Object.sp_local_lighting_mode = EnumProperty(
        name="Lighting Mode", items=SP_LOCAL_PRESETS, options=set(),
        get=_local_mode, set=_set_local_mode,
    )
    bpy.types.Object.sp_outlines_visible = BoolProperty(
        name="Outlines", get=_get_visible, set=_set_visible,
    )
    bpy.types.Object.sp_outlines_viewport = BoolProperty(
        name="Show Outlines in Viewport",
        description="Toggle outlines in the 3D viewport while keeping them enabled in renders (improves viewport FPS)",
        get=_get_outlines_viewport,
        set=_set_outlines_viewport,
    )
    bpy.types.Object.sp_rain_enabled = BoolProperty(
        name="Enable Rain / Wetness Shader",
        description="Compile the procedural rain and droplets node graph (disable when dry for much faster shader compilation)",
        get=_get_rain_enabled,
        set=_set_rain_enabled,
    )
    bpy.types.Object.sp_face_hair_shadows = BoolProperty(
        name="Hair Shadows on Face", get=_get_hair_shadows, set=_set_hair_shadows,
        description="Let the hair cast shadows on the face. The hat and the clothes always do",
    )
    bpy.types.Scene.sp_lighting_control_type = EnumProperty(
        name="Lighting Control",
        description="Choose how lighting colors and tints are controlled for Silver Palace",
        items=[
            ("PANEL", "Light Panel", "Use 3D Lighting Panel in viewport"),
            ("THIS_PANEL", "This Panel", "Use Character Settings panel controls"),
        ],
        default="PANEL",
        update=_on_sp_lighting_control_type_update,
    )
    bpy.types.Scene.sp_lighting_preset = EnumProperty(
        name="Silver Palace Lighting Preset",
        items=SP_PRESETS,
        default="0",
        update=_on_sp_preset_update,
    )
    bpy.types.Scene.sp_enable_outlines = BoolProperty(
        name="Enable Outlines",
        default=True,
        update=_on_sp_outlines_toggle,
    )
    bpy.types.Object.sp_outline_thickness = FloatProperty(
        name="Outline Thickness",
        description="Outline thickness (0.5 = 0.0005m, 1.0 = 0.001m, 2.0 = 0.002m)",
        min=0.0,
        max=2.0,
        soft_min=0.0,
        soft_max=2.0,
        precision=2,
        step=5,
        get=_get_outline_thickness,
        set=_set_outline_thickness,
    )
    bpy.types.ShaderNodeTree.sp_rim_intensity = FloatProperty(
        name="Rim Intensity",
        description="Rim light intensity",
        min=0.0,
        max=2.0,
        soft_min=0.0,
        soft_max=1.5,
        precision=2,
        step=5,
        get=_get_sp_rim_intensity,
        set=_set_sp_rim_intensity,
    )
    bpy.types.ShaderNodeTree.sp_use_fresnel = BoolProperty(
        name="Use Fresnel",
        description="Enable Fresnel silhouette glow",
        get=_get_sp_use_fresnel,
        set=_set_sp_use_fresnel,
    )
    bpy.types.ShaderNodeTree.sp_fresnel_strength = FloatProperty(
        name="Fresnel Strength",
        description="Fresnel silhouette glow strength",
        min=0.0,
        max=2.0,
        soft_min=0.0,
        soft_max=1.5,
        precision=2,
        step=5,
        get=_get_sp_fresnel_strength,
        set=_set_sp_fresnel_strength,
    )


def unregister():
    for attr in ("sp_local_lighting_mode", "sp_outlines_visible", "sp_outlines_viewport", "sp_rain_enabled", "sp_face_hair_shadows"):
        if hasattr(bpy.types.Object, attr):
            delattr(bpy.types.Object, attr)
    for attr in ("sp_shader_type", "sp_lighting_control_type", "sp_lighting_preset", "sp_enable_outlines"):
        if hasattr(bpy.types.Scene, attr):
            delattr(bpy.types.Scene, attr)
    if hasattr(bpy.types.Object, "sp_outline_thickness"):
        delattr(bpy.types.Object, "sp_outline_thickness")
    for attr in ("sp_rim_intensity", "sp_use_fresnel", "sp_fresnel_strength"):
        if hasattr(bpy.types.ShaderNodeTree, attr):
            delattr(bpy.types.ShaderNodeTree, attr)
