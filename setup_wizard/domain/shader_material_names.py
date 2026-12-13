# Author: michael-gh1


# Durin-specific eye materials (Durin only). The Pupil mesh uses two dedicated
# materials so the eyes are easy to find and toggle:
# - Slot 0: dark base eyes (New Pupil copy with PupilaTodo).
# - Slot 1: normal/special eyes (New Pupil copy with the Hair diffuse texture
#   wired directly to the shader's Diffuse Color).
# They keep the 'HoYoverse - ' prefix so outline creation and the other
# prefix-based pipeline steps keep treating them as shader materials.
DURIN_DARK_EYE_MATERIAL_NAME = 'HoYoverse - Durin Dark Eye'
DURIN_NORMAL_EYE_MATERIAL_NAME = 'HoYoverse - Durin Normal Eye'
DURIN_EYE_MATERIAL_NAMES = (DURIN_DARK_EYE_MATERIAL_NAME, DURIN_NORMAL_EYE_MATERIAL_NAME)


class ShaderMaterialNames:
    EMISSIVE_TEMPLATE_MATERIAL_NAME = 'HoYoverse - HELPER Template'
    MATERIAL_PREFIX = ''
    MATERIAL_PREFIX_AFTER_RENAME = ''
    BODY = ''
    BODY1 = ''
    BODY2 = ''
    BODY3 = ''
    BODY_TRANS = ''
    BODY2_TRANS = ''
    BROW = ''
    DRESS = ''
    EFFECT = ''
    EFFECT_HAIR = ''
    GAUNTLET = ''
    GLASS = ''
    GLASS_EFF = ''
    HELMET = ''
    HELMET_EMO = ''
    LEATHER = ''
    HAIR = ''
    FACE = ''
    EYESHADOW = ''
    OUTLINES = ''
    NIGHT_SOUL_OUTLINES_SUFFIX = 'Night Soul Outlines'
    NIGHT_SOUL_OUTLINES = ''
    PUPIL = ''
    NEW_PUPIL = ''
    HIGHLIGHT = ''
    RIBBON = ''
    SKILLOBJ = f'{MATERIAL_PREFIX}SkillObj'
    SKIRT = ''
    STAR_CLOAK = ''
    STOCKINGS = ''
    VEILSHADOW = ''
    VFX = ''
    # HSR
    WEAPON = ''
    WEAPON01 = ''
    WEAPON02 = ''
    WEAPON_TRANS = ''  # Serval
    HANDBAG = ''  # Sampo
    KENDAMA = ''  # Sparkle
    COAT = ''  # Feixiao
    # HSR: StellarToon
    BASE = ''
    BASE_OUTLINES = ''
    HAIR_OUTLINES = ''
    FACE_OUTLINES = ''
    WEAPON_OUTLINES = ''
    # PGR
    ALPHA = ''
    EYE = ''
    FACE = ''
    HAIR = ''
    MAIN = ''
    OUTLINES = ''
    BODY = ''
    XDEFAULTMATERIAL = ''
    CHIBIFACE = ''

class V2_FestivityGenshinImpactMaterialNames(ShaderMaterialNames):
    MATERIAL_PREFIX = 'miHoYo - Genshin '
    MATERIAL_PREFIX_AFTER_RENAME = 'miHoYo - '
    BODY = f'{MATERIAL_PREFIX}Body'
    BODY1 = f'{MATERIAL_PREFIX}Body1'
    BODY2 = f'{MATERIAL_PREFIX}Body2'
    DRESS = f'{MATERIAL_PREFIX}Dress'
    EFFECT = f'{MATERIAL_PREFIX}Effect'
    EFFECT_HAIR = f'{MATERIAL_PREFIX}EffectHair'
    GAUNTLET = f'{MATERIAL_PREFIX}Gauntlet'
    GLASS = f'{MATERIAL_PREFIX}Glass'
    HAIR = f'{MATERIAL_PREFIX}Hair'
    HELMET = f'{MATERIAL_PREFIX}Helmet'
    HELMET_EMO = f'{MATERIAL_PREFIX}HelmetEmo'
    LEATHER = f'{MATERIAL_PREFIX}Leather'
    FACE = f'{MATERIAL_PREFIX}Face'
    OUTLINES = f'{MATERIAL_PREFIX}Outlines'
    PUPIL = f'{MATERIAL_PREFIX}Pupil'
    NEW_PUPIL = f'{MATERIAL_PREFIX}New Pupil'
    HIGHLIGHT = f'{MATERIAL_PREFIX}Highlight'
    SKILLOBJ = f'{MATERIAL_PREFIX}SkillObj'
    SKIRT = f'{MATERIAL_PREFIX}Skirt'


