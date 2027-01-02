"""Read-only, per-character bindings and extension section renderer for Character Settings."""

from __future__ import annotations

from typing import Any, Callable, Dict, Optional, Sequence

from setup_wizard.api.registries import RegistryHub, get_registry_hub
from setup_wizard.ui.settings_engine.schema import (
    ControlSpec,
    LEGACY_ARMATURE_KEYS,
    ObjectPropRef,
    OperatorActionRef,
)

_PENDING_DEFERRED_PULLS: Dict[str, Callable[[], None]] = {}
_DEFERRED_PULL_TIMER_ACTIVE = False


def _flush_deferred_panel_pulls():
    global _DEFERRED_PULL_TIMER_ACTIVE
    _DEFERRED_PULL_TIMER_ACTIVE = False
    pending = list(_PENDING_DEFERRED_PULLS.items())
    _PENDING_DEFERRED_PULLS.clear()
    any_redraw = False
    for _key, (callback, redraw) in pending:
        try:
            callback()
        except Exception:
            pass
        if redraw:
            any_redraw = True
    if any_redraw:
        try:
            import bpy

            wm = getattr(bpy.context, "window_manager", None)
            for win in getattr(wm, "windows", ()) or ():
                screen = getattr(win, "screen", None)
                for area in getattr(screen, "areas", ()) or ():
                    if getattr(area, "type", None) == "VIEW_3D":
                        area.tag_redraw()
        except Exception:
            pass
    return None


def schedule_deferred_panel_pull(
    key: str,
    callback: Callable[[], None],
    *,
    redraw: bool = True,
) -> bool:
    """Queue a deduplicated one-shot timer callback so ``Panel.draw()`` never mutates ID/Scene data."""
    global _DEFERRED_PULL_TIMER_ACTIVE
    if key in _PENDING_DEFERRED_PULLS:
        return False
    try:
        import bpy
    except ImportError:
        return False
    _PENDING_DEFERRED_PULLS[key] = (callback, bool(redraw))
    if not _DEFERRED_PULL_TIMER_ACTIVE:
        try:
            bpy.app.timers.register(_flush_deferred_panel_pulls, first_interval=0.0)
            _DEFERRED_PULL_TIMER_ACTIVE = True
        except Exception:
            _PENDING_DEFERRED_PULLS.pop(key, None)
            return False
    return True


STANDARD_SETTINGS_CATEGORIES: Sequence[tuple] = (
    ("animate_mode", "Animate Mode", "RESTRICT_RENDER_OFF"),
    ("lighting", "Lighting", "LIGHT"),
    ("face", "Face & Expressions", "USER"),
    ("shader", "Body & Shader", "SHADING_RENDERED"),
    ("outlines", "Outlines", "MOD_SOLIDIFY"),
    ("physics", "Hair & Clothes Physics", "PHYSICS"),
)


def resolve_section_category(sec: Any) -> tuple:
    """Resolve ``(category_id, display_label, icon)`` for a registered ``SettingsSectionSpec``.

    Each extension section gets its own toggleable category by default (using ``sec.id``
    and ``sec.title``) unless it explicitly declares a non-empty, non-``extras`` category.
    """
    raw_cat = str(getattr(sec, "category", "") or "").strip().lower()
    icon = getattr(sec, "icon", None) or "PREFERENCES"
    if raw_cat and raw_cat != "extras":
        return (raw_cat, raw_cat.replace("_", " ").title(), icon)
    sec_id = str(getattr(sec, "id", "") or "").strip().lower()
    sec_title = str(getattr(sec, "title", "") or sec_id or "Extension").strip()
    return (sec_id, sec_title, icon)

_HIDDEN_SETTINGS_CATEGORIES: Optional[set] = None


def refresh_settings_categories_cache(hidden: Optional[Sequence[str]] = None) -> set:
    """Refresh the in-memory hidden-categories cache (never called with disk I/O inside draw)."""
    global _HIDDEN_SETTINGS_CATEGORIES
    if hidden is None:
        try:
            from setup_wizard.core.user_store import UserConfigStore

            prefs = UserConfigStore().load_general_prefs()
            _HIDDEN_SETTINGS_CATEGORIES = {str(c).strip().lower() for c in (prefs.hidden_settings_categories or ())}
        except Exception:
            _HIDDEN_SETTINGS_CATEGORIES = set()
    else:
        _HIDDEN_SETTINGS_CATEGORIES = {str(c).strip().lower() for c in hidden if c}
    return set(_HIDDEN_SETTINGS_CATEGORIES)


