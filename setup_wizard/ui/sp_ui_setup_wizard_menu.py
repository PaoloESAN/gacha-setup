"""Silver Palace (SP) Setup Wizard UI Panels."""

import bpy
from bpy.types import Panel

from setup_wizard.domain.game_types import GameType
from setup_wizard.ui.ui_render_checker import SilverPalaceUIRenderChecker
from setup_wizard.ui.gi_ui_setup_wizard_menu import OperatorFactory


class SP_PT_Setup_Wizard_UI_Layout(Panel, SilverPalaceUIRenderChecker):
    bl_label = "Silver Palace Setup Wizard"
    bl_idname = "SP_PT_Setup_Wizard_UI_Layout"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Gacha Setup"

    @classmethod
    def poll(cls, context):
        return False

    def draw(self, context):
        layout = self.layout
        sub_layout = layout.box()
        col = sub_layout.column()
        OperatorFactory.create(
            col,
            "silver_palace.setup_wizard_ui",
            "Setup Character",
            "PLAY",
            game_type=GameType.SILVER_PALACE.name,
            operator_context="INVOKE_DEFAULT",
        )
        from setup_wizard.services.isolation import isolation_service
        isolation_service.draw_setup_status_box(sub_layout, context, col)

        settings_box = layout.box()
        settings_box.label(text="Setup Settings", icon="PREFERENCES")
        from setup_wizard.ui.sp_character_settings import draw_sp_shader_choice
        draw_sp_shader_choice(settings_box, context.scene)
        props = context.scene.character_rigger_props
        settings_box.prop(props, "disable_rigging", text="Disable Rigging")


class SP_PT_Basic_Setup_Wizard_UI_Layout(Panel, SilverPalaceUIRenderChecker):
    bl_label = "Basic Setup"
    bl_idname = "SP_PT_UI_Basic_Setup_Layout"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Gacha Setup"
    bl_parent_id = "CSW_PT_Old_Setup_UI_Layout"
    bl_order = 1
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        sub_layout = layout.box()

        OperatorFactory.create(
            sub_layout,
            "silver_palace.set_up_character",
            "Set Up Character",
            icon="OUTLINER_OB_ARMATURE",
            operator_context="INVOKE_DEFAULT",
            game_type=GameType.SILVER_PALACE.name,
        )
        OperatorFactory.create(
            sub_layout,
            "silver_palace.set_up_materials",
            "Set Up Materials",
            icon="MATERIAL",
            game_type=GameType.SILVER_PALACE.name,
            operator_context="EXEC_DEFAULT",
        )
        OperatorFactory.create(
            sub_layout,
            "silver_palace.set_up_outlines",
            "Setup Outlines",
            icon="MOD_SOLIDIFY",
            game_type=GameType.SILVER_PALACE.name,
        )
        OperatorFactory.create_rig_character_ui(sub_layout)
        sub_layout.operator(
            "silver_palace.create_shapekey_panel",
            text="Create Shapekey Panel",
            icon="FACE_MAPS",
        )
        OperatorFactory.create(
            sub_layout,
            "silver_palace.finish_setup",
            "Finish Setup",
            icon="CHECKMARK",
            game_type=GameType.SILVER_PALACE.name,
        )


class SP_PT_Advanced_Setup_Wizard_UI_Layout(Panel, SilverPalaceUIRenderChecker):
    bl_label = "Advanced Setup"
    bl_idname = "SP_PT_UI_Advanced_Setup_Layout"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Gacha Setup"
    bl_parent_id = "CSW_PT_Old_Setup_UI_Layout"
    bl_order = 2
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        col = layout.column(align=True)
        OperatorFactory.create(
            col,
            "genshin.import_materials",
            "Import Materials",
            "IMPORT",
            game_type=GameType.SILVER_PALACE.name,
            setup_mode="ADVANCED",
            operator_context="EXEC_DEFAULT",
        )
        OperatorFactory.create(
            col,
            "genshin.replace_default_materials",
            "Replace Default Materials",
            "MATERIAL",
            game_type=GameType.SILVER_PALACE.name,
            setup_mode="ADVANCED",
        )
        OperatorFactory.create(
            col,
            "genshin.import_textures",
            "Import Character Textures",
            "TEXTURE",
            game_type=GameType.SILVER_PALACE.name,
            setup_mode="ADVANCED",
            operator_context="INVOKE_DEFAULT",
        )
        col.operator(
            "silver_palace.setup_head_driver",
            text="Set Up Head Driver",
            icon="DRIVER",
        )
