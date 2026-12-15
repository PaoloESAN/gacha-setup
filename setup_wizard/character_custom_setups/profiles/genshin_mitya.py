"""Genshin Impact: Mitya (Avatar_Boy_Catalyst_Mitya) custom character setup profile.

Applies Mitya's eye/face UV and shader fixes (matching ``Mitya_eyes.blend``):
  1. Shifts the two 357-face eye/sclera islands on ``Face`` ``UV0`` out of the
     cheek-blush alpha region so the sclera/eyelids stay clean skin-toned.
  2. Splits ``Face - Expressions`` so ``Face_Diffuse`` samples ``UV0`` while
     ``Face_Diffuse_Alpha_UV1`` samples ``UV1`` for ``PrimoToon.Diffuse Alpha``.
  3. Enables ``Toggle Lightmap AO`` (``1.0``) on ``New Pupil``.
"""

from __future__ import annotations

from typing import List, Set

import bmesh
import bpy

from setup_wizard.character_custom_setups.registry import (
    CharacterSetupContext,
    CharacterSetupProfile,
    register_profile,
)
from setup_wizard.domain.game_types import GameType


MITYA_PROFILE_ID = "genshin_mitya"

_FACE_EYE_ISLAND_POLY_COUNT = 357
_UV_DU = 0.2315
_UV_DV = -0.3263


def _collect_mitya_meshes(ctx: CharacterSetupContext) -> List[object]:
    meshes = list(getattr(ctx, "meshes", None) or ())
    if meshes:
        return [m for m in meshes if m and getattr(m, "type", None) == "MESH"]
    arm = getattr(ctx, "armature", None)
    result = []
    for obj in bpy.data.objects:
        if obj.type != "MESH":
            continue
        if arm is not None:
            is_child = obj.parent == arm or any(
                mod.type == "ARMATURE" and mod.object == arm for mod in obj.modifiers
            )
            if not is_child:
                continue
        result.append(obj)
    return result


def _collect_mitya_materials(meshes: List[object]) -> Set[object]:
    mats: Set[object] = set()
    for mesh in meshes:
        for slot in getattr(mesh, "material_slots", ()) or ():
            if slot and slot.material:
                mats.add(slot.material)
    return mats


def fix_mitya_face_uvs(meshes: List[object]) -> int:
    """Shifts Mitya's two 357-face eye islands on Face UV0 out of the blush alpha region."""
    shifted_islands = 0
    for obj in meshes:
        if not obj or obj.type != "MESH" or not obj.data:
            continue
        name_low = obj.name.lower()
        if not (name_low == "face" or name_low.startswith(("face.", "face_eye"))):
            continue
        me = obj.data
        uv0 = me.uv_layers.get("UV0")
        if uv0 is None or len(uv0.data) == 0:
            continue

        bm = bmesh.new()
        try:
            bm.from_mesh(me)
            bm.faces.ensure_lookup_table()
            visited = set()
            components = []
            for face in bm.faces:
                if face.index in visited:
                    continue
                stack = [face]
                comp = []
                visited.add(face.index)
                while stack:
                    cur = stack.pop()
                    comp.append(cur.index)
                    for vert in cur.verts:
                        for linked_face in vert.link_faces:
                            if linked_face.index not in visited:
                                visited.add(linked_face.index)
                                stack.append(linked_face)
                if len(comp) == _FACE_EYE_ISLAND_POLY_COUNT:
                    components.append(comp)
        finally:
            bm.free()

        for comp in components:
            loop_indices = [li for pi in comp for li in me.polygons[pi].loop_indices]
            if not loop_indices:
                continue
            u_avg = sum(uv0.data[li].uv[0] for li in loop_indices) / len(loop_indices)
            v_avg = sum(uv0.data[li].uv[1] for li in loop_indices) / len(loop_indices)
            # Idempotent: unshifted islands sit at v_avg ~ 0.54; shifted sit at ~ 0.22
            if v_avg <= 0.40:
                continue
            du = _UV_DU if u_avg > 0.5 else -_UV_DU
            for li in loop_indices:
                uv0.data[li].uv[0] += du
                uv0.data[li].uv[1] += _UV_DV
            shifted_islands += 1

        if shifted_islands:
            me.update()

    if shifted_islands:
        print(f"[GI Mitya] Shifted {shifted_islands} Face UV0 eye island(s).")
    return shifted_islands


