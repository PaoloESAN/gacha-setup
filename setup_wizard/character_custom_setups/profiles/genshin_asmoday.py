"""Genshin Impact: Asmoday custom character profile.

Fixes the Asmoday StarCloak arm/hand effect:
1. Connects ``UV1`` to the ``HoYoverse - VFX`` node's ``UV`` socket so the vertical
   gradient and pixel-block mask align with Asmoday's arm (hand=0 -> shoulder~0.97).
2. Inverts ``Diffuse Alpha`` in ``HoYoverse - VFX`` (``Mix.002``) when
   ``Star Cloak == 4.0`` (Asmoday) and blends an emissive ``Star Cloak`` pass so
   the upper-arm effect renders over the ``Alpha == 1`` region instead of being
   hidden by ``GI Body`` or crushed in shadow.
3. Generates a two-layer animated pixel-block pattern inside ``Genshin Star Cloak``
   (only used by the Asmoday branch) and applies Asmoday's crimson-red palette.
"""

from __future__ import annotations

import bpy

from setup_wizard.character_custom_setups.registry import (
    CharacterSetupContext,
    CharacterSetupProfile,
    register_profile,
)
from setup_wizard.domain.game_types import GameType


ASMODAY_PROFILE_ID = "genshin_asmoday"
_ASMODAY_PATCH_TAG = "csw_asmoday_hand_effect"


def _find_asmoday_starcloak_materials(ctx: CharacterSetupContext = None) -> list:
    mats = []
    source_mats = []
    if ctx is not None and ctx.meshes:
        seen = set()
        for mesh in ctx.meshes:
            for slot in getattr(mesh, "material_slots", ()) or ():
                mat = getattr(slot, "material", None)
                if mat and mat.name not in seen:
                    seen.add(mat.name)
                    source_mats.append(mat)
    else:
        source_mats = list(bpy.data.materials)

    for mat in source_mats:
        if not mat or not mat.use_nodes or not mat.node_tree:
            continue
        for node in mat.node_tree.nodes:
            if node.type == "GROUP" and node.node_tree and "VFX" in node.node_tree.name:
                sc_inp = node.inputs.get("[Paimon / Dainslief / Skirk / Asmoday] - Star Cloak")
                if sc_inp and abs(float(sc_inp.default_value) - 4.0) < 0.01:
                    mats.append((mat, node))
                    break
    return mats


def _patch_star_cloak_group(ng) -> None:
    if not ng or ng.get(_ASMODAY_PATCH_TAG):
        return

    m25 = ng.nodes.get("Mix.025")
    if not m25:
        return

    # Find a Group Input node that exposes the UV socket
    uv_in = next(
        (n for n in ng.nodes if n.type == "GROUP_INPUT" and n.outputs.get("UV") is not None),
        None,
    )
    if not uv_in:
        return

    scene_time = next(
        (n for n in ng.nodes if n.type == "GROUP" and n.node_tree and n.node_tree.name == "Scene Time"),
        None,
    )

    def _make_block_layer(grid_x: float, grid_y: float, noise_scale: float, low: float, high: float, time_speed: float, y_scroll: float):
        vec_src = uv_in.outputs["UV"]
        if scene_time and y_scroll != 0.0:
            mul_s = ng.nodes.new("ShaderNodeMath")
            mul_s.operation = "MULTIPLY"
            mul_s.inputs[1].default_value = y_scroll
            ng.links.new(scene_time.outputs[0], mul_s.inputs[0])

            comb = ng.nodes.new("ShaderNodeCombineXYZ")
            ng.links.new(mul_s.outputs["Value"], comb.inputs["Y"])

            vadd = ng.nodes.new("ShaderNodeVectorMath")
            vadd.operation = "ADD"
            ng.links.new(vec_src, vadd.inputs[0])
            ng.links.new(comb.outputs["Vector"], vadd.inputs[1])
            vec_src = vadd.outputs["Vector"]

        snap = ng.nodes.new("ShaderNodeVectorMath")
        snap.operation = "SNAP"
        snap.inputs[1].default_value = (1.0 / grid_x, 1.0 / grid_y, 1.0)
        ng.links.new(vec_src, snap.inputs[0])

        noise = ng.nodes.new("ShaderNodeTexNoise")
        noise.noise_dimensions = "4D"
        noise.inputs["Scale"].default_value = noise_scale
        noise.inputs["Detail"].default_value = 0.0
        noise.inputs["Roughness"].default_value = 0.0
        ng.links.new(snap.outputs["Vector"], noise.inputs["Vector"])

        if scene_time and time_speed != 0.0:
            mul_t = ng.nodes.new("ShaderNodeMath")
            mul_t.operation = "MULTIPLY"
            mul_t.inputs[1].default_value = time_speed
            ng.links.new(scene_time.outputs[0], mul_t.inputs[0])
            ng.links.new(mul_t.outputs["Value"], noise.inputs["W"])

        ramp = ng.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = low
        ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
        ramp.color_ramp.elements[1].position = high
        ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
        ng.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        return ramp.outputs["Color"]

    b1 = _make_block_layer(16.0, 14.0, 16.0, 0.56, 0.60, 0.05, -0.04)
    b2 = _make_block_layer(28.0, 24.0, 24.0, 0.65, 0.68, 0.08, -0.06)

    mix_b1 = ng.nodes.new("ShaderNodeMix")
    mix_b1.data_type = "RGBA"
    mix_b1.blend_type = "MULTIPLY"
    mix_b1.inputs[0].default_value = 1.0
    mix_b1.inputs[7].default_value = (0.65, 0.65, 0.65, 1.0)
    ng.links.new(b1, mix_b1.inputs[6])

    mix_b2 = ng.nodes.new("ShaderNodeMix")
    mix_b2.data_type = "RGBA"
    mix_b2.blend_type = "MULTIPLY"
    mix_b2.inputs[0].default_value = 1.0
    mix_b2.inputs[7].default_value = (1.35, 1.35, 1.35, 1.0)
    ng.links.new(b2, mix_b2.inputs[6])

    add_blocks = ng.nodes.new("ShaderNodeMix")
    add_blocks.data_type = "RGBA"
    add_blocks.blend_type = "ADD"
    add_blocks.inputs[0].default_value = 1.0
    ng.links.new(mix_b1.outputs[2], add_blocks.inputs[6])
    ng.links.new(mix_b2.outputs[2], add_blocks.inputs[7])

    ng.links.new(add_blocks.outputs[2], m25.inputs[6])
    ng[_ASMODAY_PATCH_TAG] = True


