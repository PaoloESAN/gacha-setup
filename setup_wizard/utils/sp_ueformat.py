"""Compatibility scope for UEFormat 2.1.1 on Blender builds using Python 3.14."""
import sys
from contextlib import contextmanager, ExitStack
from functools import wraps
from types import ModuleType
from unittest.mock import patch

from .optional_addons import temporary_addon


@contextmanager
def sp_importer():
    with ExitStack() as stack:
        if sys.version_info >= (3, 14):
            try:
                import zstandard
            except ModuleNotFoundError:
                from compression import zstd

                class Decoder:
                    def decompress(self, data, size):
                        raw = zstd.decompress(data)
                        if len(raw) != size:
                            raise ValueError("Unexpected UEFormat payload size")
                        return raw

                shim = ModuleType("zstandard")
                shim.ZstdDecompressor = Decoder
                sys.modules["zstandard"] = shim
                stack.callback(sys.modules.pop, "zstandard", None)
        module = stack.enter_context(temporary_addon("ueformat"))
        settings = getattr(sys.modules.get(module + ".op.settings"), "UFSettings", None)
        if settings and sys.version_info >= (3, 14) and hasattr(settings, "get_props"):
            if "__annotations__" in settings.get_props.__code__.co_names:
                def get_props(self):
                    return {name: getattr(self, name) for name in settings.__annotations__}
                stack.enter_context(patch.object(settings, "get_props", get_props))
        yield


def with_ueformat(function):
    """Every game that reads .uemodel files needs the same compatibility scope."""
    @wraps(function)
    def wrapped(*args, **kwargs):
        with sp_importer():
            return function(*args, **kwargs)
    return wrapped