def fix_mitya_face_expressions_material(mat) -> bool:
    """Routes Face_Diffuse through UV0 and Diffuse Alpha through UV1 on Face - Expressions."""
    nt = getattr(mat, "node_tree", None)
    if not nt:
        return False

    face_diffuse = nt.nodes.get("Face_Diffuse")
    primotoon = nt.nodes.get("PrimoToon")
    if face_diffuse is None or primotoon is None:
        return False

    alpha_in = primotoon.inputs.get("Diffuse Alpha")
    if alpha_in is None:
        return False

    existing_alpha_uv1 = nt.nodes.get("Face_Diffuse_Alpha_UV1")
    if (
        existing_alpha_uv1 is not None
        and alpha_in.is_linked
        and alpha_in.links[0].from_node == existing_alpha_uv1
    ):
        return False

    uv0_node = nt.nodes.get("UV0_Diffuse") or nt.nodes.new("ShaderNodeUVMap")
    uv0_node.name = "UV0_Diffuse"
    uv0_node.uv_map = "UV0"
    uv0_node.location = (face_diffuse.location.x - 260.0, face_diffuse.location.y)

    uv1_node = nt.nodes.get("UV1_BlushMask") or nt.nodes.new("ShaderNodeUVMap")
    uv1_node.name = "UV1_BlushMask"
    uv1_node.uv_map = "UV1"
    uv1_node.location = (face_diffuse.location.x - 260.0, face_diffuse.location.y - 300.0)

    alpha_uv1 = existing_alpha_uv1 or nt.nodes.new("ShaderNodeTexImage")
    alpha_uv1.name = "Face_Diffuse_Alpha_UV1"
    alpha_uv1.image = face_diffuse.image
    alpha_uv1.location = (face_diffuse.location.x, face_diffuse.location.y - 300.0)

    nt.links.new(uv0_node.outputs["UV"], face_diffuse.inputs["Vector"])
    nt.links.new(uv1_node.outputs["UV"], alpha_uv1.inputs["Vector"])
    nt.links.new(alpha_uv1.outputs["Alpha"], alpha_in)
    return True


def fix_mitya_new_pupil_material(mat) -> bool:
    """Enables Toggle Lightmap AO on Mitya's New Pupil PrimoToon node."""
    nt = getattr(mat, "node_tree", None)
    if not nt:
        return False
    primotoon = nt.nodes.get("PrimoToon")
    if primotoon is None:
        return False
    sock = primotoon.inputs.get("Toggle Lightmap AO")
    if sock is None:
        return False
    target_val = True if getattr(sock, "type", "") == "BOOLEAN" else 1.0
    if bool(sock.default_value) is True:
        return False
    sock.default_value = target_val
    return True


