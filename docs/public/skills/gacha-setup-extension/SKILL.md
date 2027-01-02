---
name: gacha-setup-extension
description: Build Blender 4.2+ extensions for Gacha Setup (setup_wizard v4.0+): new games, alternative shaders, shader overrides, bone shape packs (SW_WGT_*), additive rig modifiers (Pre/Metarig/Post), 3D Lighting Panel (SW_LP_*), Lights+ modes, custom UI slots, Character Settings sections, face rigs, and Utilities.
---

# Gacha Setup Extension Development Skill

Use this skill whenever the user wants to create, adapt, or debug a **Blender 4.2+ Extension** that integrates with **Gacha Setup** (`setup_wizard` v4.0+).

## Non-Negotiable Architecture Rules

1. **Blender 4.2+ Extension structure**: Every extension ships as a folder/zip containing `blender_manifest.toml` + `__init__.py` (plus optional asset folders like `shaders/`, `widgets/`, `assets/`).
2. **Always use `sw_api.scoped(EXT_ID)`**: Register every item through `scope = sw_api.scoped(EXT_ID)` inside `register()` and clean up atomically with `scope.unregister_all()` inside `unregister()`.
3. **Never overwrite built-in IDs**: Built-in game IDs (`GENSHIN_IMPACT`, `HONKAI_STAR_RAIL`, `ZENLESS_ZONE_ZERO`, `WUTHERING_WAVES`, `NEVERNESS_TO_EVERNESS`, `ARKNIGHTS_ENDFIELD`, `PUNISHING_GRAY_RAVEN`, `HONKAI_IMPACT_3RD`, `HONKAI_NEXUS_ANIMA`, `MILASTRA_WONDERLAND`, `SILVER_PALACE`), built-in shaders, and built-in utilities are immutable (`BuiltInOverwriteError`). Always use unique extension-owned IDs.
4. **Never sweep `bpy.data.materials` or `bpy.data.node_groups` globally**: Always scope operations to the active character via `sw_api.character.get_meshes(armature)` and `sw_api.character.get_materials(context, armature)`.
5. **Never mutate Scene or ID data inside `Panel.draw()`**: Keep `draw_callback` read-only. For animatable shader sliders without lag, use `sw_api.ui.draw_animatable_socket(layout, socket, ...)`.
6. **No Expy-Kit required**: Gacha Setup uses native `DirectRigifyMetarigBuilder` — only Blender's built-in **Rigify** is required.
7. **Always stamp rigs for custom games**: If you build your own rig (instead of `run_base_rig`), call `sw_api.character.stamp_game(rig, GAME_ID, char_name)` so **Character Settings**, **Rig Layers**, and **Select Character** recognize the character automatically.
8. **Game Selector category**: Omit `category` on `GameDefinition` (recommended) so your game appears under **`Others`** automatically; only pass a custom `category="..."` if you explicitly want a dedicated column in the Game Selector.
9. **Mandatory Isolated Mode (Always Default)**: Every custom `wizard_operator.execute()` **must** run through `sw_api.isolation.run_isolated_setup(...)` (preferred 1-call helper) so it **always** executes in Gacha Setup's isolated background worker by default, and runs your setup function directly once inside the worker:
   ```python
   return sw_api.isolation.run_isolated_setup(
       context,
       game_id=GAME_ID,
       character_directory=char_dir,
       selected_model_file=filepath,
       operator=self,
       scene_props={"my_opt": context.scene.my_opt},
       run_fn=lambda: run_my_character_setup(context, char_dir, filepath),
   )
   ```
   (`launch_job` automatically normalizes `self.bl_idname` such as `MY_GAME_OT_setup_wizard_ui` → `my_game.setup_wizard_ui`, forwards `directory`/`filepath`, shows progress/log UI, and caches the resulting `.blend`.)
