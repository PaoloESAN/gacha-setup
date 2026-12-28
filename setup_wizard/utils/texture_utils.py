import os
import re
import unicodedata
import bpy

VALID_TEXTURE_EXTENSIONS = (
    '.png', '.tga', '.dds', '.jpg', '.jpeg', '.bmp', '.tif', '.tiff', '.webp'
)


def _is_texture_file(path):
    extension = os.path.splitext(path)[1].lower()
    return extension in VALID_TEXTURE_EXTENSIONS or extension in bpy.path.extensions_image


def normalize_path(path):
    if not path:
        return ""
    path = os.fspath(path)
    if os.name != 'nt':
        path = path.replace('\\', '/')
    # Keep Blender's relative marker until bpy.path.abspath resolves it.
    if path.startswith('//'):
        return '//' + os.path.normpath(path[2:])
    return os.path.normpath(path)


def absolute_texture_path(path, library=None):
    path = normalize_path(path)
    if not path:
        return ""
    return os.path.abspath(bpy.path.abspath(path, library=library))


def _filename_key(name):
    return unicodedata.normalize('NFC', name).casefold()


def path_key(path):
    """Canonical filesystem key for comparing paths across Windows and macOS (/var vs /private/var, NFD/NFC)."""
    if not path:
        return ""
    resolved = os.path.realpath(os.path.abspath(path))
    if os.name == 'nt':
        return os.path.normcase(resolved)
    return unicodedata.normalize('NFC', resolved).casefold()


def _active_texture_directory():
    try:
        from setup_wizard.import_order import get_active_character_directory
        directory = get_active_character_directory()
    except Exception:
        directory = None
    if not directory:
        scene = getattr(bpy.context, 'scene', None)
        directory = scene.get('setup_wizard_imported_model_dir') if scene is not None else None
    return absolute_texture_path(directory) if directory else ""


def find_image_datablock(name_or_filename):
    """
    Finds an existing image datablock by exact name, stem, or stripped of .001 duplicate suffixes.
    """
    if not name_or_filename:
        return None
    # 1. Exact match
    img = bpy.data.images.get(name_or_filename)
    if img:
        return img

    # 2. Match without extension
    stem = os.path.splitext(name_or_filename)[0]
    img = bpy.data.images.get(stem)
    if img:
        return img

    # 3. Match case-insensitively or ignoring .001 / .002 duplicate suffixes
    target_clean = re.sub(r'\.\d{3}$', '', name_or_filename).lower()
    target_stem = os.path.splitext(target_clean)[0]

    for im in bpy.data.images:
        im_name_clean = re.sub(r'\.\d{3}$', '', im.name).lower()
        if im_name_clean == target_clean or im_name_clean == target_stem:
            return im
        im_stem = os.path.splitext(im_name_clean)[0]
        if im_stem == target_stem:
            return im

    return None


def is_image_missing_or_invalid(img):
    """Returns True if the Blender image datablock has a missing or unresolvable file on disk."""
    if not img or getattr(img, 'packed_file', None) is not None:
        return False
    if getattr(img, 'source', '') not in ('FILE', 'SEQUENCE'):
        return False

    raw_fp = getattr(img, 'filepath', '') or ''
    if not raw_fp:
        return True

    # On non-Windows platforms (*nix: macOS and Linux):
    # Any backslash makes the path invalid in Blender's POSIX filesystem calls
    if os.name != 'nt' and '\\' in raw_fp:
        return True

    # Windows drive letter (e.g. C:, D:) on non-Windows (*nix)
    if os.name != 'nt' and re.match(r'^[a-zA-Z]:', raw_fp):
        return True

    clean_fp = raw_fp.replace('\\', '/') if os.name != 'nt' else raw_fp
    abs_fp = absolute_texture_path(clean_fp, getattr(img, 'library', None))
    if not abs_fp or not os.path.isfile(abs_fp) or not _is_texture_file(abs_fp):
        return True

    # If type is not IMAGE (e.g. UV_TEST placeholder) or size is 0x0 for a FILE source,
    # Blender has no loaded image data.
    if getattr(img, 'type', 'IMAGE') != 'IMAGE':
        return True
    size = getattr(img, 'size', (0, 0))
    if size[0] == 0 and size[1] == 0:
        return True

    return False


