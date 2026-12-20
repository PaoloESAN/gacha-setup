"""Lock-respecting helper for configuring outline Geometry Nodes modifiers."""

from __future__ import annotations

from typing import Any, Mapping, Optional

from setup_wizard.materials.defaults_store import is_socket_locked


def _modifier_has_socket(modifier: Any, sock_name: str) -> bool:
    """Return True if ``modifier`` exposes an input/property matching ``sock_name``."""
    from setup_wizard.utils.modifier_utils import has_modifier_property

    if has_modifier_property(modifier, sock_name):
        return True
    ng = getattr(modifier, "node_group", None)
    interface = getattr(ng, "interface", None) if ng is not None else None
    items = getattr(interface, "items_tree", None) if interface is not None else None
    if items is not None:
        for item in items:
            if (
                getattr(item, "item_type", None) == "SOCKET"
                and getattr(item, "in_out", None) == "INPUT"
                and (getattr(item, "name", None) == sock_name or getattr(item, "identifier", None) == sock_name)
            ):
                return True
    return False


def _can_write_outline_socket(mesh: Any, modifier: Any, sock_name: str, respect_locks: bool) -> bool:
    if not respect_locks:
        return True
    if is_socket_locked(mesh, sock_name):
        return False
    ng = getattr(modifier, "node_group", None)
    if ng is not None and is_socket_locked(ng, sock_name):
        return False
    return True


def set_outline_modifier_property_safe(
    mesh: Any,
    modifier: Any,
    sock_name: str,
    value: Any,
    *,
    respect_locks: bool = True,
) -> bool:
    """Write ``value`` to an outline Geometry Nodes modifier socket if unlocked and present."""
    from setup_wizard.utils.modifier_utils import set_modifier_property

    if modifier is None or getattr(modifier, "type", None) != "NODES":
        return False
    if not _can_write_outline_socket(mesh, modifier, sock_name, respect_locks):
        return False
    if not _modifier_has_socket(modifier, sock_name):
        return False
    set_modifier_property(modifier, sock_name, value)
    return True


def configure_outline_modifier(
    mesh: Any,
    modifier: Any,
    *,
    thickness: Optional[float] = None,
    material_bindings: Optional[Mapping[str, Any]] = None,
    toggles: Optional[Mapping[str, bool]] = None,
    extra_properties: Optional[Mapping[str, Any]] = None,
    respect_locks: bool = True,
) -> int:
    """Apply outline thickness, material bindings, toggles, and extra properties using ``modifier_utils``."""
    from setup_wizard.utils.modifier_utils import set_modifier_property

    if modifier is None or getattr(modifier, "type", None) != "NODES":
        return 0
    updated = 0

    if thickness is not None:
        for sock_name in ("Outline Thickness", "Thickness", "Socket_12"):
            if _can_write_outline_socket(mesh, modifier, sock_name, respect_locks) and _modifier_has_socket(
                modifier, sock_name
            ):
                set_modifier_property(modifier, sock_name, float(thickness))
                updated += 1
                break

    for sock_name, val in (toggles or {}).items():
        if _can_write_outline_socket(mesh, modifier, sock_name, respect_locks) and _modifier_has_socket(
            modifier, sock_name
        ):
            set_modifier_property(modifier, sock_name, bool(val))
            updated += 1

    for sock_name, mat in (material_bindings or {}).items():
        if _modifier_has_socket(modifier, sock_name):
            set_modifier_property(modifier, sock_name, mat)
            updated += 1

    for sock_name, val in (extra_properties or {}).items():
        if _can_write_outline_socket(mesh, modifier, sock_name, respect_locks) and _modifier_has_socket(
            modifier, sock_name
        ):
            set_modifier_property(modifier, sock_name, val)
            updated += 1

    return updated