def is_settings_category_visible(category_id: str) -> bool:
    """Return True if ``category_id`` is visible in Character Settings (pure in-memory lookup)."""
    global _HIDDEN_SETTINGS_CATEGORIES
    if _HIDDEN_SETTINGS_CATEGORIES is None:
        refresh_settings_categories_cache()
    norm = str(category_id or "extras").strip().lower()
    return norm not in (_HIDDEN_SETTINGS_CATEGORIES or set())


def list_all_settings_categories(hub: Optional[RegistryHub] = None) -> list:
    """Return all standard categories plus any custom categories declared by registered sections."""
    cats = list(STANDARD_SETTINGS_CATEGORIES)
    seen = {cid for cid, _label, _icon in cats}
    target_hub = hub or get_registry_hub()
    for sec in target_hub.settings_sections.values():
        cid, label, icon = resolve_section_category(sec)
        if cid and cid not in seen:
            seen.add(cid)
            cats.append((cid, label, icon))
    return cats


def draw_animate_mode_button(
    layout: Any,
    context: Any,
    arm: Any,
    *,
    operator_id: str = "genshin.toggle_animate_mode",
    is_active: Optional[bool] = None,
) -> bool:
    """Draw the unified Enable/Disable Animate Mode operator button."""
    if not is_settings_category_visible("animate_mode"):
        return False
    if is_active is None:
        try:
            from setup_wizard.operators.genshin_animate_mode import is_genshin_animate_mode

            is_anim = bool(is_genshin_animate_mode(arm, context=context))
        except Exception:
            is_anim = False
    else:
        is_anim = bool(is_active)
    layout.operator(
        operator_id,
        text="Disable Animate Mode" if is_anim else "Enable Animate Mode",
        icon="SHADING_TEXTURE" if is_anim else "RESTRICT_RENDER_OFF",
    )
    return is_anim


def draw_hair_clothes_physics_section(layout: Any, context: Any) -> bool:
    """Draw the unified Hair & Clothes Physics box."""
    if not is_settings_category_visible("physics"):
        return False
    box_physics = layout.box()
    box_physics.label(text="Hair & Clothes Physics", icon="PHYSICS")
    col_physics = box_physics.column(align=True)
    try:
        from setup_wizard.character_rig_setup.rig_ui_utils import has_hair_clothes_physics

        physics_present = bool(has_hair_clothes_physics(context))
    except Exception:
        physics_present = False
    if physics_present:
        col_physics.prop(context.scene, "gi_hair_physics_influence", text="Hair Physics", slider=True)
        col_physics.prop(context.scene, "gi_clothes_physics_influence", text="Clothes Physics", slider=True)
        box_physics.column(align=True).operator(
            "hoyoverse.remove_hair_clothes_physics",
            text="Remove Physics",
            icon="PANEL_CLOSE",
        )
    else:
        col_physics.operator(
            "hoyoverse.apply_hair_clothes_physics",
            text="Apply Physics",
            icon="FILE_REFRESH",
        )
    return physics_present


def draw_lighting_control_selector(
    layout: Any,
    scene: Any,
    prop_name: str,
    *,
    label: str = "Lighting Type:",
) -> bool:
    """Draw the Light Panel vs This Panel selector and return True when ``PANEL`` mode is active."""
    col_type = layout.column(align=False)
    col_type.label(text=label)
    row_btn = col_type.row(align=True)
    row_btn.prop(scene, prop_name, expand=True)
    return getattr(scene, prop_name, "PANEL") == "PANEL"


def draw_controls(
    layout: Any,
    specs: Sequence[ControlSpec],
    *,
    context: Any = None,
    arm: Any = None,
    node: Any = None,
) -> int:
    """Declaratively render a sequence of ``ControlSpec`` entries."""
    drawn = 0
    for spec in specs:
        ctype = spec.control_type
        if ctype == "label":
            layout.label(text=spec.label, icon=spec.icon or "NONE")
            drawn += 1
        elif ctype == "operator" and isinstance(spec.target, OperatorActionRef):
            op = layout.operator(spec.target.bl_idname, text=spec.label, icon=spec.icon or "NONE")
            for k, v in spec.target.kwargs.items():
                if hasattr(op, k):
                    setattr(op, k, v)
            drawn += 1
        elif ctype == "prop":
            if isinstance(spec.target, ObjectPropRef) and arm is not None:
                layout.prop(arm, spec.target.prop_name, text=spec.label, slider=spec.slider)
                drawn += 1
            elif node is not None and hasattr(spec.target, "socket_names"):
                sock = find_unlinked_socket(node, spec.target.socket_names)
                if draw_animatable_socket(layout, sock, spec.label, slider=spec.slider):
                    drawn += 1
    return drawn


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