10. **Mandatory Gacha Setup Rig, Outliner & Face Panel Standard (`sw_api.rig.finalize_extension_rig`)**: Whenever your extension builds a custom rig (or finishes a character setup), **always** call `sw_api.rig.finalize_extension_rig(...)` at the end so your game matches every built-in game's polish out of the box:
    - **Unified bone shapes & sticks**: applies Gacha Setup's active `WidgetPack` (`RootShape.blend`) + `RigConfig`, and sets `display_type = 'STICK'` + `show_in_front = True`.
    - **Standard bone collections**: places unclassified/internal deform bones into **`Others`** (hidden alongside `DEF`/`MCH`/`ORG`/`Props`).
    - **`Light Direction` bone**: wires the shader's `Light Direction` empty directly into a `Light Direction` pose bone on the armature.
    - **Generic 3D Shape Keys Face Panel**: automatically generates the standard HSR/NTE/AKE/SP 3D shape-key face panel whenever any mesh on the character has shape keys (`add_shapekey_panel=True`).
    - **Spotless Outliner**: leaves **only** the main `<CharacterName>` collection containing `<CharacterName>Rig` (with all meshes parented under it) and a single hidden/excluded `WGTS_<CharacterName>` subcollection holding all widgets, lighting empties, and helper objects (zero stray subcollections).
    ```python
    sw_api.rig.finalize_extension_rig(
        context,
        final_rig,
        character_name=char_name,
        game_id=GAME_ID,
        meshes=all_meshes,
        helper_collections=temp_helper_cols,
        light_direction_game_type="ZENLESS_ZONE_ZERO",  # or your shader's base game
        add_shapekey_panel=True,
        apply_widget_pack=True,
        stick_display=True,
        widget_scale=height_scale,  # optional: e.g. <1.0 for chibi rigs
    )
    ```
11. **Built-in Universal Base Toon Shader & Outlines (`gacha_base_toon`)**: If your new game doesn't have a custom shader `.blend`, you do **not** need to build one from scratch! Use Gacha Setup's built-in **Light-Direction-only** toon suite (`sw_api.materials.BASE_TOON_SHADER_ID = "gacha_base_toon"`), which ships 7 specialized templates (`GBT - Body`, `GBT - Skin`, `GBT - Face` with auto-SDF or body-matched shading, `GBT - Hair` with subtle angel-ring highlight, `GBT - Eyes`, `GBT - Metal`, `GBT - Glass`), zero `ShaderToRGB`, automatic `GBT - Light Vectors` GN + rig `Light Direction` bone at `(0,0,0)`, **optional Geometry Nodes inverted-hull outlines (`GBT - Outline`, EEVEE & Cycles safe, tinted per material, camera-distance scalable)**, and automatic `Character Settings -> Gacha Base Toon` controls:
    ```python
    sw_api.materials.apply_base_toon(
        context,
        armature,
        game_id=GAME_ID,
        textures_dir=char_dir,
        material_jsons=json_index,                 # optional: auto-tunes Skin/Metal/Glass/Emission/AlphaClip
        texture_map_by_material=per_mat_tex_paths, # optional: {"mat_name": {"diffuse": p, "normal": p, "mask": p}}
        add_outlines=True,                         # optional: adds GBT - Outline GN + live Character Settings controls
        outline_thickness=0.0022,
        outline_color_mode="auto",                 # "auto" (base texture on cloth/hair + JSON color on face), "texture", or "custom"
        outline_colors={"face": (0.25, 0.06, 0.06, 1.0)},  # optional per-material or per-role linear RGBA overrides
    )
    # Or attach outlines separately on any character / custom shader:
    sw_api.materials.apply_base_toon_outlines(
        context,
        armature,
        thickness=0.0022,
        face_thickness_scale=0.60,
        hair_thickness_scale=0.80,
        use_distance_scale=True,
        use_vertex_color=True,                     # reads Col.A to auto-thin/hide mouth corners, eyes & fine tips
        outline_color_mode="auto",
        materials_dir=char_dir,                    # auto-reads _OutlineColor from Unity/GI/HSR/UE JSONs
        outline_colors=None,
    )
    ```

## UI & UX Philosophy (Where Every Control Belongs)

