from setup_wizard.domain.game_types import GameType


class UIRenderChecker:
    @classmethod
    def poll(cls, context):
        return context.scene.game_type_dropdown == cls.GAME_TYPE


class GenshinImpactUIRenderChecker(UIRenderChecker):
    GAME_TYPE = GameType.GENSHIN_IMPACT.name


class HonkaiStarRailUIRenderChecker(UIRenderChecker):
    GAME_TYPE = GameType.HONKAI_STAR_RAIL.name


class PunishingGrayRavenUIRenderChecker(UIRenderChecker):
    GAME_TYPE = GameType.PUNISHING_GRAY_RAVEN.name


class ZenlessZoneZeroUIRenderChecker(UIRenderChecker):
    GAME_TYPE = GameType.ZENLESS_ZONE_ZERO.name


class NevernessToEvernessUIRenderChecker(UIRenderChecker):
    GAME_TYPE = GameType.NEVERNESS_TO_EVERNESS.name


class WutheringWavesUIRenderChecker(UIRenderChecker):
    GAME_TYPE = GameType.WUTHERING_WAVES.name


class ArknightsEndfieldUIRenderChecker(UIRenderChecker):
    GAME_TYPE = GameType.ARKNIGHTS_ENDFIELD.name


class HonkaiImpact3rdUIRenderChecker(UIRenderChecker):
    GAME_TYPE = GameType.HONKAI_IMPACT_3RD.name


class HonkaiNexusAnimaUIRenderChecker(UIRenderChecker):
    GAME_TYPE = GameType.HONKAI_NEXUS_ANIMA.name


class SilverPalaceUIRenderChecker(UIRenderChecker):
    GAME_TYPE = GameType.SILVER_PALACE.name


