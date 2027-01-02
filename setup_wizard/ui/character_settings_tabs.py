"""Shared Character / Bone Layers navigation for every game panel."""

import ast
from functools import lru_cache
from types import SimpleNamespace
import bpy


SUPPORTED_GAMES = {
    'GENSHIN_IMPACT', 'MILASTRA_WONDERLAND', 'HONKAI_STAR_RAIL', 'ZENLESS_ZONE_ZERO',
    'PUNISHING_GRAY_RAVEN', 'HONKAI_IMPACT_3RD', 'HONKAI_NEXUS_ANIMA',
    'NEVERNESS_TO_EVERNESS', 'WUTHERING_WAVES', 'ARKNIGHTS_ENDFIELD',
    'SILVER_PALACE',
}

def has_character_settings(context):
    from setup_wizard.ui.character_settings_utils import (
        resolve_settings_armature, detect_armature_game,
    )
    arm = resolve_settings_armature(context)
    if not arm:
        return False
    game = detect_armature_game(arm)
    if not game:
        return False
    if game in SUPPORTED_GAMES:
        return True
    try:
        from setup_wizard.api.registries import get_registry_hub
        return game in get_registry_hub().games
    except Exception:
        return False


def draw_character_settings_tabs(layout, context):
    """Return True when the Bone Layers tab has consumed this draw call."""
    from setup_wizard.ui.character_settings_utils import (
        resolve_settings_armature, resolve_character_name,
    )
    arm = resolve_settings_armature(context)
    if arm is None:
        return False
    card = layout.box()
    heading = card.row()
    heading.alignment = 'CENTER'
    heading.label(text=resolve_character_name(arm, 'Character'))
    card.row(align=True).prop(arm, 'gacha_settings_tab', expand=True)
    if arm.gacha_settings_tab == 'BONE_LAYERS':
        draw_bone_layers(layout, arm)
        return True
    if arm.gacha_settings_tab == 'EXPRESSIONS':
        from setup_wizard.utils.genshin_face_expressions import draw_face_expressions
        draw_face_expressions(layout, arm)
        return True
    if arm.gacha_settings_tab == 'FACE':
        from setup_wizard.ui.hi3_character_settings import draw_face_settings
        draw_face_settings(layout, arm, context)
        return True
    layout.separator()
    try:
        from setup_wizard.ui.character_settings_utils import detect_armature_game
        game = detect_armature_game(arm) or ""
        if game in SUPPORTED_GAMES:
            from setup_wizard.ui.settings_engine.bindings import draw_registered_extension_sections
            draw_registered_extension_sections(
                layout, context, arm, game, include_profile_ui=False, placement="TOP"
            )
    except Exception:
        pass
    return False


@lru_cache(maxsize=1)
def _original_bone_layers_draw():
    """Reuse the original rig layout, including paired buttons and solo stars."""
    from setup_wizard import ADDON_INFO
    from setup_wizard.character_rig_setup.rig_ui_utils import build_rig_layers_ui_code
    version = '.'.join(map(str, ADDON_INFO['version']))
    body = build_rig_layers_ui_code('', version)
    namespace = {'bpy': bpy, 'rig_id': ''}
    exec(compile('def draw(self, context):' + body + '\n',
                 '<character-settings-bone-layers>', 'exec'), namespace)
    return namespace['draw']


_STANDARD_RIGIFY_COLLECTIONS = frozenset({
    'Face', 'Face (Primary)', 'Face (Secondary)', 'Face (Detail)',
    'Torso', 'Torso (IK)', 'Torso (FK)', 'Torso (Tweak)',
    'Arm.L (IK)', 'Arm.R (IK)', 'Arm.L (FK)', 'Arm.R (FK)',
    'Leg.L (IK)', 'Leg.R (IK)', 'Leg.L (FK)', 'Leg.R (FK)',
    'Fingers', 'Fingers (Detail)', 'Root', 'Hair', 'Clothes',
})

_INTERNAL_COLLECTION_HINTS = ('internal', 'mch', 'org', 'def')


def _is_internal_collection_name(name: str) -> bool:
    low = (name or '').strip().lower()
    if low in ('mch', 'org', 'def', 'other', 'others'):
        return True
    return any(low.startswith(p) or f' {p}' in low or f'_{p}' in low for p in _INTERNAL_COLLECTION_HINTS)


def _draw_custom_bone_collections(layout, arm):
    """Fallback Rig Layers renderer for non-Rigify custom rigs (e.g. extension rigs)."""
    colls = getattr(getattr(arm, 'data', None), 'collections', None)
    if not colls:
        layout.label(text='No bone collections found', icon='INFO')
        return
    primary = []
    internal = []
    for c in colls:
        if not getattr(c, 'bones', None):
            continue
        if _is_internal_collection_name(c.name):
            internal.append(c)
        else:
            primary.append(c)
    if not primary and not internal:
        layout.label(text='No bone collections found', icon='INFO')
        return
    col = layout.column(align=True)
    for c in primary:
        row = col.row(align=True)
        row.prop(c, 'is_visible', toggle=True, text=c.name)
        row.prop(c, 'is_solo', toggle=True, text='★')
    if internal:
        col.separator()
        for c in internal:
            row = col.row(align=True)
            row.prop(c, 'is_visible', toggle=True, text=c.name)
            row.prop(c, 'is_solo', toggle=True, text='★')


