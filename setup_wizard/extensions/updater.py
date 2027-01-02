"""Optional unified update manager for local extension packs and external addons.

Pure-Python (no top-level ``bpy`` import). Supports GitHub Releases API and
simple remote ``manifest.json`` endpoints, safe zip-slip-protected extraction,
and atomic backup/rollback when updating local packs.
"""

from __future__ import annotations

import json
import re
import shutil
import tempfile
import threading
import time
import urllib.request
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from setup_wizard.api.registries import RegistryHub, get_registry_hub
from setup_wizard.api.types import ExtensionUpdateSource


@dataclass(frozen=True)
class ExtensionUpdateResult:
    """Result of checking a single extension update source."""

    extension_id: str
    name: str
    current_version: str
    latest_version: str = ""
    update_available: bool = False
    download_url: str = ""
    homepage_url: str = ""
    is_local_pack: bool = True
    error: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "extension_id": self.extension_id,
            "name": self.name,
            "current_version": self.current_version,
            "latest_version": self.latest_version,
            "update_available": bool(self.update_available),
            "download_url": self.download_url,
            "homepage_url": self.homepage_url,
            "is_local_pack": bool(self.is_local_pack),
            "error": self.error,
        }


_SEMVER_RE = re.compile(r"\d+")


def parse_semver(version_str: str) -> Tuple[int, ...]:
    """Parse a version string like ``'v1.2.3-beta.1'`` into a comparable int tuple."""
    nums = [int(m.group(0)) for m in _SEMVER_RE.finditer(str(version_str or ""))]
    return tuple(nums[:4]) if nums else (0,)


def is_newer_version(remote_version: str, local_version: str) -> bool:
    """Return True if ``remote_version`` is strictly newer than ``local_version``."""
    r = parse_semver(remote_version)
    l = parse_semver(local_version)
    max_len = max(len(r), len(l))
    r_pad = r + (0,) * (max_len - len(r))
    l_pad = l + (0,) * (max_len - len(l))
    return r_pad > l_pad


def _default_fetcher(url: str, timeout: float = 6.0) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Gacha-Setup-Wizard-Extension-Updater/1.0",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _default_downloader(url: str, dest_path: Path, timeout: float = 20.0) -> Path:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Gacha-Setup-Wizard-Extension-Updater/1.0"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        dest_path.write_bytes(resp.read())
    return dest_path


def _default_status_path() -> Path:
    try:
        import bpy

        cfg = bpy.utils.user_resource("CONFIG")
        if cfg:
            return Path(cfg) / "setup_wizard" / "extension_updates_status.json"
    except Exception:
        pass
    return Path.home() / ".setup_wizard" / "extension_updates_status.json"


def _detect_channel(source: ExtensionUpdateSource) -> str:
    ch = (source.update_channel or "auto").strip().lower()
    if ch in ("github_release", "manifest_json"):
        return ch
    if "api.github.com/repos/" in (source.update_url or "").lower():
        return "github_release"
    return "manifest_json"


def _safe_extract_zip(zip_path: Path, extract_dir: Path) -> None:
    """Extract zip archive while rejecting path traversal (zip-slip) entries."""
    root = extract_dir.resolve()
    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.infolist():
            target = (root / member.filename).resolve()
            if root != target and root not in target.parents:
                raise ValueError(f"Unsafe zip path detected: {member.filename}")
        zf.extractall(root)


def _locate_pack_root(extract_dir: Path) -> Path:
    """Find ``manifest.json`` either at archive root or inside a single top-level folder."""
    if (extract_dir / "manifest.json").is_file():
        return extract_dir
    subdirs = [p for p in extract_dir.iterdir() if p.is_dir()]
    if len(subdirs) == 1 and (subdirs[0] / "manifest.json").is_file():
        return subdirs[0]
    for sub in subdirs:
        if (sub / "manifest.json").is_file():
            return sub
    raise ValueError("Downloaded archive does not contain a manifest.json.")