Never create separate floating sidebar tabs when Gacha Setup is active. Place every control in its designated Gacha Setup home:

- **Pre-setup options** (import flags, color index, IK mode, paper toggle) → `UISlotSpec(placement="setup_settings", game_ids=(GAME_ID,))` (shown on the right side of the File Browser during *Setup Character*).
- **Game-specific pre-setup pickers** (only if needed before setup: library scanner, search list, FModel root folder) → `UISlotSpec(placement="below_game_selector", game_ids=(GAME_ID,))`.
- **Standalone / extra tools** (separate weapon/prop importer, batch tools) → `UtilityActionSpec` or `UISlotSpec(placement="between_utilities_and_manual", game_ids=(GAME_ID,))`.
- **All per-character controls after setup** (lighting, outlines, materials, face/expressions, accessories, physics, IK/FK snap/mirror) → `SettingsSectionSpec(game_id=GAME_ID, category="lighting"|"face"|"outlines"|"physics"|"body", ...)` inside **Character Settings**.
- If keeping standalone panels for users without Gacha Setup, hide them in `poll()` whenever Gacha Setup is active so there are never duplicate sidebar tabs.

## Self-Testing Your Extension

Always verify your extension after `register()` using the built-in validator (checks registered operators in `bpy.ops`, shader/widget `.blend` paths, UI slot callbacks, and Character Settings sections):

```python
from setup_wizard import api as sw_api

report = sw_api.validate_extension(EXT_ID)
assert report["ok"], report["errors"]
```

---

## Minimal Extension Skeleton

### `blender_manifest.toml`
```toml
schema_version = "1.0.0"

id = "my_gacha_extension"
version = "1.0.0"
name = "My Gacha Extension"
tagline = "Extension for Gacha Setup"
maintainer = "YourName"
type = "add-on"

tags = ["3D View", "Material", "Rigging"]
blender_version_min = "4.2.0"

license = [
  "SPDX:GPL-3.0-or-later",
]
```

### `__init__.py`
```python
from pathlib import Path
import bpy
from setup_wizard import api as sw_api

EXT_ID = "my_gacha_extension"
ROOT = Path(__file__).resolve().parent
scope = sw_api.scoped(EXT_ID)


def register():
    # 1. Register your bpy.types classes first
    # 2. Register with Gacha Setup via scope.register_*
    pass


def unregister():
    scope.unregister_all()
    # Unregister your bpy.types classes in reverse order
```

---

## Complete `setup_wizard.api` Reference

### 1. Register a New Game (`GameDefinition`)
```python
scope.register_game(
    sw_api.GameDefinition(
        id="MY_GAME",                       # Unique UPPERCASE ID
        display_name="My Game",             # Shown in Game Selector
        short_name="mygame",                # Subfolder for Open Folder & Saved .blend Folder (mygame/)
        category="Extensions",              # Column header in Game Selector
        wizard_operator="my_game.setup",    # Optional: operator called by "Setup Character" button
        model_formats=("fbx", "uemodel"),
        default_shader_id="my_game_toon",
        manual_steps=(                      # Optional: replaces generic Manual -> Basic Steps & hides Advanced Steps
            sw_api.ManualStepSpec("my_game.import_model", "Import Model", "IMPORT"),
            sw_api.ManualStepSpec("my_game.setup_rig", "Build Rig", "OUTLINER_OB_ARMATURE"),
        ),
        show_manual_setup=True,             # Set False to hide the Manual panel completely for this game
        icon="STAR",                        # Optional: Blender built-in icon
        icon_path=str(ROOT / "assets/icon.png"),   # Optional: custom PNG in Game Selector
        change_logo=str(ROOT / "assets/logo.png"), # Optional: replaces top-left Gacha Setup logo
        hooks=sw_api.GamePipelineHooks(
            on_after_import=None,
            on_after_materials=None,
            on_after_textures=None,
            on_after_outlines=None,
            on_after_rig=None,
            on_finish_setup=None,
        ),
    )
)
```
- If `wizard_operator` is omitted, you can draw your own complete setup UI (library browser, variant selector, import buttons) right under the Game Selector using `UISlotSpec(placement="below_game_selector")`.
- **Custom (non-Rigify) rigs**: If your game creates its own rig with Blender 4+ bone collections, stamping the rig with `sw_api.character.stamp_game(rig, GAME_ID, char_name)` automatically renders all non-empty bone collections with visibility + solo (`★`) toggles inside the **Rig Layers** tab of Character Settings (internal/debug collections like `99 Internal`, `MCH`, `ORG`, `DEF` are grouped separately at the bottom).

