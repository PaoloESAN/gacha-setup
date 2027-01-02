"""Genshin setup shader selection shared by the UI and isolated workers."""
import bpy


def default_genshin_shader(version=None):
    try:
        from setup_wizard.core.user_store import UserConfigStore
        pref = UserConfigStore().get_preferred_shader("GENSHIN_IMPACT")
        if pref == "gi_primotoon_v4":
            return 'NEW'
        if pref == "gi_starriia_v34":
            return 'OLD'
        if pref:
            from setup_wizard.api.registries import get_registry_hub
            if get_registry_hub().shaders.get(pref) is not None:
                return pref
    except Exception:
        pass
    version = bpy.app.version if version is None else version
    return 'NEW' if tuple(version) >= (5, 0, 0) else 'OLD'


def get_genshin_shader_selection(scene=None):
    scene = scene if scene is not None else getattr(bpy.context, 'scene', None)
    selected = getattr(scene, 'gi_shader_type', default_genshin_shader())
    if selected in {'NEW', 'OLD'}:
        return selected
    try:
        from setup_wizard.api.registries import get_registry_hub
        if selected and get_registry_hub().shaders.get(selected) is not None:
            return selected
    except Exception:
        pass
    return default_genshin_shader()
