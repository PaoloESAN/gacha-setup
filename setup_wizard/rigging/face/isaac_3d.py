"""Normalized Isaac 3D Face Rig (``isaacfacerig.blend``) attachment for any character/game.

Pure-Python at import time (no top-level ``bpy`` import).
Developers can map their character's facial bones via semantic role names
(``ISAAC_STANDARD_BONE_ROLES``) or exact ``isaacfacerig.blend`` bone names.
"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Mapping, Optional

# Semantic facial bone roles -> canonical bone names inside isaacfacerig.blend
ISAAC_STANDARD_BONE_ROLES: Dict[str, str] = {
    # Eyes & Pupils
    "eye_l": "eye_L",
    "eye_r": "eye_R",
    "pupil_l": "eyeEnd_L",
    "pupil_r": "eyeEnd_R",
    "eyelid_up_l": "eyeup_M_L",
    "eyelid_up_r": "eyeup_M_R",
    "eyelid_dn_l": "eyedn_M_L",
    "eyelid_dn_r": "eyedn_M_R",
    "eye_corner_in_l": "eyeconner_inn_L",
    "eye_corner_out_l": "eyeconner_out_L",
    "eye_corner_in_r": "eyeconner_inn_R",
    "eye_corner_out_r": "eyeconner_out_R",
    # Eyebrows
    "brow_m": "brow_M",
    "eyebrow_in_l": "eyebrow_Inn_L",
    "eyebrow_mid_l": "eyebrow_Mid_L",
    "eyebrow_out_l": "eyebrow_Out_L",
    "eyebrow_in_r": "eyebrow_Inn_R",
    "eyebrow_mid_r": "eyebrow_Mid_R",
    "eyebrow_out_r": "eyebrow_Out_R",
    # Jaw, Mouth & Lips
    "jaw": "JawdnEnd_M",
    "jaw_upper": "JawupeerEnd_M",
    "lip_upper_m": "lipUpper_M",
    "lip_lower_m": "lipLower_M",
    "lip_upper_l": "lipUpper_00_L",
    "lip_upper_r": "lipUpper_00_R",
    "lip_lower_l": "lipLower_00_L",
    "lip_lower_r": "lipLower_00_R",
    "lip_corner_l": "lipConner_L",
    "lip_corner_r": "lipConner_R",
    # Cheeks, Nose, Teeth & Tongue
    "cheek_l": "chhek_L",
    "cheek_r": "chhek_R",
    "nose_mid": "nosemid_M",
    "nose_tip": "nosetip_M",
    "teeth_up": "UpTeeth",
    "teeth_down": "DownTeeth",
    "tongue_01": "tongue_01",
    "tongue_02": "tongue_02",
    "tongue_03": "tongue_03",
    "tongue_04": "tongue_04",
}

_ISAAC_CONTROL_BONES = (
    "Eye-Track-Master",
    "Eye-Track-Follow.L",
    "Eye-Track-Follow.R",
    "Eye-Scale-Control.L",
    "Eye-Scale-Control.R",
    "Eye-Master.L",
    "Eye-Master.R",
    "Eye-Blink-Top.L",
    "Eye-Blink-Bot.L",
    "Eye-Blink-Top.R",
    "Eye-Blink-Bot.R",
    "Eye-Track.L",
    "Eye-Track.R",
    "Eyebrow-Master.L",
    "Eyebrow-Master.R",
    "Eyebrow-Shape-Control.L",
    "Eyebrow-Shape-Control.R",
    "Mouth-Master",
    "Lip-Master",
    "Mouth-Shape-Control",
    "Lip-Top",
    "Lip-Bot",
    "Lip-Top.L",
    "Lip-Bot.L",
    "Lip-Top.R",
    "Lip-Bot.R",
    "Lip-Crnr.L",
    "Lip-Crnr.R",
    "Upper-Teeth-Master",
    "Lower-Teeth-Master",
    "Tongue-Master",
)


def list_isaac_bone_roles() -> Dict[str, str]:
    """Return a copy of the standard semantic facial bone role -> Isaac bone name map."""
    return dict(ISAAC_STANDARD_BONE_ROLES)


def resolve_isaac_bone_map(bone_map: Optional[Mapping[str, str]]) -> Dict[str, str]:
    """Resolve user-supplied ``{role_or_isaac_bone: target_char_bone}`` into ``{isaac_bone: target_char_bone}``."""
    resolved: Dict[str, str] = {}
    if not bone_map:
        return resolved
    for raw_key, target_name in bone_map.items():
        if not raw_key or not target_name:
            continue
        key_str = str(raw_key).strip()
        target_str = str(target_name).strip()
        if not key_str or not target_str:
            continue
        canonical = ISAAC_STANDARD_BONE_ROLES.get(key_str.lower(), key_str)
        resolved[canonical] = target_str
    return resolved


def default_isaac_blend_path() -> str:
    """Return the bundled ``isaacfacerig.blend`` path."""
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(root, "character_rig_setup", "isaacfacerig.blend")


def attach_isaac_3d_face_rig(
    context: Any,
    rig: Any,
    *,
    head_bone: Optional[str] = None,
    bone_map: Optional[Mapping[str, str]] = None,
    bind_mode: str = "constraint",
    clear_dumb_face_bones: bool = False,
    blend_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Fuse ``isaacfacerig.blend`` into ``rig`` and optionally bind to arbitrary character facial bones.

    Parameters
    ----------
    context:
        Active Blender context.
    rig:
        Target character armature object.
    head_bone:
        Head bone name on ``rig`` to align and parent ``joint_face`` to. Auto-detected if omitted.
    bone_map:
        Optional mapping ``{semantic_role_or_isaac_bone: target_character_bone}`` so Isaac 3D controls
        can drive any character's facial bones regardless of naming convention.
    bind_mode:
        ``"constraint"`` (default, non-destructive LOCAL Copy Rotation + Copy Location on target bones)
        or ``"rename_vg"`` (renames vertex groups on ``rig``'s meshes to Isaac bone names).
    clear_dumb_face_bones:
        If ``True`` (and ``bone_map`` is empty), removes raw ``joint_face`` / eye bones from ``rig``
        before joining (matching HSR/HNA behavior).
    blend_path:
        Optional override path to ``isaacfacerig.blend``.
    """
    import bpy

    result: Dict[str, Any] = {
        "ok": False,
        "head_bone": "",
        "bound_bones": [],
        "missing_bones": [],
        "error": "",
    }
    if rig is None or getattr(rig, "type", None) != "ARMATURE":
        result["error"] = "Target rig must be an ARMATURE object."
        return result

    path = blend_path or default_isaac_blend_path()
    if not os.path.isfile(path):
        result["error"] = f"isaacfacerig.blend not found at '{path}'."
        return result

    # 1. Resolve head bone on body rig
    body_head_name = head_bone if (head_bone and head_bone in rig.data.bones) else None
    if not body_head_name:
        for cand in ("DEF-spine.006", "head", "Head", "Head_M", "Bip001 Head", "Bip001_Head"):
            if cand in rig.data.bones:
                body_head_name = cand
                break
    if not body_head_name:
        for b in rig.data.bones:
            if "head" in b.name.lower() or "spine.006" in b.name.lower():
                body_head_name = b.name
                break
    if not body_head_name:
        result["error"] = "Could not find head bone on target armature."
        return result
    result["head_bone"] = body_head_name

    resolved_map = resolve_isaac_bone_map(bone_map)

    # Optionally clear colliding dumb face bones when using direct HSR-style binding
    if clear_dumb_face_bones and not resolved_map and "joint_face" in rig.data.bones:
        dumb: List[str] = []

        def _collect(b):
            dumb.append(b.name)
            for ch in b.children:
                _collect(ch)

        _collect(rig.data.bones["joint_face"])
        context.view_layer.objects.active = rig
        bpy.ops.object.mode_set(mode="EDIT")
        for bn in dumb:
            eb = rig.data.edit_bones.get(bn)
            if eb is not None:
                rig.data.edit_bones.remove(eb)
        bpy.ops.object.mode_set(mode="OBJECT")

    # 2. Load isaacfacerig.blend in one pass
    objects_before = set(bpy.data.objects)
    appended_coll = None
    with bpy.data.libraries.load(path, link=False) as (data_from, data_to):
        if data_from.collections:
            data_to.collections = [data_from.collections[0]]
    for coll in data_to.collections:
        if coll is not None:
            appended_coll = coll
            if coll.name not in context.scene.collection.children:
                context.scene.collection.children.link(coll)

    new_objects = set(bpy.data.objects) - objects_before
    facerig_obj = next((o for o in new_objects if o.type == "ARMATURE"), None)
    if facerig_obj is None:
        result["error"] = "No armature found in isaacfacerig.blend."
        return result

    # Clear 650+ stale body drivers carried by the template blend
    facerig_obj.animation_data_clear()

    # Move facerig to rig's collection and widget meshes to WGTS collection
    target_coll = rig.users_collection[0] if rig.users_collection else context.scene.collection
    if facerig_obj.name not in target_coll.objects:
        target_coll.objects.link(facerig_obj)

    char_name = rig.get("gacha_character") or target_coll.name or rig.name.replace("Rig", "")
    try:
        from setup_wizard.character_rig_setup.wgts_isolation import get_or_create_char_wgts

        wgt_coll = get_or_create_char_wgts(target_coll, char_name)
    except Exception:
        wgt_coll = bpy.data.collections.get(f"WGTS_{char_name}") or bpy.data.collections.new(f"WGTS_{char_name}")
        if wgt_coll.name not in target_coll.children:
            target_coll.children.link(wgt_coll)

    widget_objs = [o for o in new_objects if o != facerig_obj]
    if appended_coll:
        widget_objs.extend([o for o in appended_coll.objects if o != facerig_obj and o not in widget_objs])
    for w_obj in widget_objs:
        if w_obj.name not in wgt_coll.objects:
            wgt_coll.objects.link(w_obj)
        for c in list(w_obj.users_collection):
            if c != wgt_coll:
                c.objects.unlink(w_obj)

    if appended_coll is not None:
        try:
            for parent_c in bpy.data.collections:
                if appended_coll.name in parent_c.children:
                    parent_c.children.unlink(appended_coll)
            if appended_coll.name in context.scene.collection.children:
                context.scene.collection.children.unlink(appended_coll)
            bpy.data.collections.remove(appended_coll, do_unlink=True)
        except Exception:
            pass

    # 3. Align FaceRig world matrix to rig's head bone and strip template head bone
    facerig_head = "DEF-spine.006" if "DEF-spine.006" in facerig_obj.data.bones else facerig_obj.data.bones[0].name
    try:
        body_head_world = rig.matrix_world @ rig.pose.bones[body_head_name].matrix
        face_head_local = facerig_obj.pose.bones[facerig_head].matrix
        facerig_obj.matrix_world = body_head_world @ face_head_local.inverted()
    except Exception:
        pass
    context.view_layer.update()

    context.view_layer.objects.active = facerig_obj
    bpy.ops.object.mode_set(mode="EDIT")
    eb_head_tpl = facerig_obj.data.edit_bones.get(facerig_head)
    if eb_head_tpl is not None:
        facerig_obj.data.edit_bones.remove(eb_head_tpl)
    bpy.ops.object.mode_set(mode="OBJECT")

    # 4. Join into body rig and parent joint_face to body head bone
    bpy.ops.object.select_all(action="DESELECT")
    facerig_obj.select_set(True)
    rig.select_set(True)
    context.view_layer.objects.active = rig
    bpy.ops.object.join()

    bpy.ops.object.mode_set(mode="EDIT")
    head_eb = rig.data.edit_bones.get(body_head_name)
    jf_eb = rig.data.edit_bones.get("joint_face")
    if head_eb is not None and jf_eb is not None:
        jf_eb.parent = head_eb
    bpy.ops.object.mode_set(mode="OBJECT")

    # 5. Refresh Child Of inverse matrices & retarget any stale constraint targets
    context.view_layer.update()
    for bname in ("Eye-Track-Follow.L", "Eye-Track-Follow.R"):
        pb = rig.pose.bones.get(bname)
        if pb:
            c = pb.constraints.get("Child Of")
            if c:
                c.target = rig
                if not c.subtarget:
                    c.subtarget = "Eye-Track-Master"
                if c.subtarget in rig.pose.bones:
                    c.inverse_matrix = rig.pose.bones[c.subtarget].matrix.inverted()

    for pb in rig.pose.bones:
        for c in pb.constraints:
            if hasattr(c, "target") and c.target and c.target != rig and "isaac" in c.target.name.lower():
                c.target = rig

    # Put Isaac controls into Face bone collection
    if hasattr(rig.data, "collections"):
        face_coll = rig.data.collections.get("Face") or rig.data.collections.new("Face")
        for cname in _ISAAC_CONTROL_BONES:
            b = rig.data.bones.get(cname)
            if b is not None:
                try:
                    face_coll.assign(b)
                except Exception:
                    pass

    # 6. Bind mapped character facial bones (arbitrary rigs/games)
    if resolved_map:
        if bind_mode == "rename_vg":
            from setup_wizard.ui.character_settings_utils import _iter_rig_meshes

            meshes = list(_iter_rig_meshes(rig))
            for isaac_bone, target_bone in resolved_map.items():
                if isaac_bone not in rig.data.bones:
                    result["missing_bones"].append(isaac_bone)
                    continue
                renamed_any = False
                for m in meshes:
                    vg = m.vertex_groups.get(target_bone)
                    if vg is not None and m.vertex_groups.get(isaac_bone) is None:
                        vg.name = isaac_bone
                        renamed_any = True
                if target_bone in rig.data.bones and target_bone != isaac_bone:
                    rig.data.bones[target_bone].use_deform = False
                if renamed_any or target_bone in rig.data.bones:
                    result["bound_bones"].append((isaac_bone, target_bone))
                else:
                    result["missing_bones"].append(target_bone)
        else:
            for isaac_bone, target_bone in resolved_map.items():
                if isaac_bone not in rig.pose.bones or target_bone not in rig.pose.bones:
                    result["missing_bones"].append(target_bone if target_bone not in rig.pose.bones else isaac_bone)
                    continue
                if isaac_bone == target_bone:
                    result["bound_bones"].append((isaac_bone, target_bone))
                    continue
                tpb = rig.pose.bones[target_bone]
                # Prevent Isaac template bone from double-deforming when driving target_bone
                if isaac_bone in rig.data.bones:
                    rig.data.bones[isaac_bone].use_deform = False
                for old_c in [c for c in tpb.constraints if c.name.startswith("SW_Isaac_")]:
                    tpb.constraints.remove(old_c)
                c_rot = tpb.constraints.new(type="COPY_ROTATION")
                c_rot.name = f"SW_Isaac_Rot_{isaac_bone}"
                c_rot.target = rig
                c_rot.subtarget = isaac_bone
                c_rot.target_space = "LOCAL"
                c_rot.owner_space = "LOCAL"
                try:
                    c_rot.mix_mode = "ADD"
                except Exception:
                    pass
                c_loc = tpb.constraints.new(type="COPY_LOCATION")
                c_loc.name = f"SW_Isaac_Loc_{isaac_bone}"
                c_loc.target = rig
                c_loc.subtarget = isaac_bone
                c_loc.target_space = "LOCAL"
                c_loc.owner_space = "LOCAL"
                c_loc.use_offset = True
                result["bound_bones"].append((isaac_bone, target_bone))

    result["ok"] = True
    return result
