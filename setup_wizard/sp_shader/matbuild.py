"""Build the shader in the existing material so Geometry Nodes keeps its references."""
import os
import bpy
from . import rain, silk, effects, glow, fur
from .session import current


def load_image(path, colorspace="sRGB", packed=False):
    if not path or not os.path.isfile(path):
        return None
    path = os.path.abspath(path)
    mode = "CHANNEL_PACKED" if packed or colorspace == "Non-Color" else "STRAIGHT"
    for img in bpy.data.images:
        if (img.get("_sp_source") == path and img.colorspace_settings.name == colorspace
                and img.alpha_mode == mode):
            return img
    img = bpy.data.images.load(path, check_existing=False)
    img["_sp_source"] = path
    img.colorspace_settings.name = colorspace
    img.alpha_mode = mode
    return img


def metal_matcap_image():
    """The metal picture already packed in Gacha Setup's own Silver Palace library, copied into the scene once."""
    key, name = "gacha-setup:metal-matcap", "T_Matcap_26.png"
    for img in bpy.data.images:
        if img.get("_sp_source") == key and img.packed_file:
            return img
    library = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "shaders", "sp", "Silver Palace Shader.blend")
    with bpy.data.libraries.load(library, link=False) as (source, target):
        if name not in source.images:
            raise RuntimeError(f"{name} is missing from {library}")
        target.images = [name]
    img = target.images[0]
    img["_sp_source"] = key
    img.colorspace_settings.name = "sRGB"
    img.alpha_mode = "STRAIGHT"
    return img


