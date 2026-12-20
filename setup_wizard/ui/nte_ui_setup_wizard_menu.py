# Author: Gacha Setup (NTE Integration)

import bpy
from bpy.types import Panel, UILayout

from setup_wizard.domain.game_types import GameType


class NTE_PT_Rig_Character_Settings(Panel):
    bl_label = "Character Settings"
    bl_idname = "NTE_PT_Rig_Character_Settings_Main"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Item"
    bl_order = 1

    @classmethod
    def poll(cls, context):
        from setup_wizard.ui.character_settings_utils import is_game_armature
        return is_game_armature(context, GameType.NEVERNESS_TO_EVERNESS.name)

    def draw(self, context):
        from setup_wizard.ui.character_settings_tabs import draw_character_settings_tabs
        if draw_character_settings_tabs(self.layout, context):
            return
        from setup_wizard.ui.nte_character_settings import draw_nte_character_settings
        draw_nte_character_settings(self.layout, context)


classes = (
    NTE_PT_Rig_Character_Settings,
)




def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