class ExtensionUpdateManager:
    """Checks and safely updates extensions that opt in with an ``update_url``."""

    def __init__(
        self,
        *,
        status_path: Optional[Path] = None,
        fetcher: Optional[Callable[[str], bytes]] = None,
    ) -> None:
        self.status_path = Path(status_path) if status_path is not None else _default_status_path()
        self._fetcher = fetcher or _default_fetcher
        self._lock = threading.RLock()
        self._checking = False
        self._results: Dict[str, ExtensionUpdateResult] = {}
        self._last_check_ts: float = 0.0
        self._last_check_iso: str = ""
        self._load_status()

    def _load_status(self) -> None:
        if not self.status_path.is_file():
            return
        try:
            data = json.loads(self.status_path.read_text(encoding="utf-8"))
            self._last_check_ts = float(data.get("last_check_ts", 0.0) or 0.0)
            self._last_check_iso = str(data.get("last_check_iso", "") or "")
            raw_res = data.get("results", {}) or {}
            if isinstance(raw_res, dict):
                for ext_id, entry in raw_res.items():
                    if isinstance(entry, dict):
                        self._results[ext_id] = ExtensionUpdateResult(
                            extension_id=str(entry.get("extension_id", ext_id)),
                            name=str(entry.get("name", ext_id)),
                            current_version=str(entry.get("current_version", "")),
                            latest_version=str(entry.get("latest_version", "")),
                            update_available=bool(entry.get("update_available", False)),
                            download_url=str(entry.get("download_url", "")),
                            homepage_url=str(entry.get("homepage_url", "")),
                            is_local_pack=bool(entry.get("is_local_pack", True)),
                            error=str(entry.get("error", "")),
                        )
        except Exception:
            pass

    def _save_status(self) -> None:
        try:
            self.status_path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "last_check_ts": self._last_check_ts,
                "last_check_iso": self._last_check_iso,
                "results": {k: v.to_dict() for k, v in self._results.items()},
            }
            self.status_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except Exception:
            pass

    @property
    def is_checking(self) -> bool:
        with self._lock:
            return self._checking

    @property
    def last_check_iso(self) -> str:
        with self._lock:
            return self._last_check_iso

    def get_results(self) -> Dict[str, ExtensionUpdateResult]:
        with self._lock:
            return dict(self._results)

    def get_available_updates(self) -> List[ExtensionUpdateResult]:
        with self._lock:
            return [r for r in self._results.values() if r.update_available]

    def check_source(self, source: ExtensionUpdateSource) -> ExtensionUpdateResult:
        try:
            raw = self._fetcher(source.update_url)
            payload = json.loads(raw.decode("utf-8")) if isinstance(raw, (bytes, bytearray)) else json.loads(str(raw))
            channel = _detect_channel(source)
            if channel == "github_release":
                latest = str(payload.get("tag_name") or payload.get("name") or "").strip()
                homepage = str(payload.get("html_url") or source.homepage_url or "").strip()
                download_url = ""
                for asset in payload.get("assets") or ():
                    if isinstance(asset, dict):
                        aname = str(asset.get("name", "")).lower()
                        if aname.endswith(".zip"):
                            download_url = str(asset.get("browser_download_url", "")).strip()
                            break
                if not download_url:
                    download_url = str(payload.get("zipball_url") or "").strip()
            else:
                latest = str(payload.get("version") or "").strip()
                download_url = str(payload.get("download_url") or "").strip()
                homepage = str(payload.get("homepage_url") or source.homepage_url or "").strip()

            available = bool(latest) and is_newer_version(latest, source.current_version)
            return ExtensionUpdateResult(
                extension_id=source.extension_id,
                name=source.name,
                current_version=source.current_version,
                latest_version=latest,
                update_available=available,
                download_url=download_url,
                homepage_url=homepage,
                is_local_pack=source.is_local_pack,
            )
        except Exception as exc:
            return ExtensionUpdateResult(
                extension_id=source.extension_id,
                name=source.name,
                current_version=source.current_version,
                homepage_url=source.homepage_url,
                is_local_pack=source.is_local_pack,
                error=str(exc),
            )

    def check_one(
        self,
        extension_id: str,
        hub: Optional[RegistryHub] = None,
    ) -> Optional[ExtensionUpdateResult]:
        """Check updates for a single registered extension and persist the result."""
        target = hub or get_registry_hub()
        source = target.extension_updaters.get(extension_id)
        if source is None:
            return None
        res = self.check_source(source)
        with self._lock:
            self._results[source.extension_id] = res
            self._last_check_ts = time.time()
            self._last_check_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            self._save_status()
        return res

    def check_all(self, hub: Optional[RegistryHub] = None) -> Dict[str, ExtensionUpdateResult]:
        target = hub or get_registry_hub()
        sources = target.extension_updaters.values()
        new_results: Dict[str, ExtensionUpdateResult] = {}
        for source in sources:
            new_results[source.extension_id] = self.check_source(source)
        with self._lock:
            self._results = new_results
            self._last_check_ts = time.time()
            self._last_check_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            self._save_status()
            return dict(self._results)

    def check_all_async(
        self,
        hub: Optional[RegistryHub] = None,
        on_complete: Optional[Callable[[Dict[str, ExtensionUpdateResult]], None]] = None,
    ) -> bool:
        with self._lock:
            if self._checking:
                return False
            self._checking = True

        def _worker() -> None:
            try:
                res = self.check_all(hub=hub)
                if callable(on_complete):
                    try:
                        on_complete(res)
                    except Exception:
                        pass
            finally:
                with self._lock:
                    self._checking = False

        t = threading.Thread(target=_worker, name="SW-ExtensionUpdateCheck", daemon=True)
        t.start()
        return True

    def check_if_due(
        self,
        *,
        interval_days: float = 1.0,
        hub: Optional[RegistryHub] = None,
        async_mode: bool = True,
    ) -> bool:
        target = hub or get_registry_hub()
        if not target.extension_updaters.values():
            return False
        now = time.time()
        with self._lock:
            if self._checking:
                return False
            if self._last_check_ts > 0 and (now - self._last_check_ts) < max(60.0, interval_days * 86400.0):
                return False
        if async_mode:
            return self.check_all_async(hub=target)
        self.check_all(hub=target)
        return True

    def update_local_pack(
        self,
        extension_id: str,
        loader: Any,
        *,
        hub: Optional[RegistryHub] = None,
        downloader: Optional[Callable[[str, Path], Path]] = None,
    ) -> Tuple[bool, str]:
        """Download, validate, and atomically replace a local extension pack with rollback."""
        target = hub or get_registry_hub()
        source = target.extension_updaters.get(extension_id)
        if source is None:
            return False, f"No update source registered for '{extension_id}'."
        if not source.is_local_pack or not source.pack_dir:
            return False, f"Extension '{extension_id}' is not a local pack; update it from {source.homepage_url or source.update_url}."

        with self._lock:
            result = self._results.get(extension_id)
        if result is None or not result.download_url:
            result = self.check_source(source)
        if result.error:
            return False, f"Failed to check '{extension_id}': {result.error}"
        if not result.download_url:
            return False, f"No downloadable .zip URL found for '{extension_id}'."

        pack_dir = Path(source.pack_dir).resolve()
        backup_dir = pack_dir.parent / f".{pack_dir.name}.sw_backup"
        dl_fn = downloader or _default_downloader

        with tempfile.TemporaryDirectory(prefix="sw_ext_upd_") as tmp_str:
            tmp_dir = Path(tmp_str)
            zip_path = tmp_dir / "extension.zip"
            extract_dir = tmp_dir / "extracted"
            extract_dir.mkdir(parents=True, exist_ok=True)
            try:
                dl_fn(result.download_url, zip_path)
                _safe_extract_zip(zip_path, extract_dir)
                new_root = _locate_pack_root(extract_dir)
                manifest = json.loads((new_root / "manifest.json").read_text(encoding="utf-8"))
                if str(manifest.get("id", "")).strip() != extension_id:
                    return False, f"Manifest id mismatch in update archive for '{extension_id}'."
            except Exception as exc:
                return False, f"Invalid update archive for '{extension_id}': {exc}"

            had_backup = False
            try:
                if loader is not None:
                    loader.unload_pack(extension_id)
                if backup_dir.exists():
                    shutil.rmtree(backup_dir, ignore_errors=True)
                if pack_dir.exists():
                    shutil.move(str(pack_dir), str(backup_dir))
                    had_backup = True
                shutil.move(str(new_root), str(pack_dir))
                if loader is not None:
                    status = loader.load_pack(pack_dir)
                    if not status.loaded:
                        raise RuntimeError(status.error or "Failed to reload updated extension.")
                if had_backup and backup_dir.exists():
                    shutil.rmtree(backup_dir, ignore_errors=True)
                with self._lock:
                    self._results[extension_id] = ExtensionUpdateResult(
                        extension_id=extension_id,
                        name=source.name,
                        current_version=str(manifest.get("version", result.latest_version)),
                        latest_version=result.latest_version,
                        update_available=False,
                        download_url="",
                        homepage_url=result.homepage_url,
                        is_local_pack=True,
                    )
                    self._save_status()
                return True, f"Updated '{source.name}' to {manifest.get('version', result.latest_version)}."
            except Exception as exc:
                # Roll back atomically to the backup copy
                try:
                    if pack_dir.exists():
                        shutil.rmtree(pack_dir, ignore_errors=True)
                    if had_backup and backup_dir.exists():
                        shutil.move(str(backup_dir), str(pack_dir))
                    if loader is not None and pack_dir.exists():
                        loader.load_pack(pack_dir)
                except Exception:
                    pass
                return False, f"Update failed for '{extension_id}' (rolled back): {exc}"

    def update_external_addon(
        self,
        extension_id: str,
        *,
        hub: Optional[RegistryHub] = None,
        downloader: Optional[Callable[[str, Path], Path]] = None,
    ) -> Tuple[bool, str]:
        """Download and install an external Blender 4.2+ extension or legacy addon in-place."""
        target = hub or get_registry_hub()
        source = target.extension_updaters.get(extension_id)
        if source is None:
            return False, f"No update source registered for '{extension_id}'."

        with self._lock:
            result = self._results.get(extension_id)
        if result is None or not result.download_url:
            result = self.check_source(source)
        if result.error:
            return False, f"Failed to check '{extension_id}': {result.error}"
        if not result.download_url:
            return False, f"No downloadable .zip URL found for '{extension_id}'."

        dl_fn = downloader or _default_downloader
        with tempfile.TemporaryDirectory(prefix="sw_ext_addon_upd_") as tmp_str:
            tmp_dir = Path(tmp_str)
            zip_path = tmp_dir / f"{extension_id}.zip"
            extract_dir = tmp_dir / "extracted"
            extract_dir.mkdir(parents=True, exist_ok=True)
            try:
                dl_fn(result.download_url, zip_path)
                _safe_extract_zip(zip_path, extract_dir)
            except Exception as exc:
                return False, f"Failed to download/validate '{extension_id}': {exc}"

            # Detect Blender 4.2+ Extension (blender_manifest.toml at root or 1 level deep)
            manifest_root: Optional[Path] = None
            if (extract_dir / "blender_manifest.toml").is_file():
                manifest_root = extract_dir
            else:
                subdirs = [p for p in extract_dir.iterdir() if p.is_dir()]
                for sub in subdirs:
                    if (sub / "blender_manifest.toml").is_file():
                        manifest_root = sub
                        break

            try:
                import bpy

                if manifest_root is not None and hasattr(bpy.ops, "extensions") and hasattr(bpy.ops.extensions, "package_install_files"):
                    install_zip = zip_path
                    if manifest_root != extract_dir:
                        # Blender's package_install_files expects blender_manifest.toml at archive root
                        install_zip = tmp_dir / f"{extension_id}_pkg.zip"
                        with zipfile.ZipFile(install_zip, "w", zipfile.ZIP_DEFLATED) as zf:
                            for p in sorted(manifest_root.rglob("*")):
                                if p.is_file():
                                    zf.write(p, p.relative_to(manifest_root).as_posix())

                    repo_name = "user_default"
                    try:
                        for addon in bpy.context.preferences.addons:
                            mod = str(addon.module)
                            if mod.startswith("bl_ext.") and mod.endswith(f".{extension_id}"):
                                parts = mod.split(".")
                                if len(parts) >= 3:
                                    repo_name = parts[1]
                                    break
                    except Exception:
                        pass

                    res_op = bpy.ops.extensions.package_install_files(
                        repo=repo_name,
                        filepath=str(install_zip),
                        enable_on_install=True,
                        overwrite=True,
                    )
                    if "FINISHED" not in set(res_op or ()):
                        return False, f"Blender extension installer returned {res_op} for '{extension_id}'."
                else:
                    res_op = bpy.ops.preferences.addon_install(
                        filepath=str(zip_path),
                        overwrite=True,
                    )
                    if "FINISHED" not in set(res_op or ()):
                        return False, f"Blender addon installer returned {res_op} for '{extension_id}'."
                    try:
                        bpy.ops.preferences.addon_enable(module=extension_id)
                    except Exception:
                        pass
            except Exception as exc:
                return False, f"Failed to install update for '{extension_id}': {exc}"

            new_ver = result.latest_version.lstrip("vV") or result.latest_version
            with self._lock:
                self._results[extension_id] = ExtensionUpdateResult(
                    extension_id=extension_id,
                    name=source.name,
                    current_version=new_ver,
                    latest_version=result.latest_version,
                    update_available=False,
                    download_url="",
                    homepage_url=result.homepage_url,
                    is_local_pack=False,
                )
                self._save_status()
            return True, f"Updated '{source.name}' to {result.latest_version}."


_GLOBAL_UPDATE_MANAGER: Optional[ExtensionUpdateManager] = None


def get_extension_update_manager() -> ExtensionUpdateManager:
    global _GLOBAL_UPDATE_MANAGER
    if _GLOBAL_UPDATE_MANAGER is None:
        _GLOBAL_UPDATE_MANAGER = ExtensionUpdateManager()
    return _GLOBAL_UPDATE_MANAGER