def fix_mitya_face_shadow_uv1(mats: Set[object]) -> bool:
    """Routes Shadow Alpha and Face Factor through UV1 for Mitya's face materials.

    Because Mitya's Face UV0 shifts the eye-socket islands out of the blush
    alpha region, both Shadow Alpha (Face_Shadow) and Face Factor (UV Map) must
    sample the untouched UV1 layout so the SDF face shadow does not shift around
    the eyes and cheek. Uses dedicated Mitya copies so other characters in the
    scene are unaffected.
    """
    base_shadow_alpha = bpy.data.node_groups.get("Shadow Alpha")
    if not base_shadow_alpha:
        return False

    mitya_shadow_alpha = bpy.data.node_groups.get("Shadow Alpha (Mitya)")
    if mitya_shadow_alpha is None:
        mitya_shadow_alpha = base_shadow_alpha.copy()
        mitya_shadow_alpha.name = "Shadow Alpha (Mitya)"

    face_shadow = mitya_shadow_alpha.nodes.get("Face_Shadow")
    base_face_shadow = base_shadow_alpha.nodes.get("Face_Shadow")
    if face_shadow is not None and base_face_shadow is not None and base_face_shadow.image is not None:
        face_shadow.image = base_face_shadow.image

    if face_shadow is not None:
        uv1_node = mitya_shadow_alpha.nodes.get("UV1_FaceShadow") or mitya_shadow_alpha.nodes.new("ShaderNodeUVMap")
        uv1_node.name = "UV1_FaceShadow"
        uv1_node.uv_map = "UV1"
        uv1_node.location = (face_shadow.location.x - 260.0, face_shadow.location.y)
        mitya_shadow_alpha.links.new(uv1_node.outputs["UV"], face_shadow.inputs["Vector"])

    base_face_factor = bpy.data.node_groups.get("Face Factor")
    mitya_face_factor = None
    if base_face_factor is not None:
        mitya_face_factor = bpy.data.node_groups.get("Face Factor (Mitya)")
        if mitya_face_factor is None:
            mitya_face_factor = base_face_factor.copy()
            mitya_face_factor.name = "Face Factor (Mitya)"
        for node in mitya_face_factor.nodes:
            if node.type == "UVMAP":
                node.uv_map = "UV1"
            elif node.type == "GROUP" and node.node_tree in (base_shadow_alpha, mitya_shadow_alpha):
                node.node_tree = mitya_shadow_alpha

    updated = False
    for mat in mats:
        nt = getattr(mat, "node_tree", None)
        if not nt:
            continue
        low = mat.name.lower()
        if "outline" in low or "face" not in low:
            continue
        primotoon = nt.nodes.get("PrimoToon")
        if primotoon is None or primotoon.type != "GROUP" or not primotoon.node_tree:
            continue
        if primotoon.node_tree.name == "HoYoverse - GI Face (Mitya)":
            continue
        if "gi face" not in primotoon.node_tree.name.lower():
            continue

        mitya_gi_face = bpy.data.node_groups.get("HoYoverse - GI Face (Mitya)")
        if mitya_gi_face is None:
            mitya_gi_face = primotoon.node_tree.copy()
            mitya_gi_face.name = "HoYoverse - GI Face (Mitya)"
        for node in mitya_gi_face.nodes:
            if node.type == "GROUP":
                if node.node_tree in (base_shadow_alpha, mitya_shadow_alpha):
                    node.node_tree = mitya_shadow_alpha
                elif mitya_face_factor is not None and node.node_tree in (base_face_factor, mitya_face_factor):
                    node.node_tree = mitya_face_factor
        primotoon.node_tree = mitya_gi_face
        updated = True

    return updated


def _apply_mitya_eye_and_uv_fixes(ctx: CharacterSetupContext) -> None:
    meshes = _collect_mitya_meshes(ctx)
    fix_mitya_face_uvs(meshes)

    mats = set(_collect_mitya_materials(meshes)) | {
        m for m in bpy.data.materials
        if any(tok in m.name.lower() for tok in ("face", "new pupil"))
    }

    if fix_mitya_face_shadow_uv1(mats):
        print("[GI Mitya] Routed Shadow Alpha Face_Shadow through UV1 on Mitya face materials.")

    for mat in mats:
        if not mat or not getattr(mat, "node_tree", None):
            continue
        low = mat.name.lower()
        if "outline" in low:
            continue
        if "face - expressions" in low:
            if fix_mitya_face_expressions_material(mat):
                print(f"[GI Mitya] Applied UV0/UV1 split on '{mat.name}'.")
        elif "new pupil" in low:
            if fix_mitya_new_pupil_material(mat):
                print(f"[GI Mitya] Enabled Toggle Lightmap AO on '{mat.name}'.")


MITYA_PROFILE = register_profile(
    CharacterSetupProfile(
        id=MITYA_PROFILE_ID,
        display_name="Mitya",
        aliases=("mitya", "avatar_boy_catalyst_mitya"),
        game_types=(GameType.GENSHIN_IMPACT.name,),
        on_after_materials=_apply_mitya_eye_and_uv_fixes,
        on_after_outlines=_apply_mitya_eye_and_uv_fixes,
        on_finish_setup=_apply_mitya_eye_and_uv_fixes,
    )
)
