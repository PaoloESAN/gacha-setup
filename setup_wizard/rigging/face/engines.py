"""Face-rig sharing matrix and public engine dispatch/builder helpers."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Dict, List, Mapping, Optional

from setup_wizard.api.registries import RegistryHub, get_registry_hub
from setup_wizard.rigging.face.common import find_armature_and_head

# Exact confirmed per-game face-rig sharing matrix:
# - Isaac 3D (isaacfacerig.blend): HSR, AKE, HNA
# - Shape Keys Panel 3D (shape_keys_panel.py): HSR, NTE, AKE, SP
# - On-Model / WuWa (wuwa_face_on_model.py / face_panel_wuwa.blend): WuWa, HI3, PGR
# - Game-exclusive: ZZZ (ZZZ_Facerig.blend), GI / Milastra (Face Plate 2D)
FACE_RIG_ENGINE_MAP: Dict[str, str] = {
    "GENSHIN_IMPACT": "genshin_face_plate",
    "MILASTRA_WONDERLAND": "genshin_face_plate",
    "HONKAI_STAR_RAIL": "isaac_3d+shape_keys_panel",
    "ARKNIGHTS_ENDFIELD": "isaac_3d+shape_keys_panel",
    "HONKAI_NEXUS_ANIMA": "isaac_3d",
    "NEVERNESS_TO_EVERNESS": "shape_keys_panel",
    "SILVER_PALACE": "shape_keys_panel",
    "WUTHERING_WAVES": "wuwa_on_model",
    "HONKAI_IMPACT_3RD": "wuwa_on_model",
    "PUNISHING_GRAY_RAVEN": "wuwa_on_model",
    "ZENLESS_ZONE_ZERO": "zzz_facerig",
}


def resolve_face_rig_engine(game_id: str, hub: Optional[RegistryHub] = None) -> str:
    """Resolve the face-rig engine identifier for ``game_id`` (built-in or extension)."""
    norm = str(game_id or "").strip().upper()
    target = hub or get_registry_hub()
    game_def = target.games.get(norm)
    if game_def is not None and game_def.face_rig_profile_id:
        return game_def.face_rig_profile_id
    return FACE_RIG_ENGINE_MAP.get(norm, "custom")


@contextmanager
def _temporary_shapekey_aliases(mesh_obj: Any, shapekey_map: Optional[Mapping[str, str]]):
    """Temporarily rename mesh shape keys so built-in engines can bind custom names safely."""
    if not shapekey_map or mesh_obj is None:
        yield
        return
    sk = getattr(getattr(mesh_obj, "data", None), "shape_keys", None)
    kb = getattr(sk, "key_blocks", None)
    if kb is None:
        yield
        return

    renamed: List[tuple] = []
    try:
        for canonical_name, actual_name in shapekey_map.items():
            if not canonical_name or not actual_name or canonical_name == actual_name:
                continue
            if actual_name in kb and canonical_name not in kb:
                block = kb[actual_name]
                block.name = canonical_name
                renamed.append((block, actual_name))
        yield
    finally:
        for block, original_name in reversed(renamed):
            try:
                block.name = original_name
            except Exception:
                pass


def build_shapekey_panel(
    context: Any,
    rig: Any,
    face_mesh: Any,
    *,
    head_bone: Optional[str] = None,
    groups: Optional[List[Dict[str, Any]]] = None,
    **options: Any,
) -> bool:
    """Build a procedural 3D Shape Keys Panel for ``face_mesh`` attached to ``rig``."""
    import bpy
    from mathutils import Vector
    from setup_wizard.character_rig_setup.shape_keys_panel import (
        COL_EXTRA,
        build_shape_keys_panel,
    )
    from setup_wizard.rigging.face.common import get_face_metrics

    if face_mesh is None:
        return False

    if head_bone is None and rig is not None:
        _, head_bone = find_armature_and_head([rig])

    center_xyz, face_height = get_face_metrics(face_mesh)
    face_center = Vector(center_xyz)
    face_size = max(float(face_height), 0.15)
    right = Vector((1.0, 0.0, 0.0))
    up = Vector((0.0, 0.0, 1.0))
    fwd = Vector((0.0, -1.0, 0.0))
    origin_world = face_center + right * (face_size * 1.15)

    wgt_coll_name = options.pop("wgt_coll_name", "Widgets")
    wgt_coll = bpy.data.collections.get(wgt_coll_name)
    if wgt_coll is None:
        wgt_coll = bpy.data.collections.new(wgt_coll_name)
        bpy.context.scene.collection.children.link(wgt_coll)

    if groups is None:
        sk = getattr(getattr(face_mesh, "data", None), "shape_keys", None)
        kb = getattr(sk, "key_blocks", None)
        keys = [k for k in (kb.keys() if kb is not None else ()) if k != "Basis"]
        if not keys:
            return False
        items = [
            {
                "kind": "hslider",
                "name": f"CTRL-SK-{k}",
                "label": k,
                "color": COL_EXTRA,
                "drivers": [(k, 1.0)],
            }
            for k in keys
        ]
        rows = [{"type": "grid", "cols": 2, "items": items}]
        panel_columns = [{"title": "Shape Keys", "sections": [{"title": "Expressions", "rows": rows}]}]
    else:
        panel_columns = groups

    board_widget, panel_controls = build_shape_keys_panel(
        panel_columns,
        origin_world,
        right,
        up,
        fwd,
        face_size,
        wgt_coll,
        armature=rig,
        face_center=face_center,
        **options,
    )
    return bool(board_widget is not None or panel_controls)


def build_face_rig(
    context: Any,
    rig: Any,
    engine_id: str,
    *,
    face_mesh: Any = None,
    head_bone: Optional[str] = None,
    shapekey_map: Optional[Mapping[str, str]] = None,
    hub: Optional[RegistryHub] = None,
    **options: Any,
) -> bool:
    """Invoke a built-in or extension-registered face-rig engine by ID."""
    target = hub or get_registry_hub()
    spec = target.face_rig_engines.get(engine_id)

    if spec is not None and spec.builder is not None:
        with _temporary_shapekey_aliases(face_mesh, shapekey_map):
            return bool(
                spec.builder(
                    context=context,
                    rig=rig,
                    face_mesh=face_mesh,
                    head_bone=head_bone,
                    shapekey_map=shapekey_map,
                    **options,
                )
            )

    if head_bone is None and rig is not None:
        _, head_bone = find_armature_and_head([rig])

    with _temporary_shapekey_aliases(face_mesh, shapekey_map):
        if engine_id == "wuwa_on_model":
            from setup_wizard.character_rig_setup.wuwa_face_on_model import build_wuwa_face_on_model

            return bool(build_wuwa_face_on_model(context, rig, face_mesh, head_bone))
        if engine_id == "shape_keys_panel":
            return build_shapekey_panel(
                context, rig, face_mesh, head_bone=head_bone, **options
            )
        if engine_id == "isaac_3d":
            if options.get("bone_map") is not None or options.get("use_isaac_blend", False) or face_mesh is None:
                from setup_wizard.rigging.face.isaac_3d import attach_isaac_3d_face_rig

                res = attach_isaac_3d_face_rig(
                    context,
                    rig,
                    head_bone=head_bone,
                    bone_map=options.get("bone_map"),
                    bind_mode=options.get("bind_mode", "constraint"),
                    clear_dumb_face_bones=bool(options.get("clear_dumb_face_bones", False)),
                    blend_path=options.get("blend_path"),
                )
                return bool(res.get("ok"))
            from setup_wizard.character_rig_setup.hsr_face_rig import attach_hsr_face_rig

            return bool(attach_hsr_face_rig(context, face_mesh, **options))
        if engine_id == "zzz_facerig":
            from setup_wizard.character_rig_setup.zzz_face_rig import attach_zzz_face_rig

            return bool(attach_zzz_face_rig(context, face_mesh, **options))
        if engine_id == "genshin_face_plate":
            from setup_wizard.character_rig_setup.rig_script import setup_face_rig

            return bool(setup_face_rig(rig, **options))

    raise ValueError(f"Unknown or unbuildable face-rig engine: '{engine_id}'")
