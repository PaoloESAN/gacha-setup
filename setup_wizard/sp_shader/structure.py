"""Shared visual language: frame colours, socket panels and group descriptions.

Panels only wrap consecutive sockets and never reorder them. Material drivers
address inputs by index, so the order of the interface is part of the API.
"""
KINDS = {
    "INPUT":    (.30, .36, .44),   # coordinates, attributes, decoded textures
    "LIGHT":    (.62, .50, .22),   # light direction, sun, sky
    "SHADOW":   (.20, .22, .27),   # shadow masks and SDF
    "SHADING":  (.22, .42, .22),   # diffuse colour under light
    "SPECULAR": (.16, .42, .46),   # highlights and reflections
    "METAL":    (.44, .20, .14),   # conductors and matcap
    "RIM":      (.24, .32, .58),   # rim light
    "SKIN":     (.55, .30, .32),   # skin tints, blush
    "WEATHER":  (.14, .34, .52),   # rain and wetness
    "GRADE":    (.38, .26, .50),   # final colour response
    "ALPHA":    (.36, .36, .30),   # transparency and clipping
    "DEBUG":    (.18, .18, .18),   # diagnostic views, off when Debug = 0
    "OUTPUT":   (.40, .12, .20),
}

DESCRIPTIONS = {
    "SP Atmosphere": "Time of day and rain. Every value comes from the character's SP_Control object",
    "SP Color Response": "Final colour of every material: sun and sky tint, exposure, highlight compression",
    "SP Light Probe": "Light direction of the rig, plus the cast shadows received from SP_Sun",
    "SP Lighting": "Toon and soft diffuse lighting. Lit is the light/shade mask, Light the resulting colour",
    "SP Rim Lighting": "Light around the silhouette, separate for the lit and shaded sides",
    "SP Fabric": "Cloth, leather and plastic: diffuse colour and a soft highlight",
    "SP Metal": "Metals: a small built-in studio, a matcap and a little of the scene reflection",
    "SP Master Shader": "Clothes, metal and accessories. MRA = Metallic, Roughness, Ambient occlusion",
    "SP Metal Studio": "The studio reflected by the metals: sky, dark horizon, softbox and back light",
    "SP Metal Matcap": "Chrome picture read from the camera side, tinted by the metal",
    "SP Light Setup": "Light direction and colours, from the rig bone or from the scene",
    "SP Fabric Metal Mix": "Occlusion, felt and cloudy weather, then the choice between fabric and metal",
    "SP Surface Debug": "Diagnostic views, shown instead of the final colour when Debug is not 0",
    "SP Skin Tone": "Pale skin tone of the game, shared by the face and the body",
    "SP Skin Weather": "Keeps the skin warm under rain and in the outfit menu",
    "SP Skin Fresnel": "Coloured glow on the edges of the skin, one colour per side",
    "SP Skin Highlight": "Soft highlight of the scene lights on the skin",
    "SP Skin Debug": "Diagnostic views, shown instead of the final colour when Debug is not 0",
    "SP Face Light": "Turns the light toward the front of the face, as in the game",
    "SP Face Shadow Color": "Softer cast shadows, pink shadow border and skin glow",
    "SP Nose Shadow": "Warm tint of the small shadow under the nose",
    "SP Face Debug": "Diagnostic views, shown instead of the final colour when Debug is not 0",
    "SP Iris": "Iris: painted colour, light at the bottom, readable in shade",
    "SP Eye Debug": "Diagnostic views of the eyes, on the Color output only",
    "SP Hair Strands": "Directions of the strands, painted masks and jitter",
    "SP Hair Highlight Color": "Colours the highlight bands and tints them with the hair",
    "SP Hair Sheen": "Wide soft reflection of dark hair, and the overall highlight strength",
    "SP Hair Body": "Diffuse colour of the hair, edge and center light, then the highlights",
    "SP Hair Contrast": "Contrast between the locks, around their middle tone",
    "SP Hair Overcast": "Reflection of a grey sky on dark hair",
    "SP Body Skin": "Skin of the arms, legs and neck",
    "SP Face": "Face skin. The shadow shape is painted in the SDF map",
    "SP Face SDF": "Reads the painted face shadow for the current light direction",
    "SP Hair": "Hair: three highlight lobes along the strands, dark lines, soft fringe",
    "SP Hair Lobe": "One highlight band across the hair strands. Shift moves it, Width and Smooth shape it",
    "SP Hair Menu Lights": "Studio lights of the outfit menu. Both outputs are 0 outdoors",
    "SP Hair Opacity": "Painted transparency of the strands, fringe fade over the eyes and cut-out shadows",
    "SP Hair Debug": "Diagnostic views, shown instead of the final colour when Debug is not 0",
    "SP Lobe Shape": "Falloff of a highlight band around its centre",
    "SP Chin Shadow": "Under the chin, replaces the painted face shadow by the real shape",
    "SP Eyes": "Four eye layers chosen by Mode: 0 iris, 1 cornea, 2 iris ring, 3 lash shadow",
    "SP Cornea": "Moving reflection and painted catchlights of the eye surface",
    "SP Eye Parallax": "Shifts the iris texture with the camera to give it depth",
    "SP Wet Surface": "Rain: wet film, darkening and water beads",
    "SP Silk": "Tights and silk: weave density and off-axis sheen",
    "SP Embers": "Glowing embers on burnt cloth and skin",
    "SP Gem Facets": "Moving sparkle of cut stones",
    "SP Blush": "Blush on the cheeks and nose, placed in UV space",
    "SP Neck Blend": "Hides the seam between the face and body meshes",
    "SP Outline": "Colour of the outline hull",
}

