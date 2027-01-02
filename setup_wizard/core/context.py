"""Character-scoped execution context passed through every setup pipeline stage."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from setup_wizard.api.types import RigConfig


@dataclass
class SetupContext:
    """Strictly scoped context for a single character setup run.

    Every pipeline stage, importer, material setter, and character profile hook
    should operate exclusively on ``armature``, ``meshes``, ``materials``, and
    ``isolated_node_groups`` inside this context rather than sweeping ``bpy.data.*``.
    """

    game_id: str
    shader_id: str = ""
    char_dir: str = ""
    char_name: str = ""
    collection: Optional[Any] = None
    armature: Optional[Any] = None
    meshes: List[Any] = field(default_factory=list)
    materials: List[Any] = field(default_factory=list)
    isolated_node_groups: List[Any] = field(default_factory=list)
    rig_config: RigConfig = field(default_factory=RigConfig)
    character_profile: Optional[Any] = None
    blender_context: Optional[Any] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def iter_character_materials(self) -> List[Any]:
        """Return unique materials belonging strictly to this character."""
        seen = set()
        result: List[Any] = []
        for mat in self.materials:
            if mat is not None and id(mat) not in seen:
                seen.add(id(mat))
                result.append(mat)
        for mesh in self.meshes:
            for slot in getattr(mesh, "material_slots", ()) or ():
                mat = getattr(slot, "material", None)
                if mat is not None and id(mat) not in seen:
                    seen.add(id(mat))
                    result.append(mat)
        return result

    def iter_character_node_groups(self) -> List[Any]:
        """Return unique node groups registered or referenced by this character."""
        seen = set()
        result: List[Any] = []

        def _visit(tree: Any) -> None:
            if tree is None or id(tree) in seen:
                return
            seen.add(id(tree))
            result.append(tree)
            for node in getattr(tree, "nodes", ()) or ():
                child = getattr(node, "node_tree", None)
                if child is not None:
                    _visit(child)

        for ng in self.isolated_node_groups:
            _visit(ng)
        for mat in self.iter_character_materials():
            if getattr(mat, "use_nodes", False):
                _visit(getattr(mat, "node_tree", None))
        return result
