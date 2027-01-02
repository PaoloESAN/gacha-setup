import addon_utils
import bpy
import importlib
import json
import os
import re
import sys
import time
import traceback
from contextlib import nullcontext
from pathlib import Path

GAME_TO_WIZARD = {
    "GENSHIN_IMPACT": "genshin.setup_wizard_ui",
    "HONKAI_STAR_RAIL": "honkai_star_rail.setup_wizard_ui",
    "ZENLESS_ZONE_ZERO": "zenless_zone_zero.setup_wizard_ui",
    "NEVERNESS_TO_EVERNESS": "neverness_to_everness.setup_wizard_ui",
    "WUTHERING_WAVES": "wuthering_waves.setup_wizard_ui",
    "ARKNIGHTS_ENDFIELD": "arknights_endfield.setup_wizard_ui",
    "PUNISHING_GRAY_RAVEN": "punishing_gray_raven.setup_wizard_ui",
    "HONKAI_IMPACT_3RD": "honkai_impact_3rd.setup_wizard_ui",
    "HONKAI_NEXUS_ANIMA": "honkai_nexus_anima.setup_wizard_ui",
    "MILASTRA_WONDERLAND": "milastra_wonderland.setup_wizard_ui",
    "SILVER_PALACE": "silver_palace.setup_wizard_ui",
}


def load_job():
    if "--" not in sys.argv:
        raise RuntimeError("Missing job.json in arguments.")
    index = sys.argv.index("--")
    if index + 1 >= len(sys.argv):
        raise RuntimeError("Path to job.json was not provided.")
    job_path = Path(sys.argv[index + 1]).resolve()
    return json.loads(job_path.read_text(encoding="utf-8"))


JOB = load_job()
STATUS_PATH = Path(JOB["status_path"])
RESULT_PATH = Path(JOB["result_path"])