# Group -> [(panel, first socket, closed)]. A panel runs up to the next first socket.
_WET = ("Rain", "Wet Mask", True)
_RIG = ("Light Direction", "Use Rig Light", True)
PANELS = {
    "SP Master Shader": [("Surface", "Base Color", False), ("Light Ramp", "Soft Blend", True),
                         ("Rim Light", "Rim Light Intensity", True), ("Fabric & Metal", "Spec Strength", True),
                         _RIG, _WET, ("Silk", "Silk Mix", True), ("Boot Leather", "Boot Leather", True)],
    "SP Body Skin": [("Surface", "Base Color", False), ("Terminator", "DividingLine Color", True),
                     ("Fresnel · Lit Side", "Fresnel Light Color", True), ("Fresnel · Shaded Side", "Fresnel Shade Color", True),
                     ("Highlight", "Specular", True), ("Shade", "Shade Tint", True), _RIG,
                     ("Shadow & Skin Tone", "Shadow Strength", True), _WET],
    "SP Face": [("Textures", "Base Color", False), ("Head Direction", "Head Forward", True),
                ("Shadow Edge", "SDF Smooth", True), ("Skin Glow & Highlight", "Substance Color", True),
                ("Shade", "Shade Tint", True), ("Rim Light", "Rim Light Intensity", True), _RIG,
                ("Skin Tone", "Skin Gain", True)],
    "SP Hair": [("Surface & Masks", "Base Color", False), ("Highlight · Base", "Base Color K", True),
                ("Highlight · Primary", "K1 On", True), ("Highlight · Secondary", "K2 On", True),
                ("Dark Lines", "Lines On", True), ("Highlight Tuning", "Jitter Scale", True),
                ("Transparency", "Transparency", True), ("Edge & Center Light", "Edge Strength", True),
                ("Shade", "Soft Blend Scale", True), ("Rim Light", "Rim Light Intensity", True),
                ("Highlight Tint", "Energy Conservation", True), _RIG, _WET],
    "SP Hair Lobe": [("Vectors", "Normal", False), ("Position", "Strand Shift", False), ("Shape", "Width", False)],
    "SP Eyes": [("Layer", "Mode", False), ("Textures", "Base Color", False), ("Caustic Textures", "Caustic", True),
                ("Face Shadow", "SDF", True), ("Caustic Light", "Light Roughness", True), ("Cornea", "Matcap Light", True),
                ("Shade", "Shade Tint", True), _RIG],
    "SP Outline": [("Surface", "Base Color", False), ("Fringe", "Transparency", True),
                   ("Color", "Darken", False), ("Power State", "Power State", True)],
    "SP Lighting": [("Light", "Normal", False), ("Ramp", "AO", False), ("Color", "Shade Tint", False),
                    ("Mask Override", "Lit Override", True), ("Response", "Shadow Strength", True)],
    "SP Rim Lighting": [("Vectors", "Normal", False), ("Light", "Key Color", False), ("Shape", "Rim Light Intensity", False)],
    "SP Metal": [("Surface", "Base Color", False), ("Light", "Light Dir", False), ("Studio Reflection", "Scene Reflection", True),
                 ("Matcap", "Matcap Mix", True)],
    "SP Wet Surface": [("Rain Textures", "Wet Mask", False), ("Vectors", "Normal", False), ("Surface", "Roughness", False)],
    "SP Silk": [("Silk", "Silk Mix", False), ("Surface", "Color", False)],
    "SP Cornea": [("Matcap", "Matcap", False), ("Catchlights", "Emission Tex", False)],
}

