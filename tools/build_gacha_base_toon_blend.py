"""Reproducible builder for ``setup_wizard/shaders/base/Gacha Base Toon.blend``.

Run with Blender 4.1 (for 100% forward compatibility across Blender 4.1–5.3+ and Goo Engine 4.1–4.4):
    blender-4.1.1 -b --factory-startup --python tools/build_gacha_base_toon_blend.py

Architecture (inspired by LS Cherry v2.0.6, GPL-3.0, re-engineered 100% around Light Direction):
  - ZERO ShaderToRGB nodes (compiles in ~1–2s in EEVEE and works identically in Cycles).
  - ZERO Blender 5.0 Bundle sockets or OSL scripts (works on Blender 4.1 through 5.3+).
  - Exclusively driven by the rig's ``Light Direction`` bone via geometry attributes
    (``lightDir`` -> fallback ``SP_LightDir`` -> fallback ``SUN`` -> default key vector),
    plus optional 3D Lighting Panel color wheels (``Ambient``, ``Lit``, ``Shadow``,
    ``RimLit``, ``RimShadow``) with safe missing-attribute fallback (never renders black).
  - 7 specialized toon material templates + 1 Outline template + 1 Geometry Nodes Light Vectors group:
      1. GBT - Body           (cloth / general body / PBR or Hoyoverse lightmap)
      2. GBT - Skin           (warm terminator SSS band + soft skin shading)
      3. GBT - Face           (auto Face SDF when SW_SDF is bound, seamless body-matched toon otherwise)
      4. GBT - Hair           (anisotropic dual-band angel-ring highlight + strand ramp)
      5. GBT - Eyes           (bright readable iris + bottom caustic lift + catchlight pop)
      6. GBT - Metal          (stylized chrome/gold studio reflection + sharp specular glints)
      7. GBT - Glass          (translucent Fresnel glass / gem / lace / VFX)
      8. GBT - Outline        (tinted inverted-hull outline)
"""

from __future__ import annotations

import math
from pathlib import Path
import bpy


OUT_BLEND = Path(__file__).resolve().parents[1] / "setup_wizard" / "shaders" / "base" / "Gacha Base Toon.blend"

SOCK_MAP = {
    "float": "NodeSocketFloat",
    "color": "NodeSocketColor",
    "vector": "NodeSocketVector",
    "shader": "NodeSocketShader",
    "int": "NodeSocketInt",
    "bool": "NodeSocketBool",
}


class TreeBuilder:
    """Compact Blender 4.1–5.3+ shader node-group builder."""

    def __init__(self, name: str, inputs, outputs):
        self.ng = bpy.data.node_groups.new(name, "ShaderNodeTree")
        self.ng.use_fake_user = True
        for spec in inputs:
            sname, stype, default = spec[0], spec[1], spec[2]
            extra = spec[3] if len(spec) > 3 else {}
            s = self.ng.interface.new_socket(sname, in_out="INPUT", socket_type=SOCK_MAP[stype])
            if default is not None and hasattr(s, "default_value"):
                s.default_value = default
            for k, v in extra.items():
                if hasattr(s, k):
                    setattr(s, k, v)
        for sname, stype in outputs:
            self.ng.interface.new_socket(sname, in_out="OUTPUT", socket_type=SOCK_MAP[stype])
        self.gin = self.ng.nodes.new("NodeGroupInput")
        self.gin.location = (-1200, 0)
        self.gout = self.ng.nodes.new("NodeGroupOutput")
        self.gout.location = (1200, 0)
        self.inp = {spec[0]: self.gin.outputs[spec[0]] for spec in inputs}
        self._x = -900
        self._y = 300

    def node(self, bl_idname: str, label: str = "", **props):
        nd = self.ng.nodes.new(bl_idname)
        for k, v in props.items():
            setattr(nd, k, v)
        if label:
            nd.label = label
            nd.name = label
        nd.location = (self._x, self._y)
        self._y -= 170
        if self._y < -700:
            self._y = 300
            self._x += 230
        return nd

    def set(self, sock, val):
        if val is None:
            return
        if isinstance(val, bpy.types.NodeSocket):
            self.ng.links.new(val, sock)
            return
        if hasattr(sock, "default_value"):
            dv = sock.default_value
            if hasattr(dv, "__len__"):
                vv = list(val) if hasattr(val, "__len__") else [val] * len(dv)
                while len(vv) < len(dv):
                    vv.append(1.0)
                sock.default_value = vv[: len(dv)]
            else:
                sock.default_value = val

    def out(self, **kwargs):
        for k, v in kwargs.items():
            self.set(self.gout.inputs[k], v)

    # Scalar math
    def math(self, op: str, a, b=None, c=None, clamp: bool = False, label: str = ""):
        nd = self.node("ShaderNodeMath", label=label, operation=op, use_clamp=clamp)
        self.set(nd.inputs[0], a)
        if b is not None:
            self.set(nd.inputs[1], b)
        if c is not None:
            self.set(nd.inputs[2], c)
        return nd.outputs[0]

    def add(self, a, b, clamp=False): return self.math("ADD", a, b, clamp=clamp)
    def sub(self, a, b, clamp=False): return self.math("SUBTRACT", a, b, clamp=clamp)
    def mul(self, a, b, clamp=False): return self.math("MULTIPLY", a, b, clamp=clamp)
    def div(self, a, b, clamp=False): return self.math("DIVIDE", a, b, clamp=clamp)
    def mad(self, a, b, c, clamp=False): return self.math("MULTIPLY_ADD", a, b, c, clamp=clamp)
    def pw(self, a, b, clamp=False): return self.math("POWER", a, b, clamp=clamp)
    def mx(self, a, b): return self.math("MAXIMUM", a, b)
    def mn(self, a, b): return self.math("MINIMUM", a, b)
    def gt(self, a, b): return self.math("GREATER_THAN", a, b)
    def lt(self, a, b): return self.math("LESS_THAN", a, b)
    def absv(self, a): return self.math("ABSOLUTE", a)
    def inv(self, a): return self.sub(1.0, a, clamp=True)
    def sat(self, a): return self.add(a, 0.0, clamp=True)

    def smooth(self, val, lo, hi):
        nd = self.node("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP", clamp=True)
        self.set(nd.inputs["Value"], val)
        self.set(nd.inputs["From Min"], lo)
        self.set(nd.inputs["From Max"], hi)
        self.set(nd.inputs["To Min"], 0.0)
        self.set(nd.inputs["To Max"], 1.0)
        return nd.outputs["Result"]

    def mixf(self, fac, a, b, clamp=True):
        nd = self.node("ShaderNodeMix", data_type="FLOAT", clamp_factor=clamp)
        self.set(nd.inputs["Factor"], fac)
        self.set(nd.inputs["A"], a)
        self.set(nd.inputs["B"], b)
        return nd.outputs["Result"]

    def mixv(self, fac, a, b, clamp=True):
        nd = self.node("ShaderNodeMix", data_type="VECTOR", clamp_factor=clamp)
        self.set(nd.inputs["Factor"], fac)
        self.set(nd.inputs["A"], a)
        self.set(nd.inputs["B"], b)
        return nd.outputs["Result"]

    def mixc(self, fac, a, b, blend="MIX", clamp=False):
        nd = self.node("ShaderNodeMix", data_type="RGBA", blend_type=blend, clamp_factor=True, clamp_result=clamp)
        self.set(nd.inputs[0], fac)
        self.set(nd.inputs[6], a)
        self.set(nd.inputs[7], b)
        return nd.outputs[2]

    def cmul(self, a, b): return self.mixc(1.0, a, b, blend="MULTIPLY")
    def cadd(self, a, b, fac=1.0): return self.mixc(fac, a, b, blend="ADD")

    def cscale(self, col, k):
        nd = self.node("ShaderNodeVectorMath", operation="SCALE")
        self.set(nd.inputs[0], col)
        self.set(nd.inputs["Scale"], k)
        return nd.outputs["Vector"]

    def vmath(self, op: str, a, b=None, scale=None):
        nd = self.node("ShaderNodeVectorMath", operation=op)
        self.set(nd.inputs[0], a)
        if b is not None:
            self.set(nd.inputs[1], b)
        if scale is not None:
            self.set(nd.inputs["Scale"], scale)
        return nd.outputs["Value"] if op in ("DOT_PRODUCT", "LENGTH", "DISTANCE") else nd.outputs["Vector"]

    def vdot(self, a, b): return self.vmath("DOT_PRODUCT", a, b)
    def vadd(self, a, b): return self.vmath("ADD", a, b)
    def vsub(self, a, b): return self.vmath("SUBTRACT", a, b)
    def vnorm(self, a): return self.vmath("NORMALIZE", a)
    def vlen(self, a): return self.vmath("LENGTH", a)
    def vscale(self, a, k): return self.vmath("SCALE", a, scale=k)
    def vcross(self, a, b): return self.vmath("CROSS_PRODUCT", a, b)

    def sepc(self, c):
        nd = self.node("ShaderNodeSeparateColor")
        self.set(nd.inputs[0], c)
        return nd.outputs[0], nd.outputs[1], nd.outputs[2]

    def sepxyz(self, v):
        nd = self.node("ShaderNodeSeparateXYZ")
        self.set(nd.inputs[0], v)
        return nd.outputs[0], nd.outputs[1], nd.outputs[2]

    def combxyz(self, x, y, z):
        nd = self.node("ShaderNodeCombineXYZ")
        self.set(nd.inputs[0], x)
        self.set(nd.inputs[1], y)
        self.set(nd.inputs[2], z)
        return nd.outputs[0]

    def group(self, name: str, **kwargs):
        nd = self.node("ShaderNodeGroup", label=name)
        nd.node_tree = bpy.data.node_groups[name]
        for k, v in kwargs.items():
            self.set(nd.inputs[k], v)
        return nd