def _reload_image(img, filepath=None, log_errors=False):
    """Reload a FILE/SEQUENCE image, resetting stale UV_TEST/generated state first."""
    orig_source = getattr(img, 'source', 'FILE')
    orig_filepath = getattr(img, 'filepath', '')
    alpha_mode = getattr(img, 'alpha_mode', None)
    colorspace = getattr(getattr(img, 'colorspace_settings', None), 'name', '')
    if orig_source in ('FILE', 'SEQUENCE') and getattr(img, 'type', 'IMAGE') != 'IMAGE':
        img.source = 'GENERATED'
        img.source = orig_source
        if alpha_mode:
            try:
                img.alpha_mode = alpha_mode
            except Exception:
                pass
        if colorspace and img.colorspace_settings.name != colorspace:
            try:
                img.colorspace_settings.name = colorspace
            except Exception:
                pass
    target_filepath = orig_filepath if filepath is None else filepath
    if target_filepath:
        img.filepath = target_filepath
    try:
        img.reload()
    except Exception as ex:
        if log_errors:
            print(f"[TEXTURE UTILS] Notice reloading '{img.name}': {ex}")


def scan_directory_for_textures(directory):
    """
    Recursively scans directory for texture files.
    Returns:
        filename_map: {filename.lower(): full_path}
        stem_map: {stem.lower(): full_path}
    """
    filename_map = {}
    stem_map = {}
    if not directory:
        return filename_map, stem_map
    directory = absolute_texture_path(directory)
    if os.path.isfile(directory):
        directory = os.path.dirname(directory)
    if not os.path.isdir(directory):
        return filename_map, stem_map

    for root, folders, files in os.walk(directory):
        folders.sort(key=str.casefold)
        if '__MACOSX' in root or '.git' in root:
            continue
        for f in sorted(files, key=str.casefold):
            if f.startswith('.') or f.startswith('._'):
                continue
            ext = os.path.splitext(f)[1].lower()
            if ext in VALID_TEXTURE_EXTENSIONS:
                full_p = normalize_path(os.path.join(root, f))
                f_low = _filename_key(f)
                stem_low = _filename_key(os.path.splitext(f)[0])
                filename_map.setdefault(f_low, full_p)
                if stem_low not in stem_map:
                    stem_map[stem_low] = full_p
    return filename_map, stem_map


def fix_missing_textures(directory=None, images=None):
    """
    Finds and re-links missing textures across all bpy.data.images using directory.
    Crucial for *nix (macOS / Linux) systems where FBX or .blend files contain
    stale Windows paths with backslashes or non-existent drive letters.
    """
    if not directory:
        try:
            from setup_wizard.import_order import get_active_character_directory
            directory = get_active_character_directory()
        except Exception:
            directory = None

    if not directory:
        scene = getattr(bpy.context, 'scene', None) if hasattr(bpy, 'context') else None
        if scene:
            directory = scene.get('setup_wizard_imported_model_dir')

    if not directory:
        return
    directory = absolute_texture_path(directory)

    if os.path.isfile(directory):
        directory = os.path.dirname(directory)
    if not os.path.isdir(directory):
        return

    # Index all image files in directory (and parent if in a Textures/Materials subfolder)
    # and resolve missing datablocks directly without running bpy.ops.file.find_missing_files,
    # which spams console warnings for unrelated template images in appended shaders.

    # 2. Build index of all image files in directory and parent if in subfolder
    filename_map, stem_map = scan_directory_for_textures(directory)
    parent = os.path.dirname(directory)
    if os.path.isdir(parent) and os.path.basename(directory).lower() in ('textures', 'texture', 'materials', 'material'):
        p_map, p_stem = scan_directory_for_textures(parent)
        p_map.update(filename_map)
        p_stem.update(stem_map)
        filename_map = p_map
        stem_map = p_stem

    if not filename_map:
        return

    # 3. Resolve any broken/missing images in bpy.data.images
    for image in list(bpy.data.images if images is None else images):
        if not is_image_missing_or_invalid(image):
            continue

        raw_fp = getattr(image, 'filepath', '') or ''
        clean_fp = raw_fp.replace('\\', '/')

        # 3a. Direct slash normalization (e.g. relative path //textures\foo.png on macOS/Linux)
        if clean_fp:
            abs_candidate = absolute_texture_path(clean_fp, getattr(image, "library", None))
            if abs_candidate and os.path.isfile(abs_candidate) and _is_texture_file(abs_candidate):
                _reload_image(image, clean_fp if clean_fp.startswith('//') else abs_candidate)
                image.alpha_mode = 'CHANNEL_PACKED'
                continue

        # 3b. Name and stem matching against scanned textures
        clean_name = _filename_key(re.sub(r'\.\d{3}$', '', image.name))
        fp_basename = clean_fp.split('/')[-1] if clean_fp else ''
        clean_fp_basename = _filename_key(re.sub(r'\.\d{3}$', '', fp_basename))

        candidates = [clean_fp_basename, clean_name]
        matched_path = None
        for c in candidates:
            if not c:
                continue
            if c in filename_map:
                matched_path = filename_map[c]
                break
            c_stem = os.path.splitext(c)[0]
            if c_stem in stem_map:
                matched_path = stem_map[c_stem]
                break
            # Handle FBX channel-split suffixes (e.g. *_Diffuse_rgb.png -> *_Diffuse.png)
            stripped_stem = re.sub(r'_rgba?$', '', c_stem)
            if stripped_stem != c_stem and stripped_stem in stem_map:
                matched_path = stem_map[stripped_stem]
                break

        # Never repair a missing color image using the first substring match:
        # a same-prefix lightmap/mask is a different asset, not a moved image.

        if matched_path and os.path.exists(matched_path):
            _reload_image(image, matched_path, log_errors=True)
            image.alpha_mode = 'CHANNEL_PACKED'


