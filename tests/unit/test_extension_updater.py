"""Unit tests for the optional unified ExtensionUpdateManager."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from setup_wizard import api as sw_api
from setup_wizard.extensions.loader import ExtensionLoader
from setup_wizard.extensions.schemas import validate_manifest
from setup_wizard.extensions.updater import (
    ExtensionUpdateManager,
    is_newer_version,
    parse_semver,
)


def test_semver_parsing_and_comparison():
    assert parse_semver("v1.2.3") == (1, 2, 3)
    assert parse_semver("2.0") == (2, 0)
    assert is_newer_version("v1.2.0", "1.1.9") is True
    assert is_newer_version("1.1.0", "1.1.0") is False
    assert is_newer_version("1.0.9", "1.1.0") is False


def test_validate_manifest_accepts_optional_update_fields():
    m = validate_manifest(
        {
            "id": "my_pack",
            "name": "My Pack",
            "version": "1.0.0",
            "update_url": "https://api.github.com/repos/example/my-pack/releases/latest",
            "update_channel": "github_release",
            "homepage_url": "https://github.com/example/my-pack",
        }
    )
    assert m["update_url"].endswith("/releases/latest")
    assert m["update_channel"] == "github_release"
    assert m["homepage_url"] == "https://github.com/example/my-pack"


def test_check_github_release_and_manifest_json_mocked(tmp_path: Path):
    hub = sw_api.reset_registry_hub()
    sw_api.register_extension_updater(
        sw_api.ExtensionUpdateSource(
            extension_id="gh_ext",
            name="GH Ext",
            current_version="1.0.0",
            update_url="https://api.github.com/repos/org/repo/releases/latest",
            is_local_pack=True,
        ),
        extension_id="gh_ext",
        hub=hub,
    )
    sw_api.register_extension_updater(
        sw_api.ExtensionUpdateSource(
            extension_id="json_ext",
            name="JSON Ext",
            current_version="2.0.0",
            update_url="https://example.com/manifest.json",
            update_channel="manifest_json",
            is_local_pack=False,
        ),
        extension_id="json_ext",
        hub=hub,
    )

    def fake_fetcher(url: str) -> bytes:
        if "github.com" in url:
            return json.dumps(
                {
                    "tag_name": "v1.3.0",
                    "html_url": "https://github.com/org/repo/releases/tag/v1.3.0",
                    "assets": [
                        {
                            "name": "gh_ext.zip",
                            "browser_download_url": "https://example.com/gh_ext-1.3.0.zip",
                        }
                    ],
                }
            ).encode("utf-8")
        return json.dumps({"version": "2.0.0", "download_url": ""}).encode("utf-8")

    mgr = ExtensionUpdateManager(status_path=tmp_path / "status.json", fetcher=fake_fetcher)
    results = mgr.check_all(hub=hub)
    assert results["gh_ext"].update_available is True
    assert results["gh_ext"].latest_version == "v1.3.0"
    assert results["gh_ext"].download_url == "https://example.com/gh_ext-1.3.0.zip"
    assert results["json_ext"].update_available is False
    assert (tmp_path / "status.json").is_file()
    # Due check should skip immediately because we just checked
    assert mgr.check_if_due(interval_days=1, hub=hub, async_mode=False) is False


def test_update_local_pack_atomic_and_rollback(tmp_path: Path):
    ext_root = tmp_path / "extensions"
    pack_dir = ext_root / "sample_pack"
    pack_dir.mkdir(parents=True)
    (pack_dir / "manifest.json").write_text(
        json.dumps(
            {
                "id": "sample_pack",
                "name": "Sample Pack",
                "version": "1.0.0",
                "update_url": "https://example.com/sample_pack.json",
            }
        ),
        encoding="utf-8",
    )

    hub = sw_api.reset_registry_hub()
    loader = ExtensionLoader(hub=hub, search_dirs=[ext_root])
    statuses = loader.load_all()
    assert len(statuses) == 1 and statuses[0].loaded
    assert "sample_pack" in hub.extension_updaters

    def build_zip(path: Path, ext_id: str, version: str) -> Path:
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr(
                f"repo-{version}/manifest.json",
                json.dumps(
                    {
                        "id": ext_id,
                        "name": "Sample Pack",
                        "version": version,
                        "update_url": "https://example.com/sample_pack.json",
                    }
                ),
            )
        return path

    mgr = ExtensionUpdateManager(
        status_path=tmp_path / "status.json",
        fetcher=lambda _url: json.dumps(
            {"version": "1.2.0", "download_url": "https://example.com/new.zip"}
        ).encode("utf-8"),
    )
    mgr.check_all(hub=hub)

    # Bad manifest id should fail cleanly without touching v1.0.0
    ok_bad, _msg_bad = mgr.update_local_pack(
        "sample_pack",
        loader,
        hub=hub,
        downloader=lambda _u, dest: build_zip(dest, "wrong_id", "9.9.9"),
    )
    assert ok_bad is False
    assert json.loads((pack_dir / "manifest.json").read_text(encoding="utf-8"))["version"] == "1.0.0"

    # Valid zip should atomically replace and reload to v1.2.0
    ok_good, _msg_good = mgr.update_local_pack(
        "sample_pack",
        loader,
        hub=hub,
        downloader=lambda _u, dest: build_zip(dest, "sample_pack", "1.2.0"),
    )
    assert ok_good is True
    assert json.loads((pack_dir / "manifest.json").read_text(encoding="utf-8"))["version"] == "1.2.0"