def _patch_vfx_group(ng_vfx) -> None:
    if not ng_vfx or ng_vfx.get(_ASMODAY_PATCH_TAG):
        return

    m2_vfx = ng_vfx.nodes.get("Mix.002")
    reroute_alpha = ng_vfx.nodes.get("Reroute.002")
    ms_vfx = ng_vfx.nodes.get("Mix Shader")
    star_cloak_grp = ng_vfx.nodes.get("Genshin Star Cloak")
    math_asmoday = ng_vfx.nodes.get("Math")
    ms1 = ng_vfx.nodes.get("Mix Shader.001")

    if not all((m2_vfx, reroute_alpha, ms_vfx, star_cloak_grp, math_asmoday, ms1)):
        return

    # Invert Diffuse Alpha so Alpha == 1 (upper arm) routes to Star Cloak instead of GI Body
    inv_alpha = ng_vfx.nodes.new("ShaderNodeMath")
    inv_alpha.operation = "SUBTRACT"
    inv_alpha.use_clamp = True
    inv_alpha.inputs[0].default_value = 1.0
    ng_vfx.links.new(reroute_alpha.outputs["Output"], inv_alpha.inputs[1])
    ng_vfx.links.new(inv_alpha.outputs["Value"], m2_vfx.inputs[3])

    # Blend emissive Star Cloak for Star Cloak == 4.0 (Asmoday) only
    emit = ng_vfx.nodes.new("ShaderNodeEmission")
    emit.inputs["Strength"].default_value = 1.15
    ng_vfx.links.new(star_cloak_grp.outputs["Star Cloak"], emit.inputs["Color"])

    mul_emit = ng_vfx.nodes.new("ShaderNodeMath")
    mul_emit.operation = "MULTIPLY"
    mul_emit.inputs[1].default_value = 0.85
    ng_vfx.links.new(math_asmoday.outputs["Value"], mul_emit.inputs[0])

    ms_asmoday = ng_vfx.nodes.new("ShaderNodeMixShader")
    ng_vfx.links.new(mul_emit.outputs["Value"], ms_asmoday.inputs["Fac"])
    ng_vfx.links.new(ms_vfx.outputs["Shader"], ms_asmoday.inputs[1])
    ng_vfx.links.new(emit.outputs["Emission"], ms_asmoday.inputs[2])
    ng_vfx.links.new(ms_asmoday.outputs["Shader"], ms1.inputs[1])

    ng_vfx[_ASMODAY_PATCH_TAG] = True


def apply_asmoday_hand_effect(ctx: CharacterSetupContext) -> None:
    """Applies Asmoday's StarCloak arm effect setup idempotently."""
    targets = _find_asmoday_starcloak_materials(ctx)
    if not targets:
        return

    _patch_star_cloak_group(bpy.data.node_groups.get("Genshin Star Cloak"))
    _patch_vfx_group(bpy.data.node_groups.get("HoYoverse - VFX"))

    for mat, vfx_node in targets:
        nt = mat.node_tree
        uv1_node = nt.nodes.get("UV1")
        if uv1_node is None:
            uv1_node = nt.nodes.new("ShaderNodeUVMap")
            uv1_node.name = "UV1"
        uv1_node.uv_map = "UV1"

        uv_inp = vfx_node.inputs.get("UV")
        if uv_inp is not None:
            nt.links.new(uv1_node.outputs["UV"], uv_inp)

        overrides = {
            "Flow Color": (1.0, 0.16, 0.12, 1.0),
            "Flow Scaler": 2.5,
            "Flow Mask Scale": 1.5,
            "Flow Mask Power": 2.0,
            "Gradient Color 1": (0.055, 0.012, 0.010, 1.0),
            "Gradient Color 2": (0.55, 0.015, 0.012, 1.0),
            "Gradient Scaler": 1.05,
            "Gradient Power": 2.2,
        }
        for sock_name, val in overrides.items():
            sock = vfx_node.inputs.get(sock_name)
            if sock is not None:
                sock.default_value = val


ASMODAY_PROFILE = register_profile(
    CharacterSetupProfile(
        id=ASMODAY_PROFILE_ID,
        display_name="Asmoday",
        aliases=("asmoday", "asmodey", "asmoda"),
        game_types=(GameType.GENSHIN_IMPACT.name,),
        on_after_materials=apply_asmoday_hand_effect,
        on_finish_setup=apply_asmoday_hand_effect,
    )
)
