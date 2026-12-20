"""Synthetic headless Blender test verifying isolated-worker extension & UserConfigStore propagation."""

from __future__ import annotations

import json

import pytest


@pytest.mark.blender_synthetic
def test_worker_loads_user_config_and_local_extension_pack(blender_harness, tmp_path):
    user_cfg_dir = tmp_path / "user_cfg"
    ext_dir = user_cfg_dir / "extensions"
    pack_dir = ext_dir / "synth_pack"
    pack_dir.mkdir(parents=True)

    (user_cfg_dir / "rig_config.json").write_text(
        json.dumps(
            {
                "active": {
                    "widget_pack_id": "default_genshin",
                    "use_arm_ik_poles": True,
                    "use_leg_ik_poles": True,
                    "default_visible_collections": ["Face", "Hair", "Root"],
                }
            }
        ),
        encoding="utf-8",
    )
    (user_cfg_dir / "shader_defaults.json").write_text(
        json.dumps(
            {
                "preferred_shaders": {"GENSHIN_IMPACT": "synth_alt_shader"},
                "overrides": [
                    {
                        "id": "lock_rim",
                        "game_id": "GENSHIN_IMPACT",
                        "shader_id": "gi_primotoon_v4",
                        "target_socket": "Rim Scale",
                        "value": [0.25, 0.25, 0.0],
                        "locked": True,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    (pack_dir / "manifest.json").write_text(
        json.dumps({"id": "synth_pack", "name": "Synth Pack", "version": "1.0.0"}),
        encoding="utf-8",
    )
    (pack_dir / "games.json").write_text(
        json.dumps([{"id": "SYNTH_GAME", "display_name": "Synth Game", "wizard_operator": "synth.setup"}]),
        encoding="utf-8",
    )
    (pack_dir / "shaders.json").write_text(
        json.dumps([{"id": "synth_alt_shader", "game_id": "GENSHIN_IMPACT", "display_name": "Synth Alt"}]),
        encoding="utf-8",
    )

    code = f"""
import json
import setup_wizard
from setup_wizard import api as sw_api
from setup_wizard.core.user_store import UserConfigStore
from setup_wizard.extensions.loader import ExtensionLoader
from setup_wizard.services.isolation.job_payload import resolve_wizard_operator

setup_wizard.register()
loader = ExtensionLoader(search_dirs=[{str(ext_dir)!r}])
statuses = loader.load_all()
assert len(statuses) == 1 and statuses[0].loaded, f"Pack failed: {{statuses}}"

hub = sw_api.get_registry_hub()
assert "SYNTH_GAME" in hub.games
assert "synth_alt_shader" in hub.shaders
assert resolve_wizard_operator("SYNTH_GAME") == "synth.setup"

store = UserConfigStore()
cfg = store.load_rig_config()
assert cfg.use_arm_ik_poles is True
assert cfg.use_leg_ik_poles is True
assert cfg.default_visible_collections == ("Face", "Hair", "Root")
assert store.get_preferred_shader("GENSHIN_IMPACT") == "synth_alt_shader"
ovs = store.load_shader_defaults()
assert len(ovs) == 1 and ovs[0].locked is True

loader.unload_all()
setup_wizard.unregister()

with open(RESULT_JSON_PATH, "w", encoding="utf-8") as fh:
    json.dump({{"status": "PASS"}}, fh)
"""
    res = blender_harness.run_snippet(
        code,
        env_overrides={"GACHA_SETUP_USER_CONFIG_DIR": str(user_cfg_dir)},
        expect_json=True,
    )
    assert res.returncode == 0, f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    assert res.payload and res.payload.get("status") == "PASS"
