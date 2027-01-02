"""Unified headless Blender execution harness.

Centralizes:
- Binary discovery (BLENDER_EXE, D:\\BlenderVersions\\*, Program Files, PATH)
- Clean --background --factory-startup --python-exit-code 1 execution
- Isolated BLENDER_USER_CONFIG / BLENDER_USER_SCRIPTS sandboxes
- Session-cached Expy-Kit dependency extraction
- Structured result loading and immediate step-failure detection
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional


_VERSION_GLOBS = [
    ("D:/BlenderVersions", "*/blender.exe"),
    ("C:/Program Files/Blender Foundation", "Blender */blender.exe"),
]


def discover_blender_binaries() -> Dict[str, Path]:
    """Return mapping of normalized version aliases to discovered blender.exe paths."""
    found: Dict[str, Path] = {}
    ver_re = re.compile(r"(?<!\d)(\d+)[._](\d+)")
    for root_str, pattern in _VERSION_GLOBS:
        root = Path(root_str)
        if not root.is_dir():
            continue
        for exe in sorted(root.glob(pattern)):
            folder = exe.parent.name.lower()
            match = ver_re.search(folder)
            if not match:
                continue
            major_minor = f"{match.group(1)}.{match.group(2)}"
            key = f"goo-{major_minor}" if "goo" in folder else major_minor
            found[key] = exe
    return found


def resolve_blender_exe(
    version: Optional[str] = None,
    explicit_path: Optional[str] = None,
) -> Optional[Path]:
    """Resolve the requested Blender executable path, or None if unavailable."""
    if explicit_path:
        p = Path(explicit_path)
        return p if p.is_file() else None

    env_exe = os.environ.get("BLENDER_EXE")
    if env_exe:
        p = Path(env_exe)
        if p.is_file():
            return p

    binaries = discover_blender_binaries()
    if version:
        norm = version.strip().lower()
        if norm in binaries:
            return binaries[norm]
        for key, path in binaries.items():
            if norm in key or key in norm:
                return path

    if binaries:
        for pref in ("5.2", "5.3", "4.5", "4.1"):
            if pref in binaries:
                return binaries[pref]
        return next(iter(binaries.values()))

    on_path = shutil.which("blender")
    return Path(on_path) if on_path else None


@dataclass
class BlenderRunResult:
    returncode: int
    stdout: str
    stderr: str
    payload: Optional[dict] = None


class BlenderHarness:
    """Runs isolated headless Blender scripts and setup jobs cleanly."""

    def __init__(
        self,
        repo_root: Path,
        blender_exe: Path,
        session_cache_dir: Path,
        keep_artifacts: bool = False,
    ) -> None:
        self.repo_root = repo_root
        self.blender_exe = blender_exe
        self.session_cache_dir = session_cache_dir
        self.keep_artifacts = keep_artifacts
        self._expy_kit_dir: Optional[Path] = None

    def get_expy_kit_addon_dir(self) -> Optional[Path]:
        """Extract bundled Expy-Kit zip once per test session."""
        if self._expy_kit_dir is not None:
            return self._expy_kit_dir
        zip_path = self.repo_root / "setup_wizard" / "dependencies" / "Expy-Kit-v052.zip"
        if not zip_path.is_file():
            return None
        dest = self.session_cache_dir / "expy_kit_extract"
        dest.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(dest)
        self._expy_kit_dir = dest
        return dest

    def run_snippet(
        self,
        code: str,
        extra_args: Optional[List[str]] = None,
        timeout: int = 120,
        env_overrides: Optional[Dict[str, str]] = None,
        expect_json: bool = False,
    ) -> BlenderRunResult:
        """Execute a Python snippet inside a clean --factory-startup Blender process."""
        run_dir = Path(tempfile.mkdtemp(prefix="sw_pytest_"))
        try:
            script_path = run_dir / "snippet.py"
            result_json = run_dir / "result.json"
            user_cfg = run_dir / "user_config"
            user_scripts = run_dir / "user_scripts"
            user_cfg.mkdir()
            user_scripts.mkdir()

            header = (
                "import sys, os\n"
                f"sys.path.insert(0, {str(self.repo_root)!r})\n"
                f"RESULT_JSON_PATH = {str(result_json)!r}\n"
            )
            script_path.write_text(header + code, encoding="utf-8")

            cmd = [
                str(self.blender_exe),
                "--background",
                "--factory-startup",
                "--python-exit-code",
                "1",
                "--python",
                str(script_path),
            ]
            if extra_args:
                cmd.extend(["--", *extra_args])

            env = os.environ.copy()
            env.pop("PYTEST_CURRENT_TEST", None)
            env.pop("PYTEST_VERSION", None)
            env["BLENDER_USER_CONFIG"] = str(user_cfg)
            env["BLENDER_USER_SCRIPTS"] = str(user_scripts)
            if env_overrides:
                env.update(env_overrides)

            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                env=env,
                cwd=str(self.repo_root),
            )
            payload = None
            if expect_json and result_json.is_file():
                payload = json.loads(result_json.read_text(encoding="utf-8"))
            return BlenderRunResult(
                returncode=proc.returncode,
                stdout=proc.stdout,
                stderr=proc.stderr,
                payload=payload,
            )
        finally:
            if not self.keep_artifacts:
                shutil.rmtree(run_dir, ignore_errors=True)
