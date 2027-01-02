import os
import shutil
import subprocess
import tempfile
import zipfile
from typing import Optional, Tuple
import bpy


SUPPORTED_ARCHIVE_EXTENSIONS = (".zip", ".7z", ".rar")


def is_archive_file(filepath: Optional[str]) -> bool:
    """Check if the given path is a supported character archive (.zip, .7z, or .rar)."""
    if not filepath or not isinstance(filepath, str):
        return False
    resolved = os.path.abspath(bpy.path.abspath(filepath))
    base = os.path.basename(resolved)
    if base.startswith("._") or base.startswith("."):
        return False
    return resolved.lower().endswith(SUPPORTED_ARCHIVE_EXTENSIONS) and os.path.isfile(resolved)


def find_character_root_and_model(extract_dir: str) -> Tuple[str, str]:
    """
    Scans extract_dir to identify the folder containing the character model and textures,
    and returns (character_directory, primary_model_file).
    """
    model_extensions = (".fbx", ".uemodel", ".pmx")
    candidate_models = []

    for root, _, files in os.walk(extract_dir):
        if "__MACOSX" in root:
            continue
        for f in files:
            if f.startswith("._") or f.startswith("."):
                continue
            if f.lower().endswith(model_extensions):
                full_path = os.path.join(root, f)
                try:
                    size = os.path.getsize(full_path)
                except Exception:
                    size = 0
                candidate_models.append((size, full_path, root))

    if not candidate_models:
        subdirs = [
            os.path.join(extract_dir, d)
            for d in os.listdir(extract_dir)
            if os.path.isdir(os.path.join(extract_dir, d)) and d != "__MACOSX" and not d.startswith(".")
        ]
        if len(subdirs) == 1:
            return subdirs[0], ""
        return extract_dir, ""

    def sort_key(item):
        size, path, _ = item
        fname = os.path.basename(path).lower()
        score = float(size)
        if any(w in fname for w in ["weapon", "equip", "sword", "bow", "claymore", "catalyst", "pole"]):
            score = score / 2.0
        return score

    candidate_models.sort(key=sort_key, reverse=True)
    _, best_model_path, model_dir = candidate_models[0]
    return model_dir, best_model_path


def _find_7z_extractors():
    """Return an ordered list of (tool_name, build_cmd_fn) for native .7z extractors."""
    extractors = []

    # 1. 7-Zip / NanaZip / PeaZip (full Unicode/CJK + solid/LZMA2/BCJ2 support)
    seven_zip_cmd = (
        shutil.which("7z")
        or shutil.which("7za")
        or shutil.which("7zz")
        or shutil.which("NanaZipC")
    )
    if not seven_zip_cmd and os.name == "nt":
        for cand in (
            r"C:\Program Files\7-Zip\7z.exe",
            r"C:\Program Files (x86)\7-Zip\7z.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Programs\7-Zip\7z.exe"),
            os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WindowsApps\NanaZipC.exe"),
            r"C:\Program Files\PeaZip\res\bin\7z\7z.exe",
            r"C:\Program Files (x86)\PeaZip\res\bin\7z\7z.exe",
        ):
            if cand and os.path.isfile(cand):
                seven_zip_cmd = cand
                break
    if seven_zip_cmd:
        extractors.append(
            ("7z", lambda arc, dst, cmd=seven_zip_cmd: [cmd, "x", arc, f"-o{dst}", "-y"])
        )

    # 2. WinRAR (very common on Windows; supports .7z with full Unicode filenames)
    winrar_cmd = shutil.which("WinRAR")
    if not winrar_cmd and os.name == "nt":
        for cand in (
            r"C:\Program Files\WinRAR\WinRAR.exe",
            r"C:\Program Files (x86)\WinRAR\WinRAR.exe",
        ):
            if os.path.isfile(cand):
                winrar_cmd = cand
                break
    if winrar_cmd:
        extractors.append(
            (
                "WinRAR",
                lambda arc, dst, cmd=winrar_cmd: [
                    cmd,
                    "x",
                    "-y",
                    "-ibck",
                    arc,
                    dst.rstrip("\\/") + os.sep,
                ],
            )
        )

    # 3. Bandizip CLI
    bz_cmd = shutil.which("bz")
    if not bz_cmd and os.name == "nt":
        for cand in (
            r"C:\Program Files\Bandizip\bz.exe",
            r"C:\Program Files (x86)\Bandizip\bz.exe",
        ):
            if os.path.isfile(cand):
                bz_cmd = cand
                break
    if bz_cmd:
        extractors.append(
            ("Bandizip", lambda arc, dst, cmd=bz_cmd: [cmd, "x", "-y", f"-o:{dst}", arc])
        )

    return extractors