def write_status(state, message="", **extra):
    payload = {"state": state, "message": message, "time": time.time(), **extra}
    temp = STATUS_PATH.with_suffix(".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, STATUS_PATH)
    print(f"[GACHA SETUP WORKER] {state}: {message}", flush=True)
    if "traceback" in extra and extra["traceback"]:
        print(f"[GACHA SETUP WORKER] Traceback:\n{extra['traceback']}", flush=True)


def clear_all_objects():
    """Completely clear temporary Blender scene before registering Gacha Setup."""
    try:
        if bpy.context.object and bpy.context.object.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
    except Exception:
        pass

    for obj in list(bpy.data.objects):
        try:
            bpy.data.objects.remove(obj, do_unlink=True)
        except Exception:
            pass

    scene = bpy.context.scene
    for collection in list(scene.collection.children):
        try:
            scene.collection.children.unlink(collection)
        except Exception:
            pass

    for collection in list(bpy.data.collections):
        try:
            if collection.users == 0:
                bpy.data.collections.remove(collection)
        except Exception:
            pass

    for datablocks in (
        bpy.data.cameras,
        bpy.data.lights,
        bpy.data.meshes,
        bpy.data.curves,
    ):
        for datablock in list(datablocks):
            try:
                if datablock.users == 0:
                    datablocks.remove(datablock)
            except Exception:
                pass

    try:
        bpy.data.orphans_purge(
            do_local_ids=True,
            do_linked_ids=True,
            do_recursive=True,
        )
    except Exception:
        pass

    write_status("SCENE_CLEARED", "Temporary scene cleared.")


def ensure_gacha_registered():
    os.environ["GACHA_SETUP_ISOLATED_WORKER"] = "1"
    user_cfg_dir = JOB.get("user_config_dir", "")
    if user_cfg_dir:
        os.environ["GACHA_SETUP_USER_CONFIG_DIR"] = str(user_cfg_dir)
    addon_parent = JOB.get("gacha_addon_parent", "")
    module_name = JOB.get("gacha_module", "setup_wizard")

    if addon_parent and addon_parent not in sys.path:
        sys.path.insert(0, addon_parent)

    write_status("ENABLE_GACHA", "Registering Gacha Setup...")

    enabled = False
    try:
        is_enabled, _ = addon_utils.check(module_name)
        if not is_enabled:
            try:
                bpy.ops.preferences.addon_enable(module=module_name)
            except Exception:
                pass
        enabled, _ = addon_utils.check(module_name)
    except Exception:
        pass

    setup_wizard = importlib.import_module(module_name)
    if not enabled:
        try:
            setup_wizard.register()
        except Exception as exc:
            print(f"[GACHA SETUP WORKER] Direct register notice: {exc!r}", flush=True)

    try:
        try:
            wizard = importlib.import_module(module_name + ".operators.genshin_setup_wizard")
        except ModuleNotFoundError:
            wizard = importlib.import_module(module_name + ".genshin_setup_wizard")
        if hasattr(wizard, "on_register"):
            wizard.on_register()
    except Exception as exc:
        print(f"[GACHA SETUP WORKER] Dependency bootstrap notice: {exc!r}", flush=True)

    if not JOB.get("disable_rigging", False) and "rigify" not in bpy.context.preferences.addons:
        try:
            addon_utils.enable("rigify", default_set=True, persistent=False)
        except Exception as exc:
            print(f"[GACHA SETUP WORKER] Rigify enable notice: {exc!r}", flush=True)

    # Forward external extension addons and local extension packs into the isolated worker
    ext_module_paths = JOB.get("extension_module_paths") or {}
    for ext_mod in JOB.get("extension_addon_modules", ()) or ():
        if not ext_mod or ext_mod == module_name:
            continue
        enabled_ok = False
        try:
            addon_utils.enable(ext_mod, default_set=False, persistent=False)
            if ext_mod in sys.modules:
                enabled_ok = True
                print(f"[GACHA SETUP WORKER] Enabled extension addon: {ext_mod}", flush=True)
        except Exception as exc:
            print(f"[GACHA SETUP WORKER] Extension addon '{ext_mod}' enable notice: {exc!r}", flush=True)
        if not enabled_ok:
            # Fallback for Blender 4.2+ Extensions (bl_ext.<repo>.<id>) under --factory-startup
            pkg_parent = ext_module_paths.get(ext_mod)
            leaf = ext_mod.rsplit(".", 1)[-1]
            if pkg_parent and os.path.isdir(pkg_parent):
                if pkg_parent not in sys.path:
                    sys.path.insert(0, pkg_parent)
                try:
                    mod = importlib.import_module(leaf)
                    if hasattr(mod, "register"):
                        mod.register()
                    print(f"[GACHA SETUP WORKER] Loaded extension module directly: {leaf} (from {pkg_parent})", flush=True)
                except Exception as exc2:
                    print(f"[GACHA SETUP WORKER] Direct extension load '{leaf}' failed: {exc2!r}", flush=True)

    local_ext_dirs = JOB.get("local_extension_dirs", ()) or ()
    if local_ext_dirs:
        try:
            ext_loader_mod = importlib.import_module(module_name + ".extensions.loader")
            loader = ext_loader_mod.ExtensionLoader(search_dirs=local_ext_dirs)
            for status in loader.load_all():
                if not status.loaded:
                    print(
                        f"[GACHA SETUP WORKER] Local extension '{status.extension_id}' failed: {status.error}",
                        flush=True,
                    )
        except Exception as exc:
            print(f"[GACHA SETUP WORKER] Local extension loader notice: {exc!r}", flush=True)

    _sw_info = getattr(setup_wizard, "ADDON_INFO", None) or getattr(setup_wizard, "bl_info", None) or {}
    detected = tuple(_sw_info.get("version", (0, 0, 0)))
    write_status(
        "GACHA_READY",
        "Gacha Setup ready.",
        gacha_version=".".join(str(x) for x in detected),
    )


def apply_settings():
    scene = bpy.context.scene

    if JOB.get("rig_config"):
        try:
            scene["gacha_active_rig_config_json"] = json.dumps(JOB["rig_config"], ensure_ascii=False)
        except Exception:
            pass

    if hasattr(scene, "game_type_dropdown"):
        try:
            scene.game_type_dropdown = JOB["game_type"]
        except Exception:
            pass

    if JOB["game_type"] == "ZENLESS_ZONE_ZERO" and hasattr(scene, "zzz_shader_type"):
        try:
            scene.zzz_shader_type = JOB.get("zzz_shader_type", "LEGACY")
        except Exception:
            pass

    if JOB["game_type"] in ("GENSHIN_IMPACT", "MILASTRA_WONDERLAND") and hasattr(scene, "gi_shader_type"):
        from setup_wizard.utils.genshin_shader_selection import default_genshin_shader
        scene.gi_shader_type = JOB.get("gi_shader_type", default_genshin_shader())

    if JOB["game_type"] == "SILVER_PALACE" and hasattr(scene, "sp_shader_type"):
        from setup_wizard.utils.sp_shader_selection import default_sp_shader
        scene.sp_shader_type = JOB.get("sp_shader_type", default_sp_shader())

    if hasattr(scene, "gacha_ext_shader_override") and JOB.get("ext_shader_override"):
        try:
            scene.gacha_ext_shader_override = JOB["ext_shader_override"]
        except Exception:
            pass

    props = getattr(scene, "character_rigger_props", None)
    if props is None:
        return

    values = {
        "enable_hair_clothes_physics": JOB.get("enable_hair_clothes_physics", False),
        "enable_hair_dress_physics": JOB.get("enable_hair_clothes_physics", False),
        "hair_physics_influence": JOB.get("hair_physics_influence", 0.70),
        "clothes_physics_influence": JOB.get("clothes_physics_influence", 0.40),
        "disable_rigging": JOB.get("disable_rigging", False),
    }
    for name, value in values.items():
        if hasattr(props, name):
            try:
                setattr(props, name, value)
            except Exception:
                pass

    # Restore all scalar rigging properties (IK toggles, pole targets, head tracking, etc.)
    for name, value in JOB.get("rigger_settings", {}).items():
        if hasattr(props, name):
            try:
                setattr(props, name, value)
            except Exception:
                pass

    # Safely restore scene lighting properties if present
    if hasattr(scene, "gi_light_mode"):
        try:
            val = str(JOB.get("gi_light_mode", "0"))
            if val in ('0', '1', '2', '3', '4', '5', '6'):
                scene.gi_light_mode = val
        except Exception:
            pass
    if hasattr(scene, "gi_lighting_control_type"):
        try:
            val = str(JOB.get("gi_lighting_control_type", "PANEL"))
            if val in ('PANEL', 'THIS_PANEL'):
                scene.gi_lighting_control_type = val
        except Exception:
            pass
    if hasattr(scene, "zzz_light_mode"):
        try:
            val = str(JOB.get("zzz_light_mode", "0"))
            if val in ('0', '1', '2', '3', '4', '5', '6'):
                scene.zzz_light_mode = val
        except Exception:
            pass
    if hasattr(scene, "zzz_lighting_control_type"):
        try:
            val = str(JOB.get("zzz_lighting_control_type", "PANEL"))
            if val in ('PANEL', 'THIS_PANEL'):
                scene.zzz_lighting_control_type = val
        except Exception:
            pass
    if hasattr(scene, "hsr_light_mode"):
        try:
            val = str(JOB.get("hsr_light_mode", "0"))
            if val in ('0', '1', '2', '3', '4', '5', '6'):
                scene.hsr_light_mode = val
        except Exception:
            pass
    if hasattr(scene, "hsr_lighting_control_type"):
        try:
            val = str(JOB.get("hsr_lighting_control_type", "PANEL"))
            if val in ('PANEL', 'THIS_PANEL'):
                scene.hsr_lighting_control_type = val
        except Exception:
            pass


def save_and_quit():
    try:
        write_status("PACKAGING", "Packaging finished character...")
        scene = bpy.context.scene

        # Validate result integrity
        mesh_count = sum(1 for obj in scene.objects if obj.type == "MESH")
        if not mesh_count:
            raise RuntimeError("Setup produced no mesh objects.")
        rigger_props = getattr(scene, "character_rigger_props", None)
        rigging_disabled = bool(
            JOB.get("disable_rigging", False)
            or getattr(rigger_props, "disable_rigging", False)
            or scene.get("setup_wizard_rigging_fallback", False)
        )
        is_extension_game = JOB.get("game_type") not in GAME_TO_WIZARD
        if not rigging_disabled and not is_extension_game and not any(
            obj.type == "ARMATURE" and obj.data.get("rig_id") for obj in scene.objects
        ):
            raise RuntimeError("Setup produced no generated rig with rig_id.")

        # Capture collections and loose objects in clean original hierarchy
        top_level_collections = [c.name for c in scene.collection.children]
        loose_objects = [o.name for o in scene.collection.objects]

        # Repair late-appended shader/rig images too, then freeze native absolute
        # paths before changing the blend's directory to the worker temp folder.
        from setup_wizard.utils.texture_utils import prepare_image_paths, path_key
        from setup_wizard.import_order import get_active_character_directory
        missing = prepare_image_paths(JOB.get('character_directory') or get_active_character_directory())
        if missing:
            print(f"[GACHA SETUP WORKER] Unresolved texture files: {', '.join(missing)}", flush=True)

        # Pack textures if imported from an archive (.zip/.7z) OR if any image lives
        # inside a temporary extraction folder (GachaSetup_*, gacha_extract_*, milastra_*).
        # Normal user folders keep their external file paths without packing.
        job_dir_norm = path_key(os.path.dirname(str(RESULT_PATH)))
        temp_markers = ("gachasetup_", "gacha_extract_", "milastra_")

        def _is_temp_image(img_obj):
            fp = bpy.path.abspath(getattr(img_obj, "filepath", "") or "")
            if not fp:
                return False
            norm_fp = path_key(fp)
            if norm_fp.startswith(job_dir_norm + os.sep) or norm_fp == job_dir_norm:
                return True
            return any(m in norm_fp for m in temp_markers)

        should_pack_all = bool(JOB.get("is_archive", False))
        temp_images = [
            img for img in bpy.data.images
            if img.source in ('FILE', 'SEQUENCE')
            and not getattr(img, 'packed_file', None)
            and (should_pack_all or _is_temp_image(img))
        ]
        if should_pack_all or temp_images:
            write_status(
                "SAVING",
                "Packing textures into .blend...",
                collections=top_level_collections,
                loose_objects=loose_objects,
            )
            try:
                for img in temp_images:
                    try:
                        fp = bpy.path.abspath(getattr(img, "filepath", "") or "")
                        if fp and os.path.isfile(fp):
                            img.filepath = os.path.abspath(fp)
                            if not img.has_data:
                                img.reload()
                        img.pack()
                    except Exception as e_p:
                        print(f"[GACHA SETUP WORKER] Notice packing {img.name}: {e_p}")
                if should_pack_all and hasattr(bpy.ops.file, "pack_all"):
                    try:
                        bpy.ops.file.pack_all()
                    except Exception:
                        pass
            except Exception as e_pack:
                print(f"[GACHA SETUP WORKER] Notice in pack textures: {e_pack}")
        else:
            write_status(
                "SAVING",
                "Writing temporary .blend...",
                collections=top_level_collections,
                loose_objects=loose_objects,
            )

        # Stamp game tag inside the saved .blend so Select Character / character_library
        # can detect the character even when loading the file directly from disk.
        try:
            game_tag = str(JOB.get("game_type", "") or "").strip()
            if game_tag:
                from setup_wizard.ui.character_settings_utils import stamp_rig_game
                arms = [obj for obj in scene.objects if obj.type == "ARMATURE"]
                if arms:
                    for arm in arms:
                        stamp_rig_game(arm, game_tag)
                elif rigging_disabled:
                    for obj in scene.objects:
                        if obj.type == "MESH" and not obj.find_armature() and not obj.parent:
                            obj["gacha_game"] = game_tag
        except Exception as e_stamp:
            print(f"[GACHA SETUP WORKER] Game tag stamp notice: {e_stamp}")

        bpy.ops.wm.save_as_mainfile(filepath=str(RESULT_PATH), relative_remap=False)

        write_status(
            "SUCCESS",
            "Setup completed successfully.",
            collections=top_level_collections,
            loose_objects=loose_objects,
            game_type=JOB.get("game_type", ""),
        )
    except Exception:
        write_status(
            "ERROR",
            "Failed while saving isolated result.",
            traceback=traceback.format_exc(),
        )
    finally:
        if bpy.app.background:
            sys.exit(0)
        else:
            bpy.app.timers.register(
                lambda: (bpy.ops.wm.quit_blender(), None)[1],
                first_interval=0.25,
            )
    return None


def run_setup():
    try:
        apply_settings()

        game = JOB["game_type"]
        from setup_wizard.api.registries import get_registry_hub
        is_registered_game = get_registry_hub().games.get(game) is not None
        if game not in GAME_TO_WIZARD and not is_registered_game and not JOB.get("wizard_operator"):
            raise RuntimeError(f"Unsupported game: {game}")

        from setup_wizard.utils.archive_extractor import is_archive_file, extract_character_archive

        character_dir = os.path.abspath(JOB["character_directory"]) if JOB.get("character_directory") else ""
        selected_file = os.path.abspath(JOB["selected_model_file"]) if JOB.get("selected_model_file") else ""

        if selected_file and os.path.basename(selected_file).startswith("._"):
            real_cand = os.path.join(os.path.dirname(selected_file), os.path.basename(selected_file)[2:])
            if os.path.isfile(real_cand):
                selected_file = real_cand

        if character_dir and os.path.basename(character_dir).startswith("._"):
            real_cand = os.path.join(os.path.dirname(character_dir), os.path.basename(character_dir)[2:])
            if os.path.isdir(real_cand) or os.path.isfile(real_cand):
                character_dir = real_cand

        if (selected_file and is_archive_file(selected_file)) or (character_dir and is_archive_file(character_dir)):
            archive_to_extract = selected_file if (selected_file and is_archive_file(selected_file)) else character_dir
            extracted_folder = os.path.join(os.path.dirname(str(RESULT_PATH)), "extracted_runner")
            char_dir, m_file = extract_character_archive(archive_to_extract, extracted_folder)
            character_dir = os.path.abspath(char_dir)
            selected_file = os.path.abspath(m_file) if m_file else ""
            JOB["is_archive"] = True

        if not os.path.isdir(character_dir):
            raise RuntimeError(f"Character directory does not exist: {character_dir}")

        import_order = importlib.import_module(JOB["gacha_module"] + ".import_order")
        import_order.set_active_character_directory(character_dir)

        if selected_file and not os.path.isabs(selected_file):
            candidate = os.path.join(character_dir, selected_file)
            if os.path.isfile(candidate):
                selected_file = candidate
            else:
                selected_file = os.path.abspath(selected_file)

        if selected_file and not os.path.isfile(selected_file):
            candidate = os.path.join(character_dir, os.path.basename(selected_file))
            if os.path.isfile(candidate):
                selected_file = candidate
            else:
                raise RuntimeError(f"Selected model file does not exist: {selected_file}")

        config = json.loads(
            Path(import_order.__file__).with_name("config_ui.json").read_text(encoding="utf-8")
        )
        from setup_wizard.services.isolation.job_payload import resolve_wizard_operator
        wizard_name = JOB.get("wizard_operator") or resolve_wizard_operator(game)
        prefix, suffix = wizard_name.split(".", 1)
        order = config.get("ui_order", {})
        steps = order.get(wizard_name) or order.get(prefix.upper() + "_OT_" + suffix)

        from setup_wizard.services.isolation.workflow import checked_workflow

        write_status("SETUP_RUNNING", "Running setup pipeline...")

        # Restore optional extension scene properties passed by sw_api.isolation.launch_job
        for _pk, _pv in (JOB.get("scene_props") or {}).items():
            if hasattr(bpy.context.scene, _pk):
                try:
                    setattr(bpy.context.scene, _pk, _pv)
                except Exception as _sp_exc:
                    print(f"[ISOLATED] Notice setting scene.{_pk}: {_sp_exc}")

        # Provide a VIEW_3D context override so all steps, operators and third-party addons
        # (like ExpyKit) have access to valid space_data and areas in headless mode.
        screens = [bpy.context.screen] if getattr(bpy.context, "screen", None) else []
        screens.extend([s for s in bpy.data.screens if s not in screens])
        ov = {}
        for s in screens:
            for a in getattr(s, "areas", []):
                if a.type == "VIEW_3D":
                    sp = a.spaces.active if a.spaces else None
                    reg = next((r for r in a.regions if r.type == "WINDOW"), None)
                    ov = {"screen": s, "area": a}
                    if sp:
                        ov["space_data"] = sp
                    if reg and not bpy.app.background:
                        ov["region"] = reg
                    break
            if ov:
                break

        override_ctx = (
            bpy.context.temp_override(**ov)
            if (ov and hasattr(bpy.context, "temp_override"))
            else nullcontext()
        )

        # Resolve any active non-builtin extension shader BEFORE running the pipeline so
        # ShaderDefinition.skip_pipeline_steps can skip built-in shader steps (outlines,
        # head_driver, compositor, builtin_materials, etc.) cleanly without running them first.
        selected_shader_id = None
        selected_shader_def = None
        try:
            from setup_wizard import api as sw_api
            if game in ("GENSHIN_IMPACT", "MILASTRA_WONDERLAND"):
                explicit_ov = str(JOB.get("gi_shader_type") or "")
            elif game == "ZENLESS_ZONE_ZERO":
                explicit_ov = str(JOB.get("zzz_shader_type") or "")
            elif game == "SILVER_PALACE":
                explicit_ov = str(JOB.get("sp_shader_type") or "")
            else:
                explicit_ov = str(JOB.get("ext_shader_override") or "")
            selected_shader_id = sw_api.materials.resolve_effective_extension_shader_id(
                game,
                explicit_ov,
                preferred_shader_id=JOB.get("preferred_shader_id") or None,
            )
            if selected_shader_id:
                selected_shader_def = sw_api.get_registry_hub().shaders.get(selected_shader_id)
        except Exception as exc_sh_pre:
            print(f"[GACHA SETUP WORKER] Pre-resolve extension shader notice: {exc_sh_pre!r}", flush=True)

        if hasattr(import_order, "set_active_extension_shader_override"):
            import_order.set_active_extension_shader_override(selected_shader_id or "")

        try:
            with override_ctx:
                if game == "MILASTRA_WONDERLAND":
                    milastra_steps = order.get("GENSHIN_OT_setup_wizard_ui") or steps
                    expected_milastra = [
                        s for s in milastra_steps
                        if selected_shader_def is None or not selected_shader_def.should_skip_step(s)
                    ]
                    milastra_source = JOB.get("milastra_source") or character_dir
                    op_kwargs = {"gender": JOB.get("milastra_gender", "GIRL")}
                    if milastra_source and os.path.isfile(milastra_source) and milastra_source.lower().endswith(".zip"):
                        op_kwargs["filepath"] = milastra_source
                    else:
                        op_kwargs["directory"] = milastra_source
                    with checked_workflow(import_order, expected_milastra):
                        bpy.ops.milastra_wonderland.setup_wizard_ui("EXEC_DEFAULT", **op_kwargs)
                elif not steps:
                    # Extension-owned wizard operator (not defined in config_ui.json ui_order)
                    op_group = getattr(bpy.ops, prefix, None)
                    ext_op = getattr(op_group, suffix, None) if op_group is not None else None
                    if ext_op is None:
                        raise RuntimeError(f"Extension wizard operator '{wizard_name}' is not registered.")
                    op_kwargs = dict(JOB.get("operator_kwargs") or {})
                    try:
                        valid_props = set(ext_op.get_rna_type().properties.keys())
                    except Exception:
                        valid_props = set()
                    if selected_file and os.path.isfile(selected_file) and "filepath" in valid_props and "filepath" not in op_kwargs:
                        op_kwargs["filepath"] = selected_file
                    if character_dir and "directory" in valid_props and "directory" not in op_kwargs:
                        op_kwargs["directory"] = character_dir
                    if valid_props:
                        op_kwargs = {k: v for k, v in op_kwargs.items() if k in valid_props}
                    res = ext_op("EXEC_DEFAULT", **op_kwargs)
                    if "FINISHED" not in res:
                        raise RuntimeError(f"Extension operator '{wizard_name}' returned {res}")
                else:
                    expected_steps = [
                        s for s in steps
                        if selected_shader_def is None or not selected_shader_def.should_skip_step(s)
                    ]
                    with checked_workflow(import_order, expected_steps):
                        if selected_file and os.path.isfile(selected_file):
                            import_op = import_order.ComponentFunctionFactory.create_component_function(
                                "import_character_model"
                            )
                            import_op(
                                "EXEC_DEFAULT",
                                filepath=selected_file,
                                file_directory=character_dir,
                                next_step_idx=1,
                                invoker_type="invoke_next_step_ui",
                                high_level_step_name=wizard_name,
                                game_type=game,
                            )
                        else:
                            import_order.NextStepInvoker().invoke(
                                0,
                                "invoke_next_step_ui",
                                file_path_to_cache=character_dir,
                                high_level_step_name=wizard_name,
                                game_type=game,
                            )
        finally:
            if hasattr(import_order, "set_active_extension_shader_override"):
                import_order.set_active_extension_shader_override("")

        # If the user selected a non-builtin extension shader (explicitly or via Global Settings default /
        # universal multishader), apply it now via the normalized MaterialsAPI so textures & role templates
        # are bound cleanly.
        try:
            if selected_shader_id:
                from setup_wizard import api as sw_api
                armatures = [
                    o for o in bpy.context.scene.objects
                    if o.type == "ARMATURE"
                    and not any(k in o.name.lower() for k in ("lighting", "facerig", "eyerig", "metarig", "wgt"))
                ]
                target_arm = max(armatures, key=lambda o: len(o.data.bones), default=None)
                if target_arm is not None:
                    res = sw_api.materials.apply_shader_to_character(
                        bpy.context,
                        target_arm,
                        selected_shader_id,
                        game_id=game,
                        textures_dir=character_dir,
                    )
                    print(f"[GACHA SETUP WORKER] Applied extension shader '{selected_shader_id}': {res}", flush=True)
        except Exception as exc_sh:
            print(f"[GACHA SETUP WORKER] Extension shader apply notice: {exc_sh!r}", flush=True)

        try:
            from setup_wizard.api.events import emit_event
            emit_event(
                "character_setup_finished",
                game_id=game,
                character_directory=character_dir,
                context=bpy.context,
            )
        except Exception:
            pass

        if bpy.app.background:
            save_and_quit()
        else:
            bpy.app.timers.register(save_and_quit, first_interval=0.75)
    except Exception:
        write_status(
            "ERROR",
            "Error during setup process.",
            traceback=traceback.format_exc(),
        )
        if bpy.app.background:
            sys.exit(1)
        else:
            bpy.app.timers.register(
                lambda: (bpy.ops.wm.quit_blender(), None)[1],
                first_interval=0.5,
            )
    return None


def bootstrap():
    os.environ["GACHA_SETUP_IN_ISOLATED_WORKER"] = "1"
    try:
        clear_all_objects()
        ensure_gacha_registered()
        if bpy.app.background:
            run_setup()
        else:
            bpy.app.timers.register(run_setup, first_interval=1.0)
    except Exception:
        write_status(
            "ERROR",
            "Error initializing isolated setup.",
            traceback=traceback.format_exc(),
        )
        if bpy.app.background:
            sys.exit(1)
        else:
            bpy.app.timers.register(
                lambda: (bpy.ops.wm.quit_blender(), None)[1],
                first_interval=0.5,
            )
    return None


if bpy.app.background:
    bootstrap()
else:
    bpy.app.timers.register(bootstrap, first_interval=0.25)
