"""Extensible texture resolver (pure Python) and scoped Blender image binder."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Mapping, Optional, Sequence, Tuple

from setup_wizard.api.registries import RegistryHub, get_registry_hub
from setup_wizard.materials.json_parser import ParsedMaterialData

DEFAULT_SLOT_TOKENS: Mapping[str, Tuple[str, ...]] = {
    "diffuse": ("_maintex", "_basemap", "_diffuse", "_albedo", "_d", "basecolor", "diffuse"),
    "lightmap": ("_lightmap", "_light_map", "_lm", "lightmap"),
    "normal": ("_bumpmap", "_normalmap", "_normal", "_n", "_hn"),
    "shadow_ramp": ("_ramp", "shadowramp", "shadow_ramp"),
    "metalmap": ("_metalmap", "_matcap", "metalmap"),
    "facemap": ("_facemap", "facemap"),
    "stockings": ("_stockings", "stocking"),
    "emissive": ("_emissive", "_emission", "_e"),
    "alpha": ("_alpha", "_mask", "_opacity"),
    "mra": ("_mra", "_orm", "_arm"),
    "sdf": ("_sdf", "sdf"),
}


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
    alpha_mode: str = "CHANNEL_PACKED",
    non_color_slots: Sequence[str] = ("lightmap", "normal", "metalmap", "mra", "sdf", "facemap"),
) -> int:
    """Load and bind resolved texture paths strictly into ``mat``'s image nodes."""
    if mat is None or not getattr(mat, "use_nodes", False) or not mat.node_tree:
        return 0
    import bpy

    non_color_set = {s.lower() for s in non_color_slots}
    bound = 0
    for slot, path in resolved_paths.items():
        node_name = (node_map or {}).get(slot, slot)
        node = mat.node_tree.nodes.get(node_name)
        if node is None or node.type != "TEX_IMAGE":
            continue
        img = bpy.data.images.load(str(path), check_existing=True)
        try:
            img.alpha_mode = alpha_mode
        except Exception:
            pass
        if slot.lower() in non_color_set:
            try:
                img.colorspace_settings.name = "Non-Color"
            except Exception:
                pass
        node.image = img
        bound += 1
    return bound
