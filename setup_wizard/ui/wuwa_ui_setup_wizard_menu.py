from setup_wizard.utilities.new_lights import draw_lights_plus
# Based on Blender-WuWa-Character-Setup by @fnoji and @nytsjared
# Adapted for Gacha Setup by PaoloESAN
# Licensed under GPL-3.0-or-later

import bpy
from bpy.types import Panel, UILayout


def _deferred_pull_wuwa():
    from setup_wizard.operators.wuwa_operations import pull_wuwa_panel_values
    pull_wuwa_panel_values(bpy.context.scene, bpy.context, force=True)


class WW_PT_Rig_Character_Settings(Panel):
    bl_label = "Character Settings"
    bl_idname = "WW_PT_Rig_Character_Settings_Main"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Item"
    bl_order = 1

    @classmethod
    def poll(cls, context):
        try:
            from setup_wizard.ui.character_settings_utils import is_game_armature
            return is_game_armature(context, "WUTHERING_WAVES")
        except Exception:
            pass
        obj = context.active_object or context.object
        if not obj:
            return False
        is_rig = (obj.type == 'ARMATURE') or (obj.type == 'MESH' and obj.parent and obj.parent.type == 'ARMATURE')
        if not is_rig:
            return False
        return False

    def draw(self, context):
        from setup_wizard.ui.character_settings_tabs import draw_character_settings_tabs
        if draw_character_settings_tabs(self.layout, context):
            return
        layout = self.layout
        scene = context.scene

        from setup_wizard.ui.settings_engine.bindings import (
            draw_animate_mode_button,
            draw_hair_clothes_physics_section,
            is_settings_category_visible,
            schedule_deferred_panel_pull,
        )
        from setup_wizard.ui.character_settings_utils import has_active_character_changed
        if has_active_character_changed(context):
            schedule_deferred_panel_pull(
                "wuwa_panel_pull",
                lambda: _deferred_pull_wuwa(),
            )

        # 1. Enable / Disable Animate Mode
        from setup_wizard.ui.character_settings_utils import resolve_settings_armature
        arm = resolve_settings_armature(context)
        is_anim = bool(arm and arm.get("ww_animate_mode", False))
        draw_animate_mode_button(
            layout,
            context,
            arm,
            operator_id="wuthering_waves.toggle_animate_mode",
            is_active=is_anim,
        )

        # 2. Lighting Mode (Own row with label on top)
        if is_settings_category_visible("lighting"):
            box_lighting = layout.box()
            box_lighting.label(text="Lighting", icon="LIGHT")
            col_light = box_lighting.column(align=True)
            col_light.label(text="Lighting Mode:")
            col_light.prop(scene, "ww_light_mode", text="")

            # Custom Colors when Lighting Mode is Custom ("6")
            if getattr(scene, "ww_light_mode", "0") == "6":
                box_col = col_light.box()
                box_col.label(text="Custom Colors", icon="COLOR")
                col_colors = box_col.column(align=True)
                col_colors.prop(scene, "ww_amb_color", text="Ambient")
                col_colors.prop(scene, "ww_light_color", text="Light")
                col_colors.prop(scene, "ww_shadow_color", text="Shadow")
                col_colors.prop(scene, "ww_rim_color", text="Rim")

            draw_lights_plus(box_lighting, context)

        # 3. Blush
        if is_settings_category_visible("face"):
            box_face = layout.box()
            box_face.label(text="Face & Expressions", icon="USER")
            box_face.prop(scene, "ww_blush_value", text="Blush", slider=True)

        if is_settings_category_visible("shader"):
            box_shader = layout.box()
            box_shader.label(text="Body & Shader", icon="SHADING_RENDERED")
            # 4. Toggle Resonator Star
            box_shader.operator("wuthering_waves.toggle_star_motion", text="Toggle Resonator Star", icon="LIGHT_SUN")

            # 5. Use Fresnel
            col_fresnel = box_shader.column(align=True)
            col_fresnel.prop(scene, "ww_use_fresnel", text="Use Fresnel")
            if getattr(scene, "ww_use_fresnel", False):
                box_fr = col_fresnel.box()
                box_fr.label(text="Fresnel Options", icon="SHADING_RENDERED")
                col_fr_props = box_fr.column(align=True)
                col_fr_props.prop(scene, "ww_fresnel_color", text="Fresnel Color")
                col_fr_props.prop(scene, "ww_fresnel_scale", text="Fresnel Scale")
                col_fr_props.prop(scene, "ww_fresnel_strength", text="Fresnel Strength")

            # 6. Alpha Transparency (Animatable checkbox)
            box_shader.prop(scene, "ww_alpha_transparency", text="Alpha Transparency")

        # 7. Outlines Mode (Default / Custom)
        if is_settings_category_visible("outlines"):
            box_outlines = layout.box()
            box_outlines.label(text="Outlines", icon="STROKE")
            col_ol = box_outlines.column(align=True)
            col_ol.prop(scene, "ww_outline_mode", text="")

            # Custom Outline Colors when Outlines Mode is Custom
            if getattr(scene, "ww_outline_mode", "DEFAULT") == "CUSTOM":
                box_ol = col_ol.box()
                box_ol.label(text="Custom Outline Colors", icon="COLOR")
                col_ol_colors = box_ol.column(align=True)
                col_ol_colors.prop(scene, "ww_outline_color_1", text="Outline Color 1")
                col_ol_colors.prop(scene, "ww_outline_color_2", text="Outline Color 2")

            # 8. Outline Thickness Slider
            box_outlines.prop(scene, "ww_outline_thickness", text="Outline Thickness", slider=True)

        # Character-specific custom profile settings (e.g. Denia Variant Switcher)
        try:
            from setup_wizard.character_custom_setups import draw_character_profile_ui
            draw_character_profile_ui(layout, context, game_type=GameType.WUTHERING_WAVES.name)
        except Exception:
            pass

        # 9. Hair & Clothes Physics
        draw_hair_clothes_physics_section(layout, context)

        # --- Other controls commented out ---
        # layout.prop(scene, "ww_metallic_value", text="Metallics", slider=True)
        # layout.prop(scene, "ww_specular_value", text="Specular", slider=True)
        # layout.prop(scene, "ww_disgust_value", text="Disgust Shadow", slider=True)
        # layout.prop(scene, "ww_catch_shadows", text="Catch Shadows")
        # layout.prop(scene, "ww_shadow_transition_range_value", text="Shadow Range", slider=True)
        # layout.prop(scene, "ww_face_shadow_softness_value", text="Face Softness", slider=True)
        # layout.prop(scene, "ww_tex_mode", text="Texture Mode")
        # layout.operator("wuthering_waves.fix_eye_uv", text="Fix Eye UV (UV2)", icon="UV")
        # layout.operator("wuthering_waves.toggle_outlines", text="Toggle Outlines", icon="MOD_EDGESPLIT")
        # layout.operator("wuthering_waves.toggle_hair_transparency", text="Toggle Hair Transparency", icon="GHOST_ENABLED")
        # layout.operator("wuthering_waves.set_performance_mode", text="Performance", icon="PREVIEW_RANGE")
        # layout.operator("wuthering_waves.set_quality_mode", text="Quality", icon="SCENE")
        # layout.operator("wuthering_waves.separate_mesh", text="Separate Mesh Parts", icon="SELECT_SUBTRACT")


classes = (
    WW_PT_Rig_Character_Settings,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
