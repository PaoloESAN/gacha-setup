"""Extensible material role classifier driven by MaterialRuleRegistry."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from setup_wizard.api.registries import RegistryHub, get_registry_hub
from setup_wizard.materials.json_parser import ParsedMaterialData


@dataclass(frozen=True)
class MaterialMatch:
    role: str
    target_template: str
    rule_id: str
    source: str  # "extension_rule" | "builtin_rule" | "fallback"


_FALLBACK_PATTERNS = (
    ("eyeshadow", ("eyeshadow", "lashshadow", "eye_shadow")),
    ("pupil", ("pupil", "iris")),
    ("eye", ("eye", "cornea", "sclera")),
    ("face", ("face", "head", "brow", "mouth", "teeth", "tongue")),
    ("hair", ("hair", "bang", "front_hair", "back_hair")),
    ("star_cloak", ("starcloak", "star_cloak")),
    ("crystal", ("crystal",)),
    ("vfx", ("effect", "eff_", "_eff", "vfx", "fx_")),
    ("weapon", ("weapon", "equip", "sword", "bow", "claymore", "polearm", "catalyst")),
    ("alpha", ("alpha", "trans", "glass", "veil")),
    ("dress", ("dress", "skirt", "cloak", "coat", "cloth")),
    ("body", ("body", "skin", "arm", "leg")),
)


def _matches_any(text: str, patterns) -> bool:
    if not text or not patterns:
        return False
    low = text.lower()
    for pat in patterns:
        if not pat:
            continue
        p_low = str(pat).lower()
        if p_low.startswith("re:"):
            if re.search(pat[3:], text, flags=re.IGNORECASE):
                return True
        elif p_low in low:
            return True
    return False


class MaterialClassifier:
    """Classifies raw mesh material slots into semantic shader roles."""

    def __init__(self, hub: Optional[RegistryHub] = None) -> None:
        self.hub = hub or get_registry_hub()

    def classify(
        self,
        game_id: str,
        shader_id: str,
        material_name: str,
        *,
        mesh_name: str = "",
        parsed_json: Optional[ParsedMaterialData] = None,
    ) -> MaterialMatch:
        shader_name = parsed_json.shader_name if parsed_json else ""

        for rule in self.hub.material_rules_for(game_id, shader_id):
            matched = False
            if rule.matcher is not None:
                try:
                    matched = bool(
                        rule.matcher(
                            material_name=material_name,
                            mesh_name=mesh_name,
                            parsed_json=parsed_json,
                        )
                    )
                except Exception:
                    matched = False
            else:
                mat_ok = (not rule.match_material_patterns) or _matches_any(
                    material_name, rule.match_material_patterns
                )
                mesh_ok = (not rule.match_mesh_patterns) or _matches_any(
                    mesh_name, rule.match_mesh_patterns
                )
                shd_ok = (not rule.match_shader_names) or _matches_any(
                    shader_name, rule.match_shader_names
                )
                has_cond = bool(
                    rule.match_material_patterns or rule.match_mesh_patterns or rule.match_shader_names
                )
                matched = has_cond and mat_ok and mesh_ok and shd_ok

            if matched:
                src = "builtin_rule" if rule.builtin else "extension_rule"
                return MaterialMatch(
                    role=rule.role or "body",
                    target_template=rule.target_template,
                    rule_id=rule.id,
                    source=src,
                )

        low_mat = (material_name or "").lower()
        for role, keywords in _FALLBACK_PATTERNS:
            if any(k in low_mat for k in keywords):
                return MaterialMatch(role=role, target_template="", rule_id=f"fallback_{role}", source="fallback")

        return MaterialMatch(role="other", target_template="", rule_id="fallback_other", source="fallback")
