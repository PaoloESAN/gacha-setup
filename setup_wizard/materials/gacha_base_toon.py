"""Gacha Base Toon — universal, Light-Direction-only base toon shader suite.

Provides 7 specialized anime/toon shader templates + Outline + Light Vectors GN
stored in ``setup_wizard/shaders/base/Gacha Base Toon.blend`` (Blender 4.1–5.3+ &
Goo Engine 4.1–4.4 compatible, zero ShaderToRGB).

Can be selected directly by users on any game (universal multishader ``game_id="*"``)
OR invoked in one call by extension developers via ``sw_api.materials.apply_base_toon(...)``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Sequence


BASE_TOON_SHADER_ID = "gacha_base_toon"
BASE_TOON_BLEND_PATH = (
    Path(__file__).resolve().parents[1] / "shaders" / "base" / "Gacha Base Toon.blend"
)

# Games whose Lightmaps follow Hoyoverse conventions:
#   Mode 1 (GI / HI3 / Milastra): R=SpecType (>0.85 metal), G=ShadowAO (0.5=neutral), B=SpecMask
#   Mode 2 (HSR / HNA):           R=SpecPower/Smoothness,   G=ShadowAO (0.5=neutral), B=Spec/Metal mask
GI_LIGHTMAP_GAMES = frozenset({
    "GENSHIN_IMPACT",
    "HONKAI_IMPACT_3RD",
    "MILASTRA_WONDERLAND",
})
HSR_LIGHTMAP_GAMES = frozenset({
    "HONKAI_STAR_RAIL",
    "HONKAI_NEXUS_ANIMA",
})
HOYOVERSE_LIGHTMAP_GAMES = GI_LIGHTMAP_GAMES | HSR_LIGHTMAP_GAMES

BASE_TOON_ROLE_TEMPLATES: Dict[str, str] = {
    "body": "GBT - Body",
    "cloth": "GBT - Body",
    "skin": "GBT - Skin",
    "face": "GBT - Face",
    "hair": "GBT - Hair",
    "eye": "GBT - Eyes",
    "eyes": "GBT - Eyes",
    "metal": "GBT - Metal",
    "weapon": "GBT - Metal",
    "glass": "GBT - Glass",
    "transparent": "GBT - Glass",
    "effect": "GBT - Glass",
    "vfx": "GBT - Glass",
    "outline": "GBT - Outline",
}

BASE_TOON_SLOT_TO_NODE: Dict[str, str] = {
    "diffuse": "SW_Diffuse",
    "lightmap": "SW_Lightmap",
    "mask": "SW_Lightmap",
    "normal": "SW_Normal",
    "emission": "SW_Emission",
    "sdf": "SW_SDF",
    "face_shadow": "SW_SDF",
}


def classify_base_toon_role(
    material_name: str,
    mat_json: Optional[Mapping[str, Any]] = None,
) -> str:
    """Classify a material into one of Gacha Base Toon's 7 specialized roles."""
    low = str(material_name or "").lower()
    shader_low = str((mat_json or {}).get("shader") or "").lower()
    render_type = str((mat_json or {}).get("renderType") or "").lower()
    floats = (mat_json or {}).get("floats") or {}
    scalars = (mat_json or {}).get("scalars") or {}

    if any(tok in low for tok in ("outline",)):
        return "outline"
    if any(tok in low for tok in ("facemask", "eyeshadow", "lashshadow", "stigmata", "glass", "crystal", "gem", "jewel", "lens", "veil", "trans", "effect", "eff_", "fresnel", "vfx", "fx_")) or render_type == "transparent":
        return "glass"
    if any(tok in low for tok in ("eye", "iris", "pupil", "cornea", "eyeball")) or "eye" in shader_low:
        return "eye"
    if "hair" in low or "hair" in shader_low or any(tok in low for tok in ("bang", "ponytail", "braid")):
        return "hair"
    if "face" in low or "face" in shader_low or "brow" in low or "mouth" in low:
        return "face"
    if "skin" in low or "skin" in shader_low or float(floats.get("_IsSkin", 0.0) or 0.0) >= 0.5:
        return "skin"
    metallic_hint = float(
        floats.get("_Metallic", scalars.get("Metallic", floats.get("_Metal", 0.0))) or 0.0
    )
    if metallic_hint >= 0.65 or any(
        tok in low for tok in ("metal", "gold", "silver", "iron", "steel", "armor", "weapon", "sword", "blade", "spear", "pistol", "gun", "buckle", "equip")
    ):
        return "metal"
    return "body"


def _set_gn_object_input(mod: Any, ng: Any, socket_name: str, obj: Any) -> None:
    if ng is None or obj is None or not hasattr(ng, "interface"):
        return
    for item in ng.interface.items_tree:
        if getattr(item, "item_type", "") == "SOCKET" and getattr(item, "in_out", "") == "INPUT" and item.name == socket_name:
            ident = getattr(item, "identifier", "")
            if not ident:
                return
            try:
                mod[ident] = obj
                return
            except Exception:
                pass
            try:
                if hasattr(mod, "properties") and hasattr(mod.properties, "inputs"):
                    sock = getattr(mod.properties.inputs, ident, None)
                    if sock is not None and hasattr(sock, "value"):
                        sock.value = obj
            except Exception:
                pass
            return