# Help shown when the mouse stays on a value.
_TIPS_FOR = ("SP Master Shader", "SP Fabric", "SP Metal", "SP Metal Studio", "SP Metal Matcap", "SP Light Setup", "SP Fabric Metal Mix",
             "SP Body Skin", "SP Face", "SP Hair", "SP Eyes")
TIPS = {
    "Base Color": "Color texture (_D)",
    "Alpha": "Alpha of the color texture",
    "Clip": "The surface is hidden where Alpha is below this value",
    "Normal": "Normal map, already converted to a direction",
    "MRA": "Mask texture. Red = metal, green = roughness, blue = ambient occlusion",
    "Metallic Scale": "Multiplies the metal mask. 0 = no metal at all",
    "Roughness Bias": "Added to the roughness. Below 0 = shinier, above 0 = more matte",
    "Soft Blend": "0 = hard anime shadow, 1 = soft shading",
    "Ramp Threshold": "Where light turns into shade. Higher = more shade",
    "Ramp Softness": "Blur of the border between light and shade",
    "Shade Tint": "Color of the shaded side",
    "Fill": "Brightness of the shaded side",
    "Reference Intensity": "Light strength seen as normal brightness. Best left alone",
    "Rim Light Intensity": "Rim light on the lit side",
    "Rim Shade Intensity": "Rim light on the shaded side",
    "Rim Exponent": "Higher = thinner rim light",
    "Rim Color": "Color of the rim light",
    "Spec Strength": "Highlight on cloth and leather",
    "Highlight Tint": "0 = white highlights, 1 = highlights in the color of the cloth",
    "Satin": "Extra shine of smooth fabrics. Rough wool stays matte",
    "Metal Reflection": "Brightness of the metal reflections",
    "Volume": "How much the folds and shapes stand out",
    "Felt": "1 = felt, as on the hats",
    "Emission": "Light given off by the surface",
    "Use Rig Light": "1 = the 'Light Direction' bone of the rig, 0 = the scene lights",
    "Rig Light Dir": "Light direction used when the mesh does not get one from the rig",
    "Shadow Strength": "Strength of the shadows cast by SP_Sun",
    "Debug": "0 = normal render. 1 to 12 and 20 to 28 show one step of the shader",
    "Wet Mask": "Rain texture: where water stays",
    "Wet Alpha": "Alpha of the rain texture: how much the fabric soaks",
    "Drop Scale": "Size of the water beads",
    "Drop Seed": "Changes the position of the water beads",
    "Drop Random Mask": "Higher = fewer water beads",
    "Wet Roughness": "Roughness of wet areas. Lower = shinier",
    "Silk Mix": "0 = no silk, 1 = full silk effect",
    "Silk Light": "Silk effect on the lit side",
    "Silk Shade": "Silk effect on the shaded side",
    "Silk Detail": "Weave texture of the silk",
    "Silk Tint": "Color of the silk sheen",
    "Silk Width": "Higher = wider sheen",
    # skin
    "LB Mask": "Mask texture. Red = where the shading is soft instead of a hard anime shadow",
    "DividingLine Color": "Color of the line between light and shade",
    "Light Offset": "Where the light side begins",
    "Shade Offset": "Where the shaded side begins",
    "Width Hard": "Value kept from the game, not used",
    "Fresnel Light Color": "Edge glow on the lit side: color",
    "Fresnel Light Strength": "Edge glow on the lit side: strength",
    "Fresnel Light Width": "Edge glow on the lit side. Higher = thinner",
    "Fresnel Light Smooth": "Edge glow on the lit side: blur",
    "Fresnel Shade Color": "Edge glow on the shaded side: color",
    "Fresnel Shade Strength": "Edge glow on the shaded side: strength",
    "Fresnel Shade Width": "Edge glow on the shaded side. Higher = thinner",
    "Fresnel Shade Smooth": "Edge glow on the shaded side: blur",
    "Specular": "Strength of the skin highlight",
    "Roughness": "Lower = shinier",
    "Shadow Specular Intensity": "How much of the highlight remains in shade",
    "Skin Gain": "Brightness of the skin. Use the same value on face and body",
    "Skin Desat": "Higher = paler skin. Use the same value on face and body",
    "Shade Desat": "How much the paler skin also applies in shade",
    # face
    "SDF": "Painted shadow map (_SDF)",
    "SDF Flipped": "The same map, mirrored for the other side of the face",
    "Center Mask": "Mask of the eye and nose area",
    "Shadow Fade": "Softens the cast shadows around the eyes",
    "DynAO": "Painted skin glow of the cheeks (_DynAO)",
    "Head Forward": "Direction the face looks at. Set by the rig",
    "Head Right": "Direction of the right ear. Set by the rig",
    "SDF Smooth": "Blur of the painted shadow",
    "Terminator Color": "Color of the line between light and shade",
    "Terminator Blend": "Higher = thinner line",
    "Substance Color": "Color of the skin glow",
    "SSS Strength": "Strength of the skin glow",
    "Highlight Light": "Nose highlight in light",
    "Highlight Shade": "Nose highlight in shade",
    "Flip Side": "Not used",
    "Front Bias": "0 = real light direction, higher = the face stays lit from the front",
    # hair
    "Aniso Mask": "Painted masks of the highlight bands (_AnisoMask)",
    "Prom Mask": "Not used",
    "Jitter1": "Noise that breaks up the secondary band",
    "Jitter2": "Noise that breaks up the primary band",
    "Lines Tex": "Texture of the dark lines",
    "Base Color K": "Base band: color", "Base Width": "Base band: width", "Base Smooth": "Base band. Higher = sharper", "Base Shift": "Base band: moves it along the hair",
    "K1 On": "Primary band: 0 = off, 1 = on", "K1 Edge Color": "Primary band: color of the edge", "K1 Inner Color": "Primary band: color of the core",
    "K1 Width": "Primary band: width", "K1 Smooth": "Primary band. Higher = sharper", "K1 Shift": "Primary band: moves it along the hair",
    "K1 Inner Width": "Primary band: width of the core", "K1 Inner Smooth": "Primary band: sharpness of the core", "K1 Jitter": "Primary band: how broken up it is",
    "K2 On": "Secondary band: 0 = off, 1 = on", "K2 Color": "Secondary band: color", "K2 Width": "Secondary band: width", "K2 Smooth": "Secondary band. Higher = sharper",
    "K2 Shift": "Secondary band: moves it along the hair", "K2 Jitter": "Secondary band: how broken up it is",
    "Lines On": "Dark lines: 0 = off, 1 = on", "Lines Color": "Dark lines: color", "Lines Width": "Dark lines: width", "Lines Smooth": "Dark lines. Higher = sharper",
    "Lines Shift": "Dark lines: moves them along the hair",
    "Jitter Scale": "Jitter of all the bands together", "Spec Gain": "Strength of all the bands together",
    "Strand Mask": "Painted mask of the strands", "Base Detail": "Normal map detail in the base band",
    "K1 Correction": "Primary band. Higher = smoother, ignores the normal map", "K2 Correction": "Secondary band. Higher = smoother, ignores the normal map",
    "Silk": "Wide soft sheen on dark hair", "Strand Contrast": "Contrast between the locks",
    "Transparency": "1 = painted transparent tips, 0 = solid hair", "Fringe": "Extra transparency of the fringe over the eyes",
    "Brow Light": "Opacity of the tips in light", "Brow Shade": "Opacity of the tips in shade",
    "Edge Strength": "Brighter edges of the locks", "Edge Width": "Width of the brighter edges", "Center Strength": "Brighter middle of the locks",
    "Soft Blend Scale": "0 = hard anime shadow, 1 = follows the mask",
    "Energy Conservation": "Darkens the hair where the highlight is", "Spec Tint": "How much the hair color tints the highlights",
    "Tint Gain": "Brightness of that tint", "Light Hair Damp": "Calms the highlights on pale hair",
    # eyes
    "Mode": "Layer of the eye. 0 = iris, 1 = cornea, 2 = iris ring, 3 = lash shadow",
    "Emission Tex": "Painted catchlights", "Matcap": "Picture of the moving reflection", "Matcap Alpha": "Alpha of that picture",
    "Caustic": "Mask of the light at the bottom of the iris", "Caustic Tint": "Color of that light",
    "Caustic Light Strength": "Light at the bottom of the iris, when lit", "Caustic Shade Strength": "Light at the bottom of the iris, in shade",
    "Caustic Add": "Overall strength of that light",
    "Tangent Light": "Not used", "Light Roughness": "Not used", "Shade Roughness": "Not used",
    "Matcap Light": "Moving reflection, when lit", "Matcap Shade": "Moving reflection, in shade",
    "Opacity": "Opacity of the reflection and of the iris ring", "Emissive Add": "Strength of the painted catchlights",
}
_TIPS_ONLY = {("SP Face", "Specular"): "Texture: red = dot on the tip of the nose", ("SP Hair", "Base Detail"): "Normal map detail in the base band"}


