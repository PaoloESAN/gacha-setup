"""5-layer protected shader defaults resolver and lock-respecting socket writer.

Precedence (lowest -> highest):
  1. ``ShaderDefinition.defaults`` (frozen built-in / extension shader base)
  2. Character JSON material data
  3. CharacterSetupProfile ``shader_overrides``
  4. Extension ``ShaderDefaultOverride`` entries (sorted by priority)
  5. Persisted user ``ShaderDefaultOverride`` entries (``shader_defaults.json``)

Any socket marked ``locked=True`` cannot be overwritten by lower-precedence
layers, character JSONs, or game scripts.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence

from setup_wizard.api.registries import RegistryHub, get_registry_hub
from setup_wizard.core.user_store import UserConfigStore

LOCKED_SOCKETS_PROP = "_sw_locked_sockets"
USER_MODIFIED_SOCKETS_PROP = "_sw_user_modified_sockets"


@dataclass(frozen=True)
class ResolvedSocketDefault:
    target_socket: str
    value: Any
    source: str
    locked: bool = False


def resolve_shader_defaults(
    game_id: str,
    shader_id: str,
    *,
    hub: Optional[RegistryHub] = None,
    user_store: Optional[UserConfigStore] = None,
    json_values: Optional[Mapping[str, Any]] = None,
    profile_overrides: Optional[Mapping[str, Any]] = None,
) -> Dict[str, ResolvedSocketDefault]:
    """Compute final per-socket defaults enforcing 5-layer precedence and lock protection."""
    target_hub = hub or get_registry_hub()
    store = user_store or UserConfigStore()
    norm_game = str(game_id or "").strip().upper()
    norm_shader = str(shader_id or "").strip()

    resolved: Dict[str, ResolvedSocketDefault] = {}

    def _apply(socket_name: str, value: Any, source: str, locked: bool = False, override_lock: bool = False) -> None:
        existing = resolved.get(socket_name)
        if existing is not None and existing.locked and not override_lock:
            return
        resolved[socket_name] = ResolvedSocketDefault(
            target_socket=socket_name,
            value=value,
            source=source,
            locked=bool(locked or (existing.locked if existing else False)),
        )

    # Layer 1: Immutable ShaderDefinition defaults
    shader_def = target_hub.shaders.get(norm_shader) if norm_shader else None
    if shader_def is not None:
        for sock, val in shader_def.defaults.items():
            _apply(str(sock), val, "shader_builtin", locked=False)

    # Layer 2: Character JSON values
    if json_values:
        for sock, val in json_values.items():
            _apply(str(sock), val, "character_json", locked=False)

    # Layer 3: CharacterSetupProfile overrides
    if profile_overrides:
        for sock, val in profile_overrides.items():
            _apply(str(sock), val, "character_profile", locked=False)

    # Layer 4: Extension ShaderDefaultOverride entries (ordered by priority)
    ext_overrides = [
        ov
        for ov in target_hub.shader_default_overrides.values()
        if (not ov.game_id or ov.game_id.strip().upper() == norm_game)
        and (not ov.shader_id or not norm_shader or ov.shader_id == norm_shader)
    ]
    ext_overrides.sort(key=lambda o: (o.priority, o.id))
    for ov in ext_overrides:
        _apply(ov.target_socket, ov.value, ov.source or "extension", locked=ov.locked, override_lock=ov.locked)

    # Layer 5: Persisted user overrides (highest precedence; can lock sockets permanently)
    user_overrides = [
        ov
        for ov in store.load_shader_defaults()
        if (not ov.game_id or ov.game_id.strip().upper() == norm_game)
        and (not ov.shader_id or not norm_shader or ov.shader_id == norm_shader)
    ]
    user_overrides.sort(key=lambda o: (o.priority, o.id))
    for ov in user_overrides:
        _apply(ov.target_socket, ov.value, "user", locked=ov.locked, override_lock=True)

    return resolved


def is_socket_locked(id_block: Any, socket_name: str) -> bool:
    """Return True if ``socket_name`` is locked on ``id_block``."""
    if id_block is None or not socket_name:
        return False
    try:
        locked = id_block.get(LOCKED_SOCKETS_PROP, ())
        return socket_name in list(locked)
    except Exception:
        return False


def mark_socket_locked(id_block: Any, socket_name: str, locked: bool = True) -> None:
    """Add or remove ``socket_name`` in ``id_block[LOCKED_SOCKETS_PROP]``."""
    if id_block is None or not socket_name:
        return
    try:
        current = set(id_block.get(LOCKED_SOCKETS_PROP, ()) or ())
        if locked:
            current.add(socket_name)
        else:
            current.discard(socket_name)
        id_block[LOCKED_SOCKETS_PROP] = sorted(current)
    except Exception:
        pass


def _coerce_socket_value(socket: Any, value: Any) -> Any:
    dv = getattr(socket, "default_value", None)
    if dv is None:
        return value
    if isinstance(dv, bool):
        return bool(value)
    if isinstance(dv, int):
        return int(value)
    if isinstance(dv, float):
        return float(value[0]) if isinstance(value, (list, tuple)) else float(value)
    if hasattr(dv, "__len__") and isinstance(value, (list, tuple)):
        target_len = len(dv)
        if target_len == 4 and len(value) == 3:
            return (float(value[0]), float(value[1]), float(value[2]), 1.0)
        if target_len == 3 and len(value) >= 3:
            return (float(value[0]), float(value[1]), float(value[2]))
        return tuple(float(x) for x in value[:target_len])
    return value


def set_socket_value_safe(
    id_block: Any,
    socket: Any,
    value: Any,
    *,
    force_lock: bool = False,
    respect_locks: bool = True,
) -> bool:
    """Assign ``socket.default_value`` respecting socket lock flags."""
    if socket is None:
        return False
    sock_name = getattr(socket, "name", "")
    if respect_locks and not force_lock and is_socket_locked(id_block, sock_name):
        return False
    try:
        socket.default_value = _coerce_socket_value(socket, value)
        if force_lock:
            mark_socket_locked(id_block, sock_name, True)
        return True
    except Exception:
        return False


def _iter_tree_target_sockets(tree: Any, group_filter: str, socket_name: str):
    if tree is None:
        return
    tree_name_low = getattr(tree, "name", "").lower()
    if group_filter and group_filter.lower() not in tree_name_low:
        return
    for node in getattr(tree, "nodes", ()) or ():
        for sock in getattr(node, "inputs", ()) or ():
            if sock.name == socket_name:
                yield sock


def apply_resolved_defaults_to_character(
    ctx: Any,
    resolved: Mapping[str, ResolvedSocketDefault],
) -> int:
    """Apply resolved defaults strictly to materials and isolated node groups in ``ctx``."""
    updated = 0
    materials = ctx.iter_character_materials()
    node_groups = ctx.iter_character_node_groups()

    for entry in resolved.values():
        target = entry.target_socket
        group_filter = ""
        mat_filter = ""
        sock_name = target
        if "::" in target:
            scope, sock_name = target.split("::", 1)
            if scope.startswith("material:"):
                mat_filter = scope.split(":", 1)[1].lower()
            else:
                group_filter = scope

        if mat_filter:
            for mat in materials:
                if mat_filter not in getattr(mat, "name", "").lower():
                    continue
                for sock in _iter_tree_target_sockets(getattr(mat, "node_tree", None), "", sock_name):
                    if set_socket_value_safe(mat, sock, entry.value, force_lock=entry.locked):
                        updated += 1
        elif group_filter:
            for ng in node_groups:
                for sock in _iter_tree_target_sockets(ng, group_filter, sock_name):
                    if set_socket_value_safe(ng, sock, entry.value, force_lock=entry.locked):
                        updated += 1
        else:
            for ng in node_groups:
                for sock in _iter_tree_target_sockets(ng, "", sock_name):
                    if set_socket_value_safe(ng, sock, entry.value, force_lock=entry.locked):
                        updated += 1
            for mat in materials:
                for sock in _iter_tree_target_sockets(getattr(mat, "node_tree", None), "", sock_name):
                    if set_socket_value_safe(mat, sock, entry.value, force_lock=entry.locked):
                        updated += 1

    return updated


def apply_user_locked_defaults_for_objects(
    game_id: str,
    shader_id: str,
    meshes: Sequence[Any],
    armature: Any = None,
    *,
    hub: Optional[RegistryHub] = None,
    user_store: Optional[UserConfigStore] = None,
) -> int:
    """Enforce persisted locked user overrides strictly on ``meshes`` / ``armature``."""
    from setup_wizard.core.context import SetupContext

    resolved = resolve_shader_defaults(game_id, shader_id, hub=hub, user_store=user_store)
    locked_only = {k: v for k, v in resolved.items() if v.locked}
    if not locked_only:
        return 0
    ctx = SetupContext(game_id=game_id, shader_id=shader_id, armature=armature, meshes=list(meshes))
    return apply_resolved_defaults_to_character(ctx, locked_only)
