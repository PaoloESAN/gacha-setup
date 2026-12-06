"""Blender 5.3 verification suite for Lights+ NPR mode across all 9 games."""
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

import bpy
from setup_wizard.utilites import new_lights, npr_lights


def _reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    new_lights._clear_lights_cache()


def _select_active(obj):
    for o in bpy.context.scene.objects:
        o.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def test_lights_creation_and_collection_hiding():
    print("\n--- Test 1: NPR_Sun / NPR_PointLight creation, no duplicates, hide/restore Lighting collections ---")
    _reset_scene()
    new_lights.register()

    arm_data = bpy.data.armatures.new('TestArm')
    arm = bpy.data.objects.new('TestArm', arm_data)
    bpy.context.scene.collection.objects.link(arm)
    bcoll = arm_data.collections.new('Lighting')
    bcoll.is_visible = True

    lp_coll = bpy.data.collections.new('Lighting Panel')
    bpy.context.scene.collection.children.link(lp_coll)
    lp_empty = bpy.data.objects.new('LP_Helper', None)
    lp_coll.objects.link(lp_empty)

    mesh_data = bpy.data.meshes.new('BodyMesh')
    mesh_data.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    mesh = bpy.data.objects.new('Body', mesh_data)
    mesh.parent = arm
    bpy.context.scene.collection.objects.link(mesh)

    mat = bpy.data.materials.new('TestMat')
    mat.use_nodes = True
    mesh.data.materials.append(mat)

    eyeshadow_mat = bpy.data.materials.new('StellarToon - Evernight EyeShadow')
    eyeshadow_mat.use_nodes = True
    mesh.data.materials.append(eyeshadow_mat)

    _select_active(arm)
    res = bpy.ops.gacha.setup_new_lights()
    assert res == {'FINISHED'}, f'Expected FINISHED, got {res}'
    assert not any(new_lights.is_light_node(n) for n in eyeshadow_mat.node_tree.nodes), 'EyeShadow must be excluded!'

    # Before switching to NPR: no lights created, Lighting collections visible
    assert len([o for o in bpy.context.scene.objects if o.type == 'LIGHT']) == 0
    assert bcoll.is_visible is True

    # Switch to NPR mode
    arm.gacha_lights_plus_mode = 'NPR'
    suns = [o for o in bpy.context.scene.objects if o.type == 'LIGHT' and o.data.type == 'SUN']
    pts = [o for o in bpy.context.scene.objects if o.type == 'LIGHT' and o.data.type == 'POINT']
    assert len(suns) == 1, f'Expected 1 SUN, got {len(suns)}'
    assert len(pts) == 1, f'Expected 1 POINT, got {len(pts)}'
    assert suns[0].name == 'NPR_Sun'
    assert pts[0].name == 'NPR_PointLight'

    # Check Sun custom properties (only Sharp Lit/Shadow Colour, no hidden _npr_ flags)
    sd = suns[0].data
    assert set(sd.keys()) == {'Sharp Lit Colour', 'Sharp Shadow Colour'}, f'Unexpected Sun props: {set(sd.keys())}'
    for p in npr_lights.SUN_COLOR_PROPS:
        assert tuple(round(x, 3) for x in sd[p]) == (1.0, 1.0, 1.0), f'{p} not white: {tuple(sd[p])}'

    # Check Point custom properties (no hidden _npr_ flags)
    pd = pts[0].data
    assert set(pd.keys()) == {'PointLight', 'RimLight', 'AnimePointLight_RimColor', 'AnimePointLight_RimBrightness', 'Rim Size', 'Rim Focus', 'Range', 'Fade Size'}, f'Unexpected Point props: {set(pd.keys())}'
    assert pd.get('PointLight') is True
    assert pd.get('RimLight') is True
    assert abs(pd.get('Rim Size', -1.0) - 0.28) < 1e-4
    assert abs(pd.get('Rim Focus', -1.0) - 0.35) < 1e-4
    assert abs(pd.get('Range', -1.0)) < 1e-6
    assert abs(pd.get('Fade Size', -1.0) - 0.5) < 1e-6

    # Check Lighting bone & scene collections hidden
    assert bcoll.is_visible is False, 'Armature Lighting bone collection should be hidden in NPR mode'
    lp_lc = next(
        lc for lc in npr_lights._iter_layer_collections(bpy.context.view_layer.layer_collection)
        if lc.name == 'Lighting Panel'
    )
    assert lp_lc.hide_viewport is True, 'Lighting Panel scene collection should be hidden in NPR mode'

    # Switch back to DEFAULT and back to NPR: must restore collections and NEVER create duplicate lights
    arm.gacha_lights_plus_mode = 'DEFAULT'
    assert bcoll.is_visible is True, 'Armature Lighting bone collection should be restored'
    assert lp_lc.hide_viewport is False, 'Lighting Panel scene collection should be restored'

    arm.gacha_lights_plus_mode = 'NPR'
    suns = [o for o in bpy.context.scene.objects if o.type == 'LIGHT' and o.data.type == 'SUN']
    pts = [o for o in bpy.context.scene.objects if o.type == 'LIGHT' and o.data.type == 'POINT']
    assert len(suns) == 1, f'Duplicate SUN created! count={len(suns)}'
    assert len(pts) == 1, f'Duplicate POINT created! count={len(pts)}'
    print("PASS Test 1!")


