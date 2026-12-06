"""Read texture declarations from Unity dumps and compact ZZZ exports."""
import json
import os
from pathlib import PurePosixPath


def _is_material_json_dict(obj):
    return isinstance(obj, dict) and (
        'm_SavedProperties' in obj
        or any(k in obj for k in ('floats', 'colors', 'textures', 'keywords'))
    )


def load_zzz_material_jsons(folder):
    """Collect all ZZZ material JSON dicts from ``folder`` and its ``materials`` subfolders.

    Supports both per-material JSON dicts (e.g. ``materials/MAT_Base_01.json``) and
    combined list exports (e.g. ``materials.json``), while ignoring metadata JSONs
    such as ``export_report.json``.
    """
    mat_jsons = {}
    if not folder or not os.path.isdir(folder):
        return mat_jsons

    # Prefer dedicated materials/ subfolder before root folder, then walk deeper if needed.
    ordered_dirs = []
    try:
        for entry in sorted(os.listdir(folder), key=str.casefold):
            full = os.path.join(folder, entry)
            if os.path.isdir(full) and entry.lower() in ('materials', 'material'):
                ordered_dirs.append(full)
    except OSError:
        pass
    ordered_dirs.append(folder)

    seen_files = set()

    def _scan_dir(d):
        try:
            entries = sorted(os.listdir(d), key=str.casefold)
        except OSError:
            return
        for jf in entries:
            if not jf.lower().endswith('.json') or jf.startswith('._') or jf.startswith('.'):
                continue
            jpath = os.path.normcase(os.path.abspath(os.path.join(d, jf)))
            if jpath in seen_files or not os.path.isfile(jpath):
                continue
            seen_files.add(jpath)
            try:
                with open(jpath, 'r', encoding='utf-8') as f:
                    data = json.load(f)
            except Exception:
                continue

            if _is_material_json_dict(data):
                stem = os.path.splitext(jf)[0].lower()
                if stem not in mat_jsons:
                    mat_jsons[stem] = data
                m_name = (data.get('m_Name') or data.get('name') or '').strip().lower()
                if m_name and m_name not in mat_jsons:
                    mat_jsons[m_name] = data
            elif isinstance(data, list):
                for entry in data:
                    if _is_material_json_dict(entry):
                        m_name = (entry.get('m_Name') or entry.get('name') or '').strip().lower()
                        if m_name and m_name not in mat_jsons:
                            mat_jsons[m_name] = entry

    for d in ordered_dirs:
        _scan_dir(d)

    if not mat_jsons:
        for root, dirs, _ in os.walk(folder):
            dirs[:] = [x for x in dirs if x != '__MACOSX' and not x.startswith('.')]
            _scan_dir(root)

    return mat_jsons


def texture_environments(data):
    """Return Unity-style texture slots, or None for an unknown schema."""
    if not isinstance(data, dict):
        return None
    saved = data.get('m_SavedProperties')
    raw = saved.get('m_TexEnvs') if isinstance(saved, dict) else None
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, list):
        return {entry.get('Key', entry.get('first')): entry.get('Value', entry.get('second'))
                for entry in raw if isinstance(entry, dict)
                and entry.get('Key', entry.get('first'))}
    if not isinstance(data.get('textures'), list):
        return None
    slots = {}
    for entry in data['textures']:
        if not isinstance(entry, dict) or not entry.get('slot'):
            continue
        filename = entry.get('file') or entry.get('name') or ''
        if not isinstance(filename, str):
            filename = ''
        name = PurePosixPath(filename.replace('\\', '/')).stem
        empty = entry.get('empty', not bool(filename))
        slots[entry['slot']] = {'m_Texture': {'IsNull': bool(empty), 'Name': name}}
    return slots


def is_untextured(data):
    slots = texture_environments(data)
    if slots is None:
        # Missing support for a schema must not suppress shader assignment.
        return False
    for value in slots.values():
        ref = value.get('m_Texture') if isinstance(value, dict) else None
        if not isinstance(ref, dict) or ref.get('IsNull') is True:
            continue
        if ref.get('IsNull') is False or ref.get('Name') or ref.get('m_PathID'):
            return False
    return True