class V3_BonnyFestivityGenshinImpactMaterialNames(ShaderMaterialNames):
    MATERIAL_PREFIX = 'HoYoverse - Genshin '
    MATERIAL_PREFIX_AFTER_RENAME = 'HoYoverse - '
    WEAPON = f'{MATERIAL_PREFIX}Weapons'
    BODY = f'{MATERIAL_PREFIX}Body'
    BODY1 = f'{MATERIAL_PREFIX}Body1'
    BODY2 = f'{MATERIAL_PREFIX}Body2'
    BROW = f'{MATERIAL_PREFIX}Brow'
    DRESS = f'{MATERIAL_PREFIX}Dress'
    EFFECT = f'{MATERIAL_PREFIX}Effect'
    EFFECT_HAIR = f'{MATERIAL_PREFIX}EffectHair'
    GAUNTLET = f'{MATERIAL_PREFIX}Gauntlet'
    GLASS = f'{MATERIAL_PREFIX}Glass'
    HAIR = f'{MATERIAL_PREFIX}Hair'
    HELMET = f'{MATERIAL_PREFIX}Helmet'
    HELMET_EMO = f'{MATERIAL_PREFIX}HelmetEmo'
    LEATHER = f'{MATERIAL_PREFIX}Leather'
    FACE = f'{MATERIAL_PREFIX}Face'
    OUTLINES = f'{MATERIAL_PREFIX}Outlines'
    PUPIL = f'{MATERIAL_PREFIX}Pupil'
    NEW_PUPIL = f'{MATERIAL_PREFIX}New Pupil'
    HIGHLIGHT = f'{MATERIAL_PREFIX}Highlight'
    SKILLOBJ = f'{MATERIAL_PREFIX}SkillObj'
    SKIRT = f'{MATERIAL_PREFIX}Skirt'


class V4_PrimoToonGenshinImpactMaterialNames(V3_BonnyFestivityGenshinImpactMaterialNames):
    MATERIAL_PREFIX = 'HoYoverse - Genshin '
    MATERIAL_PREFIX_AFTER_RENAME = 'HoYoverse - '
    GLASS = f'{MATERIAL_PREFIX}Glass'
    GLASS_EFF = f'{MATERIAL_PREFIX}Glass_Eff'
    LEATHER = f'{MATERIAL_PREFIX}Leather'
    SKILLOBJ = f'{MATERIAL_PREFIX}SkillObj'
    VFX = f'{MATERIAL_PREFIX}VFX'
    NIGHT_SOUL_OUTLINES_SUFFIX = 'Night Soul Outlines'
    NIGHT_SOUL_OUTLINES = f'{MATERIAL_PREFIX}{NIGHT_SOUL_OUTLINES_SUFFIX}'
    STAR_CLOAK = f'{MATERIAL_PREFIX}StarCloak'


class V1_HoYoToonGenshinImpactMaterialNames(V3_BonnyFestivityGenshinImpactMaterialNames):
    MATERIAL_PREFIX = 'HoYoverse - Genshin '
    MATERIAL_PREFIX_AFTER_RENAME = 'HoYoverse - '
    GLASS = f'{MATERIAL_PREFIX}Glass'
    GLASS_EFF = f'{MATERIAL_PREFIX}Glass_Eff'
    LEATHER = f'{MATERIAL_PREFIX}Leather'
    RIBBON = f'{MATERIAL_PREFIX}Ribbon'
    SKILLOBJ = f'{MATERIAL_PREFIX}SkillObj'
    VEILSHADOW = f'{MATERIAL_PREFIX}VeilShadow'
    VFX = f'{MATERIAL_PREFIX}VFX'
    NIGHT_SOUL_OUTLINES_SUFFIX = 'Night Soul Outlines'
    NIGHT_SOUL_OUTLINES = f'{MATERIAL_PREFIX}{NIGHT_SOUL_OUTLINES_SUFFIX}'
    STAR_CLOAK = f'{MATERIAL_PREFIX}StarCloak'
    STOCKINGS = f'{MATERIAL_PREFIX}Stockings'