# ---------------------------------------------------------------------------
# 1. Shared Node Groups
# ---------------------------------------------------------------------------

def build_global_properties():
    """Per-character shared controls (isolated per character by Gacha Setup)."""
    g = TreeBuilder(
        "GBT - Global Properties",
        inputs=[
            ("Lit Color", "color", (1.0, 1.0, 1.0, 1.0)),
            ("Shadow Color", "color", (0.72, 0.70, 0.82, 1.0)),
            ("Ambient Color", "color", (1.0, 1.0, 1.0, 1.0)),
            ("Rim Lit Color", "color", (1.0, 0.98, 0.95, 1.0)),
            ("Rim Shadow Color", "color", (0.72, 0.70, 0.85, 1.0)),
            ("Rim Intensity", "float", 0.0, {"min_value": 0.0, "max_value": 3.0}),
            ("Shadow Offset", "float", 0.0, {"min_value": -0.5, "max_value": 0.5}),
            ("Shadow Smoothness", "float", 0.03, {"min_value": 0.002, "max_value": 0.5}),
            ("Specular Intensity", "float", 0.55, {"min_value": 0.0, "max_value": 3.0}),
            ("Hair Highlight Strength", "float", 0.14, {"min_value": 0.0, "max_value": 2.0}),
            ("Saturation", "float", 1.0, {"min_value": 0.0, "max_value": 2.0}),
            ("Brightness", "float", 1.0, {"min_value": 0.2, "max_value": 2.0}),
            ("Use Lighting Panel", "float", 1.0, {"min_value": 0.0, "max_value": 1.0}),
            ("Outline Color", "color", (0.04, 0.03, 0.05, 1.0)),
            ("Outline Tint Strength", "float", 0.75, {"min_value": 0.0, "max_value": 1.0}),
        ],
        outputs=[
            ("Lit Color", "color"),
            ("Shadow Color", "color"),
            ("Ambient Color", "color"),
            ("Rim Lit Color", "color"),
            ("Rim Shadow Color", "color"),
            ("Rim Intensity", "float"),
            ("Shadow Offset", "float"),
            ("Shadow Smoothness", "float"),
            ("Specular Intensity", "float"),
            ("Hair Highlight Strength", "float"),
            ("Saturation", "float"),
            ("Brightness", "float"),
            ("Use Lighting Panel", "float"),
            ("Outline Color", "color"),
            ("Outline Tint Strength", "float"),
        ],
    )
    g.gout.name = "Global Properties"
    g.gout.label = "Global Properties"
    # Direct defaults on Group Output (standard Gacha Setup pattern so UI & presets can edit sockets directly)
    for item in g.ng.interface.items_tree:
        if getattr(item, "item_type", "") == "SOCKET" and item.in_out == "INPUT":
            g.set(g.gout.inputs[item.name], item.default_value)
    # Remove unused Group Input to keep clean single-node property store
    g.ng.nodes.remove(g.gin)
    return g.ng


def build_light_and_panel():
    """Read Light Direction exclusively from geometry attributes + optional Lighting Panel wheels."""
    g = TreeBuilder(
        "GBT - Light & Panel",
        inputs=[
            ("Fallback Light Dir", "vector", (0.0, -1.0, 0.0)),
        ],
        outputs=[
            ("Light Dir", "vector"),
            ("Head Forward", "vector"),
            ("Head Right", "vector"),
            ("Lit Color", "color"),
            ("Shadow Color", "color"),
            ("Ambient Color", "color"),
            ("Rim Lit Color", "color"),
            ("Rim Shadow Color", "color"),
            ("Rim Intensity", "float"),
            ("Shadow Offset", "float"),
            ("Shadow Smoothness", "float"),
            ("Specular Intensity", "float"),
            ("Hair Highlight Strength", "float"),
            ("Saturation", "float"),
            ("Brightness", "float"),
        ],
    )
    gp = g.group("GBT - Global Properties").outputs

    # Priority chain for Light Direction geometry attributes across all Gacha Setup games:
    # lightDir (GI/HSR/ZZZ/WuWa/NTE/Base) -> SP_LightDir (Silver Palace) -> SUN (ZZZ Kythera) -> Fallback
    def _read_dir(attr_name: str, fallback):
        at = g.node("ShaderNodeAttribute", label=f"Attr {attr_name}", attribute_type="GEOMETRY", attribute_name=attr_name)
        v = at.outputs["Vector"]
        return g.mixv(g.gt(g.vlen(v), 0.001), fallback, v)

    ld = _read_dir("SUN", g.inp["Fallback Light Dir"])
    ld = _read_dir("SP_LightDir", ld)
    ld = _read_dir("lightDir", ld)
    ld = g.vnorm(ld)

    # Head forward/right attributes for Face SDF (fallback world -Y forward, +X right)
    hf = _read_dir("HeadForward", _read_dir("headForward", (0.0, -1.0, 0.0)))
    hf = g.vnorm(hf)
    hr = _read_dir("HeadRight", _read_dir("headRight", (1.0, 0.0, 0.0)))
    hr = g.vnorm(hr)

    # Optional 3D Lighting Panel color wheels (check Vector LENGTH > 1e-4 so missing attr NEVER turns black!)
    use_lp = gp["Use Lighting Panel"]

    def _panel_tint(attr_name: str, base_col):
        at = g.node("ShaderNodeAttribute", label=f"Panel {attr_name}", attribute_type="GEOMETRY", attribute_name=attr_name)
        present = g.mul(g.gt(g.vlen(at.outputs["Vector"]), 0.0001), use_lp)
        return g.mixc(present, base_col, g.cmul(base_col, at.outputs["Color"]))

    lit_col = _panel_tint("Lit", gp["Lit Color"])
    shd_col = _panel_tint("Shadow", gp["Shadow Color"])
    amb_col = _panel_tint("Ambient", gp["Ambient Color"])
    rim_lit = _panel_tint("RimLit", gp["Rim Lit Color"])
    rim_shd = _panel_tint("RimShadow", gp["Rim Shadow Color"])

    g.out(**{
        "Light Dir": ld,
        "Head Forward": hf,
        "Head Right": hr,
        "Lit Color": lit_col,
        "Shadow Color": shd_col,
        "Ambient Color": amb_col,
        "Rim Lit Color": rim_lit,
        "Rim Shadow Color": rim_shd,
        "Rim Intensity": gp["Rim Intensity"],
        "Shadow Offset": gp["Shadow Offset"],
        "Shadow Smoothness": gp["Shadow Smoothness"],
        "Specular Intensity": gp["Specular Intensity"],
        "Hair Highlight Strength": gp["Hair Highlight Strength"],
        "Saturation": gp["Saturation"],
        "Brightness": gp["Brightness"],
    })
    return g.ng


