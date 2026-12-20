"""Built-in character custom setup profiles (auto-discovered via pkgutil).

Adding a new character-specific setup:
  1. Create a new module in this folder (e.g. ``wuwa_mychar.py`` or ``hsr_mychar.py``).
  2. Call ``register_profile(CharacterSetupProfile(...))`` at module level.
  It will be discovered and registered automatically on startup.
"""

import importlib
import pkgutil

for _finder, _mod_name, _is_pkg in sorted(pkgutil.iter_modules(__path__), key=lambda x: x[1]):
    if _mod_name.startswith("_"):
        continue
    importlib.import_module(f"{__name__}.{_mod_name}")
