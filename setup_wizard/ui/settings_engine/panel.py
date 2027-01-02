"""Dynamic Character Settings panel for extension games and extension-added sections."""

from __future__ import annotations

from setup_wizard.api.registries import get_registry_hub
from setup_wizard.ui.settings_engine.bindings import (
    draw_registered_extension_sections,
    has_visible_extension_sections,
)

try:
    import bpy
    from bpy.types import Panel
except ImportError:
    bpy = None

if bpy is not None:

    class GACHA_PT_ExtensionCharacterSettings(Panel):
        bl_label = "Extension Settings"
        bl_idname = "GACHA_PT_ExtensionCharacterSettings"
        bl_space_type = "VIEW_3D"
        bl_region_type = "UI"
        bl_category = "Item"
        bl_order = 2

        @classmethod
        def poll(cls, context):
            try:
                from setup_wizard.ui.character_settings_utils import (
                    detect_armature_game,
                    resolve_settings_armature,
                )

                arm = resolve_settings_armature(context)
                if arm is None:
                    return False
                game_id = detect_armature_game(arm) or ""
                if not game_id:
                    return False
                hub = get_registry_hub()
                gdef = hub.games.get(game_id)
                is_ext_game = bool(gdef is not None and not gdef.builtin)
                if is_ext_game:
                    return True
                if getattr(arm, "gacha_settings_tab", "CHARACTER") != "CHARACTER":
                    return False
                return has_visible_extension_sections(context, arm, game_id, hub=hub, placement="BOTTOM")
            except Exception:
                return False

        def draw(self, context):
            layout = self.layout
            from setup_wizard.ui.character_settings_utils import (
                detect_armature_game,
                resolve_settings_armature,
            )

            arm = resolve_settings_armature(context)
            if arm is None:
                return
            game_id = detect_armature_game(arm) or ""
            hub = get_registry_hub()
            gdef = hub.games.get(game_id)
            is_builtin = bool(gdef is not None and gdef.builtin)
            if not is_builtin:
                from setup_wizard.ui.character_settings_tabs import draw_character_settings_tabs
                if draw_character_settings_tabs(layout, context):
                    return
            draw_registered_extension_sections(
                layout,
                context,
                arm,
                game_id,
                hub=hub,
                include_profile_ui=not is_builtin,
                placement="BOTTOM" if is_builtin else None,
            )

    CLASSES = (GACHA_PT_ExtensionCharacterSettings,)

    def register():
        for cls in CLASSES:
            bpy.utils.register_class(cls)
        from setup_wizard.ui.settings_engine.bindings import register_shader_action_pruner
        register_shader_action_pruner()

    def unregister():
        from setup_wizard.ui.settings_engine.bindings import unregister_shader_action_pruner
        unregister_shader_action_pruner()
        for cls in reversed(CLASSES):
            try:
                bpy.utils.unregister_class(cls)
            except Exception:
                pass
