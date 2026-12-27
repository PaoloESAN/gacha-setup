"""Wuthering Waves: Galbrena (Calbrena / R2T1CalbrenaMd10011) custom character setup profile.

Fixes the null ``MI_Eye_OL`` (``IsNull: true``, no textures) quad on Galbrena's upper back
that otherwise gets matched as an ``Eye`` material and renders her eye texture on her back.
"""

from __future__ import annotations

import bpy

from setup_wizard.character_custom_setups.registry import (
    CharacterSetupContext,
    CharacterSetupProfile,
    register_profile,
)
from setup_wizard.domain.game_types import GameType


GALBRENA_PROFILE_ID = "wuwa_galbrena"


def _make_material_fully_transparent(mat) -> None:
    if not mat:
        return
    mat.use_nodes = True
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = 'BLENDED'
    if hasattr(mat, "blend_method"):
        try:
            mat.blend_method = 'BLEND'
        except Exception:
            pass
    if hasattr(mat, "use_backface_culling"):
        mat.use_backface_culling = False
    if hasattr(mat, "use_transparency_overlap"):
        mat.use_transparency_overlap = False

    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (220, 0)
    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    transp.name = "Galbrena_NullEyeOL_Transparent"
    transp.location = (0, 0)
    nt.links.new(transp.outputs["BSDF"], out.inputs["Surface"])


def _hide_galbrena_back_eye_ol(ctx: CharacterSetupContext) -> None:
    """Make Galbrena's null MI_Eye_OL back quad (and its outline) fully transparent."""
    fixed = 0
    seen = set()

    # Scope strictly to ctx.meshes (plus GN-referenced outline materials) when provided.
    candidate_mats = []
    if ctx is not None and ctx.meshes:
        for obj in ctx.meshes:
            if not getattr(obj, "data", None):
                continue
            for mat in getattr(obj.data, "materials", ()) or ():
                if mat and mat not in seen:
                    seen.add(mat)
                    candidate_mats.append(mat)
            for mod in getattr(obj, "modifiers", ()) or ():
                if getattr(mod, "type", None) == 'NODES' and getattr(mod, "node_group", None):
                    iface = getattr(mod.node_group, "interface", None)
                    for item in getattr(iface, "items_tree", ()) or ():
                        if getattr(item, "in_out", None) == 'INPUT' and getattr(item, "socket_type", None) == 'NodeSocketMaterial':
                            from setup_wizard.utils.modifier_utils import get_modifier_property
                            try:
                                mat = get_modifier_property(mod, item.identifier)
                            except Exception:
                                mat = None
                            if mat and mat not in seen:
                                seen.add(mat)
                                candidate_mats.append(mat)
    else:
        for obj in bpy.data.objects:
            if obj.type != 'MESH' or not obj.data:
                continue
            for mat in obj.data.materials:
                if mat and mat not in seen:
                    seen.add(mat)
                    candidate_mats.append(mat)
        for mat in bpy.data.materials:
            if mat and mat not in seen:
                seen.add(mat)
                candidate_mats.append(mat)

    for mat in candidate_mats:
        low = mat.name.lower()
        if "eye_ol" in low and (
            "calbrena" in low
            or "galbrena" in low
            or low == "mi_eye_ol"
            or low.startswith("mi_eye_ol.")
            or low.startswith("ww - eye_ol")
            or low.startswith("ww - outlines eye_ol")
        ):
            _make_material_fully_transparent(mat)
            fixed += 1

    if fixed:
        print(f"[WuWa Galbrena] Hidden null back Eye_OL material(s) ({fixed}).")


GALBRENA_PROFILE = CharacterSetupProfile(
    id=GALBRENA_PROFILE_ID,
    display_name="Galbrena",
    game_types=(GameType.WUTHERING_WAVES.name,),
    aliases=("galbrena", "calbrena", "r2t1calbrena", "jiabeilina"),
    on_after_materials=_hide_galbrena_back_eye_ol,
    on_after_outlines=_hide_galbrena_back_eye_ol,
    on_finish_setup=_hide_galbrena_back_eye_ol,
)

register_profile(GALBRENA_PROFILE)