def _find_residual_light_attrs(tree, visited=None):
    if visited is None:
        visited = set()
    if tree in visited:
        return []
    visited.add(tree)
    found = []
    for n in tree.nodes:
        if npr_lights._is_light_dir_attr(n):
            # In PrimoToon v4 Light Vectors Shader, Y/Z channels of lightDir pack headForward/headUp
            only_head_yz = True
            for o in n.outputs:
                for l in o.links:
                    if l.to_node.bl_idname == 'ShaderNodeSeparateXYZ' and not l.to_node.outputs['X'].is_linked:
                        continue
                    only_head_yz = False
            if not only_head_yz:
                found.append((tree.name, n.name, n.attribute_name))
        if n.type == 'GROUP' and n.node_tree:
            found.extend(_find_residual_light_attrs(n.node_tree, visited))
    return found


def _count_sun_props_nodes(tree, visited=None):
    if visited is None:
        visited = set()
    if tree in visited:
        return 0
    visited.add(tree)
    cnt = 0
    for n in tree.nodes:
        if n.type == 'GROUP' and n.node_tree:
            if n.node_tree.name == 'NPR Sun Properties':
                cnt += 1
            else:
                cnt += _count_sun_props_nodes(n.node_tree, visited)
    return cnt


def test_all_9_games_shaders():
    print("\n--- Test 2: All 9 games (11 bundled shader .blend files) ---")
    shaders_dir = REPO / 'setup_wizard' / 'shaders'
    blend_files = sorted(shaders_dir.rglob('*.blend'))
    assert len(blend_files) >= 10, f'Expected >=10 shader blends, found {len(blend_files)}'

    for bf in blend_files:
        _reset_scene()
        with bpy.data.libraries.load(str(bf), link=False) as (src, dst):
            dst.materials = list(src.materials)

        mats = [m for m in bpy.data.materials if m.use_nodes and m.node_tree]
        if not mats:
            print(f"  [SKIP] {bf.name}: no node materials")
            continue

        arm_data = bpy.data.armatures.new('Arm')
        arm = bpy.data.objects.new('Arm', arm_data)
        bpy.context.scene.collection.objects.link(arm)

        mesh_data = bpy.data.meshes.new('CharMesh')
        mesh_data.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
        mesh = bpy.data.objects.new('CharMesh', mesh_data)
        mesh.parent = arm
        bpy.context.scene.collection.objects.link(mesh)

        for m in mats:
            mesh.data.materials.append(m)

        _select_active(arm)
        res = bpy.ops.gacha.setup_new_lights()
        assert res == {'FINISHED'}, f'{bf.name}: setup_new_lights failed: {res}'

        arm.gacha_lights_plus_mode = 'NPR'

        wired_npr = 0
        residual = []
        sun_props_used = 0
        for m in mesh.data.materials:
            if not m or not m.node_tree:
                continue
            for n in m.node_tree.nodes:
                if new_lights.is_light_node(n):
                    assert n.inputs['Index'].default_value == 3, f'{bf.name}/{m.name}: Index != 3'
                    npr_in = n.inputs.get('NPR Color')
                    if npr_in and npr_in.is_linked:
                        wired_npr += 1
                        src_n = npr_in.links[0].from_node
                        if src_n.type == 'GROUP' and src_n.node_tree:
                            residual.extend(_find_residual_light_attrs(src_n.node_tree))
                            sun_props_used += _count_sun_props_nodes(src_n.node_tree)

        assert wired_npr > 0, f'{bf.name}: 0 materials wired to NPR Color!'
        assert not residual, f'{bf.name}: residual lightDir attributes in NPR clones: {residual}'
        print(f"  [PASS] {bf.name:42s} | mats={len(mats):2d} | wired_npr={wired_npr:2d} | sun_props_groups={sun_props_used:2d}")