def draw_bone_layers(layout, arm):
    if getattr(arm, 'type', None) != 'ARMATURE':
        layout.label(text='This character has no armature', icon='INFO')
        return
    colls = getattr(getattr(arm, 'data', None), 'collections', None)
    if colls is not None:
        names = {c.name for c in colls}
        if names and not (names & _STANDARD_RIGIFY_COLLECTIONS):
            _draw_custom_bone_collections(layout, arm)
            return
    # The original Blender 3.x draw uses active_object directly. Resolving the
    # character first also keeps that layout working when a mesh is selected.
    _original_bone_layers_draw()(
        SimpleNamespace(layout=layout), SimpleNamespace(active_object=arm),
    )


def patch_standalone_layers(source):
    """Keep embedded rig scripts compatible while hiding the duplicate panel."""
    tree = ast.parse(source)
    lines = source.splitlines(keepends=True)
    insertions = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        if node.name != 'RigLayers' and 'rig_layers' not in node.name.lower():
            continue
        for method in node.body:
            if not isinstance(method, ast.FunctionDef) or method.name != 'poll':
                continue
            if 'has_character_settings' in ast.get_source_segment(source, method):
                continue
            first = method.body[0]
            indent = ' ' * first.col_offset
            guard = (f'{indent}from setup_wizard.ui.character_settings_tabs import has_character_settings\n'
                     f'{indent}if has_character_settings(context):\n'
                     f'{indent}    return False\n')
            insertions.append((first.lineno - 1, guard))
    for index, guard in sorted(insertions, reverse=True):
        lines.insert(index, guard)
    return ''.join(lines)


_old_polls = {}


def _replace_panel_poll(cls, replacement):
    """Refresh RNA's callback cache whenever a panel's poll method changes."""
    registered = cls.is_registered
    original = cls.__dict__.get('poll')
    if registered:
        bpy.utils.unregister_class(cls)

    def assign(value):
        if value is None:
            if 'poll' in cls.__dict__:
                delattr(cls, 'poll')
        else:
            cls.poll = value

    try:
        assign(replacement)
        if registered:
            bpy.utils.register_class(cls)
    except Exception:
        assign(original)
        if registered:
            bpy.utils.register_class(cls)
        raise


def _layers_poll(original):
    # RNA registers a two-argument class callback. Keep captured state in the
    # closure rather than adding an extra default argument to its signature.
    def poll(cls, context):
        return not has_character_settings(context) and original(context)
    return classmethod(poll)


def hide_registered_rig_layers():
    """Also cover rig scripts already executed by Blender on file load."""
    for cls in bpy.types.Panel.__subclasses__():
        name = cls.__name__.lower()
        idname = getattr(cls, 'bl_idname', '').lower()
        label = getattr(cls, 'bl_label', '')
        is_layers_panel = (
            name == 'riglayers'
            or 'rig_layers' in name
            or name == 'dynamicriglayers'
            or 'rig_layers_' in idname
            or label.startswith('Rig Layers:')
        )
        if not is_layers_panel:
            continue
        if not cls.is_registered or cls in _old_polls or not hasattr(cls, 'poll'):
            continue
        original = cls.__dict__.get('poll')
        _replace_panel_poll(cls, _layers_poll(cls.poll))
        _old_polls[cls] = original


_BASE_TAB_ITEMS = (
    ('CHARACTER', 'Character', 'Character settings'),
    ('BONE_LAYERS', 'Rig Layers', 'Show or hide groups of bones'),
)
_GENSHIN_EXPRESSIONS_TAB_ITEMS = (
    ('CHARACTER', 'Character', 'Character settings'),
    ('BONE_LAYERS', 'Rig Layers', 'Show or hide groups of bones'),
    ('EXPRESSIONS', 'Expressions', 'Facial expressions'),
)
_HI3_FACE_TAB_ITEMS = (
    ('CHARACTER', 'Character', 'Character settings'),
    ('BONE_LAYERS', 'Rig Layers', 'Show or hide groups of bones'),
    ('FACE', 'Face', 'Face settings and expressions'),
)


def _tab_items(self, context):
    if self is not None:
        try:
            from setup_wizard.ui.character_settings_utils import detect_armature_game
            game = detect_armature_game(self)
            if game == 'GENSHIN_IMPACT':
                from setup_wizard.utils.genshin_face_expressions import expression_nodes
                if next(expression_nodes(self), None) is not None:
                    return _GENSHIN_EXPRESSIONS_TAB_ITEMS
            elif game == 'HONKAI_IMPACT_3RD':
                from setup_wizard.ui.hi3_character_settings import has_face_settings
                if has_face_settings(self):
                    return _HI3_FACE_TAB_ITEMS
        except Exception:
            pass
    return _BASE_TAB_ITEMS


def register():
    bpy.types.Object.gacha_settings_tab = bpy.props.EnumProperty(
        name='Character Settings',
        items=_tab_items,
    )


def unregister():
    for cls, poll in _old_polls.items():
        _replace_panel_poll(cls, poll)
    _old_polls.clear()
    if hasattr(bpy.types.Object, 'gacha_settings_tab'):
        del bpy.types.Object.gacha_settings_tab