### 2. Custom UI Slots (`UISlotSpec`)
Three exact placements (`sw_api.VALID_UI_SLOT_PLACEMENTS`):
- `"setup_settings"`: Inside File Browser right-hand **Setup Settings** panel.
- `"below_game_selector"`: Inside **Character Setup Wizard**, right below the Game Selector dropdown.
- `"between_utilities_and_manual"`: Inside the poll-gated **Extensions** sidebar panel (`bl_order = 3`), right below **Utilities** (`2`) and above **Manual** (`4`).

```python
def draw_my_slot(layout, context, game_id, operator=None):
    layout.label(text=f"Options for {game_id}")

scope.register_ui_slot(
    sw_api.UISlotSpec(
        id="my_ext_slot",
        display_name="My Options",
        placement="below_game_selector",
        game_ids=("MY_GAME",),   # () = all games
        draw_callback=draw_my_slot,
        icon="PREFERENCES",
        order=10,
        use_box=True,
    )
)
```
`draw_callback` may accept 2, 3, or 4 positional args: `(layout, context)`, `(layout, context, game_id)`, or `(layout, context, game_id, operator)`.

### 3. Character Settings & Automatic Rig Layers (`SettingsSectionSpec`)
Any game with `gacha_game` stamped on its rig automatically gets **Character | Rig Layers** tabs in `GACHA_PT_ExtensionCharacterSettings`. Each `SettingsSectionSpec` gets its own visibility toggle in **Settings → Char Settings**.
```python
def draw_char_section(layout, context, arm):
    mats = sw_api.character.get_materials(context, arm)
    if mats and mats[0].node_tree:
        sock = sw_api.ui.find_unlinked_socket(mats[0].node_tree, "Blush Strength")
        if sock is not None:
            sw_api.ui.draw_animatable_socket(layout, sock, text="Blush Strength", slider=True)

scope.register_settings_section(
    sw_api.SettingsSectionSpec(
        id="my_game_face",
        game_id="MY_GAME",
        title="Face & Expressions",
        icon="MESH_MONKEY",
        order=20,
        placement="TOP",                      # "TOP" (top of native Character Settings) or "BOTTOM" (default)
        shader_ids=("my_shader_id",),         # Optional: show only on characters using these shader IDs
        draw_callback=draw_char_section,
    )
)
```

### 4. Alternative Shaders & Texture Contracts (`ShaderDefinition`, `api.materials`, `api.engine`)
- **25 standard semantic texture slots** (`sw_api.materials.list_standard_slots()`):
  `diffuse`, `lightmap`, `normal`, `materialmap`, `shadow_ramp`, `shadow_ramp_warm`, `shadow_ramp_cool`, `weapon_ramp`, `metalmap`, `mra`, `facemap`, `sdf`, `face_shadow`, `face_expression`, `stockings`, `emissive`, `alpha`, `night_soul_mask`, `nyx_ramp`, `vfx_diffuse`, `glass_diffuse`, `lut`, `heao`, `detail`, `specular`.