def colour(kind, title=""):
    return KINDS["OUTPUT" if title == "Output" else kind or "SHADING"]


def darker(rgb):
    return tuple(c * .68 for c in rgb)


def _items(tree, kind):
    return [i for i in tree.interface.items_tree if i.item_type == kind]


def _order(tree):
    return [(i.in_out, i.identifier) for i in _items(tree, "SOCKET")]


def remove_panels(tree):
    if "_sp_group" not in tree:
        return
    for panel in _items(tree, "PANEL"):
        tree.interface.remove(panel, move_content_to_parent=True)


def panel_count(tree):
    """Panels the group has, or will have once it is laid out itself."""
    names = {i.name for i in _items(tree, "SOCKET") if i.in_out == "INPUT"}
    planned = sum(first in names for _, first, _ in PANELS.get(tree.get("_sp_group"), ()))
    return len(_items(tree, "PANEL")) or planned


def add_panels(tree):
    name = tree.get("_sp_group")
    tree.description = DESCRIPTIONS.get(name, "") if name else tree.description
    if name in _TIPS_FOR:
        for socket in _items(tree, "SOCKET"):
            if socket.in_out == "INPUT":
                socket.description = _TIPS_ONLY.get((name, socket.name)) or TIPS.get(socket.name, "")
    spec = PANELS.get(name)
    if not spec:
        return
    before = _order(tree)
    starts = {first: (title, closed) for title, first, closed in spec}
    panel = None
    for socket in [i for i in _items(tree, "SOCKET") if i.in_out == "INPUT"]:
        if socket.name in starts:
            title, closed = starts[socket.name]
            panel = tree.interface.new_panel(title, default_closed=closed)
        if panel:
            tree.interface.move_to_parent(socket, panel, len(panel.interface_items))
    if _order(tree) != before:
        raise RuntimeError(f"{name}: panels must keep the socket order used by the drivers")
