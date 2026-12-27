"""Sort the nodes of a character material into frames, from the textures they carry."""
import json
from collections import defaultdict

SHADER, OUTPUT = "Silver Palace Shader", "Output"
KINDS = {SHADER: "SHADING", OUTPUT: "OUTPUT", "Coordinates": "INPUT", "Base Color": "SHADING", "Surface Masks": "INPUT",
         "Normal": "RIM", "Face Shadow Map": "SHADOW", "Head Direction": "LIGHT", "Rain Mask": "WEATHER",
         "Strand Details": "SPECULAR", "Eye Light Maps": "LIGHT", "Matcap": "METAL", "Iris Parallax": "INPUT",
         "Silk Weave": "SPECULAR", "Embers": "METAL", "Gems": "SPECULAR", "Gem Core": "LIGHT",
         "Boot Leather": "SKIN", "Equipment Visibility": "ALPHA", "Material Setup": "INPUT",
         "Animated Effect": "LIGHT", "Fur": "ALPHA"}
TEXTURES = {"BaseMap": "Base Color", "Noise Map": "Base Color",
            "MRA Map": "Surface Masks", "Skin Mask": "Surface Masks", "Lighting Blend Mask": "Surface Masks",
            "SpecularMask": "Surface Masks", "PromotionMask": "Surface Masks", "DynamicallyAO": "Surface Masks",
            "SDF Specular Map": "Surface Masks", "NormalMap": "Normal", "Normal": "Normal",
            "Detail NormalMap": "Silk Weave", "SDF Shadow Map": "Face Shadow Map", "SDF Flipped": "Face Shadow Map",
            "Wet Mask": "Rain Mask", "Jitter K1/K2a": "Strand Details", "Jitter2": "Strand Details", "Lines": "Strand Details",
            "EmissiveMap": "Eye Light Maps", "Caustic Texture": "Eye Light Maps", "Matcap": "Matcap", "Central Tex": "Gem Core",
            "Emissive Fire Mask": "Embers", "Distortion Map": "Embers", "Crystal Mask": "Gems", "Crystal Sparkle Map": "Gems", "Fur Pattern": "Fur", "Base Texture": "Fur",
            "Energy Mask": "Animated Effect", "Energy Pattern": "Animated Effect"}
GROUPS = {"SP Embers": "Embers", "SP Gem Facets": "Gems", "SP Eye Parallax": "Iris Parallax", "SP Fur": "Fur",
          **{"SP " + name: "Animated Effect" for name in ("Orb", "Energy Flow", "Painted Light", "Magic Water", "Burning Fluid", "Flames", "Burning Hair")}}
ATTRIBUTES = {"SP_HeadFwd": "Head Direction", "SP_HeadRight": "Head Direction",
              "SP_RestMeters": "Boot Leather", "SP_KeepGlove": "Equipment Visibility", "SP_ArmGear": "Equipment Visibility"}
# Labels written by early versions, translated when an older scene is upgraded.
ENGLISH = {"Munin • cuir des bottines": "Boot Leather Mask", "Cuir noir violacé": "Dark Purple Leather",
           "Bottines • Satin": "Boots · Satin", "Bottines • Spec Strength": "Boots · Spec Strength",
           "Bottines • Roughness Bias": "Boots · Roughness Bias", "Densité du tissage": "Weave Density",
           "Face projection • UV1": "Face UV (UV1)"}
NAMES = {"SP_HeadFwd": "Head Forward", "SP_HeadRight": "Head Right", "SP_RestMeters": "Rest Position",
         "SP_KeepGlove": "Left Glove Mask", "SP_ArmGear": "Arm Gear Mask"}


def _seed(node):
    if node.get("sp_follow_clip") or node.type == "EMISSION":
        return OUTPUT
    if node.type == "TEX_IMAGE":
        return TEXTURES.get(node.label, "Base Color" if node.name == "SP_BaseMap" else None)
    if node.type == "GROUP" and node.node_tree:
        return GROUPS.get(node.node_tree.get("_sp_group"), SHADER)
    if node.type == "ATTRIBUTE":
        return ATTRIBUTES.get(node.attribute_name)
    if node.type in {"OUTPUT_MATERIAL", "MIX_SHADER", "ADD_SHADER"}:
        return OUTPUT
    if node.type == "NEW_GEOMETRY":
        return "Matcap" if any(l.to_node.type == "VECT_TRANSFORM" for l in node.outputs["Normal"].links) else "Normal"
    if node.type == "NORMAL_MAP":
        return "Normal"
    if node.type == "RGBTOBW" or node.label in {"Densité du tissage", "Weave Density"}:
        return "Silk Weave"


def assign(tree):
    after, before = defaultdict(set), defaultdict(set)
    for link in tree.links:
        after[link.from_node.name].add(link.to_node.name)
        before[link.to_node.name].add(link.from_node.name)
    title = {}
    for node in tree.nodes:
        node.label = ENGLISH.get(node.label, node.label)
        if node.type == "ATTRIBUTE" and not node.label:
            node.label = NAMES.get(node.attribute_name, "")
        elif node.type == "UVMAP" and not node.label:
            node.label = f"Texture UV ({node.uv_map})"
        found = _seed(node)
        if found:
            title[node.name] = found
    # Everything computed from the rest position or the glove mask belongs together.
    for start, name in list(title.items()):
        if name in {"Boot Leather", "Equipment Visibility"}:
            todo = [start]
            while todo:
                for target in after[todo.pop()]:
                    if target not in title:
                        title[target] = name
                        todo.append(target)
    changed = True
    while changed:                       # helpers join the frame they feed
        changed = False
        for node in tree.nodes:
            if node.name not in title and node.type != "UVMAP":
                feeds = {title.get(n) for n in after[node.name]}
                if len(feeds) == 1 and not feeds & {None, SHADER}:
                    title[node.name] = feeds.pop()
                    changed = True
    changed = True
    while changed:                       # decoders stay beside their texture
        changed = False
        for node in tree.nodes:
            if node.name not in title and node.type != "UVMAP":
                source = next((title[n] for n in sorted(before[node.name]) if n in title), None)
                if source and source != SHADER:
                    title[node.name] = source
                    changed = True
    for node in tree.nodes:
        node["sp_section"] = title.get(node.name, "Coordinates" if node.type == "UVMAP" else "Material Setup")
    tree["sp_sections"] = json.dumps({t: KINDS[t] for t in set(title.values()) | {"Coordinates", "Material Setup"}})
