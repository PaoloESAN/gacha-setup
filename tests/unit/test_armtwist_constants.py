"""Regression test for shadowed LEFT_FOREARM / RIGHT_FOREARM constants in misc_operations.py."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.unit
def test_armtwist_operator_has_no_shadowed_forearm_constants():
    src_path = REPO_ROOT / "setup_wizard" / "operators" / "misc_operations.py"
    tree = ast.parse(src_path.read_text(encoding="utf-8"), filename=str(src_path))
    target_cls = next(
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "GI_OT_SetUpArmTwistBoneConstraints"
    )
    assignments = {}
    for stmt in target_cls.body:
        if isinstance(stmt, ast.Assign):
            for tgt in stmt.targets:
                if isinstance(tgt, ast.Name):
                    assignments.setdefault(tgt.id, []).append(
                        stmt.value.value if isinstance(stmt.value, ast.Constant) else None
                    )

    assert assignments.get("LEFT_FOREARM") == ["Bip001 L Forearm"]
    assert assignments.get("RIGHT_FOREARM") == ["Bip001 R Forearm"]
    assert assignments.get("PGR_LEFT_FOREARM") == ["Bip001LForearm"]
    assert assignments.get("PGR_RIGHT_FOREARM") == ["Bip001RForearm"]
