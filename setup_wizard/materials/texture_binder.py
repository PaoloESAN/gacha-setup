"""Extensible texture resolver (pure Python) and scoped Blender image binder."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Mapping, Optional, Sequence, Tuple

from setup_wizard.api.registries import RegistryHub, get_registry_hub
from setup_wizard.materials.contracts import (
    STANDARD_SHADER_NODE_NAMES,
    STANDARD_TEXTURE_SLOTS,
    get_node_name_for_slot,
)
from setup_wizard.materials.json_parser import ParsedMaterialData

SUPPORTED_IMAGE_EXTENSIONS: Tuple[str, ...] = (
    ".png",
    ".tga",
    ".dds",
    ".jpg",
    ".jpeg",
    ".exr",
    ".bmp",
    ".tif",
    ".tiff",
)

DEFAULT_SLOT_TOKENS: Mapping[str, Tuple[str, ...]] = {
    slot_id: spec.tokens for slot_id, spec in STANDARD_TEXTURE_SLOTS.items()
}


def index_texture_directory(directory: str | Path, *, recursive: bool = True) -> Dict[str, Path]:
    """Index image files in ``directory`` keyed by lowercase filename stem."""
    root = Path(directory)
    if not root.is_dir():
        return {}
    ext_set = {e.lower() for e in SUPPORTED_IMAGE_EXTENSIONS}
    iterator = root.rglob("*") if recursive else root.iterdir()
    index: Dict[str, Path] = {}
    for entry in iterator:
        if entry.is_file() and entry.suffix.lower() in ext_set:
            stem = entry.stem.lower()
            index.setdefault(stem, entry)
    return index


class TextureResolverEngine:
    """Resolves semantic texture slots using extension rules -> JSON -> filename scoring."""

    def __init__(self, hub: Optional[RegistryHub] = None) -> None:
        self.hub = hub or get_registry_hub()

    def _lookup_stem(self, raw_stem: str, image_index: Mapping[str, Path]) -> Optional[Path]:
        if not raw_stem:
            return None
        key = Path(raw_stem).stem.lower()
        return image_index.get(key)

    def resolve_for_material(
        self,
        game_id: str,
        shader_id: str,
        material_name: str,
        image_index: Mapping[str, Path],
        *,
        parsed_json: Optional[ParsedMaterialData] = None,
        mesh_name: str = "",
    ) -> Dict[str, Path]:
        resolved: Dict[str, Path] = {}
        specs = self.hub.texture_resolvers_for(game_id, shader_id)

        # 1. Custom callable resolvers (highest priority)
        for spec in specs:
            if spec.resolver is not None:
                try:
                    ext_res = spec.resolver(
                        material_name=material_name,
                        mesh_name=mesh_name,
                        parsed_json=parsed_json,
                        image_index=image_index,
                    )
                    if isinstance(ext_res, Mapping):
                        for slot, path in ext_res.items():
                            if path and slot not in resolved:
                                resolved[slot] = Path(path)
                except Exception:
                    pass

        # 2. Declarative slot_mappings from extensions / built-ins matched against JSON
        if parsed_json and parsed_json.textures:
            for spec in specs:
                for slot, json_keys in spec.slot_mappings.items():
                    if slot in resolved:
                        continue
                    for jkey in json_keys:
                        raw_tex = parsed_json.textures.get(jkey)
                        if raw_tex:
                            hit = self._lookup_stem(raw_tex, image_index)
                            if hit is not None:
                                resolved[slot] = hit
                                break

            # 3. Canonical JSON key matching
            for jkey, raw_tex in parsed_json.textures.items():
                jlow = jkey.lower()
                hit = self._lookup_stem(raw_tex, image_index)
                if hit is None:
                    continue
                for slot, tokens in DEFAULT_SLOT_TOKENS.items():
                    if slot in resolved:
                        continue
                    if any(tok == jlow or tok in jlow for tok in tokens):
                        resolved[slot] = hit
                        break

        # 4. Fallback filename token scoring scoped to material name
        mat_tokens = [
            t for t in material_name.lower().replace("-", "_").split("_")
            if len(t) >= 3 and t not in ("mat", "avatar", "girl", "boy", "male", "female", "lady", "mi")
        ]
        if mat_tokens:
            for slot, tokens in DEFAULT_SLOT_TOKENS.items():
                if slot in resolved:
                    continue
                best_score = 0
                best_path: Optional[Path] = None
                for stem, path in image_index.items():
                    if not any(stem.endswith(tok) or tok in stem for tok in tokens):
                        continue
                    score = sum(1 for mt in mat_tokens if mt in stem)
                    if score > best_score:
                        best_score = score
                        best_path = path
                if best_path is not None and best_score > 0:
                    resolved[slot] = best_path

        return resolved


def bind_textures_to_material(
    mat,
    resolved_paths: Mapping[str, Path],
    *,
    node_map: Optional[Mapping[str, str]] = None,
    socket_map: Optional[Mapping[str, Tuple[str, ...]]] = None,
    alpha_mode: Optional[str] = None,
    non_color_slots: Optional[Sequence[str]] = None,
) -> int:
    """Load and bind resolved texture paths strictly into ``mat``'s image nodes or sockets.

    Node resolution order for each slot:
      1. Explicit ``node_map[slot]``
      2. Standard contract name ``SW_<Slot>`` (``STANDARD_SHADER_NODE_NAMES``)
      3. Raw ``slot`` name
      4. Optional ``socket_map[slot] = (target_node_name, socket_name[, output_name])``
         which creates/reuses a ``TEX_IMAGE`` node named ``SW_<Slot>`` and links it.
    """
    if mat is None or not getattr(mat, "use_nodes", False) or not getattr(mat, "node_tree", None):
        return 0
    import bpy

    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    non_color_override = {s.lower() for s in non_color_slots} if non_color_slots is not None else None
    bound = 0

    for slot, path in resolved_paths.items():
        slot_low = str(slot).lower()
        slot_spec = STANDARD_TEXTURE_SLOTS.get(slot_low)

        candidates = []
        if node_map and slot in node_map:
            candidates.append(str(node_map[slot]))
        elif node_map and slot_low in node_map:
            candidates.append(str(node_map[slot_low]))
        std_name = STANDARD_SHADER_NODE_NAMES.get(slot_low)
        if std_name and std_name not in candidates:
            candidates.append(std_name)
        if slot not in candidates:
            candidates.append(slot)

        node = None
        for cand in candidates:
            found = nodes.get(cand)
            if found is not None and found.type == "TEX_IMAGE":
                node = found
                break

        created_for_socket = None
        if node is None and socket_map:
            sock_spec = socket_map.get(slot) or socket_map.get(slot_low)
            if sock_spec and len(sock_spec) >= 2:
                target_node_name = sock_spec[0]
                target_sock_name = sock_spec[1]
                out_name = sock_spec[2] if len(sock_spec) >= 3 else "Color"
                target_node = nodes.get(target_node_name)
                if target_node is not None and target_node.inputs.get(target_sock_name) is not None:
                    img_node_name = get_node_name_for_slot(slot, node_map)
                    node = nodes.new("ShaderNodeTexImage")
                    node.name = img_node_name
                    node.label = img_node_name
                    created_for_socket = (target_node.inputs.get(target_sock_name), out_name)

        if node is None:
            continue

        img = bpy.data.images.load(str(path), check_existing=True)
        eff_alpha = alpha_mode if alpha_mode is not None else (
            slot_spec.default_alpha_mode if slot_spec is not None else "CHANNEL_PACKED"
        )
        try:
            img.alpha_mode = eff_alpha
        except Exception:
            pass

        is_non_color = (
            (slot_low in non_color_override)
            if non_color_override is not None
            else (slot_spec.default_colorspace == "Non-Color" if slot_spec is not None else False)
        )
        if is_non_color:
            try:
                img.colorspace_settings.name = "Non-Color"
            except Exception:
                pass
        elif slot_spec is not None and slot_spec.default_colorspace == "sRGB":
            try:
                img.colorspace_settings.name = "sRGB"
            except Exception:
                pass

        node.image = img
        if created_for_socket is not None:
            target_sock, out_name = created_for_socket
            out_sock = node.outputs.get(out_name) or node.outputs.get("Color")
            if out_sock is not None:
                links.new(out_sock, target_sock)
        bound += 1

    return bound