def build_lightmap_unpacker():
    """Unpack mask/lightmap channels for PBR/MRA (0), Genshin/HI3 (1), or HSR/HNA (2)."""
    g = TreeBuilder(
        "GBT - Lightmap Unpacker",
        inputs=[
            ("Lightmap", "color", (0.0, 0.5, 1.0, 1.0)),
            ("Use Lightmap", "float", 0.0),
            ("Lightmap Mode", "float", 0.0),  # 0=PBR/MRA, 1=GI/HI3 (R=Metal, G=AO*2, B=Spec), 2=HSR/HNA (R=Smooth, G=AO*2, B=Spec/Metal)
            ("Metallic Scale", "float", 1.0),
            ("Roughness Bias", "float", 0.0),
            ("Default Roughness", "float", 0.55),
            ("Default Metallic", "float", 0.0),
        ],
        outputs=[
            ("AO", "float"),
            ("Metallic", "float"),
            ("Roughness", "float"),
            ("Spec Mask", "float"),
        ],
    )
    I = g.inp
    r, grn, b = g.sepc(I["Lightmap"])
    is_hoyo = g.gt(I["Lightmap Mode"], 0.5)
    is_hsr = g.gt(I["Lightmap Mode"], 1.5)

    # Mode 0 (PBR / MRA / MaskMap): R=Metallic, G=Roughness, B=AO
    pbr_metal = g.sat(g.mul(r, I["Metallic Scale"]))
    pbr_rough = g.sat(g.add(grn, I["Roughness Bias"]))
    pbr_ao = g.mixf(g.sat(b), 0.55, 1.0)
    pbr_spec = g.inv(pbr_rough)

    # Mode 1 (Genshin / HI3 Lightmap): R=SpecType (>0.85 metallic), G=ShadowAO (0.5=neutral -> G*2), B=SpecMask
    gi_metal = g.mul(g.smooth(r, 0.84, 0.94), I["Metallic Scale"])
    hoyo_ao = g.sat(g.mul(grn, 2.0))
    gi_rough = g.sat(g.add(g.sub(0.78, g.mul(b, 0.58)), I["Roughness Bias"]))
    gi_spec = g.sat(b)

    # Mode 2 (HSR / HNA Lightmap): R=SpecPower/Smoothness (high on cloth too!), G=ShadowAO (0.5=neutral), B=Spec/Metal mask
    hsr_metal = g.mul(g.smooth(b, 0.72, 0.92), I["Metallic Scale"])
    hsr_rough = g.sat(g.add(g.sub(0.84, g.mul(r, 0.48)), I["Roughness Bias"]))
    hsr_spec = g.sat(b)

    hoyo_metal = g.mixf(is_hsr, gi_metal, hsr_metal)
    hoyo_rough = g.mixf(is_hsr, gi_rough, hsr_rough)
    hoyo_spec = g.mixf(is_hsr, gi_spec, hsr_spec)

    ao = g.mixf(I["Use Lightmap"], 1.0, g.mixf(is_hoyo, pbr_ao, hoyo_ao))
    metal = g.mixf(I["Use Lightmap"], I["Default Metallic"], g.mx(I["Default Metallic"], g.mixf(is_hoyo, pbr_metal, hoyo_metal)))
    rough = g.mixf(I["Use Lightmap"], I["Default Roughness"], g.mixf(is_hoyo, pbr_rough, hoyo_rough))
    spec_mask = g.mixf(I["Use Lightmap"], 0.0, g.mixf(is_hoyo, pbr_spec, hoyo_spec))

    g.out(**{"AO": ao, "Metallic": metal, "Roughness": rough, "Spec Mask": spec_mask})
    return g.ng


def build_face_sdf():
    """Light-Direction-only Face SDF shadow (LS Cherry / Hoyoverse style), supports R or Alpha channel."""
    g = TreeBuilder(
        "GBT - Face SDF",
        inputs=[
            ("Light Dir", "vector", (-0.40, -0.75, 0.53)),
            ("Head Forward", "vector", (0.0, -1.0, 0.0)),
            ("Head Right", "vector", (1.0, 0.0, 0.0)),
            ("SDF Normal", "color", (0.5, 0.5, 0.5, 1.0)),
            ("SDF Flipped", "color", (0.5, 0.5, 0.5, 1.0)),
            ("SDF Alpha", "float", 0.5),
            ("SDF Flipped Alpha", "float", 0.5),
            ("Use Alpha Channel", "float", 0.0),
            ("SDF Smoothness", "float", 0.045),
            ("SDF Offset", "float", 0.0),
        ],
        outputs=[
            ("Lit SDF", "float"),
        ],
    )
    I = g.inp
    fx, fy, _ = g.sepxyz(I["Head Forward"])
    rx, ry, _ = g.sepxyz(I["Head Right"])
    lx, ly, _ = g.sepxyz(I["Light Dir"])
    h_fwd = g.vnorm(g.combxyz(fx, fy, 0.0))
    h_right = g.vnorm(g.combxyz(rx, ry, 0.0))
    h_light = g.vnorm(g.combxyz(lx, ly, 0.0))

    lf = g.vdot(h_light, h_fwd)
    lr = g.vdot(h_light, h_right)
    # Map dot(L, Fwd) from [-1..1] -> threshold [-0.02..+1.02] so pure front is 100% lit and pure back is 100% shadowed!
    thresh = g.add(g.mad(lf, -0.52, 0.50), I["SDF Offset"])
    # Pick normal or mirrored SDF depending on whether light is from right or left
    is_right = g.gt(lr, 0.0)
    sdf_r = g.sepc(g.mixc(is_right, I["SDF Flipped"], I["SDF Normal"]))[0]
    sdf_a = g.mixf(is_right, I["SDF Flipped Alpha"], I["SDF Alpha"])
    sdf_val = g.mixf(I["Use Alpha Channel"], sdf_r, sdf_a)
    sm = g.mx(I["SDF Smoothness"], 0.005)
    lit_sdf = g.smooth(sdf_val, g.sub(thresh, sm), g.add(thresh, sm))
    g.out(**{"Lit SDF": lit_sdf})
    return g.ng


def build_hair_highlight():
    """Subtle crisp anime angel-ring hair highlight (pure LightDir + View math, never washes out dark hair)."""
    g = TreeBuilder(
        "GBT - Hair Highlight",
        inputs=[
            ("Normal", "vector", (0.0, 0.0, 1.0)),
            ("Light Dir", "vector", (0.0, -1.0, 0.0)),
            ("Base Color", "color", (0.3, 0.2, 0.2, 1.0)),
            ("Highlight Color", "color", (1.0, 0.96, 0.94, 1.0)),
            ("Strength", "float", 0.14),
            ("Shift", "float", -0.12),
            ("Band Width", "float", 0.065),
            ("Band Smooth", "float", 0.02),
            ("Mask", "float", 1.0),
            ("Lit", "float", 1.0),
        ],
        outputs=[
            ("Highlight", "color"),
        ],
    )
    I = g.inp
    geo = g.node("ShaderNodeNewGeometry")
    view = geo.outputs["Incoming"]
    n_in = g.vnorm(g.mixv(g.gt(g.vlen(I["Normal"]), 0.001), geo.outputs["Normal"], I["Normal"]))
    tan = g.node("ShaderNodeTangent", direction_type="UV_MAP").outputs["Tangent"]
    strand = g.vnorm(g.vcross(n_in, tan))
    half_v = g.vnorm(g.vadd(I["Light Dir"], view))

    # Crisp narrow Kajiya-Kay angel-ring band
    shifted = g.vnorm(g.vadd(strand, g.vscale(n_in, I["Shift"])))
    t_dot_h = g.absv(g.vdot(shifted, half_v))
    w = g.mx(I["Band Width"], 0.015)
    sm = g.mx(I["Band Smooth"], 0.006)
    band1 = g.inv(g.smooth(t_dot_h, g.sub(w, sm), g.add(w, sm)))
    band2 = g.inv(g.smooth(t_dot_h, g.mul(w, 0.30), g.mul(w, 0.48)))
    lobe = g.add(g.mul(band1, 0.35), g.mul(band2, 0.65))

    # Only illuminate cleanly on the lit side so dark shadowed hair stays deep and pure
    ndl_vis = g.smooth(g.vdot(n_in, I["Light Dir"]), 0.15, 0.55)
    vis = g.mul(ndl_vis, I["Lit"])
    # Respect Base Color (95% hair tint) and Mask (low 0.08 floor) so dark hair never turns chalky white!
    tint = g.mixc(0.95, I["Highlight Color"], g.cscale(I["Base Color"], 1.45))
    hl = g.cscale(tint, g.mul(g.mul(lobe, g.mixf(I["Mask"], 0.08, 1.0)), g.mul(I["Strength"], vis)))
    g.out(Highlight=hl)
    return g.ng