def prepare_image_paths(directory=None, images=None, source_blend=None):
    """Resolve external textures before saving/appending an isolated result.

    Worker and UI processes have different working directories (and the UI may
    not have a saved blend). Never leave their image paths relative to a
    temporary blend or to an exporter's Windows filesystem.
    """
    images = list(bpy.data.images if images is None else images)
    external = [img for img in images if img.source in ('FILE', 'SEQUENCE')
                and not img.packed_file and img.library is None]
    settings = {img: (img.alpha_mode, img.colorspace_settings.name) for img in external}
    for img in external:
        # This stamp survives Blender's path remapping during library append.
        saved_path = img.get('_gacha_setup_texture_path', '')
        if saved_path and os.path.isfile(saved_path):
            img.filepath = saved_path
        elif source_blend and img.filepath.startswith('//'):
            current = absolute_texture_path(img.filepath)
            candidate = bpy.path.abspath(normalize_path(img.filepath), start=os.path.dirname(source_blend))
            if not os.path.isfile(current) and os.path.isfile(candidate):
                img.filepath = candidate

    missing_images = [img for img in external if is_image_missing_or_invalid(img)]
    if directory and missing_images:
        fix_missing_textures(directory, images=missing_images)
    unresolved = []
    for img in external:
        # Repairs must not change a texture's color interpretation or alpha.
        img.alpha_mode, colorspace = settings[img]
        # An image with an unavailable OCIO colorspace can return an empty
        # identifier. Blender rejects assigning that identifier back to the enum.
        if colorspace and img.colorspace_settings.name != colorspace:
            img.colorspace_settings.name = colorspace
        path = absolute_texture_path(img.filepath)
        if path and os.path.isfile(path) and _is_texture_file(path):
            changed = img.filepath != path
            needs_reset = img.source in ('FILE', 'SEQUENCE') and getattr(img, 'type', 'IMAGE') != 'IMAGE'
            img.filepath = path
            img['_gacha_setup_texture_path'] = path
            if changed or not img.has_data or needs_reset:
                _reload_image(img, path, log_errors=True)
        else:
            unresolved.append(img.name)
    return unresolved


def load_or_get_image(filepath, fname=None):
    """Return a usable image, resolving Blender paths and relocated textures first."""
    if not filepath:
        return None
    norm_fp = absolute_texture_path(filepath)
    # FBX names can contain Windows separators even on a POSIX host.
    fname = str(fname or filepath).replace('\\', '/').rsplit('/', 1)[-1]
    if not os.path.isfile(norm_fp):
        directory = os.path.dirname(norm_fp)
        roots = [directory, os.path.dirname(directory), _active_texture_directory()]
        for root in dict.fromkeys(r for r in roots if r):
            files, stems = scan_directory_for_textures(root)
            key = _filename_key(fname)
            candidate = files.get(key) or stems.get(os.path.splitext(key)[0])
            if candidate:
                norm_fp = candidate
                break
    if not os.path.isfile(norm_fp):
        print(f"[TEXTURE UTILS] Texture file not found: {filepath}")
        return None

    # Blender image names are display labels and may be truncated or acquire
    # .001 suffixes. Identity is the resolved file path, not the label/order.
    target_key = path_key(norm_fp)
    img = next((image for image in bpy.data.images
                if image.filepath and path_key(absolute_texture_path(
                    image.filepath, getattr(image, 'library', None))) == target_key), None)
    if img and is_image_missing_or_invalid(img):
        _reload_image(img, log_errors=True)
        if is_image_missing_or_invalid(img):
            return None
    if img is None:
        try:
            img = bpy.data.images.load(filepath=norm_fp, check_existing=True)
        except Exception as ex:
            print(f"[TEXTURE UTILS] Failed to load '{norm_fp}': {ex}")
            return None
        if is_image_missing_or_invalid(img):
            return None
    img.alpha_mode = 'CHANNEL_PACKED'
    return img
