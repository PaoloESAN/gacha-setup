import os

_preview_collections = {}


def get_addon_icon_id(icon_name="addon_icon.png"):
    pcoll = _preview_collections.get("main")
    if pcoll and icon_name in pcoll:
        return pcoll[icon_name].icon_id
    return 0


def get_custom_icon_id(icon_path):
    """Load (and cache) a custom image file as a Blender preview icon and return its icon_id."""
    if not icon_path:
        return 0
    norm_path = os.path.abspath(str(icon_path))
    if not os.path.isfile(norm_path):
        return 0
    try:
        import bpy.utils.previews

        pcoll = _preview_collections.get("custom_games")
        if pcoll is None:
            pcoll = bpy.utils.previews.new()
            _preview_collections["custom_games"] = pcoll
        if norm_path not in pcoll:
            pcoll.load(norm_path, norm_path, "IMAGE")
        return int(pcoll[norm_path].icon_id)
    except Exception:
        return 0


def resolve_game_icon_kwargs(game_def, *, default_icon="NONE"):
    """Return ``{'icon_value': ...}`` or ``{'icon': ...}`` for a ``GameDefinition``.

    Falls back to ``{'icon': default_icon}`` when no custom icon or icon_path is set.
    """
    if game_def is not None:
        icon_path = getattr(game_def, "icon_path", "") or ""
        if icon_path:
            icon_id = get_custom_icon_id(icon_path)
            if icon_id > 0:
                return {"icon_value": icon_id}
        icon_name = getattr(game_def, "icon", "") or ""
        if icon_name:
            return {"icon": str(icon_name)}
    return {"icon": default_icon}


def resolve_addon_logo_icon_id(game_def=None, default_icon_name="addon_icon.png"):
    """Return preview ``icon_id`` for the top-left Gacha Setup header logo.

    Uses ``game_def.change_logo`` (path to a custom image) when provided and valid,
    otherwise falls back to ``default_icon_name`` (the built-in Gacha Setup logo).
    """
    if game_def is not None:
        logo_path = getattr(game_def, "change_logo", "") or ""
        if logo_path:
            custom_id = get_custom_icon_id(logo_path)
            if custom_id > 0:
                return custom_id
    return get_addon_icon_id(default_icon_name)


def register_icons():
    global _preview_collections
    try:
        import bpy
        import bpy.utils.previews

        if "main" not in _preview_collections:
            pcoll = bpy.utils.previews.new()
            assets_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets")
            icon_path = os.path.join(assets_dir, icon_name := "addon_icon.png")
            if os.path.exists(icon_path):
                try:
                    pcoll.load(icon_name, icon_path, 'IMAGE')
                except Exception as e:
                    print(f"[GACHA SETUP] Notice loading addon icon: {e}")
            _preview_collections["main"] = pcoll
    except Exception as e:
        print(f"[GACHA SETUP] Notice initializing previews: {e}")


def unregister_icons():
    global _preview_collections
    try:
        import bpy
        import bpy.utils.previews

        for pcoll in _preview_collections.values():
            try:
                bpy.utils.previews.remove(pcoll)
            except Exception:
                pass
        _preview_collections.clear()
    except Exception:
        pass