def has_visible_extension_sections(
    context: Any,
    arm: Any,
    game_id: str,
    *,
    hub: Optional[RegistryHub] = None,
    placement: Optional[str] = None,
) -> bool:
    """Return True only if at least one extension SettingsSectionSpec will actually draw for ``arm``."""
    target_hub = hub or get_registry_hub()
    sections = target_hub.settings_sections_for_game(game_id)
    if not sections:
        return False
    norm_place = str(placement).strip().upper() if placement else None
    active_shader_id = str(read_armature_prop_compat(arm, "gacha_active_shader_id", default="") or "")
    for sec in sections:
        if norm_place and str(getattr(sec, "placement", "BOTTOM") or "BOTTOM").strip().upper() != norm_place:
            continue
        if getattr(sec, "shader_ids", ()) and active_shader_id not in sec.shader_ids:
            continue
        sec_cat_id, _, _ = resolve_section_category(sec)
        if not is_settings_category_visible(sec_cat_id):
            continue
        poll_fn = getattr(sec, "poll", None)
        if callable(poll_fn):
            try:
                if not poll_fn(context, arm):
                    continue
            except Exception:
                continue
        if callable(getattr(sec, "draw_callback", None)) or getattr(sec, "controls", ()):
            return True
    return False


def draw_registered_extension_sections(
    layout: Any,
    context: Any,
    arm: Any,
    game_id: str,
    *,
    hub: Optional[RegistryHub] = None,
    include_profile_ui: bool = True,
    placement: Optional[str] = None,
) -> int:
    """Draw any extension-registered SettingsSectionSpecs (and character profile UI) for ``game_id``."""
    target_hub = hub or get_registry_hub()
    sections = target_hub.settings_sections_for_game(game_id)
    norm_place = str(placement).strip().upper() if placement else None
    if norm_place is None:
        # When drawing all placements together (extension games), TOP sections render before BOTTOM.
        sections = sorted(
            sections,
            key=lambda s: (0 if str(getattr(s, "placement", "BOTTOM")).upper() == "TOP" else 1, getattr(s, "order", 100)),
        )
    active_shader_id = str(read_armature_prop_compat(arm, "gacha_active_shader_id", default="") or "")
    drawn = 0
    for sec in sections:
        if norm_place and str(getattr(sec, "placement", "BOTTOM") or "BOTTOM").strip().upper() != norm_place:
            continue
        if getattr(sec, "shader_ids", ()) and active_shader_id not in sec.shader_ids:
            continue
        poll_fn = getattr(sec, "poll", None)
        if callable(poll_fn):
            try:
                if not poll_fn(context, arm):
                    continue
            except Exception:
                continue
        cat_id, _cat_label, _cat_icon = resolve_section_category(sec)
        if cat_id and not is_settings_category_visible(cat_id):
            continue
        box = layout.box()
        box.label(text=sec.title, icon=sec.icon or "PREFERENCES")
        if callable(sec.draw_callback):
            try:
                sec.draw_callback(box, context, arm)
            except Exception as exc:
                box.label(text=f"Error: {exc}", icon="ERROR")
        drawn += 1

    if include_profile_ui:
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

    def _detach_action_from_tree(target_tree, act) -> bool:
        ad = getattr(target_tree, "animation_data", None)
        if ad is None:
            return False
        has_drivers = bool(ad.drivers and len(ad.drivers) > 0)
        has_nla = bool(ad.nla_tracks and any(t.strips for t in ad.nla_tracks))
        if ad.action == act:
            if has_drivers or has_nla:
                ad.action = None
            else:
                target_tree.animation_data_clear()
            return True
        if ad.action is None and not has_drivers and not has_nla:
            target_tree.animation_data_clear()
            return True
        return False

    for act in empty_actions:
        owners = list(umap.get(act, ()))
        if owners:
            for owner in owners:
                target_tree = None
                if isinstance(owner, bpy.types.ShaderNodeTree):
                    target_tree = owner
                elif isinstance(owner, bpy.types.Material) and getattr(owner, "node_tree", None) is not None:
                    target_tree = owner.node_tree
                if target_tree is not None and _detach_action_from_tree(target_tree, act):
                    pruned += 1
        else:
            # Blender 4.1.x omits ShaderNodeTree.animation_data.action from user_map();
            # fall back to character-scoped node groups and materials.
            from setup_wizard.materials.scope import iter_scoped_materials, iter_scoped_node_groups

            for ng in iter_scoped_node_groups():
                if _detach_action_from_tree(ng, act):
                    pruned += 1
            for mat in iter_scoped_materials():
                nt = getattr(mat, "node_tree", None)
                if nt is not None and _detach_action_from_tree(nt, act):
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