def ensure_base_toon_light_vectors(
    context: Any,
    armature: Any,
    meshes: Sequence[Any],
    *,
    helper_collection: Any = None,
    game_id: str = "",
) -> Optional[Any]:
    """Attach ``GBT - Light Vectors`` GN modifier + rig-embedded ``Light Direction`` bone at (0,0,0)."""
    import math
    import bpy
    from mathutils import Vector

    if not meshes:
        return None

    # Check if meshes already carry a Light Vectors modifier (e.g. GI / HSR / ZZZ / SP / WuWa)
    has_existing_lv = all(
        any(
            m.type == "NODES"
            and m.node_group is not None
            and "light" in m.node_group.name.lower()
            for m in mesh.modifiers
        )
        for mesh in meshes
    )
    if has_existing_lv:
        return None

    gn_lv = bpy.data.node_groups.get("GBT - Light Vectors")
    if gn_lv is None and BASE_TOON_BLEND_PATH.is_file():
        with bpy.data.libraries.load(str(BASE_TOON_BLEND_PATH), link=False) as (data_from, data_to):
            data_to.node_groups = [n for n in data_from.node_groups if n == "GBT - Light Vectors"]
        if data_to.node_groups:
            gn_lv = data_to.node_groups[0]
    if gn_lv is None:
        return None

    char_tag = armature.name.removesuffix("Rig") if armature else "Character"
    target_col = helper_collection
    if target_col is None:
        # IMPORTANT: Place driver empties in an ACTIVE (non-excluded) collection so Blender's depsgraph
        # evaluates their COPY_TRANSFORMS / BONE constraints in real time (hidden via hide_viewport/render).
        if armature and armature.users_collection:
            target_col = next(
                (c for c in armature.users_collection if "wgt" not in c.name.lower()),
                armature.users_collection[0],
            )
        else:
            target_col = context.scene.collection

    def _get_or_make_empty(name: str, disp: str = "PLAIN_AXES", size: float = 0.25) -> Any:
        obj = bpy.data.objects.get(name)
        if obj is None:
            obj = bpy.data.objects.new(name, None)
            obj.empty_display_type = disp
            obj.empty_display_size = size
            target_col.objects.link(obj)
        return obj

    def _is_collection_excluded(col: Any) -> bool:
        def _walk_lc(lc: Any) -> Optional[bool]:
            if lc.collection == col:
                return bool(lc.exclude)
            for ch in lc.children:
                res = _walk_lc(ch)
                if res is not None:
                    return res
            return None

        try:
            return bool(_walk_lc(context.view_layer.layer_collection))
        except Exception:
            return False

    # Match the addon's standard Light Direction empty convention:
    # Location (0,0,0), Rotation (-90°, 0°, 0°), SINGLE_ARROW -> rotate((0,0,-1)) = (0,-1,0) FRONT!
    ld_name = f"Light Direction_{char_tag}"
    light_dir = bpy.data.objects.get(ld_name) or bpy.data.objects.get("Light Direction")
    if light_dir is None:
        light_dir = _get_or_make_empty(ld_name, disp="SINGLE_ARROW", size=1.5)
        light_dir.location = (0.0, 0.0, 0.0)
        light_dir.rotation_euler = (math.radians(-90.0), 0.0, 0.0)
        try:
            context.view_layer.update()
        except Exception:
            pass

    # Embed Light Direction directly inside the character's armature as a pose bone at (0, 0, 0)
    # facing front, keeping the empty hidden and constrained via COPY_TRANSFORMS!
    if armature and armature.type == "ARMATURE":
        try:
            from setup_wizard.character_rig_setup.light_direction_bone import (
                setup_light_direction_bone,
            )

            setup_light_direction_bone(context, game_id or "", rig_obj=armature)
        except Exception as exc:
            print(f"[GBT] Light Direction bone setup fallback: {exc}")

    # Ensure light_dir lives in a non-excluded collection (still hidden) so posing the Light Direction bone
    # ALWAYS updates Geometry Nodes live even when WGTS_<Char> is ViewLayer-excluded!
    if light_dir.users_collection and all(_is_collection_excluded(c) for c in light_dir.users_collection):
        for c in list(light_dir.users_collection):
            c.objects.unlink(light_dir)
        target_col.objects.link(light_dir)
        light_dir.hide_viewport = True
        light_dir.hide_select = True
        light_dir.hide_render = True

    head_origin = _get_or_make_empty(f"GBT_HeadOrigin_{char_tag}", size=0.1)
    head_fwd = _get_or_make_empty(f"GBT_HeadForward_{char_tag}", size=0.1)
    head_right = _get_or_make_empty(f"GBT_HeadRight_{char_tag}", size=0.1)

    head_bone = None
    if armature and armature.type == "ARMATURE":
        for cand in ("DEF-spine.006", "DEF-spine.005", "head", "Bip001 Head", "Head"):
            head_bone = armature.data.bones.get(cand)
            if head_bone is not None:
                break
    if head_bone is not None:
        # Blender evaluates BONE parenting at the bone's tail! Cancel that rest matrix so head_origin's
        # local axes match world axes at rest (-Y = front, +X = right) while still rotating with the head.
        from mathutils import Matrix

        world_head_pos = armature.matrix_world @ head_bone.head_local
        bone_tail_world = armature.matrix_world @ (
            head_bone.matrix_local @ Matrix.Translation((0.0, head_bone.length, 0.0))
        )
        head_origin.parent = armature
        head_origin.parent_type = "BONE"
        head_origin.parent_bone = head_bone.name
        head_origin.matrix_parent_inverse = bone_tail_world.inverted()
        head_origin.location = world_head_pos
        head_origin.rotation_euler = (0.0, 0.0, 0.0)
        head_fwd.parent = head_origin
        head_fwd.matrix_parent_inverse.identity()
        head_fwd.location = (0.0, -0.25, 0.0)
        head_right.parent = head_origin
        head_right.matrix_parent_inverse.identity()
        head_right.location = (0.25, 0.0, 0.0)
    else:
        head_origin.location = Vector((0.0, 0.0, 1.4))
        head_fwd.parent = head_origin
        head_fwd.location = (0.0, -0.25, 0.0)
        head_right.parent = head_origin
        head_right.location = (0.25, 0.0, 0.0)

    # Keep head helper empties hidden out of viewport/render
    for ho in (head_origin, head_fwd, head_right):
        ho.hide_viewport = True
        ho.hide_render = True

    for mesh in meshes:
        if any(
            m.type == "NODES"
            and m.node_group is not None
            and "light" in m.node_group.name.lower()
            for m in mesh.modifiers
        ):
            continue
        mod = mesh.modifiers.new(name="GBT Light Vectors", type="NODES")
        mod.node_group = gn_lv
        _set_gn_object_input(mod, gn_lv, "Light Direction", light_dir)
        _set_gn_object_input(mod, gn_lv, "Head Origin", head_origin)
        _set_gn_object_input(mod, gn_lv, "Head Forward", head_fwd)
        _set_gn_object_input(mod, gn_lv, "Head Right", head_right)

    return light_dir


