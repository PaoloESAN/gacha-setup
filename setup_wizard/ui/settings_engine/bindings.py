"""Read-only, per-character bindings and extension section renderer for Character Settings."""

from __future__ import annotations

from typing import Any, Optional, Sequence

from setup_wizard.api.registries import RegistryHub, get_registry_hub
from setup_wizard.ui.settings_engine.schema import LEGACY_ARMATURE_KEYS


def read_armature_prop_compat(
    arm: Any,
    canonical_key: str,
    legacy_keys: Optional[Sequence[str]] = None,
    default: Any = None,
) -> Any:
    """Read ``canonical_key`` from ``arm`` (or legacy saved-.blend keys) without mutating ID data."""
    if arm is None:
        return default
    if hasattr(arm, "get") and canonical_key in arm:
        return arm.get(canonical_key)
    candidates = tuple(legacy_keys) if legacy_keys is not None else LEGACY_ARMATURE_KEYS.get(canonical_key, ())
    for key in candidates:
        if hasattr(arm, "get") and key in arm:
            return arm.get(key)
    data = getattr(arm, "data", None)
    if data is not None and hasattr(data, "get"):
        if canonical_key in data:
            return data.get(canonical_key)
        for key in candidates:
            if key in data:
                return data.get(key)
    return default


def draw_registered_extension_sections(
    layout: Any,
    context: Any,
    arm: Any,
    game_id: str,
    *,
    hub: Optional[RegistryHub] = None,
) -> int:
    """Draw any extension-registered SettingsSectionSpecs (and character profile UI) for ``game_id``."""
    target_hub = hub or get_registry_hub()
    sections = target_hub.settings_sections_for_game(game_id)
    drawn = 0
    for sec in sections:
        box = layout.box()
        box.label(text=sec.title, icon=sec.icon or "PREFERENCES")
        if callable(sec.draw_callback):
            try:
                sec.draw_callback(box, context, arm)
            except Exception as exc:
                box.label(text=f"Error: {exc}", icon="ERROR")
        drawn += 1

    try:
        from setup_wizard.character_custom_setups.registry import draw_character_profile_ui
        draw_character_profile_ui(layout, context, game_type=game_id)
    except Exception:
        pass
    return drawn


def find_unlinked_socket(node: Any, names: Sequence[str]) -> Any:
    """Return the first unlinked input socket matching any candidate name in ``names``."""
    if node is None:
        return None
    inputs = getattr(node, "inputs", None)
    if inputs is None:
        return None
    for name in names:
        sock = inputs.get(name) if hasattr(inputs, "get") else None
        if sock is not None and not getattr(sock, "is_linked", False) and hasattr(sock, "default_value"):
            return sock
    return None


def draw_animatable_socket(
    layout: Any,
    socket: Any,
    text: str,
    *,
    slider: Optional[bool] = None,
) -> bool:
    """Draw a socket directly on ``default_value`` preserving full-width layout + right-side keyframe diamond."""
    if socket is None or getattr(socket, "is_linked", False) or not hasattr(socket, "default_value"):
        return False
    sock_type = getattr(socket, "type", "")
    use_slider = (sock_type == "VALUE") if slider is None else bool(slider)

    if sock_type in ("RGBA", "VECTOR") and text:
        col = layout.column(align=True)
        col.label(text=text)
        row = col.row(align=True)
        row.use_property_split = False
        row.use_property_decorate = False
        row.prop(socket, "default_value", text="", slider=use_slider)
    else:
        row = layout.row(align=True)
        row.use_property_split = False
        row.use_property_decorate = False
        row.prop(socket, "default_value", text=text, slider=use_slider)

    if hasattr(row, "prop_decorator"):
        row.prop_decorator(socket, "default_value")
    return True


def draw_animatable_sockets(layout: Any, node: Any, specs: Sequence[Any]) -> int:
    """Draw multiple unlinked input sockets from ``node`` with native keyframe decorators."""
    drawn = 0
    for spec in specs:
        slider: Optional[bool] = None
        if isinstance(spec, str):
            names: Sequence[str] = (spec,)
            label = spec
        elif len(spec) == 2:
            raw_names, label = spec
            names = (raw_names,) if isinstance(raw_names, str) else tuple(raw_names)
        else:
            raw_names, label, slider = spec
            names = (raw_names,) if isinstance(raw_names, str) else tuple(raw_names)
        sock = find_unlinked_socket(node, names)
        if draw_animatable_socket(layout, sock, label, slider=slider):
            drawn += 1
    return drawn