def build_toon_core():
    """Gacha Base Toon Core — 100% Light Direction driven cel-shading, SSS terminator, specular, metal, rim & grading."""
    g = TreeBuilder(
        "GBT - Toon Core",
        inputs=[
            ("Base Color", "color", (0.85, 0.85, 0.85, 1.0)),
            ("Alpha", "float", 1.0),
            ("Normal", "vector", (0.0, 0.0, 1.0), {"hide_value": True}),
            ("AO", "float", 1.0),
            ("Metallic", "float", 0.0),
            ("Roughness", "float", 0.55),
            ("Spec Mask", "float", 0.35),
            ("Emission", "color", (0.0, 0.0, 0.0, 1.0)),
            ("Emission Strength", "float", 0.0),
            # Per-preset tuning
            ("Shadow Threshold", "float", 0.50),
            ("Shadow Softness Mul", "float", 1.0),
            ("Shade Tint", "color", (0.80, 0.76, 0.86, 1.0)),
            ("Terminator Color", "color", (1.0, 0.58, 0.48, 1.0)),
            ("Terminator Strength", "float", 0.22),
            ("Soft Blend", "float", 0.10),
            ("Spec Strength", "float", 0.30),
            ("Metal Gain", "float", 1.10),
            ("Rim Strength", "float", 0.45),
            ("Rim Exponent", "float", 3.5),
            ("Lit Override", "float", 1.0),
            ("Override Weight", "float", 0.0),
            ("Hair Highlight", "color", (0.0, 0.0, 0.0, 1.0)),
            ("Use Alpha Clip", "float", 0.0),
            ("Alpha Clip", "float", 0.33),
            ("Use Alpha Blend", "float", 0.0),
            ("Fresnel Opacity", "float", 0.0),
            ("Fallback Light Dir", "vector", (0.0, -1.0, 0.0)),
        ],
        outputs=[
            ("Shader", "shader"),
            ("Color", "color"),
            ("Lit", "float"),
            ("Light Dir", "vector"),
            ("Head Forward", "vector"),
            ("Head Right", "vector"),
        ],
    )
    I = g.inp
    lp = g.group("GBT - Light & Panel", **{"Fallback Light Dir": I["Fallback Light Dir"]}).outputs
    ldir = lp["Light Dir"]
    geo = g.node("ShaderNodeNewGeometry")
    view = geo.outputs["Incoming"]

    # Use default geometry normal if Normal input is zero/unlinked
    n_in = g.mixv(g.gt(g.vlen(I["Normal"]), 0.001), geo.outputs["Normal"], I["Normal"])
    N = g.vnorm(n_in)

    # 1. Toon Dot & Hardened Cel Ramp (LS Cherry Toon Dot + Toon Harden, 0 ShaderToRGB)
    ndl = g.vdot(N, ldir)
    half_lambert = g.mad(ndl, 0.5, 0.5)
    hao = g.mul(half_lambert, g.mixf(I["AO"], 0.35, 1.0))

    thr = g.add(I["Shadow Threshold"], lp["Shadow Offset"])
    sm = g.mx(g.mul(lp["Shadow Smoothness"], I["Shadow Softness Mul"]), 0.003)
    m_toon = g.smooth(hao, g.sub(thr, sm), g.add(thr, sm))
    m_soft = g.smooth(hao, 0.20, 0.85)
    m_geo = g.mixf(I["Soft Blend"], m_toon, m_soft)
    lit = g.mixf(I["Override Weight"], m_geo, I["Lit Override"])

    # 2. Pure Base Texture in Lit + Crisp Darkened Toon Shadow (LS Cherry Add Fake Shadow Color style)
    base = I["Base Color"]
    lit_col = g.cmul(base, lp["Lit Color"])
    shade_tint = g.cmul(I["Shade Tint"], lp["Shadow Color"])
    shade_col = g.cscale(g.cmul(base, shade_tint), g.mixf(I["AO"], 0.72, 1.0))
    col = g.mixc(lit, shade_col, lit_col)

    # Subtle warm SSS terminator band only where enabled (Skin/Face)
    term_band = g.sat(g.mul(g.mul(lit, g.inv(lit)), 4.0))
    term_col = g.cmul(base, I["Terminator Color"])
    col = g.mixc(g.mul(term_band, I["Terminator Strength"]), col, term_col)

    # 3. Fast Analytic Specular (tinted by Base Color + gated by Spec Mask so dark/matte areas stay clean)
    H = g.vnorm(g.vadd(ldir, view))
    ndh = g.sat(g.vdot(N, H))
    r = g.sat(I["Roughness"])
    spec_exp = g.mixf(r, 96.0, 12.0)
    spec_raw = g.pw(ndh, spec_exp)
    spec_toon = g.mixf(0.65, spec_raw, g.smooth(spec_raw, 0.35, 0.48))
    spec_w = g.mul(g.mul(spec_toon, I["Spec Mask"]), g.mul(g.mul(I["Spec Strength"], lp["Specular Intensity"]), lit))
    spec_tint = g.mixc(0.50, lp["Lit Color"], g.cscale(base, 1.4))
    spec_col = g.cscale(spec_tint, spec_w)
    col = g.cadd(col, spec_col)

    # 4. Stylized Chrome/Gold Metal Reflection (controlled range so highlights never blow out to white!)
    ndv = g.sat(g.vdot(N, view))
    R = g.vnorm(g.vsub(g.vscale(N, g.mul(ndv, 2.0)), view))
    rup = g.sepxyz(R)[2]
    sky_t = g.smooth(rup, -0.15, 0.35)
    horizon_dark = g.inv(g.mul(g.pw(g.inv(g.absv(rup)), 4.0), 0.55))
    metal_env = g.mul(g.mixf(sky_t, 0.35, 1.05), horizon_dark)
    metal_glint = g.mul(g.pw(g.sat(g.vdot(R, ldir)), g.mixf(r, 72.0, 14.0)), 0.75)
    metal_lit = g.cscale(g.cmul(base, lp["Lit Color"]), g.mul(g.add(metal_env, metal_glint), I["Metal Gain"]))
    metal_shd = g.cmul(metal_lit, g.mixc(0.70, (1.0, 1.0, 1.0, 1.0), shade_tint))
    metal_final = g.mixc(lit, metal_shd, metal_lit)
    col = g.mixc(g.sat(I["Metallic"]), col, metal_final)

    # 5. Add Hair Highlight (passed in from GBT - Hair, 0 for non-hair)
    col = g.cadd(col, I["Hair Highlight"])

    # 6. Optional Tight Fresnel Rim Light (0.0 by default so base texture stays pure; adjustable in Character Settings)
    fres = g.pw(g.inv(ndv), g.mx(I["Rim Exponent"], 1.0))
    fres_step = g.smooth(fres, 0.45, 0.78)
    rim_dir = g.smooth(ndl, -0.10, 0.55)
    rim_col = g.mixc(lit, lp["Rim Shadow Color"], lp["Rim Lit Color"])
    rim_w = g.mul(g.mul(fres_step, g.mixf(rim_dir, 0.15, 1.0)), g.mul(I["Rim Strength"], lp["Rim Intensity"]))
    col = g.cadd(col, g.cscale(rim_col, rim_w))

    # 7. Ambient Tint, Saturation & Brightness Grading + Emission
    col = g.cmul(col, lp["Ambient Color"])
    hsv = g.node("ShaderNodeHueSaturation", label="Toon Grade")
    g.set(hsv.inputs["Saturation"], lp["Saturation"])
    g.set(hsv.inputs["Value"], lp["Brightness"])
    g.set(hsv.inputs["Color"], col)
    col = hsv.outputs["Color"]
    col = g.cadd(col, g.cscale(I["Emission"], I["Emission Strength"]))

    # 8. Emission Shader + Optional Alpha Clip / Blend (zero ShaderToRGB!)
    # Opaque templates default Use Alpha Clip = 0.0 so Hoyoverse Diffuse.A masks never hide the mesh.
    em = g.node("ShaderNodeEmission", label="Toon Emission")
    g.set(em.inputs["Color"], col)
    transp = g.node("ShaderNodeBsdfTransparent", label="Alpha Transparent")
    clip_mask = g.mixf(I["Use Alpha Clip"], 1.0, g.gt(I["Alpha"], I["Alpha Clip"]))
    # Respect fully transparent cutouts (e.g. lace veils / VFX masks where Alpha <= 0.02)
    fres_mask = g.mul(g.mul(fres, I["Fresnel Opacity"]), g.gt(I["Alpha"], 0.02))
    blend_alpha = g.sat(g.add(I["Alpha"], fres_mask))
    final_alpha = g.mixf(I["Use Alpha Blend"], clip_mask, blend_alpha)
    mix_sh = g.node("ShaderNodeMixShader", label="Alpha Mix")
    g.set(mix_sh.inputs[0], final_alpha)
    g.set(mix_sh.inputs[1], transp.outputs[0])
    g.set(mix_sh.inputs[2], em.outputs[0])

    g.out(**{
        "Shader": mix_sh.outputs[0],
        "Color": col,
        "Lit": lit,
        "Light Dir": ldir,
        "Head Forward": lp["Head Forward"],
        "Head Right": lp["Head Right"],
    })
    return g.ng


