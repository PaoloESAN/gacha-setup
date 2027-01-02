"""Silver Palace setup shader selection shared by the UI and isolated workers."""
import bpy


def new_shader_available():
    """The new shader needs Blender 5.0, or Goo Engine."""
    from setup_wizard.sp_shader import goo
    return bpy.app.version >= (5, 0, 0) or goo.available()


def default_sp_shader():
    try:
        from setup_wizard.core.user_store import UserConfigStore
        pref = UserConfigStore().get_preferred_shader("SILVER_PALACE")
        if pref:
            if pref in ("NEW", "sp_quality"):
                return "NEW" if new_shader_available() else "OLD"
            if pref in ("OLD", "sp_performance"):
                return "OLD"
            from setup_wizard.api.registries import get_registry_hub
            if get_registry_hub().shaders.get(pref) is not None:
                return pref
    except Exception:
        pass
    return 'NEW' if new_shader_available() else 'OLD'


def get_sp_shader_selection(scene=None):
    scene = scene if scene is not None else getattr(bpy.context, 'scene', None)
    selected = getattr(scene, 'sp_shader_type', default_sp_shader())
    if selected not in {'NEW', 'OLD'}:
        try:
            from setup_wizard.api.registries import get_registry_hub
            if selected and get_registry_hub().shaders.get(selected) is not None:
                return selected
        except Exception:
            pass
    if not new_shader_available():
        return 'OLD'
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
