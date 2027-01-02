"""Local extension pack discovery, validation, and lifecycle management."""

from setup_wizard.extensions.loader import (
    ExtensionLoader,
    ExtensionLoadStatus,
    get_default_extensions_dir,
)
from setup_wizard.extensions.schemas import ManifestValidationError

__all__ = [
    "ExtensionLoader",
    "ExtensionLoadStatus",
    "ManifestValidationError",
    "get_default_extensions_dir",
]