class Nya222HonkaiStarRailShaderMaterialNames(ShaderMaterialNames):
    MATERIAL_PREFIX = 'HSR - '
    MATERIAL_PREFIX_AFTER_RENAME = 'HSR - '
    BODY = f'{MATERIAL_PREFIX}Body'
    BODY1 = f'{MATERIAL_PREFIX}Body1'
    BODY2 = f'{MATERIAL_PREFIX}Body2'
    BODY3 = f'{MATERIAL_PREFIX}Body3'
    BODY_TRANS = f'{MATERIAL_PREFIX}Body_Trans'
    BODY2_TRANS = f'{MATERIAL_PREFIX}Body2_Trans'
    HAIR = f'{MATERIAL_PREFIX}Hair'
    FACE = f'{MATERIAL_PREFIX}Face'
    EYESHADOW = f'{MATERIAL_PREFIX}EyeShadow'
    OUTLINES = f'{MATERIAL_PREFIX}Outlines'
    WEAPON = f'{MATERIAL_PREFIX}Weapon'
    WEAPON1 = f'{MATERIAL_PREFIX}Weapon1'
    WEAPON01 = f'{MATERIAL_PREFIX}Weapon01'
    WEAPON02 = f'{MATERIAL_PREFIX}Weapon02'
    HANDBAG = f'{MATERIAL_PREFIX}Handbag'
    KENDAMA = f'{MATERIAL_PREFIX}Kendama'  # Sparkle
    COAT = f'{MATERIAL_PREFIX}Coat'  # Feixiao


class StellarToonShaderMaterialNames(ShaderMaterialNames):
    # Shader Materials
    MATERIAL_PREFIX = 'StellarToon - '
    MATERIAL_PREFIX_AFTER_RENAME = 'StellarToon - '
    BASE = f'{MATERIAL_PREFIX}Base'
    HAIR = f'{MATERIAL_PREFIX}Hair'
    FACE = f'{MATERIAL_PREFIX}Face'
    WEAPON = f'{MATERIAL_PREFIX}Weapon'
    BASE_OUTLINES = f'{MATERIAL_PREFIX}Base Outlines'
    OUTLINES = BASE_OUTLINES
    HAIR_OUTLINES = f'{MATERIAL_PREFIX}Hair Outlines'
    FACE_OUTLINES = f'{MATERIAL_PREFIX}Face Outlines'
    WEAPON_OUTLINES = f'{MATERIAL_PREFIX}Weapon Outlines'

    # Game Materials
    BODY = f'{MATERIAL_PREFIX}Body'
    BODY1 = f'{MATERIAL_PREFIX}Body1'
    BODY2 = f'{MATERIAL_PREFIX}Body2'
    BODY3 = f'{MATERIAL_PREFIX}Body3'
    BODY_TRANS = f'{MATERIAL_PREFIX}Body_Trans'
    BODY2_TRANS = f'{MATERIAL_PREFIX}Body2_Trans'
    HAIR = f'{MATERIAL_PREFIX}Hair'
    FACE = f'{MATERIAL_PREFIX}Face'
    EYESHADOW = f'{MATERIAL_PREFIX}EyeShadow'
    WEAPON = f'{MATERIAL_PREFIX}Weapon'
    WEAPON1 = f'{MATERIAL_PREFIX}Weapon1'
    WEAPON01 = f'{MATERIAL_PREFIX}Weapon01'
    WEAPON02 = f'{MATERIAL_PREFIX}Weapon02'
    WEAPON_TRANS = f'{MATERIAL_PREFIX}Weapon_Trans'
    HANDBAG = f'{MATERIAL_PREFIX}Handbag'
    KENDAMA = f'{MATERIAL_PREFIX}Kendama'  # Sparkle
    COAT = f'{MATERIAL_PREFIX}Coat'  # Feixiao


class JaredNytsPunishingGrayRavenShaderMaterialNames(ShaderMaterialNames):
    MATERIAL_PREFIX = 'PGR - '
    MATERIAL_PREFIX_AFTER_RENAME = 'PGR - '
    ALPHA = f'{MATERIAL_PREFIX}Alpha'
    EYE = f'{MATERIAL_PREFIX}Eye'
    FACE = f'{MATERIAL_PREFIX}Face'
    HAIR = f'{MATERIAL_PREFIX}Hair'
    MAIN = f'{MATERIAL_PREFIX}Main'
    OUTLINES = f'{MATERIAL_PREFIX}Outlines'

    # Custom
    BODY = f'{MATERIAL_PREFIX}Body'
    BODY1 = f'{MATERIAL_PREFIX}Body01'
    XDEFAULTMATERIAL = f'{MATERIAL_PREFIX}XDefaultMaterial'  # Chibi Body
    CHIBIFACE = 'ChibiFace'  # Chibi Face