- **Image node naming convention**: Name image nodes `SW_<Slot>` (e.g. `SW_Diffuse`, `SW_Normal`, `SW_Lightmap`, `SW_Shadow_Ramp`) or map them explicitly in `slot_to_node`.
- **Registering a shader**:
```python
scope.register_shader(
    sw_api.ShaderDefinition(
        id="my_gi_toon",
        game_id="GENSHIN_IMPACT",
        display_name="My GI Toon",
        blend_path=str(ROOT / "shaders/my_toon.blend"),
        material_prefix="MyToon - ",
        required_slots=("diffuse", "normal"),
        optional_slots=("lightmap", "shadow_ramp", "emissive"),
        slot_to_node={"diffuse": "SW_Diffuse", "normal": "SW_Normal"},
        # Optional: procedural / full-replacement shader flags (v4.0.1+)
        min_blender_version=(4, 1, 0),            # Filtered automatically in Setup Settings & Global Settings
        prefer_as_default=False,                  # True = place first & default (last-registered wins)
        replaces_builtin_shader=False,            # True = auto-skip builtin_materials + builtin_textures + outlines
        on_apply_shader=None,                     # Called with (armature, meshes, materials, game_id, context, textures_dir)
        # Or fine-grained skip_pipeline_steps instead of replaces_builtin_shader
        skip_pipeline_steps=("builtin_materials", "outlines", "head_driver", "lighting_panel", "compositor"),
    )
)
```
- **Skipping built-in game shader steps (`skip_pipeline_steps` / `replaces_builtin_shader`)**: Portable aliases (`sw_api.PIPELINE_STEP_SKIP_ALIASES`): `"builtin_materials"`, `"builtin_textures"`, `"outlines"`, `"head_driver"`, `"lighting_panel"` (skips 3D Lighting Panel attachment during rigging), `"face_rig"` (skips built-in face rig generation), `"compositor"`, `"color_management"`, `"ssr"` (or any exact `config_ui.json` step name). Setting `replaces_builtin_shader=True` automatically skips `"builtin_materials"`, `"builtin_textures"`, and `"outlines"` in both Isolated and Legacy modes so `on_apply_shader` builds everything in one pass. Non-builtin shaders automatically skip the game's built-in compositor unless `metadata={"use_game_compositor": True}` is set.
- **Forcing an extension shader as default (`prefer_as_default=True`)**: Optional flag that places the shader first and makes it the automatic default for its game (when compatible with the running Blender version). If multiple extensions set `prefer_as_default=True` for the same game, the **last-registered** extension prevails. Users can still pick the built-in shader or any other shader at any time.
- **Safe UEFormat imports**: Use `with sw_api.materials.safe_ueformat_import():` around `bpy.ops.uf.import_uemodel(...)` to guard against FModel list-rooted material JSONs without importing private internals.
- **Locked Shader Default Overrides**:
```python
scope.register_shader_default_override(
    sw_api.ShaderDefaultOverride(
        id="my_outline_lock",
        game_id="GENSHIN_IMPACT",
        shader_id="",                  # "" = any shader for this game
        target_socket="Outline Thickness",
        value=0.25,
        locked=True,                   # Never overwritten by character JSONs
    )
)
```
- **Validation & Goo Engine**:
  - `sw_api.materials.validate_shader(mat, shader_def)`
  - `sw_api.materials.detect_textures(directory, game_id=..., shader_id=..., material_name=...)`
  - `sw_api.materials.bind_textures(mat, resolved_paths, shader_id=...)`
  - `sw_api.engine.is_goo_engine()`, `sw_api.engine.apply_goo_link_variants(mat)`

### 5. Standardized 3D Lighting Panel (`SW_LP_*`, `api.lighting_panel`)
Expose these sockets on your shader's global properties node group:
- **Required**: `SW_LP_Ambient` (Color), `SW_LP_Lit` (Color), `SW_LP_Shadow` (Color)
- **Optional**: `SW_LP_SoftLit`, `SW_LP_SoftShadow`, `SW_LP_RimLit`, `SW_LP_RimShadow`, `SW_LP_RimScale` (Vector), `SW_LP_ShadowOffset` (Float), `SW_LP_FresnelToggle` (Bool), `SW_LP_FresnelColor`, `SW_LP_FresnelPower` (Float), `SW_LP_FresnelScaler` (Float)
- Methods: `sw_api.lighting_panel.validate_shader(mat)`, `sw_api.lighting_panel.attach(context, rig, materials=...)`, `connect()`, `disconnect()`, `is_connected()`.

