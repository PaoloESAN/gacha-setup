"""Pure-Python unit tests for normalized Lighting Panel 3D contract (SW_LP_*)."""

from __future__ import annotations

import pytest

from setup_wizard import api as sw_api
from setup_wizard.api.lighting_panel import (
    STANDARD_LIGHTING_PANEL_PREFIX,
    STANDARD_LIGHTING_PANEL_SOCKETS,
    resolve_lighting_panel_sockets,
    validate_lighting_panel_sockets,
)


@pytest.mark.unit
def test_lighting_panel_standard_socket_catalog():
    assert STANDARD_LIGHTING_PANEL_PREFIX == "SW_LP_"
    assert len(STANDARD_LIGHTING_PANEL_SOCKETS) == 13
    ids = {s.id for s in STANDARD_LIGHTING_PANEL_SOCKETS}
    assert {"ambient", "lit", "shadow", "rim_lit", "rim_shadow", "rim_scale", "shadow_offset", "fresnel_toggle"}.issubset(ids)
    req_ids = {s.id for s in STANDARD_LIGHTING_PANEL_SOCKETS if s.required}
    assert req_ids == {"ambient", "lit", "shadow"}
    catalog = sw_api.lighting_panel.list_standard_sockets()
    assert len(catalog) == 13
    assert all(item["standard_socket"].startswith("SW_LP_") for item in catalog)


@pytest.mark.unit
def test_resolve_lighting_panel_sockets_priority():
    available = [
        "SW_LP_Ambient",
        "Sharp Lit Colour",
        "CustomShadowTint",
        "SW_LP_Shadow",
        "Rim Lit",
        "Shadow Position Offset",
    ]
    resolved = resolve_lighting_panel_sockets(
        available,
        socket_map={"shadow": "CustomShadowTint"},
    )
    # Explicit socket_map wins over SW_LP_Shadow
    assert resolved["shadow"] == "CustomShadowTint"
    # SW_LP_* wins automatically
    assert resolved["ambient"] == "SW_LP_Ambient"
    # Built-in aliases resolve automatically
    assert resolved["lit"] == "Sharp Lit Colour"
    assert resolved["rim_lit"] == "Rim Lit"
    assert resolved["shadow_offset"] == "Shadow Position Offset"


@pytest.mark.unit
def test_validate_lighting_panel_sockets_reports_missing_required():
    ok = validate_lighting_panel_sockets(["SW_LP_Ambient", "SW_LP_Lit", "SW_LP_Shadow"])
    assert ok.valid is True
    assert ok.missing_required == ()
    assert "rim_lit" in ok.missing_optional

    bad = validate_lighting_panel_sockets(["SW_LP_Ambient", "SW_LP_RimLit"])
    assert bad.valid is False
    assert set(bad.missing_required) == {"lit", "shadow"}
    assert any("SW_LP_Lit" in n and "SW_LP_Shadow" in n for n in bad.notes)

    assert sw_api.lighting_panel.validate_shader(["SW_LP_Ambient", "SW_LP_Lit", "SW_LP_Shadow"]).valid is True