class ZenlessZoneZeroShaderMaterialNames(ShaderMaterialNames):
    MATERIAL_PREFIX = "Kythera's ZZZ "
    MATERIAL_PREFIX_AFTER_RENAME = "Kythera's ZZZ "
    FACE = "Kythera's ZZZ Face Shader"
    BODY = "Kythera's ZZZ Shader V1.2"
    BODY_V1_2 = "Kythera's ZZZ Shader V1.2"
    SHADER = "Kythera's ZZZ Shader V1.2"
    SHADER_T = "Kythera's ZZZ Shader V1.2"
    EYE = "ZZZ Shader Eye"
    
    # Custom outline properties
    BODY_OUTLINE = 'ZZZ Body Outlines'
    BODY2_OUTLINE = 'ZZZ Body 2 Outlines'
    BODY3_OUTLINE = 'ZZZ Body3/Leg Outlines'
    FACE_OUTLINE = 'ZZZ Face Outline'
    FACE_OUTLINES = 'ZZZ Face Outlines'
    HAIR_OUTLINE = 'ZZZ Hair Outlines'
    WEAPON_OUTLINE = 'ZZZ Weapon Outlines'


class NevernessToEvernessShaderMaterialNames(ShaderMaterialNames):
    MATERIAL_PREFIX = 'NTE Shader '
    MATERIAL_PREFIX_AFTER_RENAME = 'NTE Shader '
    HAIR = '异环-头发'
    BODY = '异环-身体'
    FACE = '异环-面部'
    OUTLINES = '几何节点描边'

    # Original Chinese material names
    HAIR_FRONT = '前发'
    HAIR_BACK = '后发'
    FACE_MAT = '面'
    SKIN = '肌'
    MAIN_UP = 'YH-Main-UP'
    MAIN_DOWN = 'YH-Main-DOWN'
    EYE = '目'
    EYE_HI = '目Hi'
    EYE_SHADOW = '目影'
    EYE_WHITE = '目白'
    EYEBROW = '眉毛'
    EYELASH = '睫毛'
    DOUBLE_EYELID = '二重'
    MOUTH = '口'
    TEETH_TONGUE = '齿舌'
    EXPRESSION = '表情'


class WutheringWavesShaderMaterialNames(ShaderMaterialNames):
    MATERIAL_PREFIX = 'WW - '
    MATERIAL_PREFIX_AFTER_RENAME = 'WW - '
    MAIN = 'WW - Main'
    FACE = 'WW - Face'
    EYE = 'WW - Eye'
    HAIR = 'WW - Hair'
    BANGS = 'WW - Bangs'
    OUTLINES = 'WW - Outlines'
    RESONATOR_STAR = 'WW - ResonatorStar'
    FACE_SEETHRU = 'WW - Face_SEETHRU'
    EYE_SEETHRU = 'WW - Eye_SEETHRU'


class ArknightsEndfieldShaderMaterialNames(ShaderMaterialNames):
    MATERIAL_PREFIX = 'AKE - '
    MATERIAL_PREFIX_AFTER_RENAME = 'AKE - '
    BODY = 'body_01'
    CLOTH_01 = 'cloth_01'
    CLOTH_02 = 'cloth_02'
    EYEBROW = 'eyebrow_01'
    EYEBROW_ALPHA = 'eyebrow_01_ALPHA'
    EYESHADOW = 'eyeshadow_01'
    FACE = 'face_01'
    HAIR = 'hair_01'
    HAIRSHADOW = 'hairshadow_01'
    HEAD = 'head'
    IRIS = 'iris_01'
    IRIS_ALPHA = 'iris_01_ALPHA'
    WEAPON = 'weapon'
    WING = 'wing'
    OUTLINES = 'Dots Stroke'


class HonkaiImpact3rdShaderMaterialNames(ShaderMaterialNames):
    MATERIAL_PREFIX = 'ImpactToon - '
    MATERIAL_PREFIX_AFTER_RENAME = 'ImpactToon - '
    BASE = 'ImpactToon - Base'
    BODY = 'ImpactToon - Base'
    EYE = 'ImpactToon - Eye'
    FACE = 'ImpactToon - Face'
    HAIR = 'ImpactToon - Hair'
    OUTLINES = 'ImpactToon - Outlines'


class SilverPalaceShaderMaterialNames(ShaderMaterialNames):
    MATERIAL_PREFIX = 'SP - '
    MATERIAL_PREFIX_AFTER_RENAME = 'SP - '
    BODY = 'SP - Body'
    SKIN = 'SP - Skin'
    FACE = 'SP - Face'
    HAIR = 'SP - Hair'
    EYE = 'SP - Eye'
    CORNEA = 'SP - Cornea'
    EYETRANS = 'SP - EyeTrans'
    LASHSHADOW = 'SP - LashShadow'
    TRANSLUCENT = 'SP - Translucent'
    OUTLINES = 'SP - Outlines'


