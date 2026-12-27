import os


def parse_milastra_part_name(name: str):
    """Extract canonical part name from a Milastra Wonderland Beyd_Avatar_* asset name.

    Examples:
        'Beyd_Avatar_Girl_BaseBody_Common_01_Mat.001' -> 'Body'
        'Beyd_Avatar_Girl_Top_S0053_01_Mat' -> 'Top'
        'Beyd_Avatar_Girl_Top_S0126_Sub01_01_Mat' -> 'Top_Sub01'
        'Beyd_Avatar_Girl_Top_S0126_Sub02_01_Tex_Diffuse.png' -> 'Top_Sub02'
        'Beyd_Avatar_Girl_Hair_P0126_01_Tex_Diffuse.png' -> 'Hair'
    """
    if not name or not name.startswith("Beyd_Avatar_"):
        return None
    stem = os.path.splitext(name)[0]
    parts = stem.split("_")
    if len(parts) < 4:
        return None
    part = parts[3]
    if part == "BaseBody":
        return "Body"
    for tok in parts[4:]:
        if len(tok) >= 4 and tok[:3].lower() == "sub" and tok[3:].isdigit():
            return f"{part}_Sub{tok[3:]}"
    return part


def extract_milastra_variant_id(name: str):
    """Extract the variant ID token (e.g. 'p0111', 's0195', 'common_01', 'default001') from a Beyd_Avatar_* name."""
    if not name or not name.startswith("Beyd_Avatar_"):
        return None
    stem = os.path.splitext(name)[0]
    parts = stem.split("_")
    if len(parts) < 5:
        return None
    token = parts[4].lower()
    if token == "common" and len(parts) >= 6:
        return f"common_{parts[5].lower()}"
    if token == "tex":
        return None
    return token
