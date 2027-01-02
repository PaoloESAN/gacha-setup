import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path
import bpy

from setup_wizard.services.isolation import face_widget_manager, rig_ui_manager

_ACTIVE_JOB = None
_POLL_TIMER_REGISTERED = False


def is_isolated_mode_enabled():
    """Check if safe isolated setup mode is enabled in add-on preferences."""
    try:
        pref = bpy.context.preferences.addons.get("setup_wizard")
        if pref and hasattr(pref.preferences, "setup_execution_mode"):
            return pref.preferences.setup_execution_mode == "ISOLATED"
    except Exception:
        pass
    return True


def should_auto_cleanup():
    try:
        pref = bpy.context.preferences.addons.get("setup_wizard")
        if pref and hasattr(pref.preferences, "auto_cleanup_temp_blend"):
            return bool(pref.preferences.auto_cleanup_temp_blend)
    except Exception:
        pass
    return True


SETUP_LOG_TEXT_NAME = "Gacha_Setup_Log"


def store_setup_log_text(log_path, extra_header=""):
    """Store the isolated setup log inside a Blender Text datablock so it survives temp cleanup."""
    content = ""
    if log_path and os.path.isfile(log_path):
        try:
            content = Path(log_path).read_text(encoding="utf-8", errors="replace")
        except Exception as exc:
            content = f"Could not read log file '{log_path}': {exc}\n"
    if not content and not extra_header:
        return None
    text = bpy.data.texts.get(SETUP_LOG_TEXT_NAME)
    if text is None:
        text = bpy.data.texts.new(SETUP_LOG_TEXT_NAME)
    text.clear()
    payload = f"{extra_header}\n{content}" if extra_header else content
    text.write(payload)
    try:
        text.use_fake_user = False
    except Exception:
        pass
    return text


def draw_setup_status_box(sub_layout, context, column):
    """Draws execution status and cancel/open log buttons in wizard UI panels."""
    is_running = getattr(context.scene, "gacha_setup_is_running", False) and _ACTIVE_JOB is not None
    column.enabled = not is_running
    if is_running:
        status_row = sub_layout.row(align=True)
        status_row.label(
            text=getattr(context.scene, "gacha_setup_status", "Processing in background..."),
            icon="TIME",
        )
        status_row.operator("hoyoverse.cancel_isolated_setup", text="", icon="CANCEL")
    else:
        status_txt = getattr(context.scene, "gacha_setup_status", "")
        if status_txt and status_txt != "Idle":
            status_row = sub_layout.row(align=True)
            icon = (
                "ERROR"
                if "error" in status_txt.lower() or "failed" in status_txt.lower()
                else "CHECKMARK"
            )
            status_row.label(text=status_txt[:50], icon=icon)
            has_text = bpy.data.texts.get(SETUP_LOG_TEXT_NAME) is not None
            last_log = getattr(context.scene, "gacha_setup_last_log", "")
            has_file = bool(last_log and os.path.isfile(last_log))
            if has_text or has_file:
                status_row.operator(
                    "hoyoverse.open_isolated_setup_log", text="", icon="TEXT"
                )


def _runner_path():
    return Path(__file__).resolve().with_name("isolated_runner.py")


def snapshot_settings(scene, game_type=""):
    props = getattr(scene, "character_rigger_props", None)
    physics = False
    hair = 0.70
    clothes = 0.40
    disable_rigging = False

    if props is not None:
        physics = bool(
            getattr(
                props,
                "enable_hair_clothes_physics",
                getattr(props, "enable_hair_dress_physics", False),
            )
        )
        hair = float(getattr(props, "hair_physics_influence", 0.70))
        clothes = float(getattr(props, "clothes_physics_influence", 0.40))
        disable_rigging = bool(getattr(props, "disable_rigging", False))

    current_game = game_type or getattr(scene, "game_type_dropdown", "ZENLESS_ZONE_ZERO")
    from setup_wizard.utils.genshin_shader_selection import get_genshin_shader_selection
    from setup_wizard.utils.sp_shader_selection import get_sp_shader_selection
    preferred_shader_id = ""
    try:
        from setup_wizard.core.user_store import UserConfigStore
        preferred_shader_id = UserConfigStore().get_preferred_shader(current_game) or ""
    except Exception:
        preferred_shader_id = ""
    values = {
        "game_type": current_game,
        "sp_shader_type": get_sp_shader_selection(scene),
        "gi_shader_type": get_genshin_shader_selection(scene),
        "zzz_shader_type": getattr(scene, "zzz_shader_type", "LEGACY"),
        "ext_shader_override": getattr(scene, "gacha_ext_shader_override", "DEFAULT"),
        "preferred_shader_id": preferred_shader_id,
        "enable_hair_clothes_physics": physics,
        "hair_physics_influence": hair,
        "clothes_physics_influence": clothes,
        "disable_rigging": disable_rigging,
    }
    if props is not None:
        values["rigger_settings"] = {
            prop.identifier: getattr(props, prop.identifier)
            for prop in props.bl_rna.properties
            if prop.identifier != "rna_type"
            and not prop.is_readonly
            and prop.type in {"BOOLEAN", "INT", "FLOAT", "STRING", "ENUM"}
            and not getattr(prop, "is_array", False)
            and isinstance(getattr(props, prop.identifier), (bool, int, float, str))
        }
    return values


