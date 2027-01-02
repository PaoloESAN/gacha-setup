"""Genshin setup shader selection shared by the UI and isolated workers."""
import bpy


def default_genshin_shader(version=None):
    try:
        from setup_wizard.core.user_store import UserConfigStore
        from setup_wizard.api.registries import get_registry_hub
        from setup_wizard.api.helpers import MaterialsAPI
        hub = get_registry_hub()
        pref = UserConfigStore().get_preferred_shader("GENSHIN_IMPACT")
        if pref and pref not in ("NEW", "OLD", "gi_primotoon_v4", "gi_starriia_v34"):
            sdef = hub.shaders.get(pref)
            if sdef is not None and not sdef.builtin and sdef.is_compatible_with_blender(version):
                return pref
        ext_def = MaterialsAPI.get_preferred_extension_default_shader("GENSHIN_IMPACT", hub=hub, blender_version=version)
        if ext_def is not None:
            return ext_def.id
        if pref == "gi_primotoon_v4":
            return 'NEW'
        if pref == "gi_starriia_v34":
            return 'OLD'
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
