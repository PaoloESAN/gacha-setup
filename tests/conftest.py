"""Shared pytest configuration and fixtures for the 3-tier test suite."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.helpers.blender_harness import BlenderHarness, resolve_blender_exe
from tests.helpers.character_registry import CharacterRegistry
from tests.helpers.snapshot_cache import SnapshotCache

REPO_ROOT = Path(__file__).resolve().parent.parent


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--blender-version",
        action="store",
        default="5.2",
        help="Blender / Goo Engine version alias (e.g. 4.1, 4.5, 5.2, 5.3, goo-4.1, goo-4.4).",
    )
    parser.addoption(
        "--blender-exe",
        action="store",
        default=None,
        help="Explicit path to blender.exe (overrides --blender-version and BLENDER_EXE).",
    )
    parser.addoption(
        "--keep-artifacts",
        action="store_true",
        default=False,
        help="Preserve temporary test artifacts instead of cleaning them automatically.",
    )


@pytest.fixture(scope="session")
def repo_root() -> Path:
    return REPO_ROOT


@pytest.fixture(scope="session")
def blender_version(request: pytest.FixtureRequest) -> str:
    return str(request.config.getoption("--blender-version"))


@pytest.fixture(scope="session")
def blender_exe(request: pytest.FixtureRequest, blender_version: str) -> Path:
    explicit = request.config.getoption("--blender-exe")
    exe = resolve_blender_exe(version=blender_version, explicit_path=explicit)
    if exe is None:
        pytest.skip(f"Blender binary not found for version '{blender_version}'.")
    return exe


@pytest.fixture(scope="session")
def blender_harness(
    request: pytest.FixtureRequest,
    repo_root: Path,
    blender_exe: Path,
    tmp_path_factory: pytest.TempPathFactory,
) -> BlenderHarness:
    keep = bool(request.config.getoption("--keep-artifacts"))
    cache_root = tmp_path_factory.mktemp("sw_blender_harness")
    return BlenderHarness(
        repo_root=repo_root,
        blender_exe=blender_exe,
        session_cache_dir=cache_root,
        keep_artifacts=keep,
    )


@pytest.fixture(scope="session")
def character_registry(repo_root: Path) -> CharacterRegistry:
    return CharacterRegistry(chars_root=repo_root / "chars")


@pytest.fixture(scope="session")
def snapshot_cache(
    repo_root: Path,
    blender_version: str,
    tmp_path_factory: pytest.TempPathFactory,
) -> SnapshotCache:
    cache_dir = tmp_path_factory.mktemp("sw_snapshot_cache")
    return SnapshotCache(cache_root=cache_dir, blender_version=blender_version, repo_root=repo_root)
