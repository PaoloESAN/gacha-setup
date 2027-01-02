"""Auto-discovery loader for all 11 built-in game plugin modules."""

from __future__ import annotations

import importlib
import pkgutil
from typing import List, Optional

from setup_wizard.api.registries import RegistryHub


_CANONICAL_GAME_ORDER = (
    "genshin",
    "hsr",
    "zzz",
    "hi3",
    "hna",
    "milastra",
    "wuwa",
    "pgr",
    "nte",
    "ake",
    "silver_palace",
)


def list_builtin_game_modules() -> List[str]:
    found = [
        mod_name
        for _finder, mod_name, _is_pkg in pkgutil.iter_modules(__path__)
        if not mod_name.startswith("_")
    ]
    order_index = {name: idx for idx, name in enumerate(_CANONICAL_GAME_ORDER)}
    return sorted(found, key=lambda name: (order_index.get(name, 1000), name))


def register_all_builtin_games(hub: Optional[RegistryHub] = None) -> List[str]:
    registered: List[str] = []
    for mod_name in list_builtin_game_modules():
        module = importlib.import_module(f"{__name__}.{mod_name}")
        reg_fn = getattr(module, "register", None)
        if callable(reg_fn):
            reg_fn(hub=hub)
            registered.append(mod_name)
    return registered
