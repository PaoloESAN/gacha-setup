# Author: michael-gh1

import bpy
from bpy.types import Operator
from setup_wizard.materials.geometry_nodes_setup.game_geometry_nodes_setup_service import GameGeometryNodesSetupService
from setup_wizard.materials.geometry_nodes_setup.geometry_nodes_setups import GameGeometryNodesSetupFactory

from setup_wizard.import_order import NextStepInvoker
from setup_wizard.setup_wizard_operator_base_classes import CustomOperatorProperties


class GI_OT_SetUpGeometryNodes(Operator, CustomOperatorProperties):
    '''Sets Up Geometry Nodes for Outlines'''
    bl_idname = 'genshin.setup_geometry_nodes'
    bl_label = 'Genshin: Setup Geometry Nodes'

    report_message_level = {'INFO'}
    report_message = []

    def execute(self, context):
        active = context.view_layer.objects.active
        target = active if active and active.type in {'ARMATURE', 'MESH'} else next(
            (obj for obj in context.selected_objects if obj.type in {'ARMATURE', 'MESH'}), None)
        try:
            game_geometry_nodes_setup = GameGeometryNodesSetupFactory.create(self.game_type, self, context)

            geometry_nodes_service = GameGeometryNodesSetupService(game_geometry_nodes_setup)
            geometry_nodes_service.setup_geometry_nodes()

            try:
                from setup_wizard.materials.scope import finalize_character_shader_defaults
                finalize_character_shader_defaults(
                    self.game_type,
                    "",
                    context,
                    armature=target if target and target.type == 'ARMATURE' else None,
                    meshes=[target] if target and target.type == 'MESH' else None,
                    locked_only=True,
                )
            except Exception as ex_defaults:
                print(f"[GEOMETRY NODES] Locked defaults notice: {ex_defaults}")

            from setup_wizard.utils.unrigged_light_direction import setup_unrigged_light_direction
            setup_unrigged_light_direction(context, self.game_type, target_object=target)

            NextStepInvoker().invoke(
                self.next_step_idx, 
                self.invoker_type, 
                high_level_step_name=self.high_level_step_name,
                game_type=self.game_type,
            )
        except Exception as ex:
            raise ex
        finally:
            super().clear_custom_properties()

        self.report(self.report_message_level, str(self.report_message + ['Successfully set up geometry nodes (for outlines)']))
        return {'FINISHED'}


register, unregister = bpy.utils.register_classes_factory(GI_OT_SetUpGeometryNodes)