def resolve_base_toon_textures(
    textures_dir: str | Path,
    material_name: str,
    game_id: str = "",
) -> Dict[str, Path]:
    """Part-aware multi-game texture resolver for Gacha Base Toon (GI/HSR/HI3/ZZZ/WuWa/SP/Petit Planet)."""
    root = Path(textures_dir)
    if not root.is_dir():
        return {}

    exts = {".png", ".tga", ".dds", ".jpg", ".jpeg", ".webp"}
    files = [p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in exts]
    if not files:
        return {}

    mat_low = str(material_name or "").lower()
    # Extract semantic part tokens from material name (e.g. body1, body2, hair, face, eye, weapon, dress, head, tail)
    part_candidates = (
        "body1", "body2", "body3", "body", "hair", "face", "eye", "eyes",
        "weapon", "dress", "cloth", "skin", "head", "tail", "hat", "shoe", "glove", "cloak", "cape",
    )
    mat_parts = [p for p in part_candidates if p in mat_low]
    # Also handle GI/HSR/HI3 suffixes like _Body, _Hair, _Face, _Dress
    norm_game = str(game_id or "").strip().upper()
    is_hoyo = norm_game in HOYOVERSE_LIGHTMAP_GAMES

    def _slot_of(stem_low: str) -> Optional[str]:
        # Ignore ramps, stock/lut atlases, split-channel _rgb duplicates, UI/preview icons, soft face_shadow/appear overlays
        if any(bad in stem_low for bad in (
            "ramp", "stocking", "twinkle", "gradient", "dummy", "preview", "icon",
            "skillobj", "metalmap", "expressionmap", "expatlas", "lut", "tex_face_shadow",
            "appear_face", "nyxstate", "face01_shadow",
        )) or stem_low.endswith("_rgb"):
            return None
        if any(tok in stem_low for tok in ("_normal", "normalmap", "_nrm", "_bump")) or stem_low.endswith("_n"):
            return "normal"
        if any(tok in stem_low for tok in ("_sdf", "facelightmap", "face_lightmap", "facemap")):
            return "sdf"
        if "lightmap" in stem_low:
            return "lightmap"
        if not is_hoyo and (
            any(tok in stem_low for tok in ("_mask", "_mra", "_orm", "_rmo", "_arm"))
            or stem_low.endswith(("_l", "_m", "_s"))
        ):
            return "lightmap"
        if any(tok in stem_low for tok in ("emission", "emissive", "_glow")) or stem_low.endswith("_e"):
            return "emission"
        if any(tok in stem_low for tok in ("diffuse", "_color", "basemap", "basecolor", "albedo", "tex_d")) or stem_low.endswith(("_d", "_c", "_base")):
            return "diffuse"
        # Face painted eye / face textures without _d suffix
        if "painted" in stem_low and ("eye" in stem_low or "face" in stem_low):
            return "diffuse"
        return None

    # Overlay helper materials (HSR FaceMask / EyeShadow / LashShadow) should not steal Face_Color/Body_Color
    if any(tok in mat_low for tok in ("facemask", "eyeshadow", "lashshadow")):
        return {}

    exclusive_parts = ("face", "body", "hair", "head", "tail", "weapon", "dress", "shoe", "glove", "hat", "pupil", "veil")
    non_body_parts = ("face", "hair", "eye", "pupil", "brow", "mouth", "veil", "weapon", "spear", "pistol", "gun", "head", "tail")
    weapon_aliases = ("weapon", "spear", "sword", "blade", "pistol", "gun", "bow", "staff", "lance", "shield")

    best: Dict[str, tuple[int, Path]] = {}
    for p in files:
        stem = p.stem.lower()
        slot = _slot_of(stem)
        if slot is None:
            continue
        # Only allow face SDF on face/brow materials!
        if slot == "sdf" and "face" not in mat_low and "brow" not in mat_low:
            continue
        # On Hoyoverse games, face/brow/veil/pupil do not use body/mask lightmaps (faces use SDF instead)
        if is_hoyo and slot == "lightmap" and any(k in mat_low for k in ("face", "brow", "veil", "pupil")):
            if not ("face" in stem and "lightmap" in stem):
                continue
        # Avoid cross-binding exclusive body parts (e.g. head_n onto face_mat, body onto hair/face)
        mismatch = False
        for epart in exclusive_parts:
            if epart in stem and epart not in mat_low:
                # Allow face diffuse/sdf fallback on eye/mouth/brow mats (e.g. GI/HI3 Eye/Brow share Face_Diffuse & SDF)
                if epart == "face" and ("eye" in mat_low or "mouth" in mat_low or "brow" in mat_low) and slot in ("diffuse", "sdf"):
                    continue
                # Allow body textures on generic/default/cloth/dress/wings/ribbon materials that aren't face/hair/weapon
                if epart == "body" and not any(k in mat_low for k in non_body_parts):
                    continue
                # Allow weapon textures on spear/sword/pistol/gun materials
                if epart == "weapon" and any(k in mat_low for k in weapon_aliases):
                    continue
                mismatch = True
                break
        if mismatch:
            continue

        score = 10
        for part in mat_parts:
            if part in stem:
                score += 40 if len(part) >= 5 else 30
            elif part.rstrip("0123456789") and part.rstrip("0123456789") in stem:
                score += 18
        # Bonus if material name shares distinctive tokens with texture stem
        mat_toks = [t for t in mat_low.replace(".", "_").split("_") if len(t) >= 3 and t not in ("mat", "avatar", "npc", "gbt", "mi")]
        for tok in mat_toks:
            if tok in stem:
                score += 12
        # Prefer _Color / _Diffuse over generic fallback
        if slot == "diffuse" and any(k in stem for k in ("_diffuse", "_color", "basemap", "_d")):
            score += 8
        # Prefer explicit Face SDF maps (_sdf, facelightmap, facemap) over any generic face mask
        if slot == "sdf":
            score += 45
        # On GI/HSR/HI3 faces, Face_Lightmap (not *_Mask) is the SDF map
        if slot == "lightmap" and is_hoyo and ("face" in mat_low or "brow" in mat_low) and "face" in stem and "lightmap" in stem:
            slot = "sdf"
            score += 35

        if slot not in best or score > best[slot][0]:
            best[slot] = (score, p)

    return {slot: pair[1] for slot, pair in best.items()}


def apply_gacha_base_toon_adapter(
    *,
    armature: Any,
    meshes: Sequence[Any],
    materials: Sequence[Any],
    game_id: str = "",
    context: Any = None,
    material_jsons: Optional[Mapping[str, Mapping[str, Any]]] = None,
) -> Dict[str, Any]:
    """Configure per-material lightmap channels, normal/emission flags, Face SDF, and Light Vectors."""
    norm_game = str(game_id or "").strip().upper()
    is_hsr_lm = norm_game in HSR_LIGHTMAP_GAMES
    is_gi_lm = norm_game in GI_LIGHTMAP_GAMES
    is_hoyo_lm = is_hsr_lm or is_gi_lm
    lm_mode_val = 2.0 if is_hsr_lm else (1.0 if is_gi_lm else 0.0)
    configured = 0
    sdf_enabled = 0

    for mat in materials:
        if mat is None or not getattr(mat, "use_nodes", False) or mat.node_tree is None:
            continue
        nt = mat.node_tree
        core = nt.nodes.get("GBT - Toon Core")
        lm_unpack = nt.nodes.get("GBT - Lightmap Unpacker")
        nmap = nt.nodes.get("GBT Normal Map")
        sdf_ng = nt.nodes.get("GBT - Face SDF")
        if core is None:
            continue

        tex_diff = nt.nodes.get("SW_Diffuse")
        tex_lm = nt.nodes.get("SW_Lightmap")
        tex_norm = nt.nodes.get("SW_Normal")
        tex_em = nt.nodes.get("SW_Emission")
        tex_sdf = nt.nodes.get("SW_SDF")
        tex_sdf_flip = nt.nodes.get("SW_SDF_Flipped")

        has_diff = bool(tex_diff and getattr(tex_diff, "image", None) is not None)
        has_lm = bool(tex_lm and getattr(tex_lm, "image", None) is not None)
        has_norm = bool(tex_norm and getattr(tex_norm, "image", None) is not None)
        has_em = bool(tex_em and getattr(tex_em, "image", None) is not None)
        has_sdf = bool(tex_sdf and getattr(tex_sdf, "image", None) is not None)

        # Hoyoverse (GI/HSR/HI3) Diffuse/Face/Pupil/Lightmap PNGs pack emission/blush/matID in Alpha (often 0.0).
        # Setting alpha_mode='CHANNEL_PACKED' on data maps (and opaque Hoyo Diffuse) prevents Blender from zeroing RGB to black!
        is_alpha_blend = "Use Alpha Blend" in core.inputs and float(core.inputs["Use Alpha Blend"].default_value) > 0.5
        if not is_alpha_blend:
            pack_nodes = (tex_diff, tex_lm, tex_norm, tex_sdf) if is_hoyo_lm else (tex_lm, tex_norm, tex_sdf)
            for tnode in pack_nodes:
                if tnode and getattr(tnode, "image", None) is not None:
                    try:
                        tnode.image.alpha_mode = "CHANNEL_PACKED"
                    except Exception:
                        pass

        # Unbound transparent/overlay masks (e.g. HSR FaceMask / EyeShadow) should stay clear, not black
        if not has_diff and is_alpha_blend:
            if "Alpha" in core.inputs:
                for lk in list(core.inputs["Alpha"].links):
                    nt.links.remove(lk)
                core.inputs["Alpha"].default_value = 0.0
            if "Fresnel Opacity" in core.inputs:
                core.inputs["Fresnel Opacity"].default_value = 0.0

        if lm_unpack is not None:
            lm_unpack.inputs["Use Lightmap"].default_value = 1.0 if has_lm else 0.0
            lm_unpack.inputs["Lightmap Mode"].default_value = lm_mode_val

        if nmap is not None:
            # Subtle normal detail (0.45) preserves clean anime cel shading without over-creasing
            nmap.inputs["Strength"].default_value = 0.45 if has_norm else 0.0

        if "Emission Strength" in core.inputs:
            core.inputs["Emission Strength"].default_value = 1.0 if has_em else 0.0

        # Face SDF: auto-enable ONLY when an SDF texture is bound (or GI/HSR/HI3 face lightmap is present)
        if tex_sdf is not None:
            if not has_sdf and is_hoyo_lm and has_lm:
                # On Hoyoverse GI/HSR/HI3 faces, the Face Lightmap IS the SDF map!
                tex_sdf.image = tex_lm.image
                has_sdf = True
            if has_sdf:
                if tex_sdf_flip is not None:
                    tex_sdf_flip.image = tex_sdf.image
                if sdf_ng is not None and "Use Alpha Channel" in sdf_ng.inputs:
                    sdf_img_low = str(getattr(tex_sdf.image, "name", "") or "").lower()
                    use_sdf_alpha = is_hsr_lm or ("facemap" in sdf_img_low)
                    sdf_ng.inputs["Use Alpha Channel"].default_value = 1.0 if use_sdf_alpha else 0.0
                core.inputs["Override Weight"].default_value = 1.0
                sdf_enabled += 1
            else:
                # No SDF map (e.g. Petit Planet / generic FBX): match Body shade tint so zero seam!
                core.inputs["Override Weight"].default_value = 0.0
                core.inputs["Shade Tint"].default_value = (0.76, 0.74, 0.84, 1.0)
                core.inputs["Terminator Strength"].default_value = 0.0

        # Optional JSON parameter refinements (Unity HYG / UE MI / generic JSONs)
        if material_jsons:
            clean_key = mat.name.removeprefix("GBT_").split(".")[0].lower()
            mjson = material_jsons.get(clean_key) or material_jsons.get(mat.name.lower())
            if isinstance(mjson, Mapping):
                floats = mjson.get("floats") or {}
                scalars = mjson.get("scalars") or {}
                if "_EmissionIntensity" in floats and has_em:
                    core.inputs["Emission Strength"].default_value = float(floats["_EmissionIntensity"])
                keywords_upper = {str(k).upper() for k in (mjson.get("keywords") or ())}
                wants_clip = (
                    ("_BaseMapClipON" in floats and float(floats["_BaseMapClipON"] or 0.0) >= 0.5)
                    or "ENABLE_ALPHA_TEST" in keywords_upper
                    or "_ALPHATEST_ON" in keywords_upper
                )
                if wants_clip:
                    if "Use Alpha Clip" in core.inputs:
                        core.inputs["Use Alpha Clip"].default_value = 1.0
                    if hasattr(mat, "blend_method"):
                        try:
                            mat.blend_method = "CLIP"
                        except Exception:
                            pass
                    if hasattr(mat, "surface_render_method"):
                        try:
                            mat.surface_render_method = "DITHERED"
                        except Exception:
                            pass
                if "_BaseMapClipAlpha" in floats and "Alpha Clip" in core.inputs:
                    core.inputs["Alpha Clip"].default_value = float(floats["_BaseMapClipAlpha"])
                if "_CullMode" in floats and float(floats["_CullMode"]) == 0.0:
                    try:
                        mat.use_backface_culling = False
                    except Exception:
                        pass
                if "Roughness" in scalars and lm_unpack is not None and not has_lm:
                    lm_unpack.inputs["Default Roughness"].default_value = float(scalars["Roughness"])

        configured += 1

    # Wire GBT - Light Vectors GN + rig Light Direction bone at (0,0,0) if missing
    light_dir_obj = None
    if context is not None and meshes:
        light_dir_obj = ensure_base_toon_light_vectors(context, armature, meshes, game_id=norm_game)

    return {
        "configured_materials": configured,
        "hoyo_lightmap_mode": is_hoyo_lm,
        "face_sdf_enabled": sdf_enabled,
        "light_dir_obj": light_dir_obj,
    }


