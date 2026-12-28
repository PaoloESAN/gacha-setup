"""Silver Palace shader for EEVEE.

build_groups() creates the plain graphs. Extra parts (cornea, blush, neck, boots)
are spliced in afterwards, then layout.arrange() dresses each tree for reading.
"""
def builders():
    from . import rain, atmosphere, lighting, surfaces, skin, face, hair, eyes, outline
    from . import debug, effects, silk, glow, fur
    return (
        ("SP Atmosphere", atmosphere.build_atmosphere),
        ("SP Wet Surface", rain.build_rain),
        ("SP Light Probe", lighting.build_light_probe),
        ("SP Lighting", lighting.build_lighting),
        ("SP Rim Lighting", lighting.build_rim),
        ("SP Fabric", surfaces.build_fabric),
        ("SP Metal Studio", surfaces.build_metal_studio),
        ("SP Metal Matcap", surfaces.build_metal_matcap),
        ("SP Metal", surfaces.build_metal),
        ("SP Light Setup", surfaces.build_light_setup),
        ("SP Fabric Metal Mix", surfaces.build_mix),
        ("SP Surface Debug", debug.build_clothes),
        ("SP Silk", silk.build),
        ("SP Embers", effects.build_fire),
        ("SP Master Shader", surfaces.build_master),
        ("SP Skin Tone", skin.build_skin_tone),
        ("SP Skin Weather", skin.build_skin_weather),
        ("SP Skin Fresnel", skin.build_skin_fresnel),
        ("SP Skin Highlight", skin.build_skin_highlight),
        ("SP Skin Debug", debug.build_skin),
        ("SP Body Skin", skin.build_body_skin),
        ("SP Face SDF", face.build_face_sdf),
        ("SP Face Light", face.build_face_light),
        ("SP Face Shadow Color", face.build_face_shadow_color),
        ("SP Nose Shadow", face.build_nose_shadow),
        ("SP Face Debug", debug.build_face),
        ("SP Face", face.build_face),
        ("SP Lobe Shape", hair.build_lobe_shape),
        ("SP Hair Lobe", hair.build_lobe),
        ("SP Hair Menu Lights", hair.build_menu_lights),
        ("SP Hair Opacity", hair.build_opacity),
        ("SP Hair Strands", hair.build_strands),
        ("SP Hair Highlight Color", hair.build_highlight_color),
        ("SP Hair Sheen", hair.build_sheen),
        ("SP Hair Body", hair.build_hair_body),
        ("SP Hair Contrast", hair.build_hair_contrast),
        ("SP Hair Overcast", hair.build_overcast),
        ("SP Hair Debug", debug.build_hair),
        ("SP Hair", hair.build_hair),
        ("SP Eye Parallax", eyes.build_parallax),
        ("SP Iris", eyes.build_iris),
        ("SP Eye Debug", debug.build_eyes),
        ("SP Eyes", eyes.build_eyes),
        ("SP Outline", outline.build_outline),
        ("SP Gem Facets", effects.build_gems),
        ("SP Orb", glow.build_orb),
        ("SP Painted Light", glow.build_light),
        ("SP Fur", fur.build_fur),
        ("SP Energy Flow", glow.build_flow),
        ("SP Magic Water", glow.build_water),
        ("SP Burning Fluid", glow.build_fluid),
        ("SP Flames", glow.build_flames),
        ("SP Burning Hair", glow.build_hot_hair),
    )


def build_groups():
    """Build the groups this character does not have yet."""
    from .session import current
    groups = current().groups
    for name, builder in builders():
        if name not in groups:
            builder()


# The add-on imports this package when it starts: the control object is then checked at each save and load.
from . import rescue
rescue.register()
