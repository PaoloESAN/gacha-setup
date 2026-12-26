"""Goo Engine 4.4: same picture as Blender 5 with its EEVEE, which has no light linking and its own shadow settings.
Nothing here runs in another Blender."""
import bpy


def available():
    """Goo Engine is the only build whose materials can ignore their own shadow."""
    return "check_shadow_id" in bpy.types.Material.bl_rna.properties


def _follow(data, source):
    """The face light stays a copy of the character's sun, whatever the user changes on it."""
    for path, size in (("energy", 0), ("angle", 0), ("color", 3)):
        for i in range(size or 1):
            fc = data.driver_add(path, i) if size else data.driver_add(path)
            fc.driver.type = "AVERAGE"
            var = fc.driver.variables.new()
            var.targets[0].id_type = "LIGHT"
            var.targets[0].id = source
            var.targets[0].data_path = f"{path}[{i}]" if size else path


def configure(scene, ctrl, face_suns):
    """Safe to call again: a second setup only refreshes the values."""
    sun = ctrl.get("_sp_sun") if ctrl else None
    if not available() or not sun:
        return
    eevee = scene.eevee
    eevee.shadow_cascade_size = "4096"
    eevee.use_shadow_high_bitdepth = True
    eevee.use_soft_shadows = True
    for light in face_suns:
        if light.data == sun.data:
            light.data = sun.data.copy()
            _follow(light.data, sun.data)
        # One sun is enough without light linking. EEVEE Next ignores the groups and keeps using both.
        light.data.light_groups.use_default = False
    for data in {sun.data, *(light.data for light in face_suns)}:
        data.shadow_cascade_max_distance = 30.0
        data.shadow_cascade_exponent = 0.95
        data.shadow_buffer_bias = 0.1
    face = face_materials(ctrl)
    for mat in bpy.data.materials:
        if mat.get("_sp_control") != ctrl:
            continue
        if mat.shadow_method == "OPAQUE":        # the cut-out of the hair cards must reach their shadow
            mat.shadow_method = "HASHED"
        if mat in face:                          # the SDF already draws the shadow of the face on itself
            mat.check_shadow_id = True


def face_materials(ctrl):
    return {s.material for o in bpy.data.objects if o.type == "MESH" and "_Face" in o.name for s in o.material_slots
            if s.material and s.material.get("_sp_control") == ctrl and "Outlines" not in s.material.name}


def face_receives_shadows(ctrl, value):
    for mat in face_materials(ctrl):
        mat.light_groups.ignore_default_shadow = not value
