"""The only settings written for one character: the game files do not say these things.
Everything else in the shader is measured on the model or read from the game's own parameters."""

# Combat gear that is not worn outside fights, hidden by default and shown with the sliders.
# glove: the gear further than this on the left is a glove that always stays (there is no hand under it).
# tubes: the energy tubes further than this on the right belong to the gear.
OPTIONAL_GEAR = {"Munin": {"glove": 0.25, "tubes": -0.14}}

# Shoes in dark tinted leather that share their texture with other things.
PATENT_BOOTS = {"MuninDefault_C_Body01_B01"}


def parts(character, names):
    """Names of the accessories that have a slider."""
    found = ["Mask"] if any("_Mask01_" in name for name in names) else []
    return found + (["Equip", "Gauntlet"] if character in OPTIONAL_GEAR else [])


def shown(ctrl):
    """Same list for the panel. Files made with an older version did not store it."""
    if "_sp_parts" in ctrl:
        return [part for part in ctrl["_sp_parts"].split(",") if part]
    return ["Mask", "Equip", "Gauntlet"] if ctrl.get("_sp_character") in OPTIONAL_GEAR else []