def find_character_gbt_global_tree(armature: Any, context: Any = None) -> Optional[Any]:
    """Locate this character's isolated ``GBT - Global Properties`` NodeTree (character-scoped)."""
    if armature is None:
        return None
    from setup_wizard.api.helpers import CharacterAPI

    for mat in CharacterAPI.get_materials(context, armature):
        nt = getattr(mat, "node_tree", None) if getattr(mat, "use_nodes", False) else None
        if nt is None:
            continue
        stack = [nt]
        seen = set()
        while stack:
            cur = stack.pop()
            if cur in seen:
                continue
            seen.add(cur)
            if cur.name.startswith("GBT - Global Properties"):
                return cur
            for nd in cur.nodes:
                if nd.type == "GROUP" and nd.node_tree is not None:
                    stack.append(nd.node_tree)
    return None


def find_character_gbt_global_node(armature: Any, context: Any = None) -> Optional[Any]:
    """Locate this character's isolated ``GBT - Global Properties`` Group Output node (character-scoped)."""
    cur = find_character_gbt_global_tree(armature, context)
    if cur is None:
        return None
    return cur.nodes.get("Global Properties") or cur.nodes.get("Group Output")


def _set_gn_input(mod: Any, ng: Any, socket_name: str, value: Any) -> bool:
    """Set any Geometry Nodes modifier input socket by name (Blender 4.1–5.3+ safe)."""
    if ng is None or not hasattr(ng, "interface"):
        return False
    for item in ng.interface.items_tree:
        if (
            getattr(item, "item_type", "") == "SOCKET"
            and getattr(item, "in_out", "") == "INPUT"
            and item.name == socket_name
        ):
            ident = getattr(item, "identifier", "")
            if not ident:
                return False
            try:
                mod[ident] = value
                return True
            except Exception:
                pass
            try:
                if hasattr(mod, "properties") and hasattr(mod.properties, "inputs"):
                    sock = getattr(mod.properties.inputs, ident, None)
                    if sock is not None and hasattr(sock, "value"):
                        sock.value = value
                        return True
            except Exception:
                pass
            return False
    return False


def _character_has_gbt_outlines(armature: Any) -> bool:
    """Read-only check whether any mesh driven by ``armature`` has a ``GBT Outline`` modifier."""
    if armature is None:
        return False
    from setup_wizard.api.helpers import CharacterAPI

    for mesh in CharacterAPI.get_meshes(armature):
        if any(
            m.type == "NODES"
            and m.node_group is not None
            and m.node_group.name.startswith("GBT - Outline")
            for m in getattr(mesh, "modifiers", ())
        ):
            return True
    return False


def _srgb_to_linear_ch(c: float) -> float:
    v = max(0.0, float(c))
    if v <= 0.04045:
        return v / 12.92
    return ((v + 0.055) / 1.055) ** 2.4


def _normalize_rgba(val: Any, *, srgb_to_linear: bool = False) -> Optional[tuple[float, float, float, float]]:
    """Parse an RGBA color from dict {r,g,b,a}/{R,G,B,A} or list/tuple into a 4-float tuple."""
    if isinstance(val, Mapping):
        if "r" in val and "g" in val and "b" in val:
            rgb = [float(val["r"]), float(val["g"]), float(val["b"])]
            a = float(val.get("a", 1.0))
        elif "R" in val and "G" in val and "B" in val:
            rgb = [float(val["R"]), float(val["G"]), float(val["B"])]
            a = float(val.get("A", 1.0))
        else:
            return None
    elif isinstance(val, (list, tuple)) and len(val) >= 3:
        rgb = [float(val[0]), float(val[1]), float(val[2])]
        a = float(val[3]) if len(val) >= 4 else 1.0
    else:
        return None
    if srgb_to_linear:
        rgb = [_srgb_to_linear_ch(c) for c in rgb]
    return (rgb[0], rgb[1], rgb[2], a)