def _extract_7z_archive(archive_path: str, extract_to: str) -> None:
    """Extract a .7z archive using fast built-in tar first, falling back to 7z/WinRAR/Bandizip/py7zr."""
    errors = []
    run_kwargs = {
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "text": True,
        "check": False,
    }
    if os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW"):
        run_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

    # 1. Try fast system tar first (Windows 10/11 bsdtar has instant startup for ASCII .7z)
    tar_partial_model = ""
    try:
        tar_env = os.environ.copy()
        tar_env.setdefault("LANG", "C.UTF-8")
        tar_env.setdefault("LC_ALL", "C.UTF-8")
        res = subprocess.run(
            ["tar", "-xf", archive_path, "-C", extract_to],
            env=tar_env,
            **run_kwargs,
        )
        if res.returncode == 0:
            return
        detail = (res.stderr or res.stdout or f"exit code {res.returncode}").strip()
        errors.append(f"tar: {detail}")
        _, tar_partial_model = find_character_root_and_model(extract_to)
    except Exception as exc:
        errors.append(f"tar: {exc}")

    # 2. Fallback to native .7z tools (7-Zip / NanaZip / PeaZip / WinRAR / Bandizip) —
    #    handles Unicode/CJK filenames and codecs that break Windows built-in bsdtar.
    for tool_name, build_cmd in _find_7z_extractors():
        try:
            res = subprocess.run(build_cmd(archive_path, extract_to), **run_kwargs)
            if res.returncode == 0:
                return
            detail = (res.stderr or res.stdout or f"exit code {res.returncode}").strip()
            errors.append(f"{tool_name}: {detail}")
        except Exception as exc:
            errors.append(f"{tool_name}: {exc}")

    # 3. Fallback to py7zr Python module if installed
    try:
        import py7zr

        with py7zr.SevenZipFile(archive_path, "r") as zf:
            zf.extractall(extract_to)
        return
    except Exception as exc:
        errors.append(f"py7zr: {exc}")

    # 4. If tar only warned on a non-ASCII readme/note while the character model extracted fine, proceed.
    if tar_partial_model:
        print(
            f"[ARCHIVE] tar reported warnings while extracting {os.path.basename(archive_path)}, "
            f"but model was recovered: {os.path.basename(tar_partial_model)}"
        )
        return

    err_summary = "; ".join(errors)
    if "empty or unreadable filename" in err_summary.lower():
        raise RuntimeError(
            "Could not extract .7z archive: Windows built-in 'tar' cannot read non-English/Unicode "
            "filenames inside .7z files. Install 7-Zip, NanaZip, or WinRAR, or extract the .7z "
            f"manually and select the folder instead. ({err_summary})"
        )
    raise RuntimeError(f"Could not extract .7z archive: {err_summary}")


def _find_rar_extractors():
    """Return an ordered list of (tool_name, build_cmd_fn) for native .rar extractors."""
    extractors = []

    # 1. WinRAR / UnRAR (best RAR4 + RAR5 + Unicode support)
    unrar_cmd = shutil.which("unrar") or shutil.which("UnRAR")
    if not unrar_cmd and os.name == "nt":
        for cand in (
            r"C:\Program Files\WinRAR\UnRAR.exe",
            r"C:\Program Files (x86)\WinRAR\UnRAR.exe",
        ):
            if os.path.isfile(cand):
                unrar_cmd = cand
                break
    if unrar_cmd:
        extractors.append(
            (
                "UnRAR",
                lambda arc, dst, cmd=unrar_cmd: [
                    cmd,
                    "x",
                    "-y",
                    "-idq",
                    arc,
                    dst.rstrip("\\/") + os.sep,
                ],
            )
        )

    winrar_cmd = shutil.which("WinRAR")
    if not winrar_cmd and os.name == "nt":
        for cand in (
            r"C:\Program Files\WinRAR\WinRAR.exe",
            r"C:\Program Files (x86)\WinRAR\WinRAR.exe",
        ):
            if os.path.isfile(cand):
                winrar_cmd = cand
                break
    if winrar_cmd:
        extractors.append(
            (
                "WinRAR",
                lambda arc, dst, cmd=winrar_cmd: [
                    cmd,
                    "x",
                    "-y",
                    "-ibck",
                    arc,
                    dst.rstrip("\\/") + os.sep,
                ],
            )
        )

    # 2. 7-Zip / NanaZip / PeaZip / Bandizip also support RAR4 & RAR5
    for tool_name, build_cmd in _find_7z_extractors():
        if tool_name != "WinRAR":
            extractors.append((tool_name, build_cmd))

    return extractors


