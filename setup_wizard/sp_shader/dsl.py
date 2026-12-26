"""Tiny DSL to author Blender shader node groups from Python (Blender 5.x)."""
import json
from contextlib import contextmanager

import bpy
from .session import current

SOCK = {"float": "NodeSocketFloat", "color": "NodeSocketColor", "vector": "NodeSocketVector",
        "shader": "NodeSocketShader", "int": "NodeSocketInt", "bool": "NodeSocketBool"}

def _is_sock(x): return isinstance(x, bpy.types.NodeSocket)

def _has_vector_power():
    return "POWER" in bpy.types.ShaderNodeVectorMath.bl_rna.properties["operation"].enum_items

class G:
    """A node group under construction. Inputs are exposed via .inp[name] (output sockets of Group Input).

    compact=True writes colour maths with single Vector Math nodes instead of
    splitting the channels. Same formula, about five times fewer nodes.
    """
    def __init__(self, name, inputs, outputs, tree_type="ShaderNodeTree", compact=False):
        self.compact = compact
        self.ng = bpy.data.node_groups.new(name, tree_type)
        self.ng["_sp_group"] = name
        self.ng["_sp_control"] = current().control
        current().groups[name] = self.ng
        for (n, t, d, *rest) in inputs:
            s = self.ng.interface.new_socket(n, in_out="INPUT", socket_type=SOCK[t])
            if d is not None and hasattr(s, "default_value"):
                try: s.default_value = d
                except Exception: pass
            if rest and isinstance(rest[0], dict):
                for k, v in rest[0].items(): setattr(s, k, v)
        for (n, t) in outputs:
            self.ng.interface.new_socket(n, in_out="OUTPUT", socket_type=SOCK[t])
        self.gin = self.ng.nodes.new("NodeGroupInput"); self.gin.location = (-1400, 0)
        self.gout = self.ng.nodes.new("NodeGroupOutput"); self.gout.location = (1800, 0)
        self.inp = {n: self.gin.outputs[n] for (n, *_ ) in inputs}
        self._section = None; self._block = None; self._blocks = 0; self._kinds = {}; self._notes = {}

    # ---- organisation (labels and frames only, see layout.py)
    def section(self, title, kind, note="", early=False):
        """Nodes created from here on go to the coloured frame `title`. Kinds are listed in structure.py. `note` is a line of help shown in the frame.
        `early`: place the frame right after what it reads, not right before what it feeds."""
        if note:
            self._notes[title] = note
            self.ng["sp_notes"] = json.dumps(self._notes)
        if early:
            self.ng["sp_early"] = json.dumps(json.loads(self.ng.get("sp_early", "[]")) + [title])
        self._section = title
        self._kinds[title] = kind
        self.ng["sp_sections"] = json.dumps(self._kinds)

    @contextmanager
    def block(self, title):
        """Small helper frame inside the current section. The outermost block wins."""
        outer = self._block
        if outer is None:
            self._blocks += 1
            self._block = f"{title}|{self._blocks}"
        try:
            yield
        finally:
            self._block = outer

    def tag(self, label, value):
        """Name an intermediate result. The label shows on its node and on the wires leaving the frame."""
        if _is_sock(value) and value.node.type != "GROUP_INPUT" and (
                not value.node.label or value.node.get("sp_auto_label")):
            value.node.label = label
            if "sp_auto_label" in value.node:
                del value.node["sp_auto_label"]
        return value

    def _auto(self, label, value):
        value.node.label = label
        value.node["sp_auto_label"] = True
        return value

    # ---- generic
    def node(self, idname, label=None, **props):
        nd = self.ng.nodes.new(idname)
        for k, v in props.items(): setattr(nd, k, v)
        if label: nd.label = label; nd.name = label
        if self._section: nd["sp_section"] = self._section
        if self._block: nd["sp_block"] = self._block
        return nd

    def set(self, sock, v):
        """connect or assign constant to an input socket"""
        if v is None: return
        if _is_sock(v): self.ng.links.new(v, sock)
        else:
            try:
                if hasattr(sock, "default_value") and hasattr(sock.default_value, "__len__"):
                    vv = list(v) if hasattr(v, "__len__") else [v] * len(sock.default_value)
                    if len(vv) < len(sock.default_value): vv = vv + [1.0] * (len(sock.default_value) - len(vv))
                    sock.default_value = vv[:len(sock.default_value)]
                else: sock.default_value = v
            except Exception as e: raise RuntimeError(f"cannot set {sock.node.name}.{sock.name} = {v}: {e}")

    def out(self, **kw):
        for k, v in kw.items(): self.set(self.gout.inputs[k], v)

    # ---- scalar math
    def math(self, op, a, b=None, c=None, clamp=False, label=None):
        nd = self.node("ShaderNodeMath", label, operation=op, use_clamp=clamp)
        self.set(nd.inputs[0], a)
        if b is not None: self.set(nd.inputs[1], b)
        if c is not None: self.set(nd.inputs[2], c)
        return nd.outputs[0]
    def add(s, a, b, **k): return s.math("ADD", a, b, **k)
    def sub(s, a, b, **k): return s.math("SUBTRACT", a, b, **k)
    def mul(s, a, b, **k): return s.math("MULTIPLY", a, b, **k)
    def div(s, a, b, **k): return s.math("DIVIDE", a, b, **k)
    def pw(s, a, b, **k): return s.math("POWER", a, b, **k)
    def mad(s, a, b, c, **k): return s.math("MULTIPLY_ADD", a, b, c, **k)
    def mx(s, a, b, **k): return s.math("MAXIMUM", a, b, **k)
    def mn(s, a, b, **k): return s.math("MINIMUM", a, b, **k)
    def sat(s, a):
        """Clamp 0–1. In compact groups the previous Math node does it, so `a` must not be reused unclamped."""
        if s.compact and _is_sock(a) and a.node.type == "MATH" and not a.is_linked and not a.node.use_clamp:
            a.node.use_clamp = True
            return a
        return s._auto("Clamp 0–1", s.math("ADD", a, 0.0, clamp=True))
    def absv(s, a): return s.math("ABSOLUTE", a)
    def sqrt(s, a): return s.math("SQRT", a)
    def lt(s, a, b): return s.math("LESS_THAN", a, b)
    def gt(s, a, b): return s.math("GREATER_THAN", a, b)
    def acos(s, a): return s.math("ARCCOSINE", a)
    def inv(s, a): return s._auto("One Minus", s.sub(1.0, a))

    def smooth(self, x, a, b, clamp=True):
        """smoothstep(a,b,x) (a<b or a>b both fine)"""
        nd = self.node("ShaderNodeMapRange", data_type="FLOAT", interpolation_type="SMOOTHSTEP", clamp=clamp)
        self.set(nd.inputs["Value"], x); self.set(nd.inputs["From Min"], a); self.set(nd.inputs["From Max"], b)
        return nd.outputs["Result"]
    def remap(self, x, a, b, c, d, clamp=True):
        nd = self.node("ShaderNodeMapRange", data_type="FLOAT", interpolation_type="LINEAR", clamp=clamp)
        self.set(nd.inputs["Value"], x); self.set(nd.inputs["From Min"], a); self.set(nd.inputs["From Max"], b)
        self.set(nd.inputs["To Min"], c); self.set(nd.inputs["To Max"], d)
        return nd.outputs["Result"]
    def lerp(self, t, a, b):
        return self.mixf(t, a, b)
    def mixf(self, t, a, b):
        nd = self.node("ShaderNodeMix", data_type="FLOAT")
        self.set(nd.inputs[0], t); self.set(nd.inputs[2], a); self.set(nd.inputs[3], b)
        return nd.outputs[0]
    def mixc(self, t, a, b, blend="MIX", clamp=False):
        nd = self.node("ShaderNodeMix", data_type="RGBA", blend_type=blend, clamp_result=clamp)
        self.set(nd.inputs[0], t); self.set(nd.inputs[6], a); self.set(nd.inputs[7], b)
        return nd.outputs[2]
    def mixv(self, t, a, b):
        nd = self.node("ShaderNodeMix", data_type="VECTOR")
        nd.inputs[0].default_value = 0.0
        self.set(nd.inputs[0], t); self.set(nd.inputs[4], a); self.set(nd.inputs[5], b)
        return nd.outputs[1]

    # ---- color helpers
    def cmul(self, a, b, fac=1.0):
        if self.compact and fac == 1.0: return self.vmath("MULTIPLY", a, b)
        return self.mixc(fac, a, b, "MULTIPLY")
    def cadd(self, a, b, fac=1.0):
        if self.compact and fac == 1.0: return self.vmath("ADD", a, b)
        return self.mixc(fac, a, b, "ADD")
    def cadd_scaled(self, col, c, s):
        """col + c × s"""
        if self.compact: return self.vmath("MULTIPLY_ADD", c, s, col)
        return self.cadd(col, self.cscale(c, s))
    def cscale(self, c, s):
        if self.compact: return self.vscale(c, s)
        with self.block("Color × Value"):
            sep = self.node("ShaderNodeSeparateColor"); self.set(sep.inputs[0], c)
            comb = self.node("ShaderNodeCombineColor")
            for i, ch in enumerate(("Red", "Green", "Blue")):
                self.set(comb.inputs[ch], self.mul(sep.outputs[i], s))
        return comb.outputs[0]
    def sepc(self, c):
        sep = self.node("ShaderNodeSeparateColor"); self.set(sep.inputs[0], c)
        return sep.outputs[0], sep.outputs[1], sep.outputs[2]
    def combc(self, r, g, b):
        comb = self.node("ShaderNodeCombineColor")
        self.set(comb.inputs[0], r); self.set(comb.inputs[1], g); self.set(comb.inputs[2], b)
        return comb.outputs[0]
    def lum(self, c):
        if self.compact: return self._auto("Luminance", self.vdot(c, (0.2126, 0.7152, 0.0722)))
        with self.block("Luminance"):
            r, g, b = self.sepc(c)
            return self.add(self.add(self.mul(r, 0.2126), self.mul(g, 0.7152)), self.mul(b, 0.0722))
    def gray2col(self, v):
        if self.compact: return v        # Blender turns a value into a grey by itself
        return self.combc(v, v, v)

    # ---- vector helpers
    def vmath(self, op, a, b=None, c=None, scale=None):
        if op == "POWER" and not _has_vector_power(): return self.vpow(a, b)
        nd = self.node("ShaderNodeVectorMath", operation=op)
        self.set(nd.inputs[0], a)
        if b is not None: self.set(nd.inputs[1], b)
        if c is not None: self.set(nd.inputs[2], c)
        if scale is not None: self.set(nd.inputs["Scale"], scale)
        return nd.outputs["Value"] if op in ("DOT_PRODUCT", "LENGTH", "DISTANCE") else nd.outputs["Vector"]
    def vpow(self, a, exponent):
        """Vector power for Blender 4.x and Goo Engine, whose Vector Math node has none: same result, one axis at a time."""
        parts = self.node("ShaderNodeSeparateXYZ"); self.set(parts.inputs[0], a)
        out = self.node("ShaderNodeCombineXYZ")
        for i in range(3): self.set(out.inputs[i], self.pw(parts.outputs[i], exponent[i]))
        return out.outputs[0]
    def vadd(s, a, b): return s.vmath("ADD", a, b)
    def vsub(s, a, b): return s.vmath("SUBTRACT", a, b)
    def vscale(s, a, k): return s.vmath("SCALE", a, scale=k)
    def vnorm(s, a): return s.vmath("NORMALIZE", a)
    def vdot(s, a, b): return s.vmath("DOT_PRODUCT", a, b)
    def vcross(s, a, b): return s.vmath("CROSS_PRODUCT", a, b)
    def sepxyz(self, v):
        nd = self.node("ShaderNodeSeparateXYZ"); self.set(nd.inputs[0], v)
        return nd.outputs[0], nd.outputs[1], nd.outputs[2]
    def combxyz(self, x, y, z):
        nd = self.node("ShaderNodeCombineXYZ"); self.set(nd.inputs[0], x); self.set(nd.inputs[1], y); self.set(nd.inputs[2], z)
        return nd.outputs[0]

    def rig_dir(self, use, fallback, probe_dir):
        """Light direction from the rig 'Light Direction' bone (geometry attribute SP_LightDir written by the
        gacha-setup 'SP - Light Vectors' GN modifier = unit vector TOWARD the light), like the original SP shaders.
        use=1 -> rig (fallback = 'Rig Light Dir' input when the mesh has no SP_LightDir), use=0 -> measured scene lights."""
        at = self.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name="SP_LightDir")
        v = at.outputs["Vector"]
        rig = self.mixv(self.gt(self.vmath("LENGTH", v), 0.001), fallback, v)
        return self.vnorm(self.mixv(use, probe_dir, rig))
    def sub_group(self, name, **inputs):
        nd = self.node("ShaderNodeGroup"); nd.node_tree = current().groups[name]
        for k, v in inputs.items(): self.set(nd.inputs[k], v)
        return nd
    def use(self, name, *same, **inputs):
        """Outputs of the group `name`. `same` lists the inputs passed through under the same name."""
        return self.sub_group(name, **{n: self.inp[n] for n in same}, **inputs).outputs