### 6. Extensible & Versioned `Lights+` (`LightsPlusExtensionSpec`)
```python
scope.register_lights_plus_extension(
    sw_api.LightsPlusExtensionSpec(
        id="my_lp_mode",
        display_name="Cel Rim+",
        game_ids=(),               # () = all games
        mode_id="CEL_RIM_PLUS",
        mode_label="Cel Rim+",
        version="1.0",             # Bumping version triggers "Update Lights+" button
        on_mode_activate=activate_fn,
        on_after_setup=setup_fn,
        draw_callback=draw_fn,
    )
)
```

### 7. Rigging, Additive Modifiers & Bone Shapes (`api.rig`)
- **Reuse a base humanoid rig**:
```python
rig = sw_api.rig.run_base_rig(
    context,
    base_game_type="NEVERNESS_TO_EVERNESS",
    armature=arm,
    stamp_game_id="MY_GAME",
    skip_face_rig=True,
    skip_lighting_panel=True,
    skip_physics=True,
    on_after_rig=lambda rig, ctx: None,
)
```
- **Modify meshes/bones on ANY existing game (`RigModifierSpec`)**:
```python
scope.register_rig_modifier(
    sw_api.RigModifierSpec(
        id="my_mesh_and_rig_fix",
        display_name="My Mesh & Rig Tweak",
        game_ids=("GENSHIN_IMPACT",),  # () = all games
        order=100,
        on_before_rig=edit_meshes_or_bones_before_rig,  # (armature, context)
        on_metarig=edit_metarig_before_generate,        # (metarig, context)
        on_after_rig=edit_final_rig,                    # (rig, context)
    )
)
```
- **Custom Bone Shapes Pack (`SW_WGT_<role>`)**:
  Name widget meshes in your `.blend` as `SW_WGT_<role>` (18 standard roles: `root`, `root_mid`, `root_inner`, `torso`, `hips`, `chest`, `neck`, `head`, `hand_ik`, `foot_ik`, `pole_arm`, `pole_leg`, `head_controller`, `eyes`, `shoulder`, `breast`, `props`, `settings`) or literal bone names (`SW_WGT_upper_arm_fk.L`).
```python
scope.register_widget_pack(
    sw_api.WidgetPackSpec(
        id="my_widgets",
        display_name="My Bone Shapes",
        source_type="blend",
        blend_path=str(ROOT / "widgets/my_widgets.blend"),
    )
)
```

### 8. Face Rig API (`api.face_rig`)
Built-in engines: `wuwa_on_model`, `isaac_3d`, `shape_keys_panel`, `zzz_facerig`, `genshin_face_plate`.
- `sw_api.face_rig.list_isaac_bone_roles()` → 35+ standard facial bone roles (`eye_l`, `eye_r`, `pupil_l`, `pupil_r`, `eyelid_up_l`, `eyebrow_in_l`, `jaw`, `lip_upper_m`, `lip_corner_l`, `cheek_l`, `teeth_up`, `tongue_01`, etc.)
- `sw_api.face_rig.attach_isaac_3d(context, rig, head_bone="head", bone_map={"eye_l": "MyEye_L", "eye_r": "MyEye_R", "jaw": "MyJaw"}, bind_mode="constraint")` → fuses `isaacfacerig.blend` into any rig and binds Isaac 3D controls to arbitrary character facial bones (`bind_mode="constraint"` or `"rename_vg"`).
- `sw_api.face_rig.check_mesh_compatibility(face_mesh, engine_id)`
- `sw_api.face_rig.build(context, rig, engine_id, face_mesh=..., head_bone=..., bone_map=...)`
- `sw_api.face_rig.build_shapekey_panel(context, rig, face_mesh, head_bone=...)`
- `scope.register_face_rig_engine(FaceRigEngineSpec(...))`