def test_sandrone_pixel_match_and_sun_props():
    print("\n--- Test 3: Sandrone EEVEE 5.3 Default (0) vs NPR (3) + Sun Properties + Cast Shadows ---")
    blend_path = Path(r"d:\arreglos\nuevasLuces.blend")
    if not blend_path.exists():
        print("  [SKIP] d:\\arreglos\\nuevasLuces.blend not found")
        return

    bpy.ops.wm.open_mainfile(filepath=str(blend_path))
    new_lights._clear_lights_cache()

    # Remove pre-existing lights & old NPR clones, then force upgrade of New Light Type
    for o in list(bpy.context.scene.objects):
        if o.type == 'LIGHT':
            bpy.data.objects.remove(o, do_unlink=True)
    for ng in list(bpy.data.node_groups):
        if ng.name.endswith(' NPR') or ng.name in {'NPR', 'NPR Sun Properties'}:
            bpy.data.node_groups.remove(ng)
        elif ng.name.startswith('New Light Type'):
            ng['_gacha_lights_plus_color_version'] = 4

    arm = next(o for o in bpy.context.scene.objects if o.type == 'ARMATURE')
    _select_active(arm)

    # Run production Setup New Lights!
    res = bpy.ops.gacha.setup_new_lights()
    assert res == {'FINISHED'}

    # Setup quick small EEVEE render
    scene = bpy.context.scene
    if scene.camera is None:
        cam_data = bpy.data.cameras.new('TestCam')
        cam_obj = bpy.data.objects.new('TestCam', cam_data)
        cam_obj.location = (0.0, -2.0, 1.3)
        cam_obj.rotation_euler = (math.radians(90.0), 0.0, 0.0)
        scene.collection.objects.link(cam_obj)
        scene.camera = cam_obj
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x = 128
    scene.render.resolution_y = 128
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'

    out_dir = Path(r"C:\Users\USUARIO\.gemini\antigravity\brain\74821683-470f-4679-805e-a9e4f6af036e\scratch")

    def render_pixels(tag):
        fp = out_dir / f"test_npr_{tag}.png"
        scene.render.filepath = str(fp)
        bpy.ops.render.render(write_still=True)
        img = bpy.data.images.load(str(fp))
        px = list(img.pixels)
        bpy.data.images.remove(img)
        return px

    # 1) Render Mode 0 (Default / Light Direction)
    arm.gacha_lights_plus_mode = 'DEFAULT'
    px_default = render_pixels('default')

    # 2) Switch to Mode 3 (NPR) -> auto-creates NPR_Sun + NPR_PointLight
    arm.gacha_lights_plus_mode = 'NPR'
    sun = bpy.data.objects['NPR_Sun']
    pt = bpy.data.objects['NPR_PointLight']
    # Align NPR_Sun to shine from the front (+90° X) matching Light Direction_Character (-90° X),
    # and turn off PointLight energy for 1:1 Sun comparison
    sun.rotation_euler = (math.pi / 2.0, 0.0, 0.0)
    pt.data.energy = 0.0
    px_npr = render_pixels('npr_white')

    diffs = [abs(a - b) for a, b in zip(px_default, px_npr)]
    mean_diff = sum(diffs) / len(diffs)
    max_diff = max(diffs)
    print(f"  Default vs NPR (white Sun props): mean_diff={mean_diff:.5f}, max_diff={max_diff:.5f}")
    assert mean_diff < 0.01, f'Mean pixel diff too high: {mean_diff}'

    # 3) Tint Sharp Shadow Colour on NPR_Sun to blue (0, 0, 1) and verify visible change
    sun.data['Sharp Shadow Colour'] = (0.0, 0.0, 1.0)
    sun.rotation_euler = (math.pi / 2.0, 0.0, math.radians(60.0))
    px_tinted = render_pixels('npr_blue_shadow')
    tint_diff = sum(abs(a - b) for a, b in zip(px_npr, px_tinted)) / len(px_npr)
    print(f"  Tinted Sharp Shadow diff: mean_diff={tint_diff:.5f}")
    assert tint_diff > 0.005, f'Expected visible change when tinting Sharp Shadow Colour, got {tint_diff}'

    # 4) Verify PointLight Exposure visibly increases brightness
    sun.data.energy = 0.0
    pt.data.energy = 10.0
    pt.data.exposure = 0.0
    px_pt_exp0 = render_pixels('pt_exp0')
    pt.data.exposure = 4.0
    px_pt_exp4 = render_pixels('pt_exp4')
    lum0 = sum(px_pt_exp0[i] + px_pt_exp0[i+1] + px_pt_exp0[i+2] for i in range(0, len(px_pt_exp0), 4)) / len(px_pt_exp0)
    lum4 = sum(px_pt_exp4[i] + px_pt_exp4[i+1] + px_pt_exp4[i+2] for i in range(0, len(px_pt_exp4), 4)) / len(px_pt_exp4)
    print(f"  PointLight Exposure test: lum(exp=0)={lum0:.5f}, lum(exp=4)={lum4:.5f}")
    assert lum4 > lum0 + 0.01, f'Expected PointLight Exposure to increase brightness: {lum0} -> {lum4}'

    print("PASS Test 3!")


if __name__ == '__main__':
    test_lights_creation_and_collection_hiding()
    test_all_9_games_shaders()
    test_sandrone_pixel_match_and_sun_props()
    print("\nALL NPR LIGHTS TESTS PASSED!")