def extract_outline_color_from_json(
    mat_json: Mapping[str, Any],
) -> Optional[tuple[float, float, float, float]]:
    """Extract linear RGBA outline color from Unity/GI/HSR/HI3, HYG, UE, or flat material JSONs."""
    if not isinstance(mat_json, Mapping):
        return None

    # 1. Unity / Genshin / HSR / HI3 `m_SavedProperties.m_Colors` (values stored in sRGB!)
    saved = mat_json.get("m_SavedProperties")
    if isinstance(saved, Mapping):
        m_colors = saved.get("m_Colors")
        color_dict: Dict[str, Any] = {}
        if isinstance(m_colors, Mapping):
            color_dict = dict(m_colors)
        elif isinstance(m_colors, list):
            for entry in m_colors:
                if isinstance(entry, Mapping) and "Key" in entry:
                    color_dict[str(entry["Key"])] = entry.get("Value")
        for key in ("_OutlineColor", "_OutlineColor1", "_FirstOutlineColor"):
            if key in color_dict:
                rgba = _normalize_rgba(color_dict[key], srgb_to_linear=True)
                if rgba and (rgba[0] + rgba[1] + rgba[2]) > 1e-5:
                    return (rgba[0], rgba[1], rgba[2], 1.0)

    # 2. Flat / HYG / custom JSON `colors` / `vectors` / top-level keys
    for container_key in ("colors", "vectors", "Colors", "Vectors"):
        sub = mat_json.get(container_key)
        if isinstance(sub, Mapping):
            for key in ("_OutlineColor", "OutlineColor", "outline_color", "Outline_Color"):
                if key in sub:
                    rgba = _normalize_rgba(sub[key], srgb_to_linear=True)
                    if rgba and (rgba[0] + rgba[1] + rgba[2]) > 1e-5:
                        return (rgba[0], rgba[1], rgba[2], 1.0)

    # 3. Unreal Engine FModel `Properties.VectorParameterValues` (already linear!)
    props = mat_json.get("Properties")
    if isinstance(props, Mapping):
        vpvs = props.get("VectorParameterValues")
        if isinstance(vpvs, list):
            for item in vpvs:
                if not isinstance(item, Mapping):
                    continue
                pname = str((item.get("ParameterInfo") or {}).get("Name") or item.get("ParameterName") or "").lower()
                if "outline" in pname and "color" in pname:
                    rgba = _normalize_rgba(item.get("ParameterValue"), srgb_to_linear=False)
                    if rgba and (rgba[0] + rgba[1] + rgba[2]) > 1e-5:
                        return (rgba[0], rgba[1], rgba[2], 1.0)

    # 4. Direct top-level key
    for key in ("outline_color", "_OutlineColor", "OutlineColor"):
        if key in mat_json:
            rgba = _normalize_rgba(mat_json[key], srgb_to_linear=False)
            if rgba and (rgba[0] + rgba[1] + rgba[2]) > 1e-5:
                return (rgba[0], rgba[1], rgba[2], 1.0)

    return None


