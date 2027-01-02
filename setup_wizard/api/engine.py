"""Pure-Python engine capability detection & Goo Engine helpers.

Safe to import outside Blender (no top-level ``bpy`` import).
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Tuple

KNOWN_GOO_NODE_CLASSES: Tuple[str, ...] = (
    "ShaderNodeSetDepth",
    "ShaderNodeShaderInfo",
    "ShaderNodeCurvature",
    "ShaderNodeScreenspaceInfo",
)


def _get_bpy():
    try:
        import bpy

        return bpy
    except ImportError:
        return None


def has_shader_node(bl_idname: str) -> bool:
    """Return True if Blender currently exposes shader node class ``bl_idname``."""
    bpy = _get_bpy()
    if bpy is None or not bl_idname:
        return False
    return getattr(bpy.types, bl_idname, None) is not None


def is_goo_engine() -> bool:
    """Detect Goo Engine via native node registration (works on 4.1-4.4+ forks)."""
    return has_shader_node("ShaderNodeSetDepth")


def blender_version() -> Tuple[int, int, int]:
    """Return the running ``(major, minor, patch)`` Blender version, or ``(0, 0, 0)`` outside Blender."""
    bpy = _get_bpy()
    if bpy is None:
        return (0, 0, 0)
    ver = getattr(bpy.app, "version", (0, 0, 0))
    return (int(ver[0]), int(ver[1]), int(ver[2]))


def is_eevee_next() -> bool:
    """Return True on Blender 4.2+ (EEVEE Next)."""
    return blender_version() >= (4, 2, 0)


def get_capabilities() -> Dict[str, Any]:
    """Return a JSON-serializable summary of the current Blender/Goo runtime."""
    available_goo = [cls_name for cls_name in KNOWN_GOO_NODE_CLASSES if has_shader_node(cls_name)]
    return {
        "is_goo": is_goo_engine(),
        "eevee_next": is_eevee_next(),
        "blender_version": blender_version(),
        "available_goo_nodes": tuple(available_goo),
    }


def apply_goo_link_variants(material_or_tree: Any, *, prefer_native: Optional[bool] = None) -> int:
    """Apply ``gacha_goo_links`` link variants on a single material or ShaderNodeTree.

    Never sweeps global ``bpy.data.materials`` or ``bpy.data.node_groups``.
    """
    if material_or_tree is None:
        return 0
    tree = getattr(material_or_tree, "node_tree", None)
    if tree is None:
        tree = material_or_tree
    nodes = getattr(tree, "nodes", None)
    links = getattr(tree, "links", None)
    if nodes is None or links is None or not hasattr(tree, "get"):
        return 0

    raw = tree.get("gacha_goo_links")
    if not raw:
        return 0
    try:
        variants = json.loads(raw) if isinstance(raw, str) else dict(raw)
    except Exception:
        return 0

    use_native = is_goo_engine() if prefer_native is None else bool(prefer_native)
    entries = variants.get("native" if use_native else "standard") or []
    applied = 0
    for entry in entries:
        if not isinstance(entry, (list, tuple)) or len(entry) < 4:
            continue
        src_n, src_s, dst_n, dst_s = entry[:4]
        src_node = nodes.get(src_n)
        dst_node = nodes.get(dst_n)
        if src_node is None or dst_node is None:
            continue
        src_sock = src_node.outputs.get(src_s) if hasattr(src_node.outputs, "get") else None
        dst_sock = dst_node.inputs.get(dst_s) if hasattr(dst_node.inputs, "get") else None
        if src_sock is not None and dst_sock is not None:
            links.new(src_sock, dst_sock)
            applied += 1
    return applied


class EngineAPI:
    """Public Blender / Goo Engine runtime capability helpers."""

    @staticmethod
    def is_goo_engine() -> bool:
        return is_goo_engine()

    @staticmethod
    def has_shader_node(bl_idname: str) -> bool:
        return has_shader_node(bl_idname)

    @staticmethod
    def blender_version() -> Tuple[int, int, int]:
        return blender_version()

    @staticmethod
    def is_eevee_next() -> bool:
        return is_eevee_next()

    @staticmethod
    def get_capabilities() -> Dict[str, Any]:
        return get_capabilities()

    @staticmethod
    def apply_goo_link_variants(material_or_tree: Any, *, prefer_native: Optional[bool] = None) -> int:
        return apply_goo_link_variants(material_or_tree, prefer_native=prefer_native)

    @staticmethod
    def setup_compositor(context: Any, mode: str) -> Any:
        from setup_wizard.ui.compositor_setup import apply_compositor_for_game

        return apply_compositor_for_game(context, mode)


engine = EngineAPI()
