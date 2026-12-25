"""Per-character settings and lighting controls for Silver Palace (SP) in the Item tab."""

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


class SP_OT_ResetCharacterSettings(Operator):
    bl_idname = "silver_palace.reset_character_settings"
    bl_label = "Reset SP Settings"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        arm = resolve_settings_armature(context)
        if not arm:
            return {"CANCELLED"}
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
    from setup_wizard.ui.settings_engine.bindings import draw_animatable_socket
    for name in names:
        sock = node.inputs.get(name)
        draw_animatable_socket(layout, sock, name)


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
    draw_animate_mode_button(layout, context, arm)

    show_lighting = is_settings_category_visible("lighting")
    show_shader = is_settings_category_visible("shader")
    show_outlines = is_settings_category_visible("outlines")

    # 1. Lighting Type (Light Panel vs This Panel) & Lighting Mode Presets
    from setup_wizard.character_rig_setup.lighting_panel_setup import armature_has_lighting_panel
    has_lp = bool(arm and armature_has_lighting_panel(arm))
    is_lp_mode = False

    if show_lighting:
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

    # 3. Rim Light, Fresnel & Outlines (clean NTE/WuWa layout with zero-lag socket keyframes)
    if tree and out:
        from setup_wizard.ui.settings_engine.bindings import draw_animatable_socket

        if show_lighting:
            box_rim = layout.box()
            box_rim.label(text="Rim Light", icon="LIGHT_SUN")
            col_rim = box_rim.column(align=True)
            _draw_sockets(col_rim, out, ("Rim Color",))
            if not draw_animatable_socket(col_rim, out.inputs.get("Rim Intensity"), "Rim Intensity", slider=True):
                col_rim.prop(tree, "sp_rim_intensity", text="Rim Intensity", slider=True)
            if not is_lp_mode:
                _draw_sockets(col_rim, out, ("Rim Lit", "Rim Shadow"))

        if show_shader:
            box_fresnel = layout.box()
            box_fresnel.label(text="Fresnel", icon="SHADING_RENDERED")
            fresnel_sock = out.inputs.get("Use Fresnel")
            if draw_animatable_socket(box_fresnel, fresnel_sock, "Use Fresnel"):
                raw_fv = fresnel_sock.default_value
                use_fresnel_on = bool(raw_fv > 0.5) if isinstance(raw_fv, (int, float)) and not isinstance(raw_fv, bool) else bool(raw_fv)
            else:
                box_fresnel.prop(tree, "sp_use_fresnel", text="Use Fresnel")
                use_fresnel_on = bool(getattr(tree, "sp_use_fresnel", False))
            if use_fresnel_on:
                col_fres = box_fresnel.column(align=True)
                _draw_sockets(col_fres, out, ("Fresnel Color",))
                if not draw_animatable_socket(col_fres, out.inputs.get("Fresnel Strength"), "Fresnel Strength", slider=True):
                    col_fres.prop(tree, "sp_fresnel_strength", text="Fresnel Strength", slider=True)

        if show_outlines:
            box_ol = layout.box()
            box_ol.label(text="Outlines", icon="STROKE")
            col_ol = box_ol.column(align=True)
            _draw_sockets(col_ol, out, ("Outline Color",))
            col_ol.prop(arm, "sp_outline_thickness", text="Outline Thickness", slider=True)

    # 4. Hair & Clothes Physics
    draw_hair_clothes_physics_section(layout, context)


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


def register():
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
    for attr in ("sp_lighting_control_type", "sp_lighting_preset", "sp_enable_outlines"):
        if hasattr(bpy.types.Scene, attr):
            delattr(bpy.types.Scene, attr)
    if hasattr(bpy.types.Object, "sp_outline_thickness"):
        delattr(bpy.types.Object, "sp_outline_thickness")
    for attr in ("sp_rim_intensity", "sp_use_fresnel", "sp_fresnel_strength"):
        if hasattr(bpy.types.ShaderNodeTree, attr):
            delattr(bpy.types.ShaderNodeTree, attr)