### 9. Utilities & Motion (`UtilityActionSpec`, `api.motion`)
Any Blender `bpy.types.Operator` can be added as a button in **Utilities** (can open a large `invoke_props_dialog`, popup/pie menu, File Browser, or run directly):
```python
scope.register_utility(
    sw_api.UtilityActionSpec(
        id="my_tool",
        display_name="My Tool",
        operator="my_ext.my_tool",
        icon="POSE_HLT",
        doc_url="",
        order=50,
    )
)
```
Motion helpers: `sw_api.motion.parse_vpd_file(path)`, `map_mmd_bones(rig, names)`, `apply_vmd(...)`, `convert_fk_to_ik(...)`.

### 10. Character-Scoped Helpers (`api.character`)
- `resolve_active_armature(context)`
- `get_meshes(armature)`
- `get_materials(armature)` or `get_materials(context, armature)`
- `detect_game(armature)`
- `resolve_name(armature, fallback=None)`
- `stamp_game(armature, game_id, char_name=None)`
- `ensure_node_trees_isolated(armature, materials=None)` (auto-resolves materials when omitted)
- `apply_physics(context, rig)` / `remove_physics(context, rig)`

### 11. Universal Multishaders & Filtered Settings Sections
Register a single shader for **all games** (built-in and future extension games) with `game_id="*"` (or a subset via `game_ids=(...)`), plus an optional `on_apply_shader(armature, meshes, materials, game_id, context)` adapter hook:
```python
scope.register_shader(
    sw_api.ShaderDefinition(
        id="my_universal_toon",
        game_id="*",  # appears in every game + Global Settings → Universal Multishader
        display_name="My Universal Toon",
        blend_path=str(Path(__file__).parent / "shaders" / "universal.blend"),
        role_templates={"body": "U_Body", "hair": "U_Hair", "face": "U_Face"},
        on_apply_shader=adapt_channels_for_game,
    )
)
scope.register_settings_section(
    sw_api.SettingsSectionSpec(
        id="my_universal_toon_ui",
        game_id="*",
        title="Universal Toon",
        shader_ids=("my_universal_toon",),  # shown only on rigs using this shader
        draw_callback=draw_toon_settings,
    )
)
```

### 12. Readiness, Capabilities, Events & Universal Rig Controls
- **Readiness & version**: `sw_api.version`, `sw_api.is_ready()`, `sw_api.when_ready(register_fn, extension_id=EXT_ID)` (runs immediately if ready, or queues until `setup_wizard.register()` completes), `sw_api.supports("multishader" | "events" | "rig.universal_controls" | ...)`.
- **Lifecycle events**: `scope.on(event_name, callback)` / `scope.off(...)` / `sw_api.emit(...)` — events: `"api_ready"`, `"character_setup_finished"`, `"rig_generated"`, `"materials_applied"`, `"character_selected"`, `"animation_imported"`. Listeners registered through `scope.on()` are automatically cleaned up on `scope.unregister_all()`.
- **Universal bone controls**: `sw_api.rig.get_control(rig, "hand.L" | "head" | "hips" | "torso" | ...)` and `sw_api.rig.get_controls(rig, group="fingers" | "fingers.L" | "fingers.R" | "arms" | "legs" | "ik" | "fk" | "torso" | "face" | "all")`.
- **Validator**: `sw_api.validate_extension(EXT_ID)` inspects all 16 `RegistryHub` registries (including rule-only / resolver-only / Lights+-only extensions).

### 13. Per-Extension Updates (`ExtensionUpdateSource`)
Registering an `ExtensionUpdateSource` adds a dedicated **Check for Updates** (and **Update** / **Open**) button directly on that extension's card in **Global Settings → Extensions**:
```python
scope.register_extension_updater(
    sw_api.ExtensionUpdateSource(
        extension_id=EXT_ID,
        name="My Extension",
        current_version="1.0.0",
        update_url="https://api.github.com/repos/user/repo/releases/latest",
        update_channel="github_release",
        homepage_url="https://github.com/user/repo",
    )
)
```
