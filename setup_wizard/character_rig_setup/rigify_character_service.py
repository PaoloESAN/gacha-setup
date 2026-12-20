# Author: michael-gh1

from bpy.types import Operator, Context

from setup_wizard.character_rig_setup.character_riggers import CharacterRiggerFactory
from setup_wizard.domain.game_types import GameType


class RigifyCharacterService:
    def __init__(self, game_type: GameType, blender_operator: Operator, context: Context):
        self.context = context
        self.game_type = game_type
        self.blender_operator = blender_operator
        self.character_rigger = CharacterRiggerFactory.create(game_type, blender_operator, context)

    def rig_character(self):
        props = getattr(self.context.scene, "character_rigger_props", None)
        disable_rigging = getattr(props, "disable_rigging", getattr(self.context.scene, "disable_rigging", False))
        if disable_rigging:
            print("[SETUP WIZARD] Rigging skipped: Disable Rigging is enabled in Setup Settings.")
            if self.blender_operator and hasattr(self.blender_operator, "report"):
                self.blender_operator.report({'INFO'}, 'Rigging skipped. Disable Rigging is enabled.')
            return
        self.character_rigger.rig_character()
        from setup_wizard.character_rig_setup.light_direction_bone import setup_light_direction_bone
        game_type = getattr(self, "game_type", None) or getattr(self.blender_operator, "game_type", None)
        setup_light_direction_bone(self.context, game_type)

        # Apply unified RigConfig (poles, IK/FK, stretch, collections, widget pack) uniformly
        try:
            import bpy
            from setup_wizard.rigging.config import apply_rig_config_to_armature, resolve_active_rig_config
            rig = getattr(self.context, "active_object", None)
            if not rig or rig.type != "ARMATURE" or not rig.data.get("rig_id"):
                rig = next(
                    (o for o in bpy.data.objects if o.type == "ARMATURE" and o.data and o.data.get("rig_id")),
                    None,
                )
            if rig is not None:
                cfg = resolve_active_rig_config(self.context)
                apply_rig_config_to_armature(rig, cfg, game_id=str(game_type or ""))
        except Exception as exc:
            print(f"[SETUP WIZARD] Notice applying unified RigConfig: {exc}")
