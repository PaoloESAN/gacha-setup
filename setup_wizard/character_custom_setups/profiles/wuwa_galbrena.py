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

    # Check materials on scene meshes and in bpy.data.materials (including Outlines Eye_OL)
    candidate_mats = []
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
