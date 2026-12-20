"""Lock-respecting helper for configuring outline Geometry Nodes modifiers."""

from __future__ import annotations

from typing import Any, Mapping, Optional

from setup_wizard.materials.defaults_store import is_socket_locked


def configure_outline_modifier(
    mesh: Any,
    modifier: Any,
    *,
    thickness: Optional[float] = None,
    material_bindings: Optional[Mapping[str, Any]] = None,
    toggles: Optional[Mapping[str, bool]] = None,
    respect_locks: bool = True,
) -> int:
    """Apply outline thickness, material bindings, and toggles using ``modifier_utils``."""
    from setup_wizard.utils.modifier_utils import set_modifier_property

    if modifier is None or getattr(modifier, "type", None) != "NODES":
        return 0
    ng = getattr(modifier, "node_group", None)
    updated = 0

    def _can_write(sock_name: str) -> bool:
        if not respect_locks:
            return True
        if is_socket_locked(mesh, sock_name):
            return False
        if ng is not None and is_socket_locked(ng, sock_name):
            return False
        return True

    if thickness is not None:
        for sock_name in ("Outline Thickness", "Thickness", "Socket_12"):
            if _can_write(sock_name) and set_modifier_property(modifier, sock_name, float(thickness)):
                updated += 1
                break

    for sock_name, val in (toggles or {}).items():
        if _can_write(sock_name) and set_modifier_property(modifier, sock_name, bool(val)):
            updated += 1

    for sock_name, mat in (material_bindings or {}).items():
        if set_modifier_property(modifier, sock_name, mat):
            updated += 1

    return updated
