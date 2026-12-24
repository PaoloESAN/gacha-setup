"""Silver Palace setup shader selection shared by the UI and isolated workers."""
import bpy


def new_shader_available():
    """The new shader needs Blender 5.0, or Goo Engine."""
    from setup_wizard.sp_shader import goo
    return bpy.app.version >= (5, 0, 0) or goo.available()


def default_sp_shader():
    return 'NEW' if new_shader_available() else 'OLD'


def get_sp_shader_selection(scene=None):
    if not new_shader_available():
        return 'OLD'
    scene = scene if scene is not None else getattr(bpy.context, 'scene', None)
    selected = getattr(scene, 'sp_shader_type', 'NEW')
    return selected if selected in {'NEW', 'OLD'} else 'NEW'


def character_sp_shader(context, arm=None):
    """A character keeps the shader it was set up with. The menu only decides for new ones."""
    if arm:
        if arm.get("_sp_control"):
            return 'NEW'
        stored = arm.get("sp_shader_type")
        if stored in {'NEW', 'OLD'} and new_shader_available():
            return stored
    return get_sp_shader_selection(context.scene)