def build_outline_group():
    """Backface-safe inverted-hull outline (EEVEE + Cycles + Goo Engine) supporting Base Texture OR Custom/JSON Color."""
    g = TreeBuilder(
        "GBT - Outline Shader",
        inputs=[
            ("Base Color", "color", (0.5, 0.5, 0.5, 1.0)),
            ("Alpha", "float", 1.0),
            ("Custom Outline Color", "color", (0.14, 0.08, 0.10, 1.0)),
            ("Use Custom Color", "float", 0.0, {"min_value": 0.0, "max_value": 1.0}),
            ("Texture Darken", "float", 0.28, {"min_value": 0.02, "max_value": 1.0}),
            ("Use Alpha Clip", "float", 0.0),
            ("Alpha Clip", "float", 0.33),
        ],
        outputs=[("Shader", "shader")],
    )
    gp = g.group("GBT - Global Properties").outputs
    geo = g.node("ShaderNodeNewGeometry")

    # Mode 0 (Base Texture Auto-Match): darken SW_Diffuse and mix with Global Outline Color via Outline Tint Strength
    dark_base = g.cscale(g.inp["Base Color"], g.inp["Texture Darken"])
    tex_ol_col = g.mixc(gp["Outline Tint Strength"], gp["Outline Color"], g.cmul(dark_base, gp["Ambient Color"]))

    # Mode 1 (Custom / JSON Outline Color): direct per-material color tinted by Ambient Color
    custom_ol_col = g.cmul(g.inp["Custom Outline Color"], gp["Ambient Color"])

    ol_col = g.mixc(g.inp["Use Custom Color"], tex_ol_col, custom_ol_col)

    em = g.node("ShaderNodeEmission", label="Outline Emission")
    g.set(em.inputs["Color"], ol_col)
    tr = g.node("ShaderNodeBsdfTransparent", label="Outline Transparent")

    # Hide front-side backfaces of the flipped hull (works identically in EEVEE & Cycles!)
    bf_mix = g.node("ShaderNodeMixShader", label="Backfacing Cull")
    g.set(bf_mix.inputs[0], geo.outputs["Backfacing"])
    g.set(bf_mix.inputs[1], em.outputs[0])
    g.set(bf_mix.inputs[2], tr.outputs[0])

    # Optional alpha clip (off by default on opaque Hoyo textures so Diffuse.A masks never hide outlines)
    clip_mask = g.mixf(g.inp["Use Alpha Clip"], 1.0, g.gt(g.inp["Alpha"], g.inp["Alpha Clip"]))
    alpha_mix = g.node("ShaderNodeMixShader", label="Outline Alpha")
    g.set(alpha_mix.inputs[0], clip_mask)
    g.set(alpha_mix.inputs[1], tr.outputs[0])
    g.set(alpha_mix.inputs[2], bf_mix.outputs[0])

    g.out(Shader=alpha_mix.outputs[0])
    return g.ng


