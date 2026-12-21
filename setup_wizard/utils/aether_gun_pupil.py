"""Single-material pupil exceptions (Avatar_Boy_Gun_AetherShadow, PlayerBoyCostumeCWXR)."""

TAG = 'setup_wizard_aether_gun_pupil'

SINGLE_PUPIL_CHARACTERS = {
    'Avatar_Boy_Gun_AetherShadow': (
        'HoYoverse - Genshin New Pupil [AetherShadow Gun]',
        'Avatar_Boy_Gun_AetherShadow_Mat_Pupil',
    ),
    'Avatar_Boy_Sword_PlayerBoyCostumeCWXR': (
        'HoYoverse - Genshin New Pupil [Aether CWXR]',
        'Avatar_Boy_Sword_PlayerBoyCostumeCWXR_Mat_Pupil',
    ),
}


def get_single_pupil_character(mesh=None, material_name=''):
    if mesh is not None:
        tag_val = mesh.get(TAG)
        if isinstance(tag_val, str) and tag_val in SINGLE_PUPIL_CHARACTERS:
            return tag_val
    from setup_wizard.materials.replace_default_materials_setup.game_default_material_replacers import is_specific_character
    for char_key in SINGLE_PUPIL_CHARACTERS:
        if is_specific_character(char_key, mesh=mesh, material=material_name, allow_context=False):
            return char_key
    if mesh is not None and mesh.get(TAG):
        return 'Avatar_Boy_Gun_AetherShadow'
    return None


def is_aether_gun(mesh=None, material_name=''):
    return get_single_pupil_character(mesh=mesh, material_name=material_name) is not None


def disable_lightmap(material):
    if not material or not material.get(TAG) or not material.node_tree:
        return False
    tree = material.node_tree
    for node in tree.nodes:
        if node.type == 'TEX_IMAGE' and 'lightmap' in node.name.lower():
            node.image = None
            node.mute = True
        if node.type != 'GROUP':
            continue
        for socket in node.inputs:
            if socket.name in ('Toggle Lightmap AO', 'Use Lightmap AO', 'Use Lightmap'):
                for link in list(socket.links):
                    tree.links.remove(link)
                socket.default_value = False
            elif socket.name in ('Lightmap Color', 'Lightmap Alpha'):
                for link in list(socket.links):
                    tree.links.remove(link)
                # Preserve the shader's saved neutral, untextured defaults.
    return True


def setup_single_pupil(mesh, template):
    char_key = get_single_pupil_character(mesh) or 'Avatar_Boy_Gun_AetherShadow'
    mat_label, orig_mat_name = SINGLE_PUPIL_CHARACTERS[char_key]
    mesh[TAG] = char_key
    material = next((m for m in mesh.data.materials if m and m.get(TAG)), None)
    if material is None:
        material = template.copy()
        material.name = mat_label
        material[TAG] = char_key
        material['_original_material_name'] = orig_mat_name
        # Keep the pupil images isolated from other characters' materials.
        for node in material.node_tree.nodes:
            if node.type == 'GROUP' and node.node_tree and 'pupilatodo' in node.node_tree.name.lower():
                node.node_tree = node.node_tree.copy()
    mesh.data.materials.clear()
    mesh.data.materials.append(material)
    for polygon in mesh.data.polygons:
        polygon.material_index = 0
    disable_lightmap(material)
    return material
