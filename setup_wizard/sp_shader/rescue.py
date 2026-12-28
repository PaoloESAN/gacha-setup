"""Keep the SP_Control object alive.
Every light and weather value of the shader is read from it by drivers. When the object is lost they all fall to 0: the
character turns dark purple. Its settings are stored on the rig at each save, and the object is rebuilt when a file opens without it."""
import json

import bpy
from bpy.app.handlers import persistent

BACKUP = "_sp_control_backup"


def _is_lost(id_block):
    return "_sp_control" in id_block and id_block["_sp_control"] is None


def _rigs():
    return [o for o in bpy.data.objects if o.type == "ARMATURE" and "_sp_control" in o]


def _meshes(arm):
    return [o for o in bpy.data.objects if o.type == "MESH" and (o.parent == arm or any(
        m.type == "ARMATURE" and m.object == arm for m in o.modifiers))]


def _plain(value):
    return value.to_list() if hasattr(value, "to_list") else value


def protect(ctrl):
    """Blender does not write an object that has no user left. The fake user keeps the count above zero.
    Setting it again repairs a count that has already dropped."""
    if ctrl.users == 0:
        ctrl.use_fake_user = False
    ctrl.use_fake_user = True


def backup(arm):
    ctrl = arm.get("_sp_control")
    if not ctrl:
        return
    protect(ctrl)
    values = {k: _plain(ctrl[k]) for k in ctrl.keys()}
    text = json.dumps({k: v for k, v in values.items() if isinstance(v, (bool, int, float, str, list))}, sort_keys=True)
    if arm.get(BACKUP) != text:
        arm[BACKUP] = text


def _trees(materials):
    """Node trees of these materials and every group inside them."""
    found, todo = [], [m.node_tree for m in materials if m.node_tree]
    while todo:
        tree = todo.pop()
        if tree in found:
            continue
        found.append(tree)
        todo.extend(n.node_tree for n in tree.nodes if n.type == "GROUP" and n.node_tree)
    return found


def _broken_targets(owners):
    for owner in owners:
        data = owner.animation_data
        for curve in data.drivers if data else ():
            for var in curve.driver.variables:
                if var.type == "SINGLE_PROP" and var.targets[0].id is None and var.targets[0].data_path.startswith('["SP_'):
                    yield curve, var.targets[0]


def restore(arm):
    """Rebuild the control object of one rig. Returns None when nothing was lost."""
    if not _is_lost(arm):
        return None
    from . import blush, control, cornea, glow, special_parts
    from .integration import _character
    from ..utils.sp_json_parser import _clean_material_key
    meshes = _meshes(arm)
    worn = {s.material for o in meshes for s in o.material_slots if s.material}
    materials = worn | {m for m in bpy.data.materials if m.get("_sp_source_mat") in worn}
    if not any(_is_lost(m) for m in materials):
        return None
    trees = _trees(materials)
    broken = list(_broken_targets([*trees, *meshes]))
    names = [_clean_material_key(m.get("_original_material_name", m.name)) for m in worn]
    character = _character([n for n in names if n.startswith("MI_")])

    ctrl = bpy.data.objects.new("SP_Control", None)
    ctrl.use_fake_user = True
    ctrl.hide_viewport = True
    home = next((c for c in arm.users_collection if not c.name.startswith("WGTS")), None)
    target_coll = next((ch for ch in getattr(home, "children", ()) if ch.name.upper().startswith("WGTS")), None) or home
    if target_coll:
        target_coll.objects.link(ctrl)
    try:
        saved = json.loads(arm.get(BACKUP, "{}"))
    except ValueError:
        saved = {}
    for key, value in saved.items():
        ctrl[key] = value
    if "_sp_parts" not in ctrl:
        ctrl["_sp_parts"] = ",".join(special_parts.parts(character, names))
    control.initialize(ctrl, ctrl.get("_sp_character", character))
    used = {target.data_path.split('"')[1] for _, target in broken}
    if used & set(cornea.SETTINGS):
        cornea.initialize(ctrl)
    if used & {*blush.SETTINGS, "SP_Blush_Color"}:
        blush.initialize(ctrl)
    glow.initialize(ctrl, [k for k in glow.PROPS if k in used])
    if "SP_Silk" in used and "SP_Silk" not in ctrl:
        ctrl["SP_Silk"] = 1.0
        ctrl.id_properties_ui("SP_Silk").update(min=0.0, max=1.0)

    sun = next((o for o in bpy.data.objects if o.type == "LIGHT" and o.name.startswith("SP_Sun") and "_spface" not in o.name
                and o.light_linking.receiver_collection
                and any(m.name in o.light_linking.receiver_collection.objects for m in meshes)), None)
    if sun:
        ctrl["_sp_sun"] = sun
    for block in (arm, *materials, *trees):
        if _is_lost(block):
            block["_sp_control"] = ctrl
    for curve, target in broken:
        target.id = ctrl
        curve.driver.is_valid = True
    for block in (ctrl, *trees, *meshes):
        block.update_tag()
    print(f"[SP] SP_Control was missing: rebuilt for {arm.name}, {len(broken)} drivers reconnected")
    return ctrl


def restore_all():
    return [c for c in (restore(arm) for arm in _rigs()) if c]


@persistent
def _on_load(_file=None):
    try:
        restore_all()
        for arm in _rigs():
            if arm["_sp_control"]:
                protect(arm["_sp_control"])
    except Exception as exc:
        print(f"[SP] Control check: {exc}")


@persistent
def _on_save(_file=None):
    try:
        for arm in _rigs():
            backup(arm)
    except Exception as exc:
        print(f"[SP] Control backup: {exc}")


_HANDLERS = (("load_post", _on_load), ("save_pre", _on_save))


def unregister():
    for name, function in _HANDLERS:
        handlers = getattr(bpy.app.handlers, name)
        handlers[:] = [h for h in handlers if getattr(h, "__module__", "") != __name__ or h.__name__ != function.__name__]


def register():
    unregister()
    for name, function in _HANDLERS:
        getattr(bpy.app.handlers, name).append(function)