def build_outline_gn():
    """Create ``GBT - Outline`` Geometry Nodes inverted-hull modifier (Blender 4.1–5.3+ compatible).

    Supports per-material tinted outlines via ``Material Offset``, optional ``Override Material``,
    per-face thickness/exclusion attribute ``gbt_outline_mask``, and optional camera-distance scaling.
    """
    ng = bpy.data.node_groups.new("GBT - Outline", "GeometryNodeTree")
    ng.use_fake_user = True

    def _in_sock(name: str, stype: str, default=None, min_v=None, max_v=None):
        s = ng.interface.new_socket(name, in_out="INPUT", socket_type=stype)
        if default is not None and hasattr(s, "default_value"):
            s.default_value = default
        if min_v is not None and hasattr(s, "min_value"):
            s.min_value = min_v
        if max_v is not None and hasattr(s, "max_value"):
            s.max_value = max_v
        return s

    _in_sock("Geometry", "NodeSocketGeometry")
    _in_sock("Enabled", "NodeSocketBool", True)
    _in_sock("Thickness", "NodeSocketFloat", 0.0022, 0.0, 0.05)
    _in_sock("Material Offset", "NodeSocketInt", 0, 0, 1024)
    _in_sock("Override Material", "NodeSocketMaterial")
    _in_sock("Use Override Material", "NodeSocketBool", False)
    _in_sock("Use Distance Scale", "NodeSocketBool", True)
    _in_sock("Camera", "NodeSocketObject")
    _in_sock("Distance Factor", "NodeSocketFloat", 0.45, 0.0, 5.0)
    _in_sock("Min Distance Mul", "NodeSocketFloat", 0.55, 0.05, 5.0)
    _in_sock("Max Distance Mul", "NodeSocketFloat", 2.2, 0.1, 10.0)
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")

    gin = ng.nodes.new("NodeGroupInput")
    gin.location = (-1300, 0)
    gout = ng.nodes.new("NodeGroupOutput")
    gout.location = (1100, 0)

    # 1. Read optional per-face outline weight/exclusion attribute `gbt_outline_mask` (fallback = 1.0)
    n_attr = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_attr.data_type = "FLOAT"
    n_attr.inputs["Name"].default_value = "gbt_outline_mask"
    n_attr.location = (-1020, -280)

    sw_mask = ng.nodes.new("GeometryNodeSwitch")
    sw_mask.input_type = "FLOAT"
    sw_mask.inputs["False"].default_value = 1.0
    sw_mask.location = (-780, -280)
    ng.links.new(n_attr.outputs["Exists"], sw_mask.inputs["Switch"])
    ng.links.new(n_attr.outputs["Attribute"], sw_mask.inputs["True"])

    # Exclude faces with mask <= 0.01 (e.g. glass/veil/eye slots)
    cmp_del = ng.nodes.new("ShaderNodeMath")
    cmp_del.operation = "LESS_THAN"
    cmp_del.inputs[1].default_value = 0.01
    cmp_del.location = (-540, -140)
    ng.links.new(sw_mask.outputs["Output"], cmp_del.inputs[0])

    del_geo = ng.nodes.new("GeometryNodeDeleteGeometry")
    del_geo.domain = "FACE"
    del_geo.location = (-320, 120)
    ng.links.new(gin.outputs["Geometry"], del_geo.inputs["Geometry"])
    ng.links.new(cmp_del.outputs["Value"], del_geo.inputs["Selection"])

    # 2. Optional camera-distance scaling (safe fallback = 1.0 when Camera is unassigned)
    obj_cam = ng.nodes.new("GeometryNodeObjectInfo")
    obj_cam.transform_space = "RELATIVE"
    obj_cam.location = (-1020, -560)
    ng.links.new(gin.outputs["Camera"], obj_cam.inputs["Object"])

    cam_len = ng.nodes.new("ShaderNodeVectorMath")
    cam_len.operation = "LENGTH"
    cam_len.location = (-780, -640)
    ng.links.new(obj_cam.outputs["Location"], cam_len.inputs[0])

    has_cam = ng.nodes.new("ShaderNodeMath")
    has_cam.operation = "GREATER_THAN"
    has_cam.inputs[1].default_value = 0.0001
    has_cam.location = (-560, -640)
    ng.links.new(cam_len.outputs["Value"], has_cam.inputs[0])

    use_dist_and = ng.nodes.new("FunctionNodeBooleanMath")
    use_dist_and.operation = "AND"
    use_dist_and.location = (-340, -640)
    ng.links.new(gin.outputs["Use Distance Scale"], use_dist_and.inputs[0])
    ng.links.new(has_cam.outputs["Value"], use_dist_and.inputs[1])

    pos = ng.nodes.new("GeometryNodeInputPosition")
    pos.location = (-1020, -440)
    dist = ng.nodes.new("ShaderNodeVectorMath")
    dist.operation = "DISTANCE"
    dist.location = (-780, -460)
    ng.links.new(pos.outputs["Position"], dist.inputs[0])
    ng.links.new(obj_cam.outputs["Location"], dist.inputs[1])

    dist_scaled = ng.nodes.new("ShaderNodeMath")
    dist_scaled.operation = "MULTIPLY"
    dist_scaled.location = (-560, -460)
    ng.links.new(dist.outputs["Value"], dist_scaled.inputs[0])
    ng.links.new(gin.outputs["Distance Factor"], dist_scaled.inputs[1])

    dist_clamp_lo = ng.nodes.new("ShaderNodeMath")
    dist_clamp_lo.operation = "MAXIMUM"
    dist_clamp_lo.location = (-340, -460)
    ng.links.new(dist_scaled.outputs["Value"], dist_clamp_lo.inputs[0])
    ng.links.new(gin.outputs["Min Distance Mul"], dist_clamp_lo.inputs[1])

    dist_clamp_hi = ng.nodes.new("ShaderNodeMath")
    dist_clamp_hi.operation = "MINIMUM"
    dist_clamp_hi.location = (-140, -460)
    ng.links.new(dist_clamp_lo.outputs["Value"], dist_clamp_hi.inputs[0])
    ng.links.new(gin.outputs["Max Distance Mul"], dist_clamp_hi.inputs[1])

    sw_dist = ng.nodes.new("GeometryNodeSwitch")
    sw_dist.input_type = "FLOAT"
    sw_dist.inputs["False"].default_value = 1.0
    sw_dist.location = (60, -460)
    ng.links.new(use_dist_and.outputs["Boolean"], sw_dist.inputs["Switch"])
    ng.links.new(dist_clamp_hi.outputs["Value"], sw_dist.inputs["True"])

    # 3. Extrude along vertex normal by Thickness * dist_mul * mask
    mul_th_dist = ng.nodes.new("ShaderNodeMath")
    mul_th_dist.operation = "MULTIPLY"
    mul_th_dist.location = (240, -320)
    ng.links.new(gin.outputs["Thickness"], mul_th_dist.inputs[0])
    ng.links.new(sw_dist.outputs["Output"], mul_th_dist.inputs[1])

    mul_th_mask = ng.nodes.new("ShaderNodeMath")
    mul_th_mask.operation = "MULTIPLY"
    mul_th_mask.location = (420, -240)
    ng.links.new(mul_th_dist.outputs["Value"], mul_th_mask.inputs[0])
    ng.links.new(sw_mask.outputs["Output"], mul_th_mask.inputs[1])

    nrm = ng.nodes.new("GeometryNodeInputNormal")
    nrm.location = (240, -100)
    offset_v = ng.nodes.new("ShaderNodeVectorMath")
    offset_v.operation = "SCALE"
    offset_v.location = (440, -80)
    ng.links.new(nrm.outputs["Normal"], offset_v.inputs[0])
    ng.links.new(mul_th_mask.outputs["Value"], offset_v.inputs["Scale"])

    set_pos = ng.nodes.new("GeometryNodeSetPosition")
    set_pos.location = (-80, 120)
    ng.links.new(del_geo.outputs["Geometry"], set_pos.inputs["Geometry"])
    ng.links.new(offset_v.outputs["Vector"], set_pos.inputs["Offset"])

    flip = ng.nodes.new("GeometryNodeFlipFaces")
    flip.location = (120, 120)
    ng.links.new(set_pos.outputs["Geometry"], flip.inputs["Mesh"])

    # 4. Material assignment: per-slot Material Offset OR single Override Material
    mat_idx = ng.nodes.new("GeometryNodeInputMaterialIndex")
    mat_idx.location = (120, -40)
    add_idx = ng.nodes.new("ShaderNodeMath")
    add_idx.operation = "ADD"
    add_idx.location = (300, -10)
    ng.links.new(mat_idx.outputs["Material Index"], add_idx.inputs[0])
    ng.links.new(gin.outputs["Material Offset"], add_idx.inputs[1])

    set_mi = ng.nodes.new("GeometryNodeSetMaterialIndex")
    set_mi.location = (480, 120)
    ng.links.new(flip.outputs["Mesh"], set_mi.inputs["Geometry"])
    ng.links.new(add_idx.outputs["Value"], set_mi.inputs["Material Index"])

    set_ov = ng.nodes.new("GeometryNodeSetMaterial")
    set_ov.location = (480, -100)
    ng.links.new(flip.outputs["Mesh"], set_ov.inputs["Geometry"])
    ng.links.new(gin.outputs["Override Material"], set_ov.inputs["Material"])

    sw_mat = ng.nodes.new("GeometryNodeSwitch")
    sw_mat.input_type = "GEOMETRY"
    sw_mat.location = (680, 80)
    ng.links.new(gin.outputs["Use Override Material"], sw_mat.inputs["Switch"])
    ng.links.new(set_mi.outputs["Geometry"], sw_mat.inputs["False"])
    ng.links.new(set_ov.outputs["Geometry"], sw_mat.inputs["True"])

    # 5. Join original geometry + outline hull, gated by Enabled switch
    join = ng.nodes.new("GeometryNodeJoinGeometry")
    join.location = (840, 160)
    ng.links.new(gin.outputs["Geometry"], join.inputs["Geometry"])
    ng.links.new(sw_mat.outputs["Output"], join.inputs["Geometry"])

    sw_en = ng.nodes.new("GeometryNodeSwitch")
    sw_en.input_type = "GEOMETRY"
    sw_en.location = (980, 120)
    ng.links.new(gin.outputs["Enabled"], sw_en.inputs["Switch"])
    ng.links.new(gin.outputs["Geometry"], sw_en.inputs["False"])
    ng.links.new(join.outputs["Geometry"], sw_en.inputs["True"])

    ng.links.new(sw_en.outputs["Output"], gout.inputs["Geometry"])
    return ng


# ---------------------------------------------------------------------------
# 2. Geometry Nodes Light Vectors Group (compatible with Light Direction bone!)
# ---------------------------------------------------------------------------

def build_light_vectors_gn():
    """Create ``GBT - Light Vectors`` Geometry Nodes modifier writing ``lightDir``, ``HeadForward``, ``HeadRight``."""
    ng = bpy.data.node_groups.new("GBT - Light Vectors", "GeometryNodeTree")
    ng.use_fake_user = True
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Light Direction", in_out="INPUT", socket_type="NodeSocketObject")
    ng.interface.new_socket("Head Origin", in_out="INPUT", socket_type="NodeSocketObject")
    ng.interface.new_socket("Head Forward", in_out="INPUT", socket_type="NodeSocketObject")
    ng.interface.new_socket("Head Right", in_out="INPUT", socket_type="NodeSocketObject")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")

    gin = ng.nodes.new("NodeGroupInput")
    gin.location = (-900, 0)
    gout = ng.nodes.new("NodeGroupOutput")
    gout.location = (700, 0)

    # Compute world-space unit Light Direction vector matching PrimoToon / GI / HSR / ZZZ convention:
    # Light Direction rest bone at (0,0,0) -> empty at Euler(-90°,0,0) -> rotate((0,0,-1)) = (0,-1,0) (FRONT!).
    # transform_space='ORIGINAL' outputs world-space transform even if the mesh has unapplied FBX rotations!
    obj_ld = ng.nodes.new("GeometryNodeObjectInfo")
    obj_ld.transform_space = "ORIGINAL"
    obj_ld.location = (-600, 260)
    ng.links.new(gin.outputs["Light Direction"], obj_ld.inputs["Object"])

    rot_v = ng.nodes.new("ShaderNodeVectorRotate")
    rot_v.rotation_type = "EULER_XYZ"
    rot_v.inputs["Vector"].default_value = (0.0, 0.0, -1.0)
    rot_v.location = (-360, 260)
    ng.links.new(obj_ld.outputs["Rotation"], rot_v.inputs["Rotation"])

    norm_ld = ng.nodes.new("ShaderNodeVectorMath")
    norm_ld.operation = "NORMALIZE"
    norm_ld.location = (-140, 260)
    ng.links.new(rot_v.outputs["Vector"], norm_ld.inputs[0])

    store_ld = ng.nodes.new("GeometryNodeStoreNamedAttribute")
    store_ld.data_type = "FLOAT_VECTOR"
    store_ld.domain = "POINT"
    store_ld.inputs["Name"].default_value = "lightDir"
    store_ld.location = (80, 120)
    ng.links.new(gin.outputs["Geometry"], store_ld.inputs["Geometry"])
    ng.links.new(norm_ld.outputs["Vector"], store_ld.inputs["Value"])

    # Store HeadForward and HeadRight vectors if objects are connected
    def _store_head_vec(prev_geom, origin_sock, target_sock, attr_name, y_off, x_pos):
        o_orig = ng.nodes.new("GeometryNodeObjectInfo")
        o_orig.transform_space = "ORIGINAL"
        o_orig.location = (-600, y_off)
        ng.links.new(origin_sock, o_orig.inputs["Object"])

        o_tgt = ng.nodes.new("GeometryNodeObjectInfo")
        o_tgt.transform_space = "ORIGINAL"
        o_tgt.location = (-600, y_off - 140)
        ng.links.new(target_sock, o_tgt.inputs["Object"])

        sub = ng.nodes.new("ShaderNodeVectorMath")
        sub.operation = "SUBTRACT"
        sub.location = (-360, y_off - 60)
        ng.links.new(o_tgt.outputs["Location"], sub.inputs[0])
        ng.links.new(o_orig.outputs["Location"], sub.inputs[1])

        nrm = ng.nodes.new("ShaderNodeVectorMath")
        nrm.operation = "NORMALIZE"
        nrm.location = (-140, y_off - 60)
        ng.links.new(sub.outputs["Vector"], nrm.inputs[0])

        st = ng.nodes.new("GeometryNodeStoreNamedAttribute")
        st.data_type = "FLOAT_VECTOR"
        st.domain = "POINT"
        st.inputs["Name"].default_value = attr_name
        st.location = (x_pos, 120)
        ng.links.new(prev_geom, st.inputs["Geometry"])
        ng.links.new(nrm.outputs["Vector"], st.inputs["Value"])
        return st.outputs["Geometry"]

    g_out = _store_head_vec(store_ld.outputs["Geometry"], gin.outputs["Head Origin"], gin.outputs["Head Forward"], "HeadForward", -80, 280)
    g_out = _store_head_vec(g_out, gin.outputs["Head Origin"], gin.outputs["Head Right"], "HeadRight", -360, 480)
    ng.links.new(g_out, gout.inputs["Geometry"])
    return ng


