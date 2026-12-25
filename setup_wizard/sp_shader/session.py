"""One graph per character. Never replace a node group by global name."""
from contextlib import contextmanager
from contextvars import ContextVar
from types import SimpleNamespace
import bpy

_active = ContextVar("silver_palace_build")


def current():
    return _active.get()


@contextmanager
def building(control):
    groups = {g["_sp_group"]: g for g in bpy.data.node_groups
              if "_sp_group" in g and g.get("_sp_control") == control}
    token = _active.set(SimpleNamespace(control=control, groups=groups))
    try:
        yield current()
    finally:
        _active.reset(token)
