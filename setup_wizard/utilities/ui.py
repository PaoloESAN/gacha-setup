import bpy
from bpy.types import Panel

from setup_wizard.utilities.jideeh_cam_rig import (
    build as build_jideeh_camrig,
)


class CSW_OT_JideehCamera(bpy.types.Operator):
    bl_idname = "setup_wizard.jideeh_camera"
    bl_label = "Camera Pro"
    bl_description = "Create Camera Pro in the active scene"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        try:
            rig, cam = build_jideeh_camrig(context)
            self.report({'INFO'}, f"Successfully created Camera Pro: '{rig.name}'")
            return {'FINISHED'}
        except Exception as e:
            self.report({'ERROR'}, f"Failed to create Camera Pro: {e}")
            return {'CANCELLED'}


def _operator_exists(bl_idname: str) -> bool:
    """Return True if ``bl_idname`` ('category.name') is actually registered in Blender."""
    if not isinstance(bl_idname, str) or "." not in bl_idname:
        return False
    cat, op_name = bl_idname.split(".", 1)
    if not cat or not op_name:
        return False
    try:
        cat_obj = getattr(bpy.ops, cat, None)
        if cat_obj is None:
            return False
        op_obj = getattr(cat_obj, op_name, None)
        if op_obj is None:
            return False
        get_rna = getattr(op_obj, "get_rna_type", None)
        if callable(get_rna):
            get_rna()
            return True
        return False
    except Exception:
        return False


def _visible_utilities():
    from setup_wizard.api.registries import get_registry_hub
    from setup_wizard.core.user_store import UserConfigStore

    prefs = UserConfigStore().load_general_prefs()
    hub = get_registry_hub()
    result = []
    for u in hub.ordered_utilities(hidden=prefs.hidden_utilities):
        if tuple(bpy.app.version) < tuple(u.min_blender_version):
            continue
        if not _operator_exists(u.operator):
            continue
        if callable(u.availability_checker):
            try:
                if not u.availability_checker():
                    continue
            except Exception:
                continue
        result.append(u)
    return result


class CSW_PT_Utilities_UI_Layout(Panel):
    bl_label = "Utilities"
    bl_idname = 'CSW_PT_Utilities_UI_Layout'
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Gacha Setup"
    bl_order = 2

    @classmethod
    def poll(cls, context):
        return bool(_visible_utilities())

    def draw(self, context):
        layout = self.layout
        col = layout.column(align=True)
        for u in _visible_utilities():
            try:
                row = col.row(align=True)
                row.operator(u.operator, text=u.display_name, icon=u.icon or 'TOOL_SETTINGS')
                if u.doc_url:
                    doc_op = row.operator("wm.url_open", text="", icon="TEXT")
                    doc_op.url = u.doc_url
            except Exception:
                continue