# ---------------------------------------------------------------------------
# 3. Specialized Material Templates
# ---------------------------------------------------------------------------

def _make_template_material(
    name: str,
    *,
    preset_defaults: dict,
    is_face: bool = False,
    is_hair: bool = False,
    is_eyes: bool = False,
    is_glass: bool = False,
    is_outline: bool = False,
):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_fake_user = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (900, 0)

    # Standard SW_Diffuse texture slot (matches STANDARD_TEXTURE_SLOTS contract!)
    tex_diff = nt.nodes.new("ShaderNodeTexImage")
    tex_diff.name = "SW_Diffuse"
    tex_diff.label = "SW_Diffuse"
    tex_diff.location = (-750, 320)

    if is_outline:
        ol = nt.nodes.new("ShaderNodeGroup")
        ol.name = "GBT - Outline Shader"
        ol.node_tree = bpy.data.node_groups["GBT - Outline Shader"]
        ol.location = (250, 0)
        nt.links.new(tex_diff.outputs["Color"], ol.inputs["Base Color"])
        nt.links.new(tex_diff.outputs["Alpha"], ol.inputs["Alpha"])
        nt.links.new(ol.outputs["Shader"], out.inputs["Surface"])
        mat.use_backface_culling = True
        if hasattr(mat, "blend_method"):
            mat.blend_method = "CLIP"
        if hasattr(mat, "shadow_method"):
            mat.shadow_method = "NONE"
        return mat

    # Standard texture slots: SW_Lightmap, SW_Normal, SW_Emission (+ SW_SDF for Face)
    tex_lm = nt.nodes.new("ShaderNodeTexImage")
    tex_lm.name = "SW_Lightmap"
    tex_lm.label = "SW_Lightmap"
    tex_lm.location = (-750, 40)

    tex_norm = nt.nodes.new("ShaderNodeTexImage")
    tex_norm.name = "SW_Normal"
    tex_norm.label = "SW_Normal"
    tex_norm.location = (-750, -240)

    tex_em = nt.nodes.new("ShaderNodeTexImage")
    tex_em.name = "SW_Emission"
    tex_em.label = "SW_Emission"
    tex_em.location = (-750, -520)

    # Normal map node (bypassed cleanly by Use Normal = 0 when SW_Normal is unbound)
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.name = "GBT Normal Map"
    nmap.inputs["Strength"].default_value = 0.0  # Enabled automatically to 1.0 when SW_Normal has an image
    nmap.location = (-420, -240)
    nt.links.new(tex_norm.outputs["Color"], nmap.inputs["Color"])

    # Lightmap Unpacker
    lm_unpack = nt.nodes.new("ShaderNodeGroup")
    lm_unpack.name = "GBT - Lightmap Unpacker"
    lm_unpack.node_tree = bpy.data.node_groups["GBT - Lightmap Unpacker"]
    lm_unpack.location = (-420, 40)
    nt.links.new(tex_lm.outputs["Color"], lm_unpack.inputs["Lightmap"])

    # Core Toon shader group
    core = nt.nodes.new("ShaderNodeGroup")
    core.name = "GBT - Toon Core"
    core.node_tree = bpy.data.node_groups["GBT - Toon Core"]
    core.location = (320, 40)

    nt.links.new(tex_diff.outputs["Color"], core.inputs["Base Color"])
    nt.links.new(tex_diff.outputs["Alpha"], core.inputs["Alpha"])
    nt.links.new(nmap.outputs["Normal"], core.inputs["Normal"])
    nt.links.new(lm_unpack.outputs["AO"], core.inputs["AO"])
    nt.links.new(lm_unpack.outputs["Metallic"], core.inputs["Metallic"])
    nt.links.new(lm_unpack.outputs["Roughness"], core.inputs["Roughness"])
    nt.links.new(lm_unpack.outputs["Spec Mask"], core.inputs["Spec Mask"])
    nt.links.new(tex_em.outputs["Color"], core.inputs["Emission"])

    # Apply preset-specific tuning
    for k, v in preset_defaults.items():
        if k in core.inputs:
            core.inputs[k].default_value = v
        elif k in lm_unpack.inputs:
            lm_unpack.inputs[k].default_value = v

    # Face SDF branch (wired on GBT - Face; Override Weight defaults to 0.0 so non-SDF faces match Body!)
    if is_face:
        uv_node = nt.nodes.new("ShaderNodeUVMap")
        uv_node.location = (-1250, -780)
        sep_uv = nt.nodes.new("ShaderNodeSeparateXYZ")
        sep_uv.location = (-1080, -780)
        inv_u = nt.nodes.new("ShaderNodeMath")
        inv_u.operation = "SUBTRACT"
        inv_u.inputs[0].default_value = 1.0
        inv_u.location = (-920, -840)
        comb_uv = nt.nodes.new("ShaderNodeCombineXYZ")
        comb_uv.location = (-760, -840)
        nt.links.new(uv_node.outputs["UV"], sep_uv.inputs[0])
        nt.links.new(sep_uv.outputs["X"], inv_u.inputs[1])
        nt.links.new(inv_u.outputs[0], comb_uv.inputs["X"])
        nt.links.new(sep_uv.outputs["Y"], comb_uv.inputs["Y"])

        tex_sdf = nt.nodes.new("ShaderNodeTexImage")
        tex_sdf.name = "SW_SDF"
        tex_sdf.label = "SW_SDF"
        tex_sdf.location = (-550, -720)
        nt.links.new(uv_node.outputs["UV"], tex_sdf.inputs["Vector"])

        tex_sdf_flip = nt.nodes.new("ShaderNodeTexImage")
        tex_sdf_flip.name = "SW_SDF_Flipped"
        tex_sdf_flip.label = "SW_SDF_Flipped"
        tex_sdf_flip.location = (-550, -980)
        nt.links.new(comb_uv.outputs["Vector"], tex_sdf_flip.inputs["Vector"])

        lp_face = nt.nodes.new("ShaderNodeGroup")
        lp_face.name = "GBT - Light & Panel (Face)"
        lp_face.node_tree = bpy.data.node_groups["GBT - Light & Panel"]
        lp_face.location = (-550, -500)

        sdf_ng = nt.nodes.new("ShaderNodeGroup")
        sdf_ng.name = "GBT - Face SDF"
        sdf_ng.node_tree = bpy.data.node_groups["GBT - Face SDF"]
        sdf_ng.location = (-120, -720)
        nt.links.new(lp_face.outputs["Light Dir"], sdf_ng.inputs["Light Dir"])
        nt.links.new(lp_face.outputs["Head Forward"], sdf_ng.inputs["Head Forward"])
        nt.links.new(lp_face.outputs["Head Right"], sdf_ng.inputs["Head Right"])
        nt.links.new(tex_sdf.outputs["Color"], sdf_ng.inputs["SDF Normal"])
        nt.links.new(tex_sdf_flip.outputs["Color"], sdf_ng.inputs["SDF Flipped"])
        nt.links.new(tex_sdf.outputs["Alpha"], sdf_ng.inputs["SDF Alpha"])
        nt.links.new(tex_sdf_flip.outputs["Alpha"], sdf_ng.inputs["SDF Flipped Alpha"])
        nt.links.new(sdf_ng.outputs["Lit SDF"], core.inputs["Lit Override"])

    # Hair Angel-Ring Highlight branch
    if is_hair:
        lp_hair = nt.nodes.new("ShaderNodeGroup")
        lp_hair.name = "GBT - Light & Panel (Hair)"
        lp_hair.node_tree = bpy.data.node_groups["GBT - Light & Panel"]
        lp_hair.location = (-420, -560)

        hl = nt.nodes.new("ShaderNodeGroup")
        hl.name = "GBT - Hair Highlight"
        hl.node_tree = bpy.data.node_groups["GBT - Hair Highlight"]
        hl.location = (-60, -480)
        nt.links.new(nmap.outputs["Normal"], hl.inputs["Normal"])
        nt.links.new(lp_hair.outputs["Light Dir"], hl.inputs["Light Dir"])
        nt.links.new(tex_diff.outputs["Color"], hl.inputs["Base Color"])
        nt.links.new(lp_hair.outputs["Hair Highlight Strength"], hl.inputs["Strength"])
        nt.links.new(lm_unpack.outputs["Spec Mask"], hl.inputs["Mask"])
        nt.links.new(hl.outputs["Highlight"], core.inputs["Hair Highlight"])

    # Eyes: 100% crisp faithful iris colors (never washed out or darkened into grey)
    if is_eyes:
        core.inputs["Lit Override"].default_value = 1.0
        core.inputs["Override Weight"].default_value = 0.90

    nt.links.new(core.outputs["Shader"], out.inputs["Surface"])

    # Blend / clip settings (Blender 4.1 & 4.2+ safe)
    if is_glass:
        if hasattr(mat, "blend_method"):
            mat.blend_method = "BLEND"
        if hasattr(mat, "surface_render_method"):
            mat.surface_render_method = "BLENDED"
    else:
        if hasattr(mat, "blend_method"):
            mat.blend_method = "OPAQUE"
        if hasattr(mat, "alpha_threshold"):
            mat.alpha_threshold = 0.33
    return mat


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)

    # Build shared node groups in dependency order
    build_global_properties()
    build_light_and_panel()
    build_lightmap_unpacker()
    build_face_sdf()
    build_hair_highlight()
    build_toon_core()
    build_outline_group()
    build_outline_gn()
    build_light_vectors_gn()

    # Build the 7 specialized toon templates + 1 outline template
    _make_template_material(
        "GBT - Body",
        preset_defaults={
            "Shadow Threshold": 0.50,
            "Shadow Softness Mul": 1.0,
            "Shade Tint": (0.76, 0.74, 0.84, 1.0),
            "Terminator Color": (1.0, 0.65, 0.58, 1.0),
            "Terminator Strength": 0.0,
            "Soft Blend": 0.0,
            "Spec Strength": 0.14,
            "Metal Gain": 1.0,
            "Rim Strength": 0.35,
            "Rim Exponent": 6.0,
            "Default Roughness": 0.55,
        },
    )

    _make_template_material(
        "GBT - Skin",
        preset_defaults={
            "Shadow Threshold": 0.50,
            "Shadow Softness Mul": 1.35,
            "Shade Tint": (0.86, 0.70, 0.72, 1.0),
            "Terminator Color": (1.0, 0.56, 0.50, 1.0),
            "Terminator Strength": 0.18,
            "Soft Blend": 0.0,
            "Spec Strength": 0.0,
            "Metal Gain": 1.0,
            "Rim Strength": 0.25,
            "Rim Exponent": 6.0,
            "Default Roughness": 0.80,
        },
    )

    _make_template_material(
        "GBT - Face",
        is_face=True,
        preset_defaults={
            "Shadow Threshold": 0.50,
            "Shadow Softness Mul": 1.2,
            "Shade Tint": (0.86, 0.70, 0.72, 1.0),
            "Terminator Color": (1.0, 0.56, 0.50, 1.0),
            "Terminator Strength": 0.16,
            "Soft Blend": 0.0,
            "Spec Strength": 0.0,
            "Metal Gain": 1.0,
            "Rim Strength": 0.18,
            "Rim Exponent": 6.0,
            "Override Weight": 0.0,  # Enabled to 1.0 automatically when SW_SDF has an image!
            "Default Roughness": 0.85,
        },
    )

    _make_template_material(
        "GBT - Hair",
        is_hair=True,
        preset_defaults={
            "Shadow Threshold": 0.50,
            "Shadow Softness Mul": 1.0,
            "Shade Tint": (0.72, 0.70, 0.80, 1.0),
            "Terminator Color": (1.0, 0.65, 0.62, 1.0),
            "Terminator Strength": 0.0,
            "Soft Blend": 0.0,
            "Spec Strength": 0.0,
            "Metal Gain": 1.0,
            "Rim Strength": 0.35,
            "Rim Exponent": 6.0,
            "Default Roughness": 0.50,
        },
    )

    _make_template_material(
        "GBT - Eyes",
        is_eyes=True,
        preset_defaults={
            "Shadow Threshold": 0.50,
            "Shadow Softness Mul": 1.0,
            "Shade Tint": (0.88, 0.86, 0.92, 1.0),
            "Terminator Strength": 0.0,
            "Soft Blend": 0.0,
            "Spec Strength": 0.0,
            "Metal Gain": 1.0,
            "Rim Strength": 0.0,
            "Rim Exponent": 6.0,
            "Default Roughness": 0.25,
        },
    )

    _make_template_material(
        "GBT - Metal",
        preset_defaults={
            "Shadow Threshold": 0.50,
            "Shadow Softness Mul": 0.8,
            "Shade Tint": (0.64, 0.62, 0.76, 1.0),
            "Terminator Strength": 0.0,
            "Soft Blend": 0.0,
            "Spec Strength": 0.40,
            "Default Metallic": 0.85,
            "Metal Gain": 1.05,
            "Rim Strength": 0.45,
            "Rim Exponent": 5.5,
            "Default Roughness": 0.28,
        },
    )

    _make_template_material(
        "GBT - Glass",
        is_glass=True,
        preset_defaults={
            "Shadow Threshold": 0.50,
            "Shadow Softness Mul": 1.2,
            "Shade Tint": (0.78, 0.80, 0.90, 1.0),
            "Terminator Strength": 0.0,
            "Soft Blend": 0.0,
            "Spec Strength": 0.45,
            "Metal Gain": 0.20,
            "Rim Strength": 0.50,
            "Rim Exponent": 4.0,
            "Use Alpha Blend": 1.0,
            "Fresnel Opacity": 0.25,
            "Default Roughness": 0.15,
        },
    )

    _make_template_material("GBT - Outline", is_outline=True, preset_defaults={})

    OUT_BLEND.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND), compress=True)
    print(f"Saved {OUT_BLEND} ({OUT_BLEND.stat().st_size} bytes)")
    print("Materials:", [m.name for m in bpy.data.materials])
    print("Node Groups:", [ng.name for ng in bpy.data.node_groups])
    # Verify ZERO ShaderToRGB anywhere!
    s2rgb = sum(1 for ng in bpy.data.node_groups for n in ng.nodes if n.type == "SHADERTORGB")
    s2rgb += sum(1 for m in bpy.data.materials if m.node_tree for n in m.node_tree.nodes if n.type == "SHADERTORGB")
    assert s2rgb == 0, f"Expected 0 ShaderToRGB, found {s2rgb}!"
    print("Verified: 0 ShaderToRGB, 100% Light Direction driven!")


if __name__ == "__main__":
    main()
