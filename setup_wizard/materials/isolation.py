"""Per-character shader node group isolation (eliminating shared mutable group leaks)."""

from __future__ import annotations

from typing import Dict, List, Sequence

DEFAULT_MUTABLE_GROUP_KEYWORDS = (
    "global material properties",
    "globalproperties",
    "shader textures",
    "shadow ramp",
    "face lightmap",
    "stockings",
    "metallic matcap",
    "color palette",
    "face factor",
    "shadow alpha",
)

OWNER_ARMATURE_PROP = "_owner_armature"


def _is_mutable_group(name: str, keywords: Sequence[str]) -> bool:
    low = (name or "").lower()
    return any(k in low for k in keywords)


def _read_gn_modifier_socket(mod, identifier: str):
    """Read a Geometry Nodes modifier input socket across Blender 4.x (IDProperty) and 5.x (mod.properties.inputs)."""
    props = getattr(mod, "properties", None)
    if props is not None:
        inputs = getattr(props, "inputs", None)
        if inputs is None:
            try:
                inputs = props["inputs"]
            except Exception:
                inputs = None
        if inputs is not None:
            sock = getattr(inputs, identifier, None)
            if sock is None:
                try:
                    sock = inputs[identifier]
                except Exception:
                    sock = None
            if sock is not None:
                if hasattr(sock, "value"):
                    try:
                        return sock.value
                    except Exception:
                        pass
                try:
                    return sock["value"]
                except Exception:
                    pass
    try:
        return mod.get(identifier)
    except Exception:
        try:
            return mod[identifier]
        except Exception:
            return None


def _collect_character_materials(meshes: Sequence[object]) -> List[object]:
    seen = set()
    mats: List[object] = []
    for mesh in meshes:
        if mesh is None:
            continue
        for slot in getattr(mesh, "material_slots", ()) or ():
            mat = getattr(slot, "material", None)
            if mat is not None and id(mat) not in seen:
                seen.add(id(mat))
                mats.append(mat)
        for mod in getattr(mesh, "modifiers", ()) or ():
            if getattr(mod, "type", None) == "NODES" and getattr(mod, "node_group", None):
                iface = getattr(mod.node_group, "interface", None)
                for item in getattr(iface, "items_tree", ()) or ():
                    if getattr(item, "in_out", None) == "INPUT" and getattr(item, "socket_type", None) == "NodeSocketMaterial":
                        mat = _read_gn_modifier_socket(mod, item.identifier)
                        if mat is not None and id(mat) not in seen:
                            seen.add(id(mat))
                            mats.append(mat)
    return mats


def isolate_character_shader_resources(
    armature,
    meshes: Sequence[object],
    *,
    mutable_group_keywords: Sequence[str] = DEFAULT_MUTABLE_GROUP_KEYWORDS,
    copy_unowned: bool = True,
) -> List[object]:
    """Clone mutable shader node groups so each character owns isolated copies.

    Only inspects materials attached to ``meshes`` (never sweeps global
    ``bpy.data.materials`` or ``bpy.data.node_groups``).
    """
    if armature is None or not meshes:
        return []

    owner_name = getattr(armature, "name", "")
    cloned_map: Dict[int, object] = {}
    isolated: List[object] = []
    visited_trees = set()

    def _isolate_tree(tree):
        if tree is None:
            return
        tid = id(tree)
        if tid in visited_trees:
            return
        visited_trees.add(tid)

        for node in getattr(tree, "nodes", ()) or ():
            if getattr(node, "type", None) != "GROUP":
                continue
            nt = getattr(node, "node_tree", None)
            if nt is None:
                continue

            if _is_mutable_group(getattr(nt, "name", ""), mutable_group_keywords):
                nt_owner = nt.get(OWNER_ARMATURE_PROP, "")
                if nt_owner == owner_name:
                    if nt not in isolated:
                        isolated.append(nt)
                    _isolate_tree(nt)
                    continue
                if not copy_unowned and not nt_owner:
                    try:
                        nt[OWNER_ARMATURE_PROP] = owner_name
                    except Exception:
                        pass
                    if nt not in isolated:
                        isolated.append(nt)
                    _isolate_tree(nt)
                    continue

                orig_id = id(nt)
                if orig_id not in cloned_map:
                    clone = nt.copy()
                    clone[OWNER_ARMATURE_PROP] = owner_name
                    cloned_map[orig_id] = clone
                    isolated.append(clone)
                    _isolate_tree(clone)
                node.node_tree = cloned_map[orig_id]
            else:
                _isolate_tree(nt)

    for mat in _collect_character_materials(meshes):
        if getattr(mat, "use_nodes", False) and getattr(mat, "node_tree", None):
            _isolate_tree(mat.node_tree)

    return isolated