def _extract_rar_archive(archive_path: str, extract_to: str) -> None:
    """Extract a .rar archive using WinRAR/UnRAR/7-Zip/Bandizip, falling back to rarfile/tar."""
    errors = []
    run_kwargs = {
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "text": True,
        "check": False,
    }
    if os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW"):
        run_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

    for tool_name, build_cmd in _find_rar_extractors():
        try:
            res = subprocess.run(build_cmd(archive_path, extract_to), **run_kwargs)
            if res.returncode == 0:
                return
            detail = (res.stderr or res.stdout or f"exit code {res.returncode}").strip()
            errors.append(f"{tool_name}: {detail}")
        except Exception as exc:
            errors.append(f"{tool_name}: {exc}")

    try:
        import rarfile

        with rarfile.RarFile(archive_path, "r") as rf:
            rf.extractall(extract_to)
        return
    except Exception as exc:
        errors.append(f"rarfile: {exc}")

    try:
        tar_env = os.environ.copy()
        tar_env.setdefault("LANG", "C.UTF-8")
        tar_env.setdefault("LC_ALL", "C.UTF-8")
        res = subprocess.run(
            ["tar", "-xf", archive_path, "-C", extract_to],
            env=tar_env,
            **run_kwargs,
        )
        if res.returncode == 0:
            return
        _, extracted_model = find_character_root_and_model(extract_to)
        if extracted_model:
            print(
                f"[ARCHIVE] tar reported warnings while extracting {os.path.basename(archive_path)}, "
                f"but model was recovered: {os.path.basename(extracted_model)}"
            )
            return
        detail = (res.stderr or res.stdout or f"exit code {res.returncode}").strip()
        errors.append(f"tar: {detail}")
    except Exception as exc:
        errors.append(f"tar: {exc}")

    err_summary = "; ".join(errors)
    raise RuntimeError(
        "Could not extract .rar archive. Install WinRAR, 7-Zip, or NanaZip, or extract the .rar "
        f"manually and select the folder instead. ({err_summary})"
    )


def extract_character_archive(archive_path: str, extract_to: Optional[str] = None) -> Tuple[str, str]:
    """
    Extracts a .zip, .7z, or .rar character archive into extract_to (or a new temp dir).
    Returns (character_dir, primary_model_file).
    """
    archive_path = os.path.abspath(bpy.path.abspath(archive_path))
    if not os.path.isfile(archive_path):
        raise FileNotFoundError(f"Archive not found: {archive_path}")

    if not extract_to:
        extract_to = tempfile.mkdtemp(prefix="gacha_extract_")
    else:
        os.makedirs(extract_to, exist_ok=True)

    lower_path = archive_path.lower()
    if lower_path.endswith(".zip"):
        with zipfile.ZipFile(archive_path, "r") as zf:
            zf.extractall(extract_to)
    elif lower_path.endswith(".7z"):
        _extract_7z_archive(archive_path, extract_to)
    elif lower_path.endswith(".rar"):
        _extract_rar_archive(archive_path, extract_to)

    # Clean up macOS metadata (__MACOSX directories and ._* AppleDouble files)
    for root, dirs, files in os.walk(extract_to, topdown=False):
        for f in files:
            if f.startswith("._") or f == ".DS_Store":
                try:
                    os.remove(os.path.join(root, f))
                except Exception:
                    pass
        for d in list(dirs):
            if d == "__MACOSX" or d.startswith("._"):
                try:
                    shutil.rmtree(os.path.join(root, d), ignore_errors=True)
                except Exception:
                    pass

    return find_character_root_and_model(extract_to)