def action_has_keyframes(action: Any) -> bool:
    """Return True if ``action`` contains at least one keyframe point (4.1–5.3+ Slotted & classic)."""
    if action is None:
        return False
    layers = getattr(action, "layers", None)
    if layers is not None:
        for layer in layers:
            for strip in getattr(layer, "strips", ()):
                for cb in getattr(strip, "channelbags", ()):
                    for fc in getattr(cb, "fcurves", ()):
                        if len(getattr(fc, "keyframe_points", ())) > 0:
                            return True
        return False
    fcurves = getattr(action, "fcurves", None)
    if fcurves is not None:
        return any(len(getattr(fc, "keyframe_points", ())) > 0 for fc in fcurves)
    return False


_PENDING_EMPTY_SHADER_ACTIONS = set()


def prune_empty_shader_actions(action_names: Sequence[str]) -> int:
    """Detach empty Actions from ShaderNodeTrees so Blender stops re-flagging shading every frame."""
    try:
        import bpy
    except ImportError:
        return 0

    empty_actions = []
    for name in action_names:
        act = bpy.data.actions.get(name)
        if act is not None and not action_has_keyframes(act):
            empty_actions.append(act)
    if not empty_actions:
        return 0

    umap = bpy.data.user_map(subset=set(empty_actions))
    pruned = 0
    for act in empty_actions:
        for owner in list(umap.get(act, ())):
            target_tree = None
            if isinstance(owner, bpy.types.ShaderNodeTree):
                target_tree = owner
            elif isinstance(owner, bpy.types.Material) and getattr(owner, "node_tree", None) is not None:
                target_tree = owner.node_tree
            if target_tree is None:
                continue
            ad = getattr(target_tree, "animation_data", None)
            if ad is None or ad.action != act:
                continue
            has_drivers = bool(ad.drivers and len(ad.drivers) > 0)
            has_nla = bool(ad.nla_tracks and any(t.strips for t in ad.nla_tracks))
            if has_drivers or has_nla:
                ad.action = None
            else:
                target_tree.animation_data_clear()
            pruned += 1

    for act in empty_actions:
        try:
            if act.users == 0 and not getattr(act, "use_fake_user", False):
                bpy.data.actions.remove(act)
        except Exception:
            pass
    return pruned


def _flush_pending_empty_shader_actions():
    if not _PENDING_EMPTY_SHADER_ACTIONS:
        return None
    names = list(_PENDING_EMPTY_SHADER_ACTIONS)
    _PENDING_EMPTY_SHADER_ACTIONS.clear()
    try:
        prune_empty_shader_actions(names)
    except Exception:
        pass
    return None


def _on_depsgraph_update_prune_empty_shader_actions(scene, depsgraph=None):
    if depsgraph is None:
        return
    try:
        import bpy
    except ImportError:
        return
    queued = False
    for update in depsgraph.updates:
        raw_id = getattr(update.id, "original", update.id)
        if not isinstance(raw_id, bpy.types.Action):
            continue
        if not action_has_keyframes(raw_id):
            _PENDING_EMPTY_SHADER_ACTIONS.add(raw_id.name)
            queued = True
    if queued:
        try:
            if not bpy.app.timers.is_registered(_flush_pending_empty_shader_actions):
                bpy.app.timers.register(_flush_pending_empty_shader_actions, first_interval=0.0)
        except Exception:
            pass


def register_shader_action_pruner() -> None:
    """Register the persistent deferred pruner for empty ShaderNodeTree Actions."""
    try:
        import bpy
        from bpy.app.handlers import persistent
    except ImportError:
        return
    global _on_depsgraph_update_prune_empty_shader_actions
    if not getattr(_on_depsgraph_update_prune_empty_shader_actions, "_is_persistent", False):
        _on_depsgraph_update_prune_empty_shader_actions = persistent(
            _on_depsgraph_update_prune_empty_shader_actions
        )
        _on_depsgraph_update_prune_empty_shader_actions._is_persistent = True
    if _on_depsgraph_update_prune_empty_shader_actions not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_on_depsgraph_update_prune_empty_shader_actions)


def unregister_shader_action_pruner() -> None:
    """Unregister the empty ShaderNodeTree Action pruner and cancel pending timer."""
    _PENDING_EMPTY_SHADER_ACTIONS.clear()
    try:
        import bpy
    except ImportError:
        return
    if _on_depsgraph_update_prune_empty_shader_actions in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_on_depsgraph_update_prune_empty_shader_actions)
    try:
        if bpy.app.timers.is_registered(_flush_pending_empty_shader_actions):
            bpy.app.timers.unregister(_flush_pending_empty_shader_actions)
    except Exception:
        pass