def load_outline_colors_from_dir(search_dir: str | Path) -> Dict[str, tuple[float, float, float, float]]:
    """Scan ``Materials/*.json`` (or direct JSONs) under ``search_dir`` for per-material outline colors."""
    import json

    root = Path(search_dir)
    if not root.is_dir():
        return {}

    candidates: list[Path] = []
    for sub in (root, root / "Materials", root / "materials", root.parent / "Materials", root.parent / "materials"):
        if sub.is_dir():
            candidates.extend(sorted(sub.glob("*.json")))

    seen: set[Path] = set()
    colors: Dict[str, tuple[float, float, float, float]] = {}
    for jf in candidates:
        rpath = jf.resolve()
        if rpath in seen:
            continue
        seen.add(rpath)
        try:
            data = json.loads(jf.read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            continue
        rgba = extract_outline_color_from_json(data)
        if rgba is None:
            continue
        stem_low = jf.stem.lower()
        colors[stem_low] = rgba
        mname = str(data.get("m_Name") or data.get("name") or "").strip().lower()
        if mname:
            colors[mname] = rgba
    return colors


def apply_base_toon_outlines(
    context: Any,
    armature: Any,
    *,
    meshes: Optional[Sequence[Any]] = None,
    thickness: float = 0.0022,
    face_thickness_scale: float = 0.60,
    hair_thickness_scale: float = 0.80,
    use_distance_scale: bool = True,
    use_vertex_color: bool = True,
    outline_color_mode: str = "auto",
    outline_colors: Optional[Mapping[str, Sequence[float]]] = None,
    material_jsons: Optional[Mapping[str, Mapping[str, Any]]] = None,
    materials_dir: Optional[str | Path] = None,
    camera: Any = None,
    exclude_roles: Sequence[str] = ("glass", "eye", "outline"),
) -> Dict[str, Any]:
    """Attach ``GBT - Outline`` GN inverted-hull outlines (tinted per material, EEVEE & Cycles safe).

    ``outline_color_mode``:
      - ``"auto"`` (default): uses ``SW_Diffuse`` base texture darkening on body/cloth/hair/metal
        so multi-color textures match pixel-for-pixel, and automatically uses JSON/custom outline
        color on ``face`` (e.g. Genshin ``_OutlineColor``) plus any material explicitly passed in
        ``outline_colors``.
      - ``"texture"``: always match base texture (except explicit entries in ``outline_colors``).
      - ``"custom"``: use per-material JSON / ``outline_colors`` on every material that has one
        (falling back to base texture when no color is specified).
    """
    import bpy
    from setup_wizard.api.helpers import CharacterAPI
    from setup_wizard.materials.scope import _is_helper_obj

    if not BASE_TOON_BLEND_PATH.is_file():
        raise FileNotFoundError(f"Gacha Base Toon blend missing: {BASE_TOON_BLEND_PATH}")

    target_meshes = (
        [m for m in meshes if m is not None and getattr(m, "type", "") == "MESH"]
        if meshes is not None
        else [m for m in CharacterAPI.get_meshes(armature) if not _is_helper_obj(m)]
    )
    if not target_meshes:
        return {"meshes_outlined": 0, "outline_materials_created": 0, "thickness": float(thickness)}

    # Load GBT - Outline GN + GBT - Outline material template from Gacha Base Toon.blend
    gn_outline = bpy.data.node_groups.get("GBT - Outline")
    tmpl_ol = None
    temp_tmpl = None
    need_gn = gn_outline is None
    with bpy.data.libraries.load(str(BASE_TOON_BLEND_PATH), link=False) as (data_from, data_to):
        if need_gn:
            data_to.node_groups = [n for n in data_from.node_groups if n == "GBT - Outline"]
        data_to.materials = [n for n in data_from.materials if n == "GBT - Outline"]
    if need_gn and data_to.node_groups:
        gn_outline = data_to.node_groups[0]
    if data_to.materials:
        tmpl_ol = data_to.materials[0]
        temp_tmpl = tmpl_ol

    if gn_outline is None or tmpl_ol is None:
        return {"meshes_outlined": 0, "outline_materials_created": 0, "thickness": float(thickness)}

    # Reuse this character's isolated GBT - Global Properties tree so Outline Color/Tint controls apply live!
    char_gp_tree = find_character_gbt_global_tree(armature, context)
    excl_set = {str(r).lower() for r in exclude_roles}
    active_cam = camera or getattr(getattr(context, "scene", None), "camera", None)
    skip_mesh_tokens = (
        "eyestar", "pupil", "veil", "eyeshadow", "facemask", "lashshadow",
        "face_eye", "eyelash", "eyelid", "brow",
    )

    # Build JSON-derived and explicit developer-provided outline color lookups
    norm_mode = str(outline_color_mode or "auto").strip().lower()
    json_ol_colors: Dict[str, tuple[float, float, float, float]] = {}
    if materials_dir is not None:
        json_ol_colors.update(load_outline_colors_from_dir(materials_dir))
    if material_jsons:
        for k, mj in material_jsons.items():
            rgba = extract_outline_color_from_json(mj)
            if rgba is not None:
                json_ol_colors[str(k).lower()] = rgba

    explicit_ol_colors: Dict[str, tuple[float, float, float, float]] = {}
    if outline_colors:
        for k, col in outline_colors.items():
            rgba = _normalize_rgba(col, srgb_to_linear=False)
            if rgba is not None:
                explicit_ol_colors[str(k).lower()] = (rgba[0], rgba[1], rgba[2], 1.0)

    def _resolve_material_outline_color(base_mat: Any, role: str) -> tuple[Optional[tuple[float, float, float, float]], float]:
        """Return ``(custom_rgba, use_custom_mix)`` according to ``outline_color_mode`` + JSON/explicit maps."""
        clean_full = (base_mat.name.removeprefix("GBT_").removeprefix("GBT_OL_") if base_mat else "").lower()
        clean_base = clean_full.split(".")[0]
        # 1. Explicit developer override by exact material name or role always wins
        for key in (clean_full, clean_base, role.lower()):
            if key and key in explicit_ol_colors:
                return explicit_ol_colors[key], 1.0
        # 2. JSON outline color lookup (exact match or substring fallback like Mat_Face -> *_Mat_Face)
        json_col = json_ol_colors.get(clean_full) or json_ol_colors.get(clean_base)
        if json_col is None and clean_base:
            for jk, jv in json_ol_colors.items():
                if jk == clean_base or clean_base.endswith(jk) or jk.endswith(clean_base):
                    json_col = jv
                    break
        if json_col is not None:
            if norm_mode == "custom":
                return json_col, 1.0
            if norm_mode == "auto" and role == "face":
                return json_col, 1.0
            # In "texture" or "auto" (non-face): pre-populate Custom Outline Color with the JSON value
            # so toggling `Use Custom Color` to 1.0 in UI instantly switches to the authentic JSON color!
            return json_col, 0.0
        return None, 0.0

    def _mat_role(mat_obj: Any) -> str:
        if mat_obj is None:
            return "body"
        # Detect transparent/blended materials directly from GBT - Toon Core when present
        nt = getattr(mat_obj, "node_tree", None) if getattr(mat_obj, "use_nodes", False) else None
        if nt is not None:
            core = nt.nodes.get("GBT - Toon Core")
            if core is not None and "Use Alpha Blend" in core.inputs:
                if float(core.inputs["Use Alpha Blend"].default_value) > 0.5:
                    return "glass"
        clean_name = mat_obj.name.removeprefix("GBT_").removeprefix("GBT_OL_")
        return classify_base_toon_role(clean_name)

    def _extract_diffuse_and_clip(mat_obj: Any) -> tuple[Any, float, float]:
        nt = getattr(mat_obj, "node_tree", None) if getattr(mat_obj, "use_nodes", False) else None
        if nt is None:
            return None, 0.0, 0.33
        img = None
        diff_nd = nt.nodes.get("SW_Diffuse")
        if diff_nd is not None and getattr(diff_nd, "image", None) is not None:
            img = diff_nd.image
        else:
            for nd in nt.nodes:
                if getattr(nd, "type", "") == "TEX_IMAGE" and nd.image is not None:
                    img = nd.image
                    break
        use_clip = 0.0
        clip_thr = 0.33
        core = nt.nodes.get("GBT - Toon Core")
        if core is not None:
            if "Use Alpha Clip" in core.inputs:
                use_clip = float(core.inputs["Use Alpha Clip"].default_value)
            if "Alpha Clip" in core.inputs:
                clip_thr = float(core.inputs["Alpha Clip"].default_value)
        return img, use_clip, clip_thr

    ol_mat_cache: Dict[Any, Any] = {}
    ol_created = 0
    custom_colored = 0
    meshes_outlined = 0

    def _get_or_create_ol_mat(base_mat: Any, role: str) -> Any:
        nonlocal ol_created, custom_colored
        if base_mat in ol_mat_cache:
            return ol_mat_cache[base_mat]
        ol_name = f"GBT_OL_{base_mat.name}" if base_mat is not None else "GBT_OL_Default"
        existing = bpy.data.materials.get(ol_name)
        if existing is not None and getattr(existing, "use_nodes", False) and existing.node_tree.nodes.get("GBT - Outline Shader"):
            ol_mat = existing
        else:
            ol_mat = tmpl_ol.copy()
            ol_mat.name = ol_name
            ol_created += 1

        # Rebind SW_Diffuse, Use Alpha Clip, Custom/JSON Outline Color, and isolated GBT - Global Properties
        nt = ol_mat.node_tree
        if base_mat is not None and nt is not None:
            img, use_clip, clip_thr = _extract_diffuse_and_clip(base_mat)
            diff_nd = nt.nodes.get("SW_Diffuse")
            if diff_nd is not None and img is not None:
                diff_nd.image = img
            ol_grp = nt.nodes.get("GBT - Outline Shader")
            if ol_grp is not None:
                if "Use Alpha Clip" in ol_grp.inputs:
                    ol_grp.inputs["Use Alpha Clip"].default_value = use_clip
                if "Alpha Clip" in ol_grp.inputs:
                    ol_grp.inputs["Alpha Clip"].default_value = clip_thr
                custom_rgba, use_custom = _resolve_material_outline_color(base_mat, role)
                if custom_rgba is not None and "Custom Outline Color" in ol_grp.inputs:
                    ol_grp.inputs["Custom Outline Color"].default_value = custom_rgba
                if "Use Custom Color" in ol_grp.inputs:
                    ol_grp.inputs["Use Custom Color"].default_value = float(use_custom)
                if use_custom >= 0.5:
                    custom_colored += 1
                # Point this outline shader's internal GBT - Global Properties node to this character's isolated tree
                if char_gp_tree is not None and ol_grp.node_tree is not None:
                    char_tag = armature.name.removesuffix("Rig") if armature else "Character"
                    scoped_ol_tree_name = f"GBT - Outline Shader_{char_tag}"
                    scoped_ol_tree = bpy.data.node_groups.get(scoped_ol_tree_name)
                    if scoped_ol_tree is None:
                        scoped_ol_tree = ol_grp.node_tree.copy()
                        scoped_ol_tree.name = scoped_ol_tree_name
                    for sub in scoped_ol_tree.nodes:
                        if sub.type == "GROUP" and sub.node_tree is not None and sub.node_tree.name.startswith("GBT - Global Properties"):
                            sub.node_tree = char_gp_tree
                    ol_grp.node_tree = scoped_ol_tree

        ol_mat_cache[base_mat] = ol_mat
        return ol_mat

    for mesh in target_meshes:
        mdata = getattr(mesh, "data", None)
        if mdata is None or not getattr(mdata, "polygons", None):
            continue
        mesh_low = mesh.name.lower()
        if any(tok in mesh_low for tok in skip_mesh_tokens):
            continue

        # Identify base materials (strip previously appended GBT_OL_* slots so re-applying is 100% idempotent)
        all_slots = list(mdata.materials)
        base_mats = [m for m in all_slots if m is None or not m.name.startswith("GBT_OL_")]
        if not base_mats:
            continue

        slot_roles = [_mat_role(m) for m in base_mats]
        if all(r in excl_set for r in slot_roles):
            continue

        # Rebuild material slots cleanly: [base_0 .. base_N-1, ol_0 .. ol_N-1]
        base_count = len(base_mats)
        while len(mdata.materials) > base_count:
            mdata.materials.pop()
        for bm, br in zip(base_mats, slot_roles):
            ol_m = _get_or_create_ol_mat(bm, br)
            mdata.materials.append(ol_m)

        # Compute per-vertex `gbt_outline_mask` (POINT domain) combining:
        #   1. Material role weight (0.0 excluded glass/eye, face_thickness_scale, hair_thickness_scale, 1.0 body)
        #   2. Mesh Vertex Color Alpha (Genshin/HSR/HI3/ZZZ/WuWa store 0.0 on mouth corners, eyes, nostrils,
        #      brows, and thin tips, and 0.5 or 1.0 on standard outer silhouettes!).
        role_weights = []
        for r in slot_roles:
            if r in excl_set:
                role_weights.append(0.0)
            elif r == "face":
                role_weights.append(float(face_thickness_scale))
            elif r == "hair":
                role_weights.append(float(hair_thickness_scale))
            else:
                role_weights.append(1.0)

        vert_count = len(mdata.vertices)
        poly_count = len(mdata.polygons)
        loop_count = len(mdata.loops)

        # Read Vertex Color Alpha per vertex when painted (min across corners so 0.0 seams stay crisp!)
        vc_vert_weights: Optional[list[float]] = None
        if use_vertex_color and getattr(mdata, "color_attributes", None) and vert_count > 0:
            ca = mdata.color_attributes.get("Col") or mdata.color_attributes[0]
            try:
                if ca.domain == "CORNER" and loop_count > 0:
                    raw = [0.0] * (loop_count * 4)
                    ca.data.foreach_get("color", raw)
                    alphas = raw[3::4]
                    loop_verts = [0] * loop_count
                    mdata.loops.foreach_get("vertex_index", loop_verts)
                    per_v = [1.0] * vert_count
                    seen_v = [False] * vert_count
                    for vi, a in zip(loop_verts, alphas):
                        if not seen_v[vi] or a < per_v[vi]:
                            per_v[vi] = a
                            seen_v[vi] = True
                elif ca.domain == "POINT" and len(ca.data) == vert_count:
                    raw = [0.0] * (vert_count * 4)
                    ca.data.foreach_get("color", raw)
                    per_v = list(raw[3::4])
                else:
                    per_v = None
                if per_v:
                    max_a = max(per_v)
                    min_a = min(per_v)
                    if max_a < 0.02:
                        # 100% zero vertex alpha (e.g. Brow / masked overlay) -> skip outlines completely!
                        while len(mdata.materials) > base_count:
                            mdata.materials.pop()
                        continue
                    if min_a < max_a - 0.02:
                        # Normalize by standard max (0.5 in Genshin/HSR/ZZZ, 1.0 in WuWa/PBR)
                        norm_div = max(max_a, 0.5)
                        vc_vert_weights = [min(1.0, max(0.0, a / norm_div)) for a in per_v]
            except Exception:
                vc_vert_weights = None

        # Compute per-vertex material weight (minimum across incident faces so excluded/face borders stay clean)
        mat_vert_weights = [1.0] * vert_count
        seen_mat_v = [False] * vert_count
        mat_indices = [0] * poly_count
        mdata.polygons.foreach_get("material_index", mat_indices)
        loop_starts = [0] * poly_count
        loop_totals = [0] * poly_count
        mdata.polygons.foreach_get("loop_start", loop_starts)
        mdata.polygons.foreach_get("loop_total", loop_totals)
        loop_verts_all = [0] * loop_count
        mdata.loops.foreach_get("vertex_index", loop_verts_all)
        for pi in range(poly_count):
            mi = mat_indices[pi]
            rw = role_weights[mi] if 0 <= mi < base_count else 0.0
            st = loop_starts[pi]
            en = st + loop_totals[pi]
            for li in range(st, en):
                vi = loop_verts_all[li]
                if not seen_mat_v[vi] or rw < mat_vert_weights[vi]:
                    mat_vert_weights[vi] = rw
                    seen_mat_v[vi] = True

        if vc_vert_weights is not None:
            point_weights = [mat_vert_weights[i] * vc_vert_weights[i] for i in range(vert_count)]
        else:
            point_weights = mat_vert_weights

        attr = mdata.attributes.get("gbt_outline_mask")
        if attr is not None and (attr.domain != "POINT" or attr.data_type != "FLOAT"):
            mdata.attributes.remove(attr)
            attr = None
        if attr is None:
            attr = mdata.attributes.new(name="gbt_outline_mask", type="FLOAT", domain="POINT")
        attr.data.foreach_set("value", point_weights)

        # Attach or update `GBT Outline` GN modifier at the end of the stack (after Armature)
        mod = next(
            (
                m
                for m in mesh.modifiers
                if m.type == "NODES"
                and m.node_group is not None
                and m.node_group.name.startswith("GBT - Outline")
            ),
            None,
        )
        if mod is None:
            mod = mesh.modifiers.new(name="GBT Outline", type="NODES")
            mod.node_group = gn_outline
        _set_gn_input(mod, mod.node_group, "Enabled", True)
        _set_gn_input(mod, mod.node_group, "Thickness", float(thickness))
        _set_gn_input(mod, mod.node_group, "Material Offset", int(base_count))
        _set_gn_input(mod, mod.node_group, "Use Override Material", False)
        _set_gn_input(mod, mod.node_group, "Use Distance Scale", bool(use_distance_scale))
        if active_cam is not None:
            _set_gn_input(mod, mod.node_group, "Camera", active_cam)
        meshes_outlined += 1

    # Remove temporary template material if unused
    if temp_tmpl is not None:
        try:
            if temp_tmpl.users == 0:
                bpy.data.materials.remove(temp_tmpl)
        except Exception:
            pass

    # Sync character armature RNA properties for live Character Settings sliders
    if armature is not None and meshes_outlined > 0:
        try:
            armature["_gbt_sync_guard"] = 1
            if hasattr(armature, "gbt_outline_enabled"):
                armature.gbt_outline_enabled = True
            if hasattr(armature, "gbt_outline_thickness"):
                armature.gbt_outline_thickness = float(thickness)
            if hasattr(armature, "gbt_outline_distance_scale"):
                armature.gbt_outline_distance_scale = bool(use_distance_scale)
        except Exception:
            pass
        finally:
            try:
                if "_gbt_sync_guard" in armature:
                    del armature["_gbt_sync_guard"]
            except Exception:
                pass

    return {
        "meshes_outlined": meshes_outlined,
        "outline_materials_created": ol_created,
        "custom_colored_outlines": custom_colored,
        "outline_color_mode": norm_mode,
        "thickness": float(thickness),
        "use_distance_scale": bool(use_distance_scale),
    }


def _on_gbt_outline_prop_update(self: Any, context: Any) -> None:
    """Propagate live Outline toggle/thickness/distance-scale edits strictly to this character's meshes."""
    if self is None or self.get("_gbt_sync_guard"):
        return
    from setup_wizard.api.helpers import CharacterAPI

    enabled = bool(getattr(self, "gbt_outline_enabled", True))
    thickness = float(getattr(self, "gbt_outline_thickness", 0.0022))
    dist_scale = bool(getattr(self, "gbt_outline_distance_scale", True))
    active_cam = getattr(getattr(context, "scene", None), "camera", None)

    for mesh in CharacterAPI.get_meshes(self):
        for mod in getattr(mesh, "modifiers", ()):
            if (
                mod.type == "NODES"
                and mod.node_group is not None
                and mod.node_group.name.startswith("GBT - Outline")
            ):
                _set_gn_input(mod, mod.node_group, "Enabled", enabled)
                _set_gn_input(mod, mod.node_group, "Thickness", thickness)
                _set_gn_input(mod, mod.node_group, "Use Distance Scale", dist_scale)
                if active_cam is not None:
                    _set_gn_input(mod, mod.node_group, "Camera", active_cam)
        try:
            mesh.update_tag()
        except Exception:
            pass


_GBT_OPERATOR_CLS = None


def register_gbt_ui() -> None:
    """Register Gacha Base Toon outline operator and per-armature RNA controls."""
    global _GBT_OPERATOR_CLS
    import bpy
    from bpy.props import BoolProperty, FloatProperty

    if not hasattr(bpy.types.Object, "gbt_outline_enabled"):
        bpy.types.Object.gbt_outline_enabled = BoolProperty(
            name="Enable Outlines",
            description="Toggle Gacha Base Toon outlines on this character",
            default=True,
            update=_on_gbt_outline_prop_update,
        )
    if not hasattr(bpy.types.Object, "gbt_outline_thickness"):
        bpy.types.Object.gbt_outline_thickness = FloatProperty(
            name="Outline Thickness",
            description="Base thickness of Gacha Base Toon outlines on this character",
            default=0.0022,
            min=0.0,
            max=0.02,
            soft_min=0.0005,
            soft_max=0.008,
            step=0.01,
            precision=4,
            update=_on_gbt_outline_prop_update,
        )
    if not hasattr(bpy.types.Object, "gbt_outline_distance_scale"):
        bpy.types.Object.gbt_outline_distance_scale = BoolProperty(
            name="Distance Scaling",
            description="Scale outline thickness smoothly by distance from the active camera",
            default=True,
            update=_on_gbt_outline_prop_update,
        )

    if _GBT_OPERATOR_CLS is None:
        class GACHA_OT_ApplyBaseToonOutlines(bpy.types.Operator):
            bl_idname = "setup_wizard.apply_gbt_outlines"
            bl_label = "Add Base Toon Outlines"
            bl_description = "Attach tinted Geometry Nodes outlines (EEVEE & Cycles) to this character"
            bl_options = {"REGISTER", "UNDO"}

            def execute(self, context):
                arm = getattr(context, "active_object", None)
                if arm is not None and arm.type != "ARMATURE":
                    arm = arm.find_armature()
                if arm is None:
                    self.report({"WARNING"}, "Select a character armature first.")
                    return {"CANCELLED"}
                res = apply_base_toon_outlines(context, arm, thickness=self.thickness)
                self.report(
                    {"INFO"},
                    f"Gacha Base Toon outlines applied to {res['meshes_outlined']} mesh(es).",
                )
                return {"FINISHED"}

        # Assign Blender RNA annotation directly (avoids PEP 563 string evaluation NameError on local FloatProperty)
        GACHA_OT_ApplyBaseToonOutlines.__annotations__ = {
            "thickness": FloatProperty(
                name="Thickness",
                default=0.0022,
                min=0.0,
                max=0.02,
                precision=4,
            ),
        }
        _GBT_OPERATOR_CLS = GACHA_OT_ApplyBaseToonOutlines

    try:
        bpy.utils.register_class(_GBT_OPERATOR_CLS)
    except ValueError:
        pass


def unregister_gbt_ui() -> None:
    """Unregister Gacha Base Toon outline operator and per-armature RNA controls."""
    import bpy

    if _GBT_OPERATOR_CLS is not None:
        try:
            bpy.utils.unregister_class(_GBT_OPERATOR_CLS)
        except Exception:
            pass
    for prop_name in ("gbt_outline_enabled", "gbt_outline_thickness", "gbt_outline_distance_scale"):
        if hasattr(bpy.types.Object, prop_name):
            try:
                delattr(bpy.types.Object, prop_name)
            except Exception:
                pass


def draw_gacha_base_toon_settings(layout: Any, context: Any, armature: Any) -> None:
    """Read-only Character Settings UI section for any character using Gacha Base Toon."""
    gp_out = find_character_gbt_global_node(armature, context)
    if gp_out is None:
        layout.label(text="Gacha Base Toon active", icon="SHADING_RENDERED")
        return

    def _draw_sock(container: Any, name: str, label: str = "") -> None:
        sock = gp_out.inputs.get(name)
        if sock is not None and not sock.is_linked:
            container.prop(sock, "default_value", text=label or name, slider=(sock.type == "VALUE"))

    box_l = layout.box()
    box_l.label(text="Lighting & Colors", icon="LIGHT_SUN")
    col_l = box_l.column(align=True)
    _draw_sock(col_l, "Use Lighting Panel", "Use Lighting Panel")
    _draw_sock(col_l, "Lit Color")
    _draw_sock(col_l, "Shadow Color")
    _draw_sock(col_l, "Ambient Color")
    _draw_sock(col_l, "Shadow Offset")
    _draw_sock(col_l, "Shadow Smoothness")

    box_r = layout.box()
    box_r.label(text="Rim, Specular & Hair", icon="SHADING_RENDERED")
    col_r = box_r.column(align=True)
    _draw_sock(col_r, "Rim Intensity")
    _draw_sock(col_r, "Rim Lit Color")
    _draw_sock(col_r, "Rim Shadow Color")
    _draw_sock(col_r, "Specular Intensity")
    _draw_sock(col_r, "Hair Highlight Strength")

    box_o = layout.box()
    box_o.label(text="Outlines", icon="MOD_SOLIDIFY")
    col_o = box_o.column(align=True)
    if _character_has_gbt_outlines(armature):
        if hasattr(armature, "gbt_outline_enabled"):
            col_o.prop(armature, "gbt_outline_enabled", text="Enable Outlines")
        if hasattr(armature, "gbt_outline_thickness"):
            col_o.prop(armature, "gbt_outline_thickness", text="Thickness", slider=True)
        if hasattr(armature, "gbt_outline_distance_scale"):
            col_o.prop(armature, "gbt_outline_distance_scale", text="Distance Scaling")
        _draw_sock(col_o, "Outline Color")
        _draw_sock(col_o, "Outline Tint Strength")

        # Per-material outline color controls (Base Texture vs Custom/JSON Color, read-only lookup)
        from setup_wizard.api.helpers import CharacterAPI

        ol_mats = [
            m for m in CharacterAPI.get_materials(context, armature)
            if m is not None
            and m.name.startswith("GBT_OL_")
            and getattr(m, "use_nodes", False)
            and m.node_tree is not None
            and m.node_tree.nodes.get("GBT - Outline Shader") is not None
        ]
        if ol_mats:
            col_o.separator(factor=0.5)
            col_o.label(text="Per-Material Outline Colors (0=Tex, 1=Custom):", icon="COLOR")
            for om in ol_mats:
                ol_nd = om.node_tree.nodes.get("GBT - Outline Shader")
                use_sock = ol_nd.inputs.get("Use Custom Color")
                col_sock = ol_nd.inputs.get("Custom Outline Color")
                if use_sock is None or col_sock is None:
                    continue
                short_lbl = om.name.removeprefix("GBT_OL_").removeprefix("GBT_").split("_Mat_")[-1]
                if len(short_lbl) > 18:
                    short_lbl = short_lbl[-18:]
                row = col_o.row(align=True)
                row.prop(use_sock, "default_value", text=short_lbl, slider=True)
                sub_c = row.row(align=True)
                sub_c.scale_x = 0.45
                sub_c.prop(col_sock, "default_value", text="")
    else:
        col_o.operator("setup_wizard.apply_gbt_outlines", text="Add Base Toon Outlines", icon="MOD_SOLIDIFY")

    box_g = layout.box()
    box_g.label(text="Color Grading", icon="COLOR")
    col_g = box_g.column(align=True)
    _draw_sock(col_g, "Saturation")
    _draw_sock(col_g, "Brightness")
