from enum import Enum, auto

'''
It's important to separate this out into its own class because import_order uses GameType and 
Setup Wizard uses GameType and import_order.

This would result in a circular dependency if it existed in import_order or a Setup Wizard class.
'''
class GameType(Enum):
    GENSHIN_IMPACT = auto()
    HONKAI_STAR_RAIL = auto()
    PUNISHING_GRAY_RAVEN = auto()
    ZENLESS_ZONE_ZERO = auto()
    NEVERNESS_TO_EVERNESS = auto()
    WUTHERING_WAVES = auto()
    ARKNIGHTS_ENDFIELD = auto()
    HONKAI_IMPACT_3RD = auto()
    HONKAI_NEXUS_ANIMA = auto()
    MILASTRA_WONDERLAND = auto()
    SILVER_PALACE = auto()