def _read_status(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return {}


def job_is_running():
    return bool(_ACTIVE_JOB and _ACTIVE_JOB["process"].poll() is None)


def cancel_job():
    global _ACTIVE_JOB
    if not _ACTIVE_JOB:
        scene = getattr(bpy.context, "scene", None)
        if scene and getattr(scene, "gacha_setup_is_running", False):
            scene.gacha_setup_is_running = False
            if hasattr(scene, "gacha_setup_status"):
                scene.gacha_setup_status = "Idle"
            return True
        return False
    try:
        proc = _ACTIVE_JOB.get("process")
        if proc and proc.poll() is None:
            proc.terminate()
        job_dir = _ACTIVE_JOB.get("job_dir")
        if job_dir and os.path.isdir(job_dir) and should_auto_cleanup():
            shutil.rmtree(job_dir, ignore_errors=True)
    except Exception:
        pass
    finally:
        _ACTIVE_JOB = None
        if hasattr(bpy.types.Scene, "gacha_setup_is_running"):
            bpy.context.scene.gacha_setup_is_running = False
        if hasattr(bpy.types.Scene, "gacha_setup_status"):
            bpy.context.scene.gacha_setup_status = "Cancelled by user"
    return True


def _get_current_addon_version():
    """Return the current setup_wizard version string (e.g. '4.0.0')."""
    try:
        import setup_wizard
        _sw_info = getattr(setup_wizard, "ADDON_INFO", None) or getattr(setup_wizard, "bl_info", None) or {}
        ver = tuple(_sw_info.get("version", ()))
        if ver:
            return ".".join(str(x) for x in ver)
    except Exception:
        pass
    return ""


def launch_job(
    context,
    operator,
    character_dir,
    selected_model_file="",
    game_type="",
    high_level_step_name="",
    extra_job_data=None,
):
    global _ACTIVE_JOB

    if _ACTIVE_JOB and _ACTIVE_JOB["process"].poll() is None:
        if operator:
            operator.report({"WARNING"}, "A setup process is already running.")
        return {"CANCELLED"}

    from setup_wizard.utils.archive_extractor import is_archive_file, extract_character_archive

    archive_file = ""
    if selected_model_file and is_archive_file(selected_model_file):
        archive_file = selected_model_file
    elif character_dir and is_archive_file(character_dir):
        archive_file = character_dir

    # Compute the raw source path BEFORE archive extraction for cache lookup.
    raw_source_path = archive_file or selected_model_file or character_dir or ""
    if raw_source_path:
        raw_source_path = os.path.abspath(bpy.path.abspath(raw_source_path))

    settings_snapshot = snapshot_settings(context.scene, game_type=game_type)
    effective_game = game_type or settings_snapshot.get("game_type", "")
    current_version = _get_current_addon_version()

    try:
        from setup_wizard.core.paths import (
            build_setup_cache_signature,
            find_cached_library_entry,
        )
        from setup_wizard.services import character_library

        cache_signature = build_setup_cache_signature(effective_game, settings_snapshot)
        if raw_source_path and current_version:
            cached_entry = find_cached_library_entry(
                character_library.read_catalog(),
                source_path=raw_source_path,
                game_type=effective_game,
                addon_version=current_version,
                setup_signature=cache_signature,
                blender_version=tuple(bpy.app.version),
            )
            if cached_entry is not None:
                try:
                    character_library.append_character(cached_entry, context, link=False)
                    label = cached_entry.get("label") or cached_entry.get("name", "Character")
                    if hasattr(bpy.types.Scene, "gacha_setup_status"):
                        context.scene.gacha_setup_status = f"Loaded cached character: {label}"
                    if operator:
                        operator.report(
                            {"INFO"},
                            f"Loaded cached character '{label}' (v{current_version}) from library.",
                        )
                    return {"FINISHED"}
                except Exception as cache_exc:
                    print(f"[GACHA SETUP] Cache load notice (re-running setup): {cache_exc}")
    except Exception as lookup_exc:
        cache_signature = None
        print(f"[GACHA SETUP] Cache lookup notice: {lookup_exc}")

    job_dir = Path(tempfile.mkdtemp(prefix="GachaSetup_"))

    if archive_file:
        extracted_root = job_dir / "extracted"
        extracted_root.mkdir(parents=True, exist_ok=True)
        try:
            char_dir, model_file = extract_character_archive(archive_file, str(extracted_root))
            character_dir = char_dir
            selected_model_file = model_file
            print(f"[GACHA SETUP] Decompressed archive '{os.path.basename(archive_file)}' into '{character_dir}' (model: '{os.path.basename(selected_model_file)}')")
        except Exception as e_ext:
            if operator:
                operator.report({"ERROR"}, f"Failed to extract archive: {e_ext}")
            try:
                shutil.rmtree(job_dir, ignore_errors=True)
            except Exception:
                pass
            return {"CANCELLED"}
    else:
        character_dir = os.path.abspath(bpy.path.abspath(character_dir)) if character_dir else ""
        if selected_model_file:
            selected_model_file = os.path.abspath(bpy.path.abspath(selected_model_file))
            if not character_dir and os.path.isfile(selected_model_file):
                character_dir = os.path.dirname(selected_model_file)

    if not character_dir or not os.path.isdir(character_dir):
        if operator:
            operator.report({"ERROR"}, "Please select a valid character folder, archive (.zip/.7z/.rar), or model file.")
        try:
            shutil.rmtree(job_dir, ignore_errors=True)
        except Exception:
            pass
        return {"CANCELLED"}

    runner = _runner_path()
    if not runner.is_file():
        if operator:
            operator.report({"ERROR"}, "isolated_runner.py not found.")
        try:
            shutil.rmtree(job_dir, ignore_errors=True)
        except Exception:
            pass
        return {"CANCELLED"}

    # Determine module root and addon parent
    module_root = Path(__file__).resolve().parent.parent.parent
    module_name = module_root.name
    addon_parent = str(module_root.parent)

    job_json = job_dir / "job.json"
    status_path = job_dir / "status.json"
    result_path = job_dir / "character_result.blend"
    log_path = job_dir / "isolated_blender.log"

    job = dict(settings_snapshot)
    from setup_wizard.services.isolation.job_payload import (
        collect_extension_context,
        resolve_wizard_operator,
    )
    from setup_wizard.extensions.loader import get_default_extensions_dir

    enabled_addons = []
    try:
        enabled_addons = list(bpy.context.preferences.addons.keys())
    except Exception:
        pass
    ext_ctx = collect_extension_context(
        extension_dirs=[str(get_default_extensions_dir())],
        enabled_addon_modules=enabled_addons,
        rigger_settings=job.get("rigger_settings"),
    )
    try:
        wizard_op = resolve_wizard_operator(game_type or job.get("game_type", ""))
    except KeyError:
        wizard_op = ""

    job.update(
        {
            "character_directory": character_dir,
            "selected_model_file": selected_model_file or "",
            "is_archive": bool(archive_file),
            "archive_path": archive_file or "",
            "gacha_module": module_name,
            "gacha_addon_parent": addon_parent,
            "status_path": str(status_path),
            "result_path": str(result_path),
            "wizard_operator": wizard_op,
            **ext_ctx,
        }
    )
    if extra_job_data:
        job.update(extra_job_data)
    job_json.write_text(json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8")

    log_handle = open(log_path, "w", encoding="utf-8", errors="replace")

    # Run in background (--background) to keep the setup completely headless
    command = [
        bpy.app.binary_path,
        "--background",
        "--factory-startup",
        "--python",
        str(runner),
        "--",
        str(job_json),
    ]

    popen_kwargs = {
        "cwd": str(job_dir),
        "stdout": log_handle,
        "stderr": subprocess.STDOUT,
    }
    # On Windows, suppress any CMD console window popup
    if sys.platform == "win32":
        popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)

    try:
        process = subprocess.Popen(command, **popen_kwargs)
    except Exception as exc:
        log_handle.close()
        shutil.rmtree(job_dir, ignore_errors=True)
        if operator:
            operator.report({"ERROR"}, f"Could not launch background Blender process: {exc!r}")
        return {"CANCELLED"}

    _ACTIVE_JOB = {
        "process": process,
        "job_dir": str(job_dir),
        "status_path": str(status_path),
        "result_path": str(result_path),
        "log_path": str(log_path),
        "log_handle": log_handle,
        "originating_scene_name": context.scene.name,
        "game_type": effective_game,
        "is_archive": bool(archive_file) or bool(job.get("is_archive", False)),
        "character_directory": character_dir,
        "source_path": raw_source_path,
        "addon_version": current_version,
        "setup_signature": cache_signature,
    }

    scene = context.scene
    if hasattr(bpy.types.Scene, "gacha_setup_is_running"):
        scene.gacha_setup_is_running = True
    if hasattr(bpy.types.Scene, "gacha_setup_status"):
        scene.gacha_setup_status = "Starting background setup..."
    if hasattr(bpy.types.Scene, "gacha_setup_last_log"):
        scene.gacha_setup_last_log = str(log_path)

    _ensure_poll_timer()
    if operator:
        operator.report(
            {"INFO"},
            "Setup started in background. Character will be added automatically.",
        )
    return {"FINISHED"}


def _ensure_poll_timer():
    global _POLL_TIMER_REGISTERED
    if _POLL_TIMER_REGISTERED:
        return
    _POLL_TIMER_REGISTERED = True
    bpy.app.timers.register(_poll_job, first_interval=0.5, persistent=False)


def _tag_all_areas_redraw():
    try:
        for window in bpy.context.window_manager.windows:
            for area in window.screen.areas:
                if area.type in ("VIEW_3D", "NODE_EDITOR", "PROPERTIES"):
                    area.tag_redraw()
    except Exception:
        pass


def _poll_job():
    global _ACTIVE_JOB, _POLL_TIMER_REGISTERED

    if not _ACTIVE_JOB:
        _POLL_TIMER_REGISTERED = False
        return None

    scene = bpy.data.scenes.get(_ACTIVE_JOB.get("originating_scene_name", "")) or bpy.context.scene
    status = _read_status(_ACTIVE_JOB["status_path"])
    state = status.get("state", "RUNNING")
    message = status.get("message", "")
    if message:
        scene.gacha_setup_status = f"{message}"
    _tag_all_areas_redraw()

    process = _ACTIVE_JOB["process"]
    return_code = process.poll()
    if return_code is None:
        return 0.5  # Next poll in 0.5s

    # Process finished
    try:
        _ACTIVE_JOB["log_handle"].flush()
        _ACTIVE_JOB["log_handle"].close()
    except Exception:
        pass

    result_path = _ACTIVE_JOB["result_path"]
    job_dir = _ACTIVE_JOB["job_dir"]
    status = _read_status(_ACTIVE_JOB["status_path"])

    # Always store the setup log in a Blender Text datablock before any temp cleanup.
    try:
        extra_hdr = ""
        if status.get("traceback"):
            extra_hdr = f"=== STATUS: {status.get('state')} ===\n{status.get('traceback')}\n=== WORKER LOG ==="
        store_setup_log_text(_ACTIVE_JOB.get("log_path", ""), extra_header=extra_hdr)
    except Exception as log_err:
        print(f"[GACHA SETUP] Could not store setup log text: {log_err}")

    if status.get("state") == "SUCCESS" and os.path.isfile(result_path):
        try:
            manifest_collections = status.get("collections", [])
            manifest_loose = status.get("loose_objects", [])
            effective_game_type = _ACTIVE_JOB.get("game_type") or status.get("game_type", "")
            rig_stats = append_result(
                result_path,
                manifest_collections=manifest_collections,
                manifest_loose_objects=manifest_loose,
                target_scene=scene,
                game_type=effective_game_type,
                character_directory=_ACTIVE_JOB.get('character_directory', ''),
            )
            if rig_stats.get('rig_ui_errors'):
                print(f"[GACHA SETUP] Rig UI notices: {rig_stats.get('rig_ui_errors')}")
            scene.gacha_setup_status = "Setup completed successfully."

            # Optionally save a copy of the finished .blend under <saved_blends_directory>/<short_name>/
            # and register it in the Select Character library automatically.
            try:
                from setup_wizard.core.paths import (
                    build_saved_blend_destination,
                    normalize_source_path,
                )
                from setup_wizard.core.user_store import UserConfigStore
                from setup_wizard.services import character_library

                prefs = UserConfigStore().load_general_prefs()
                saved_parent = (prefs.saved_blends_directory or "").strip()
                if saved_parent:
                    char_label = (
                        (manifest_collections[0] if manifest_collections else "")
                        or Path(_ACTIVE_JOB.get("character_directory", "")).name
                        or "Character"
                    )
                    dest = build_saved_blend_destination(saved_parent, effective_game_type, char_label)
                    if dest is not None:
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(result_path, dest)
                        metadata = {
                            "source_path": normalize_source_path(_ACTIVE_JOB.get("source_path", "")),
                            "addon_version": _ACTIVE_JOB.get("addon_version") or _get_current_addon_version(),
                            "setup_signature": _ACTIVE_JOB.get("setup_signature"),
                        }
                        character_library.add_blend(str(dest), effective_game_type, metadata=metadata)
                        print(f"[GACHA SETUP] Saved character .blend to '{dest}' and added to Select Character library.")
            except Exception as save_err:
                print(f"[GACHA SETUP] Saved .blend library notice: {save_err}")

            # Pack textures if imported from an archive (.zip/.7z) OR if any image still
            # references a file inside job_dir before we delete job_dir.
            from setup_wizard.utils.texture_utils import path_key
            norm_job_dir = path_key(job_dir)
            is_arch = bool(_ACTIVE_JOB.get("is_archive", False))
            unpacked_in_job_dir = []
            for img in bpy.data.images:
                if img.source not in ('FILE', 'SEQUENCE') or getattr(img, 'packed_file', None):
                    continue
                fp = bpy.path.abspath(getattr(img, 'filepath', '') or '')
                norm_fp = path_key(fp) if fp else ''
                in_job_dir = bool(norm_fp) and (norm_fp.startswith(norm_job_dir + os.sep) or norm_fp == norm_job_dir)
                if is_arch or in_job_dir:
                    try:
                        if fp and os.path.isfile(fp) and not img.has_data:
                            img.reload()
                        img.pack()
                    except Exception as e_pack:
                        print(f"[GACHA SETUP] Notice packing '{img.name}': {e_pack}")
                    if in_job_dir and not getattr(img, 'packed_file', None):
                        unpacked_in_job_dir.append(img.name)

            # Automatically clean up temporary blend file and directory if enabled,
            # but never delete job_dir while unpacked images still depend on it.
            if should_auto_cleanup():
                if unpacked_in_job_dir:
                    print(
                        f"[GACHA SETUP] Keeping temporary directory '{job_dir}' because "
                        f"{len(unpacked_in_job_dir)} image(s) could not be packed: "
                        f"{', '.join(unpacked_in_job_dir[:5])}"
                    )
                else:
                    try:
                        shutil.rmtree(job_dir, ignore_errors=True)
                        print(f"[GACHA SETUP] Cleaned up temporary files: {job_dir}")
                    except Exception as del_err:
                        print(f"[GACHA SETUP] Cleanup notice: {del_err}")
        except Exception as exc:
            scene.gacha_setup_status = f"Error appending character: {exc}"
            print(f"[GACHA SETUP] Error in append_result:\n{traceback.format_exc()}")
    else:
        err_msg = status.get("message") or f"Process exited with code {return_code}. Check log."
        scene.gacha_setup_status = f"Setup failed: {err_msg}"
        if status.get("traceback"):
            print(f"[GACHA SETUP CHILD ERROR]\n{status['traceback']}")

    scene.gacha_setup_is_running = False
    _tag_all_areas_redraw()

    _ACTIVE_JOB = None
    _POLL_TIMER_REGISTERED = False
    return None


def append_result(
    result_path,
    manifest_collections=None,
    manifest_loose_objects=None,
    target_scene=None,
    game_type="",
    character_directory="",
):
    """
    Appends finished character from the temporary .blend into target scene,
    deduplicates FaceRig widgets, registers Rig UI to eliminate lag, and
    synchronizes scene-level settings (Color Management, SSR, Compositor).
    """
    result_path = str(Path(result_path).resolve())
    if not os.path.isfile(result_path):
        raise FileNotFoundError(f"Result file not found: {result_path}")

    canonical_widgets = face_widget_manager.capture_existing_face_widgets()
    existing_images = set(bpy.data.images)
    existing_texts = set(bpy.data.texts)

    # Detect if this is a Zenless Zone Zero character import
    is_zzz = ("ZENLESS" in str(game_type).upper() or str(game_type).upper() == "ZZZ")

    with bpy.data.libraries.load(result_path, link=False) as (data_from, data_to):
        # Generated UI Texts may have no ID users, so collections alone do not
        # bring them into the foreground process. Loading a Text does not run it.
        data_to.texts = list(data_from.texts)
        available_colls = list(data_from.collections)
        if manifest_collections:
            chosen_colls = [c for c in manifest_collections if c in available_colls]
            data_to.collections = chosen_colls if chosen_colls else available_colls
        else:
            data_to.collections = available_colls

        available_objs = list(data_from.objects)
        if manifest_loose_objects:
            data_to.objects = [o for o in manifest_loose_objects if o in available_objs]

        if not is_zzz:
            is_zzz = any(
                m in ("ZZZ Shader Eye", "Kythera's ZZZ Face Shader V1.5", "Kythera's ZZZ Shader V1.5")
                or (isinstance(m, str) and m.startswith("ZZZ Shader"))
                for m in getattr(data_from, "materials", [])
            )

        # Import ZZZ Eye Shader into active scene if not already imported (multi-character deduplication)
        if is_zzz:
            zzz_eye_materials = ["ZZZ Shader Eye"]
            needed_eye_mats = [
                m for m in zzz_eye_materials
                if m not in bpy.data.materials and m in getattr(data_from, "materials", [])
            ]
            if needed_eye_mats:
                data_to.materials = needed_eye_mats

    # Ensure imported ZZZ eye materials have fake users so they persist for manual assignment
    for loaded_mat in (getattr(data_to, "materials", None) or []):
        if loaded_mat:
            loaded_mat.use_fake_user = True

    # Import FBX animation actions (takes) too. The collections/objects load
    # above only pulls those datablocks (+ their direct dependencies), so
    # 0-user take actions from the worker file would be silently lost and the
    # character would end up with no animations in the main file.
    try:
        with bpy.data.libraries.load(result_path, link=False) as (a_from, a_to):
            existing_actions = set(bpy.data.actions.keys())
            a_to.actions = [
                a for a in a_from.actions
                if a not in existing_actions
            ]
    except Exception as ex:
        print(f"[GACHA SETUP] Actions append notice: {ex}")
        a_to = None
    for loaded_action in (getattr(a_to, "actions", None) or []):
        if loaded_action:
            try:
                loaded_action.use_fake_user = True
            except Exception:
                pass

    # Fallback: If ZZZ eye material was not present in result_path for any reason, load from bundled shader blend
    if is_zzz:
        remaining_eye_mats = [
            m for m in ["ZZZ Shader Eye"]
            if m not in bpy.data.materials
        ]
        if remaining_eye_mats:
            try:
                from setup_wizard.import_order import get_shader_file_path
                from setup_wizard.domain.game_types import GameType
                shader_file = get_shader_file_path(GameType.ZENLESS_ZONE_ZERO.name, "main")
                if shader_file and os.path.isfile(shader_file):
                    with bpy.data.libraries.load(shader_file, link=False) as (s_from, s_to):
                        s_to.materials = [m for m in s_from.materials if m in remaining_eye_mats]
                    for s_mat in (s_to.materials or []):
                        if s_mat:
                            s_mat.use_fake_user = True
            except Exception as ex:
                print(f"[GACHA SETUP] ZZZ eye shader fallback import notice: {ex}")

    # The foreground process may resolve // paths against a different file/cwd.
    # Restore only the new images, never textures from existing characters.
    from setup_wizard.utils.texture_utils import prepare_image_paths
    imported_images = [img for img in bpy.data.images if img not in existing_images]
    missing = prepare_image_paths(character_directory, images=imported_images, source_blend=result_path)
    if missing:
        print(f"[GACHA SETUP] Unresolved texture files: {', '.join(missing)}")

    target = target_scene or bpy.context.scene
    scene_root = target.collection
    all_imported_objects = []

    # Link imported collections directly with original hierarchy
    for loaded_coll in (data_to.collections or []):
        if loaded_coll is None:
            continue
        if loaded_coll.name not in scene_root.children:
            scene_root.children.link(loaded_coll)
        all_imported_objects.extend(list(loaded_coll.all_objects))

    # Link loose objects if any (route widget empties like Head_Pole to WGTS)
    char_wgts_coll = next((c for c in (data_to.collections or []) if c and c.name.startswith("WGTS_")), None)
    if not char_wgts_coll:
        char_wgts_coll = next((c for c in bpy.data.collections if c.name.startswith("WGTS_")), None)

    for loaded_obj in (data_to.objects or []):
        if loaded_obj is None:
            continue
        is_hp = loaded_obj.name.startswith("Head_Pole") or loaded_obj.name.lower() in ("head_pole", "head pole")
        if is_hp and char_wgts_coll:
            if loaded_obj.name not in char_wgts_coll.objects:
                char_wgts_coll.objects.link(loaded_obj)
            loaded_obj.hide_viewport = True
            loaded_obj.hide_render = True
            for uc in list(loaded_obj.users_collection):
                if uc != char_wgts_coll:
                    try:
                        uc.objects.unlink(loaded_obj)
                    except Exception:
                        pass
        else:
            if loaded_obj.name not in scene_root.objects:
                scene_root.objects.link(loaded_obj)
        all_imported_objects.append(loaded_obj)

    # 1. Deduplicate FaceRig widgets
    face_stats = face_widget_manager.dedupe_shared_face_widgets(
        all_imported_objects, canonical_widgets
    )

    # Register only UIs from this completed isolated job, never arbitrary Texts
    # already present in the user's file. The manager matches each rig_id.
    imported_texts = [text for text in bpy.data.texts if text not in existing_texts]
    rig_stats = rig_ui_manager.initialize_rig_uis(all_imported_objects, texts=imported_texts)

    # Check if the imported character uses a non-builtin extension shader.
    # Built-in game compositors (e.g. NTE YH Shader compositor) are tuned for the
    # game's built-in shader and should NOT be forced onto extension shaders unless
    # the shader explicitly opts in via metadata={"use_game_compositor": True}.
    skip_game_compositor = False
    try:
        from setup_wizard import api as sw_api
        hub = sw_api.get_registry_hub()
        for obj in all_imported_objects:
            if obj and obj.type == "ARMATURE":
                active_sid = str(
                    obj.get("gacha_active_shader_id")
                    or (obj.data.get("gacha_active_shader_id") if getattr(obj, "data", None) else "")
                    or ""
                ).strip()
                if active_sid:
                    sdef = hub.shaders.get(active_sid)
                    if sdef is not None and sdef.skips_compositor:
                        skip_game_compositor = True
                        break
    except Exception:
        pass

    # 3. Synchronize scene-level settings (Color Management, EEVEE SSR, Compositor nodes)
    sync_scene_environment(
        target_scene=target,
        game_type=game_type,
        skip_compositor=skip_game_compositor,
    )

    # 4. Exclude and hide widget collections (unchecks the viewport checkbox in outliner)
    exclude_widget_collections(target)

    # 5. Ensure ZZZ face outline mask is generated on all imported face meshes (excluding widgets)
    gt = (game_type or "").upper()
    if gt in ("ZENLESS_ZONE_ZERO", "ZZZ"):
        try:
            from setup_wizard.services.zzz_outline_mask_service import create_face_outline_mask
            for obj in all_imported_objects:
                if obj and obj.type == 'MESH':
                    o_low = obj.name.lower()
                    is_wgt = obj.name.startswith("WGT-") or any(kw in o_low for kw in ["wgt", "facerig", "panel", "picker", "slider", "control", "shape"]) or any(c.name.startswith("WGTS") or "wgt" in c.name.lower() or "facerig" in c.name.lower() for c in obj.users_collection)
                    if is_wgt:
                        obj.modifiers.clear()
                        continue
                    if ("face" in o_low and "shadow" not in o_low) or any(slot.material and "face" in slot.material.name.lower() and "shadow" not in slot.material.name.lower() for slot in obj.material_slots):
                        create_face_outline_mask(obj, configure_modifier=True)
        except Exception as e_fom:
            print(f"[ZZZ] Notice setting up face outline mask during append: {e_fom}")

    # Appending can link nested widget collections at scene root as well.
    # Preserve the compact Bangboo hierarchy in the destination scene.
    bangboo_rigs = {o for o in all_imported_objects
                   if o.type == 'ARMATURE' and o.data.get('bangboo_widget_unit')}
    if bangboo_rigs:
        from setup_wizard.character_rig_setup.bangboo_rig import organize_bangboo_collections
        for rig in bangboo_rigs:
            organize_bangboo_collections(rig, scene=target)

    if (game_type or '').upper() == 'HONKAI_NEXUS_ANIMA':
        from setup_wizard.utils.hna_material_utils import configure_runtime_settings
        configure_runtime_settings(all_imported_objects)

    # Select primary armature for immediate user interaction and stamp game tag
    try:
        from setup_wizard.ui.character_settings_utils import stamp_rig_game
        armatures = [o for o in all_imported_objects if o.type == "ARMATURE"]
        for arm in armatures:
            if game_type:
                stamp_rig_game(arm, game_type)
        if armatures:
            bpy.context.view_layer.objects.active = armatures[0]
            armatures[0].select_set(True)
    except Exception:
        pass

    try:
        bpy.context.view_layer.update()
    except Exception:
        pass

    print(
        f"[GACHA SETUP] Character appended successfully. "
        f"Face widgets remapped: {face_stats.get('face_widget_bones_remapped', 0)}, "
        f"Rigs ready: {rig_stats.get('rig_ui_ready', 0)}"
    )
    return rig_stats


def exclude_widget_collections(scene=None):
    """
    Excludes (unchecks the checkbox in Outliner) and hides all widget collections
    (WGTS_*, wgt*, *widget*) in the view layers of the scene so they do not
    clutter the viewport after append.
    """
    scene = scene or bpy.context.scene
    if not scene:
        return

    # 1. Hide on data collections
    for coll in bpy.data.collections:
        cname = coll.name.lower()
        if cname.startswith("wgts") or cname.startswith("wgt") or "widget" in cname:
            try:
                coll.hide_viewport = True
                coll.hide_select = True
                coll.hide_render = True
            except Exception:
                pass

    # 2. Exclude from all view layers (unchecks the checkbox in Outliner)
    for vl in getattr(scene, "view_layers", []):
        def _traverse(lc):
            c = getattr(lc, "collection", None)
            if c:
                cname = c.name.lower()
                if cname.startswith("wgts") or cname.startswith("wgt") or "widget" in cname:
                    try:
                        lc.exclude = True
                    except Exception:
                        pass
            for child in getattr(lc, "children", []):
                _traverse(child)

        try:
            _traverse(vl.layer_collection)
        except Exception:
            pass


def sync_scene_environment(target_scene=None, game_type="", *, skip_compositor: bool = False):
    """
    Synchronizes scene-level configurations to the main active Blender scene:
    1. Color Management: Standard view transform and sRGB display device.
    2. EEVEE Screen Space Reflections / Next Raytracing and Shadows.
    3. Render frame rate & Film transparency.
    4. Post-processing Compositor node tree.
    """
    scene = target_scene or bpy.context.scene
    if not scene:
        return

    # 1. Color Management
    try:
        if hasattr(scene, "display_settings") and hasattr(scene.display_settings, "display_device"):
            scene.display_settings.display_device = "sRGB"
    except Exception as ex:
        print(f"[GACHA SETUP] Display device notice: {ex}")

    try:
        gt = (game_type or "").upper()
        if gt == "ARKNIGHTS_ENDFIELD":
            try:
                scene.view_settings.view_transform = "AgX"
                scene.view_settings.look = "AgX - Medium High Contrast"
            except Exception:
                scene.view_settings.view_transform = "Standard"
        else:
            scene.view_settings.view_transform = "Standard"
    except Exception as ex:
        print(f"[GACHA SETUP] Color management notice: {ex}")

    # 2. EEVEE Screen Space Reflections / Raytracing
    try:
        if hasattr(scene, "eevee"):
            eevee = scene.eevee
            # Blender 4.2+ / 5.x EEVEE Next Raytracing
            if hasattr(eevee, "use_raytracing"):
                try:
                    eevee.use_raytracing = True
                except Exception:
                    pass
            if hasattr(eevee, "raytracing_method"):
                try:
                    eevee.raytracing_method = "SCREEN_SPACE"
                except Exception:
                    pass
            # Blender 4.1 and earlier EEVEE SSR
            if hasattr(eevee, "use_ssr"):
                try:
                    eevee.use_ssr = True
                    eevee.use_ssr_refraction = True
                except Exception:
                    pass
            if hasattr(eevee, "use_shadows"):
                try:
                    eevee.use_shadows = True
                except Exception:
                    pass
    except Exception as ex:
        print(f"[GACHA SETUP] EEVEE SSR notice: {ex}")

    # 3. Render FPS & Film Transparency
    try:
        gt = (game_type or "").upper()
        if gt in ("WUTHERING_WAVES", "ARKNIGHTS_ENDFIELD"):
            scene.render.fps = 60
        if gt in ("GENSHIN_IMPACT", "NEVERNESS_TO_EVERNESS"):
            scene.render.film_transparent = False
        if gt == "SILVER_PALACE":
            from ...sp_shader import rescue
            rescue.restore_all()
            for o in scene.objects:
                if o.type == "ARMATURE" and o.get("_sp_control"):
                    rescue.protect(o["_sp_control"])
            if any(o.get("_sp_control") for o in scene.objects if o.type == "ARMATURE"):
                from ...sp_shader.shadows import configure_preview
                configure_preview(scene, bpy.context.screen)
    except Exception as ex:
        print(f"[GACHA SETUP] Render settings notice: {ex}")

    # 4. Compositor Post-Processing Nodes
    if not skip_compositor:
        try:
            _setup_scene_compositor(scene, game_type)
        except Exception as ex:
            print(f"[GACHA SETUP] Compositor sync notice: {ex}")


def _setup_scene_compositor(scene, game_type):
    """
    Ensures compositor post-processing nodes are configured directly in the target scene.
    """
    if not scene:
        return

    gt = (game_type or "").upper()
    if gt == "PUNISHING_GRAY_RAVEN":
        return

    # Enable compositing nodes on scene
    if hasattr(scene, "use_nodes"):
        scene.use_nodes = True

    if gt == "WUTHERING_WAVES":
        try:
            from setup_wizard.operators.misc_final_steps import setup_wuwa_compositor_nodes
            setup_wuwa_compositor_nodes(scene=scene)
            print("[GACHA SETUP] Configured Wuthering Waves Compositor nodes in main scene.")
        except Exception as exc:
            print(f"[GACHA SETUP] WuWa Compositor setup notice: {exc}")

    elif gt == "ARKNIGHTS_ENDFIELD":
        try:
            from setup_wizard.operators.misc_final_steps import setup_ake_compositor_nodes
            setup_ake_compositor_nodes(scene=scene)
            # Setup AKE World environment nodes if available
            world = scene.world
            world_ng = bpy.data.node_groups.get("Arknights_Endfield_Env")
            if world and world_ng:
                world.use_nodes = True
                tree = world.node_tree
                if tree:
                    out_node = next((n for n in tree.nodes if n.type == "OUTPUT_WORLD"), None)
                    if not out_node:
                        out_node = tree.nodes.new("ShaderNodeOutputWorld")
                    for bg in [n for n in tree.nodes if n.type == "BACKGROUND"]:
                        try:
                            tree.nodes.remove(bg)
                        except Exception:
                            pass
                    grp_node = next((n for n in tree.nodes if n.type == "GROUP" and n.node_tree == world_ng), None)
                    if not grp_node:
                        grp_node = tree.nodes.new("ShaderNodeGroup")
                        grp_node.node_tree = world_ng
                    if grp_node.outputs and out_node.inputs:
                        tree.links.new(grp_node.outputs[0], out_node.inputs[0])
            print("[GACHA SETUP] Configured Arknights: Endfield Compositor & World nodes in main scene.")
        except Exception as exc:
            print(f"[GACHA SETUP] AKE Compositor setup notice: {exc}")

    elif gt == "NEVERNESS_TO_EVERNESS":
        try:
            if hasattr(bpy.ops.neverness_to_everness, "setup_compositor_nodes"):
                bpy.ops.neverness_to_everness.setup_compositor_nodes("EXEC_DEFAULT")
                print("[GACHA SETUP] Configured Neverness to Everness Compositor nodes in main scene.")
        except Exception as exc:
            print(f"[GACHA SETUP] NTE Compositor setup notice: {exc}")

    elif gt == "HONKAI_NEXUS_ANIMA":
        # Scene compositor trees are not imported by collection append. Reuse
        # the same compositor and defaults as Genshin in the destination scene.
        scene.render.use_compositing = True
        with bpy.context.temp_override(scene=scene):
            bpy.ops.hoyoverse.custom_composite_node_setup('EXEC_DEFAULT', game_type=gt)
            bpy.ops.hoyoverse.post_processing_default_settings('EXEC_DEFAULT', game_type=gt)
        print("[GACHA SETUP] Configured HNA compositor with Genshin post-processing.")

    elif gt == "GENSHIN_IMPACT":
        try:
            wm = getattr(bpy.context, "window_manager", None)
            pp_enabled = getattr(wm, "post_processing_setup_enabled", False)
            if pp_enabled and hasattr(bpy.ops.hoyoverse, "custom_composite_node_setup"):
                bpy.ops.hoyoverse.custom_composite_node_setup("EXEC_DEFAULT")
                if hasattr(bpy.ops.hoyoverse, "post_processing_default_settings"):
                    bpy.ops.hoyoverse.post_processing_default_settings("EXEC_DEFAULT")
                print("[GACHA SETUP] Configured Genshin Compositor nodes in main scene.")
        except Exception as exc:
            print(f"[GACHA SETUP] Genshin Compositor setup notice: {exc}")

    elif gt in ("ZENLESS_ZONE_ZERO", "ZZZ"):
        try:
            from setup_wizard.services.zzz_bloom_service import setup_zzz_bloom
            setup_zzz_bloom(scene=scene)
            print("[GACHA SETUP] Configured Zenless Zone Zero Bloom in main scene.")
        except Exception as exc:
            print(f"[GACHA SETUP] ZZZ Bloom setup notice: {exc}")
