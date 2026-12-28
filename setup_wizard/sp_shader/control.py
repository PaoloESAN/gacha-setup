"""SP_Control: one empty holding the user-facing switches; drivers push them into every SP node-group input (non-destructive, animatable)."""
from .session import current
from .special_parts import OPTIONAL_GEAR

PROPS = {
         "SP_Hair_Transparency": (True, "Let the hair strands be see-through. Cut-outs stay visible either way"),
         "SP_Fringe": (0.17, "Extra transparency of the strands in front of the eyes"),
         "SP_Rain": (0.0, "Outdoor rain. 0 = dry and sunny, 1 = rain and overcast sky"),
         "SP_Residual_Wetness": (0.0, "Water left after the rain. Also works in clear weather"),
         "SP_Drops": (1.0, "Visibility of the droplets on wet surfaces"),
         "SP_Daylight": (1.0, "0 = outfit menu lighting, 1 = outdoors with adjustable hour"),
         "SP_Hour": (16.0, "Hour from 0 to 24. Drives the sun and sky colours. Use the Light Direction bone for the direction"),
         "SP_Rim_Gain": (1.0, "Rim light intensity"),
         "SP_Show_Gauntlet": (0.0, "Metal layer on the glove that stays when the combat gear is hidden"),
         "SP_Show_Equip": (0.0, "Show the combat gear"),
         "SP_Show_Mask": (0.0, "Show the mask"),
         "SP_Power_State": (0.0, "Red 'power state' look (PowerOutlineColor / PowerRimlight MI params) seen during ultimates in the reference footage"),
         "SP_Use_Rig_Light": (1.0, "1 = NPR light direction from the rig 'Light Direction' bone (gacha-setup convention, default); 0 = probe direction (scene measurement only with SP_PROBE=measured)"),
         "SP_Key_Intensity": (3.0, "Key light intensity of the NPR lighting (rig probe); calibrated menu value 3.0"),
         "SP_Ambient": (0.15, "Ambient / fill level of the NPR lighting (rig probe); calibrated menu value 0.15"),
         "SP_Cast_Shadows": (1.0, "1 = cast shadows from SP_Sun (needs scene lights: Rendered, or Material Preview with 'Scene Lights' and 'Scene World'); 0 = SDF/toon only (lightest)"),
         "SP_Shadow_Ref": (2.6, "SP_Sun strength used to normalise the cast-shadow visibility (keep equal to SP_Sun strength)"),
         "SP_Exposure": (0.0, "Exposure offset in stops applied inside the SP shaders (use SP Post Processing for the global one)")}

def get_control():
    return current().control


def initialize(ob, character, reset=False):
    for k, (v, doc) in PROPS.items():
        if k == "SP_Show_Mask" and character not in OPTIONAL_GEAR:
            v = 1.0
            if k in ob and "_sp_parts" not in ob:      # older files kept 0 here but always showed the mask
                ob[k] = v
        if k not in ob or reset:
            ob[k] = v
        limits = {}
        if not isinstance(v, bool):
            maximum = {"SP_Hour": 24.0, "SP_Rim_Gain": 3.0, "SP_Exposure": 5.0,
                       "SP_Key_Intensity": 10.0, "SP_Shadow_Ref": 20.0}.get(k, 1.0)
            limits = dict(min=-5.0 if k == "SP_Exposure" else 0.0, max=maximum)
        ob.id_properties_ui(k).update(description=doc, default=v, **limits)
    ob["_sp_character"] = character
    ob.hide_viewport = True
    ob.hide_render = True
    ob.use_fake_user = True      # losing this object turns the character dark purple
    ob.empty_display_size = 0.05

def drive(nt, node, input_name, prop, scale=1.0, offset=0.0, expr=None):
    """add driver on nt.nodes[node].inputs[input_name].default_value from SP_Control[prop]"""
    sock = node.inputs[input_name]
    fc = sock.driver_add("default_value")
    d = fc.driver; d.type = "SCRIPTED"
    v = d.variables.new(); v.name = "p"; v.type = "SINGLE_PROP"
    v.targets[0].id = get_control(); v.targets[0].data_path = f'["{prop}"]'
    d.expression = expr or (f"p*{scale}+{offset}" if (scale != 1.0 or offset != 0.0) else "p")
    return fc

def wire_materials(mats_by_kind):
    """mats_by_kind: iterable of (material, kind). Adds the SP_Control drivers."""
    n = 0
    gear = get_control().get("_sp_character") in OPTIONAL_GEAR
    for mat, kind in mats_by_kind:
        nt = mat.node_tree
        for nd in list(nt.nodes):
            if nd.bl_idname != "ShaderNodeGroup" or not nd.node_tree: continue
            gname = nd.node_tree.get("_sp_group")
            if gname in ("SP Master Shader", "SP Face", "SP Hair", "SP Eyes") and "Use Rig Light" in nd.inputs:
                drive(nt, nd, "Use Rig Light", "SP_Use_Rig_Light"); n += 1
            if gname in ("SP Hair", "SP Outline") and "_Hair" in mat.name:
                drive(nt, nd, "Transparency", "SP_Hair_Transparency")
            if "_Hair01_A02" in mat.name and gname in ("SP Hair", "SP Outline"):
                drive(nt,nd,"Fringe","SP_Fringe")
            if gear and "_Equip01_" in mat.name and gname in ("SP Master Shader","SP Outline"):
                # The glove shares an atlas with the optional arm armour.
                attr = nt.nodes.new("ShaderNodeAttribute")
                attr.attribute_name = "SP_KeepGlove"
                show = nt.nodes.new("ShaderNodeMix")
                show.data_type = "FLOAT"
                nt.links.new(attr.outputs["Fac"],show.inputs[0])
                drive(nt, show, 2, "SP_Show_Equip")
                drive(nt, show, 3, "SP_Show_Gauntlet")
                if gname == "SP Outline":
                    nt.links.new(show.outputs[0],nd.inputs["Visible"])
                else:
                    clip = nt.nodes.new("ShaderNodeMath")
                    clip.operation = "MULTIPLY_ADD"
                    nt.links.new(show.outputs[0],clip.inputs[0])
                    clip.inputs[1].default_value = -1.6667
                    clip.inputs[2].default_value = 2.0
                    nt.links.new(clip.outputs[0],nd.inputs["Clip"])
                    for other in nt.nodes:      # lights of a hidden part are hidden too
                        if other.get("sp_follow_clip"): nt.links.new(clip.outputs[0], other.inputs[1])
                n += 1
            if gear and "_Body01_C" in mat.name and gname == "SP Outline":
                tubes = nt.nodes.new("ShaderNodeAttribute")
                tubes.attribute_name = "SP_ArmGear"
                show = nt.nodes.new("ShaderNodeMix")
                show.data_type = "FLOAT"
                nt.links.new(tubes.outputs["Fac"], show.inputs[0])
                show.inputs[2].default_value = 1.0
                drive(nt, show, 3, "SP_Show_Equip")
                nt.links.new(show.outputs[0], nd.inputs["Visible"])
            if "_Mask01_" in mat.name and gname == "SP Master Shader":
                drive(nt, nd, "Clip", "SP_Show_Mask", expr="0.3333+(1-p)*1.6667"); n += 1
            if "_Mask01_" in mat.name and gname == "SP Outline":
                drive(nt, nd, "Visible", "SP_Show_Mask", expr="p"); n += 1
            if gname == "SP Outline":
                drive(nt, nd, "Power State", "SP_Power_State"); n += 1
    return n