class MatCtx:
    def __init__(self, mat, mi_name, mi):
        self.char = current().control["_sp_character"]
        self.mat, self.mi_name, self.mi = mat, mi_name, mi
        self.mat.use_nodes = True
        self.nt = self.mat.node_tree
        self.nt.animation_data_clear()
        self.nt.nodes.clear()
        self.n, self.l = self.nt.nodes, self.nt.links
        self.uv = self.node("ShaderNodeUVMap", uv_map="UV0")
        self.S, self.C, self.T = mi["scalars"], mi["colors"], mi["textures"]
        self.out = self.node("ShaderNodeOutputMaterial")
        self.mat.surface_render_method = "DITHERED"
    def node(self, idname, **p):
        nd = self.n.new(idname)
        for k, v in p.items(): setattr(nd, k, v)
        nd.location = (-900 + (len(self.n) % 5) * 260, -(len(self.n) // 5) * 330)
        return nd
    def scalar(self, name, default): return self.S.get(name, default)
    def color(self, name, default=None):
        return self.C.get(name, default)
    def tex_file(self, param):
        return self.T.get(param)
    def image(self, param, colorspace="Non-Color", interp="Linear", uv=None, label=None, packed=False):
        f = self.tex_file(param)
        if not f: return None
        img = load_image(f, colorspace, packed)
        if img is None: return None
        t = self.node("ShaderNodeTexImage", image=img, interpolation=interp, extension="REPEAT")
        if param == "BaseMap": t.name = "SP_BaseMap"
        t.label = label or param
        self.l.new((uv or self.uv.outputs[0]), t.inputs["Vector"])
        return t
    def normal_map(self, param="NormalMap", strength=1.0, flip_g=True):
        t = self.image(param)
        if not t: return None
        sep = self.node("ShaderNodeSeparateColor"); self.l.new(t.outputs["Color"], sep.inputs[0])
        inv = self.node("ShaderNodeMath", operation="SUBTRACT"); inv.inputs[0].default_value = 1.0; self.l.new(sep.outputs[1], inv.inputs[1])
        comb = self.node("ShaderNodeCombineColor"); self.l.new(sep.outputs[0], comb.inputs[0]); self.l.new(inv.outputs[0], comb.inputs[1]); self.l.new(sep.outputs[2], comb.inputs[2])
        nm = self.node("ShaderNodeNormalMap", uv_map="UV0"); nm.inputs["Strength"].default_value = strength
        self.l.new(comb.outputs[0], nm.inputs["Color"])
        return nm.outputs["Normal"]
    def group(self, name):
        nd = self.node("ShaderNodeGroup"); nd.node_tree = current().groups[name]; return nd

def build_body(mat, mi_name, mi):
    """Body / Mask / Saw / Equip / Hat / Skin01 materials (cloth, leather, metal, skin) -> SP Master Shader."""
    c = MatCtx(mat, mi_name, mi)
    base = c.image("BaseMap", "sRGB")
    mra = c.image("MRA Map") or c.image("Skin Mask")      # Skin01 stores its MRA under "Skin Mask" -> was missing -> MRA default (1,1,1) = full metal
    nrm = c.normal_map("NormalMap", 1.0)
    lb = c.image("Lighting Blend Mask")
    m = c.group("SP Master Shader")
    I = m.inputs
    silk.bind(c,I)
    silk.density(c,I,base)
    rain.bind(c,I)
    if base:
        c.l.new(base.outputs["Color"], I["Base Color"]); c.l.new(base.outputs["Alpha"], I["Alpha"])
    else:
        bc = c.color("BaseMap Color") or c.color("Base Color") or (1, 1, 1, 1); I["Base Color"].default_value = bc
        I["Alpha"].default_value = c.scalar("Opacity Masked Value", 1.0)
    if mra: c.l.new(mra.outputs["Color"], I["MRA"])
    else:   # NEVER fall back to full metal. Use the MI scalars (Metallic/Roughness) or a dielectric default.
        I["MRA"].default_value = (c.S.get("Metallic", c.S.get("Metallic Max", 0.0)), c.S.get("Roughness", c.S.get("Roughness Max", 0.6)), 1.0, 1.0)
        c.mat["SP_MRA_fallback"] = "MI scalars"
    if nrm: c.l.new(nrm, I["Normal"])
    else:
        geo = c.node("ShaderNodeNewGeometry"); c.l.new(geo.outputs["Normal"], I["Normal"])
    # The game mixes the cloth color into its highlights. Tights have their own silk layer.
    if "Aniso BaseColor Blend" in c.S and "Silk Strength 1" not in c.S:
        I["Highlight Tint"].default_value = min(1.0, max(0.0, c.S["Aniso BaseColor Blend"]))
    if "_Hat01" in mi_name:
        I["Felt"].default_value = 1.0
    I["Shadow Strength"].default_value = 1.0   # hat special-case removed (facets were outline-hull shadow acne)
    if "Metallic Max" in c.S: I["Metallic Scale"].default_value = c.S["Metallic Max"]
    if "Roughness Max" in c.S: I["Roughness Bias"].default_value = c.S["Roughness Max"] - 1.0
    if lb:
        sep = c.node("ShaderNodeSeparateColor")
        c.l.new(lb.outputs["Color"], sep.inputs[0])
        c.l.new(sep.outputs[0], I["Soft Blend"])
    if "RimLight Light Intensity" in c.S: I["Rim Light Intensity"].default_value = c.S["RimLight Light Intensity"]
    if "RimLight Shade  Intensity" in c.S: I["Rim Shade Intensity"].default_value = c.S["RimLight Shade  Intensity"]
    c.l.new(m.outputs["Shader"], c.out.inputs["Surface"])
    effects.bind_fire(c,m)
    effects.bind_gems(c,m)
    if "_sp_effect" in c.mat: del c.mat["_sp_effect"]
    fur.bind(c,m)
    glow.bind_flow(c,m)
    glow.bind_light(c,m,mra)
    glow.bind_water(c,m)
    glow.bind_orb(c,m)
    if "_Glass01_" in mi_name or ("GlassRef_Intensity" in c.S and not base): effects.glass(c,m)
    if "_Duct01_" in mi_name:
        noise=c.image("Noise Map","sRGB")
        if noise: c.l.new(noise.outputs[0],I["Base Color"])
    glow.bind_fluid(c,m)
    return c.mat

def classify(mi_name):
    n = mi_name
    if "_Skin0" in n: return "skin"
    for k in ("Cornea", "IrisRing", "LashShadow", "Pupil", "Face", "Hair"):
        if f"_{k}0" in n: return k.lower()
    return "body"


def attr(c, name):
    a = c.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=name); return a.outputs["Vector"]

def flipped_uv(c, uv):
    sep = c.node("ShaderNodeSeparateXYZ"); c.l.new(uv, sep.inputs[0])
    inv = c.node("ShaderNodeMath", operation="SUBTRACT"); inv.inputs[0].default_value = 1.0; c.l.new(sep.outputs[0], inv.inputs[1])
    comb = c.node("ShaderNodeCombineXYZ"); c.l.new(inv.outputs[0], comb.inputs[0]); c.l.new(sep.outputs[1], comb.inputs[1])
    return comb.outputs[0]

def build_face(mat, mi_name, mi):
    c = MatCtx(mat, mi_name, mi)
    f = c.group("SP Face"); I = f.inputs
    base = c.image("BaseMap", "sRGB"); c.l.new(base.outputs["Color"], I["Base Color"])
    # In UV1, both iris islands are projected onto the same face atlas as the nose.
    face_uv = c.node("ShaderNodeUVMap", uv_map="UV1", label="Face UV (UV1)").outputs[0]
    sdf = c.image("SDF Shadow Map", uv=face_uv)
    if sdf: c.l.new(sdf.outputs["Color"], I["SDF"])
    sdfm = c.image("SDF Shadow Map", uv=flipped_uv(c, face_uv), label="SDF Flipped")
    if sdfm: c.l.new(sdfm.outputs["Color"], I["SDF Flipped"])
    dao = c.image("DynamicallyAO")
    if dao: c.l.new(dao.outputs["Color"], I["DynAO"])
    if dao: c.l.new(dao.outputs["Alpha"], I["Center Mask"])
    I["Shadow Fade"].default_value = c.scalar("OffsetShadow CenterFade Intensity", 0.7)
    spc = c.image("SDF Specular Map")
    if spc: c.l.new(spc.outputs["Color"], I["Specular"])
    lb = c.image("Lighting Blend Mask")
    if lb: c.l.new(lb.outputs["Color"], I["LB Mask"])
    geo = c.node("ShaderNodeNewGeometry"); c.l.new(geo.outputs["Normal"], I["Normal"])
    c.l.new(attr(c, "SP_HeadFwd"), I["Head Forward"]); c.l.new(attr(c, "SP_HeadRight"), I["Head Right"])
    I["SDF Smooth"].default_value = c.scalar("SDF Shadow Smooth Hard", 0.15)
    col = c.color("SDF DividingLine Color"); 
    if col: I["Terminator Color"].default_value = col
    I["Terminator Blend"].default_value = c.scalar("SDF DividingLine ColorBlend", 1.5)
    col = c.color("Substance Color")
    if col: I["Substance Color"].default_value = col
    I["SSS Strength"].default_value = c.scalar("Dynamiclly SSS Strength", 0.5)
    I["Highlight Light"].default_value = c.scalar("SDF Shadow HighLight Intensity Light", 0.6)
    I["Highlight Shade"].default_value = c.scalar("SDF Shadow HighLight Intensity Shade", 0.3)
    c.l.new(f.outputs["Shader"], c.out.inputs["Surface"])
    return c.mat


def _second_hair_color(c, inputs, names):
    """Two-tone hair: the strands of the second color sit in the next UV tile (U above 1) and have their own highlight colors."""
    pairs = {sock: c.color(name + "【Bicolor】") for sock, name in names.items()}
    pairs = {sock: color for sock, color in pairs.items() if color}
    if not pairs:
        return
    split = c.node("ShaderNodeSeparateXYZ"); split.label = "UV Tile"
    c.l.new(c.uv.outputs[0], split.inputs[0])
    second = c.node("ShaderNodeMath", operation="GREATER_THAN"); second.label = "Second Hair Color"
    second.inputs[1].default_value = 1.0
    c.l.new(split.outputs[0], second.inputs[0])
    for sock, color in pairs.items():
        mix = c.node("ShaderNodeMix", data_type="RGBA"); mix.label = sock + " · Two-tone"
        mix.inputs[6].default_value = inputs[sock].default_value
        mix.inputs[7].default_value = color
        c.l.new(second.outputs[0], mix.inputs[0])
        c.l.new(mix.outputs[2], inputs[sock])


def build_hair(mat, mi_name, mi):
    c = MatCtx(mat, mi_name, mi)
    h = c.group("SP Hair"); I = h.inputs; S = c.scalar
    rain.bind(c,I)
    # Only the front hair cards contain the opacity fade. Keep the rear shell depth-tested.
    if mi_name.endswith("_A02"):
        c.mat.surface_render_method = "BLENDED"
        c.mat.show_transparent_back = False
    I["Brow Light"].default_value = S("OpacityBrow Light Opacity Intensity",0.5)
    I["Brow Shade"].default_value = S("OpacityBrow Shade Opacity Intensity",0.2)
    # Measured by fringe.fade_share: only the paintings that fade down to nothing need denser ends.
    share = c.mat.get("_sp_fade_share", 0.0)
    if share > 0:
        floor = 0.50 + 0.22 * min(1.0, share / 0.045)
        for key in ("Brow Light", "Brow Shade"):
            I[key].default_value = floor + (1.0 - floor) * I[key].default_value
    # The fade is stored next to the colour. Read as straight alpha, a strand turns black where it reaches 0.
    base = c.image("BaseMap", "sRGB", packed=True); c.l.new(base.outputs["Color"], I["Base Color"]); c.l.new(base.outputs["Alpha"], I["Alpha"])
    nrm = c.normal_map("NormalMap", S("Normal Intensity", 1.0))
    if nrm: c.l.new(nrm, I["Normal"])
    else:
        geo = c.node("ShaderNodeNewGeometry"); c.l.new(geo.outputs["Normal"], I["Normal"])
    an = c.image("SpecularMask")
    if an: c.l.new(an.outputs["Color"], I["Aniso Mask"])
    if an: c.l.new(an.outputs["Alpha"], I["Strand Mask"])
    I["Base Detail"].default_value = S("BaseKajiya_ Normal Detail",0.5)
    I["K1 Correction"].default_value = S("Kajiya1 SpNormal Correction Strength",0.7)
    I["K2 Correction"].default_value = S("Kajiya2 SpNormal Correction Strength",0.8)
    pm = c.image("PromotionMask")
    if pm: c.l.new(pm.outputs["Color"], I["Prom Mask"])
    lb = c.image("Lighting Blend Mask")
    if lb: c.l.new(lb.outputs["Color"], I["LB Mask"])
    def tiled(param, offscale, label):
        t = c.image(param, label=label)
        if t is None: return None
        mp = c.node("ShaderNodeMapping"); c.l.new(c.uv.outputs[0], mp.inputs["Vector"])
        mp.inputs["Scale"].default_value = (offscale[0], offscale[1], 1); mp.inputs["Location"].default_value = (offscale[2], offscale[3], 0)
        c.l.new(mp.outputs[0], t.inputs["Vector"]); return t
    def til(name): 
        v = c.color(name); return v if v else (1, 1, 0, 0)
    j1 = tiled("JitterMap", til("Kajiya1_Jitter Tilling&Offset"), "Jitter K1/K2a")
    j2 = tiled("Jitter2Map", til("Kajiya1_Jitter2 Tilling&Offset"), "Jitter2")
    ln = tiled("Lines_Map", til("Lines_Tilling&Offset"), "Lines")
    for t, sock in ((j1, "Jitter1"), (j2, "Jitter2"), (ln, "Lines Tex")):
        if t:
            sep = c.node("ShaderNodeSeparateColor"); c.l.new(t.outputs["Color"], sep.inputs[0]); c.l.new(sep.outputs[0], I[sock])
    P = {"Base Color K": ("BaseKajiya_Color", c.color), "K1 Edge Color": ("Kajiya1_Edge Color", c.color), "K1 Inner Color": ("Kajiya1_Inner Color", c.color),
         "K2 Color": ("Kajiya2_Color", c.color), "Lines Color": ("Lines_Color", c.color)}
    for sock, (nm, fn) in P.items():
        v = c.color(nm)
        if v: I[sock].default_value = v
    # A narrow base band in a bright color burns into white patches (Feys, Ashley's assistant outfit).
    # Wide bands are left alone: they carry the overall tone of pale hair (Ashley, Munin, Hugin).
    if S("BaseKajiya_Width", 0.2056) <= 0.3:
        r, g, b, a = I["Base Color K"].default_value
        lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
        if lum > 0.17:
            k = 0.17 / lum
            I["Base Color K"].default_value = (r * k, g * k, b * k, a)
    _second_hair_color(c, I, {sock: nm for sock, (nm, _) in P.items()})
    SC = {"Base Width": "BaseKajiya_Width", "Base Smooth": "BaseKajiya_Smooth", "Base Shift": "BaseKajiya_SpecularShift",
          "K1 On": "Kajiya1 ON-OFF", "K1 Width": "Kajiya1_Total Width", "K1 Smooth": "Kajiya1_Total_Smooth", "K1 Shift": "Kajiya1_Specular Shift",
          "K1 Inner Width": "Kajiya1_Inner Width", "K1 Inner Smooth": "Kajiya1_Inner Color Smooth", "K1 Jitter": "Kajiya1_Jitter2 Strength",
          "K2 On": "Kajiya2 ON-OFF", "K2 Width": "Kajiya2_Width", "K2 Smooth": "Kajiya2_Smooth", "K2 Shift": "Kajiya2_Specular Shift", "K2 Jitter": "Kajiya2_Jitter2 Strength",
          "Lines On": "Lines ON-OFF", "Lines Width": "Lines_Width", "Lines Smooth": "Lines_Smooth", "Lines Shift": "Lines_Shift",
          "Edge Strength": "Edge_Brighten Strength", "Edge Width": "Edge_Brighten width", "Center Strength": "Center_Brighten Strength"}
    for sock, nm in SC.items():
        if nm in c.S: I[sock].default_value = c.S[nm]
    # Without a line texture the default white sample paints a solid black band.
    if ln is None:
        I["Lines On"].default_value = 0.0
    c.l.new(h.outputs["Shader"], c.out.inputs["Surface"])
    return c.mat


EYE_MODE = {"pupil": 0, "cornea": 1, "irisring": 2, "lashshadow": 3}

def build_eye(mat, mi_name, mi, kind):
    c = MatCtx(mat, mi_name, mi)
    e = c.group("SP Eyes"); I = e.inputs; S = c.scalar
    I["Mode"].default_value = EYE_MODE[kind]
    uvsock = c.uv.outputs[0]
    par = S("Parallax Strength", 0.0)
    if par:
        pg = c.group("SP Eye Parallax"); c.l.new(c.uv.outputs[0], pg.inputs["UV"]); pg.inputs["Strength"].default_value = par
        uvsock = pg.outputs["UV"]; c.l.new(pg.outputs["Tangent Light"], I["Tangent Light"])
    base = c.image("BaseMap", "sRGB", uv=uvsock)
    if base:
        c.l.new(base.outputs["Color"], I["Base Color"]); c.l.new(base.outputs["Alpha"], I["Alpha"])
    # In UV1, both iris islands are projected onto the same face atlas as the nose.
    face_uv = c.node("ShaderNodeUVMap", uv_map="UV1", label="Face UV (UV1)").outputs[0]
    sdf = c.image("SDF Shadow Map", uv=face_uv)
    if sdf:
        c.l.new(sdf.outputs["Color"], I["SDF"])
        sm = c.image("SDF Shadow Map", uv=flipped_uv(c, face_uv), label="SDF Flipped"); c.l.new(sm.outputs["Color"], I["SDF Flipped"])
    c.l.new(attr(c, "SP_HeadFwd"), I["Head Forward"]); c.l.new(attr(c, "SP_HeadRight"), I["Head Right"])
    em = c.image("EmissiveMap", "sRGB")
    if em: c.l.new(em.outputs["Color"], I["Emission Tex"])
    if kind == "cornea" and c.tex_file("MatcapMap"):
        # matcap sampled with the view-space normal
        f = c.tex_file("MatcapMap")
        img = load_image(f, "sRGB")
        geo = c.node("ShaderNodeNewGeometry"); vt = c.node("ShaderNodeVectorTransform", vector_type="NORMAL", convert_from="WORLD", convert_to="CAMERA")
        c.l.new(geo.outputs["Normal"], vt.inputs["Vector"])
        sep = c.node("ShaderNodeSeparateXYZ"); c.l.new(vt.outputs[0], sep.inputs[0])
        mx = c.node("ShaderNodeMath", operation="MULTIPLY_ADD"); mx.inputs[1].default_value = 0.5; mx.inputs[2].default_value = 0.5; c.l.new(sep.outputs[0], mx.inputs[0])
        my = c.node("ShaderNodeMath", operation="MULTIPLY_ADD"); my.inputs[1].default_value = 0.5; my.inputs[2].default_value = 0.5; c.l.new(sep.outputs[1], my.inputs[0])
        cm = c.node("ShaderNodeCombineXYZ"); c.l.new(mx.outputs[0], cm.inputs[0]); c.l.new(my.outputs[0], cm.inputs[1])
        t = c.node("ShaderNodeTexImage", image=img, interpolation="Linear", extension="EXTEND"); t.label = "Matcap"; c.l.new(cm.outputs[0], t.inputs["Vector"])
        c.l.new(t.outputs["Color"], I["Matcap"]); c.l.new(t.outputs["Alpha"], I["Matcap Alpha"])
    if kind == "pupil":
        cz = c.image("Caustic Texture")
        if cz: c.l.new(cz.outputs["Color"], I["Caustic"])
    col = c.color("Caustic TInt")
    if col: I["Caustic Tint"].default_value = col
    for sock, nm in {"SDF Smooth": "SDF Shadow Smooth Hard", "Light Roughness": "Light Roughness", "Shade Roughness": "Shade Roughness",
                     "Caustic Light Strength": "Caustic Light Strength", "Caustic Shade Strength": "Caustic Shade Strength", "Caustic Add": "Caustic Add Value",
                     "Matcap Light": "Matcap Intensity Light", "Matcap Shade": "Matcap Intensity Shade", "Opacity": "Opacity", "Emissive Add": "Emissive Add Value"}.items():
        if nm in c.S: I[sock].default_value = c.S[nm]
    c.mat.surface_render_method = "BLENDED" if kind != "pupil" else "DITHERED"
    c.l.new(e.outputs["Shader"], c.out.inputs["Surface"])
    return c.mat


def build_skin(mat, mi_name, mi):
    """Body skin (Skin01_*) -> SP Body Skin with the MI's NPR1 parameters."""
    c = MatCtx(mat, mi_name, mi); k = c.group("SP Body Skin"); I = k.inputs
    rain.bind(c,I)
    base = c.image("BaseMap", "sRGB"); c.l.new(base.outputs["Color"], I["Base Color"]); c.l.new(base.outputs["Alpha"], I["Alpha"])
    mra = c.image("Skin Mask") or c.image("MRA Map")
    if mra: c.l.new(mra.outputs["Color"], I["MRA"])
    nrm = c.normal_map("NormalMap", 1.0)
    if nrm: c.l.new(nrm, I["Normal"])
    else:
        geo = c.node("ShaderNodeNewGeometry"); c.l.new(geo.outputs["Normal"], I["Normal"])
    lb = c.image("Lighting Blend Mask")
    if lb: c.l.new(lb.outputs["Color"], I["LB Mask"])
    for sock, nm in (("DividingLine Color", "DividingLine Color"), ("Fresnel Light Color", "Fresnel In Light Color"), ("Fresnel Shade Color", "Fresnel In Shade Color")):
        v = c.color(nm)
        if v: I[sock].default_value = v
    for sock, nm in (("Light Offset", "DividingLine Light Offset"), ("Shade Offset", "DividingLine Shade Offset"), ("Width Hard", "DividingLine Width Hard"),
                     ("Fresnel Light Strength", "Fresnel Light Strength"), ("Fresnel Shade Strength", "Fresnel Shade Strength"),
                     ("Fresnel Light Width", "Fresnel In Light Width"), ("Fresnel Shade Width", "Fresnel In Shade Width"),
                     ("Fresnel Light Smooth", "Fresnel In Light Smooth"), ("Fresnel Shade Smooth", "Fresnel In Shade Smooth"),
                     ("Specular", "Specular"), ("Roughness", "Roughness"), ("Shadow Specular Intensity", "Shadow Specular Intensity")):
        if nm in c.S: I[sock].default_value = c.S[nm]
    c.l.new(k.outputs["Shader"], c.out.inputs["Surface"])
    effects.bind_fire(c,k)
    return c.mat
