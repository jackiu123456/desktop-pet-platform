"""Create a Windows Desktop shortcut with Kuro's crisp pixel icon."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

try:
    from PIL import Image

    HAS_PIL = True
except ImportError:  # pragma: no cover - optional fallback
    Image = None  # type: ignore[assignment]
    HAS_PIL = False

DEFAULT_SHORTCUT_NAME = "Desktop Pet.lnk"


def ensure_pet_icon(pets_dir: Path) -> Path | None:
    """Ensure kuro.ico exists (generating it from idle_0.png if needed) and return its path."""
    ico_path = pets_dir / "kuro-neko-spirit" / "sprites" / "kuro.ico"
    idle_png = pets_dir / "kuro-neko-spirit" / "sprites" / "idle_0.png"
    if ico_path.is_file() and ico_path.stat().st_size > 0:
        return ico_path
    if not HAS_PIL or not idle_png.is_file():
        return None
    try:
        ico_path.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(idle_png) as raw:
            base = raw.convert("RGBA")
        sizes = [(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
        base.save(ico_path, format="ICO", sizes=sizes)
        return ico_path
    except Exception:
        return None


def build_shortcut_target(pets_dir: Path) -> tuple[str, str, str, str]:
    """Return (target_path, arguments, working_dir, icon_location) for Desktop Pet shortcut."""
    if getattr(sys, "frozen", False):
        exe_path = Path(sys.executable).resolve()
        return (
            str(exe_path),
            "",
            str(exe_path.parent),
            f"{exe_path},0",
        )

    repo_root = pets_dir.resolve().parent
    main_py = repo_root / "main.py"
    py_exe = Path(sys.executable).resolve()
    pythonw = py_exe.with_name("pythonw.exe")
    target = pythonw if pythonw.is_file() else py_exe
    ico_path = ensure_pet_icon(pets_dir)
    icon_loc = f"{ico_path},0" if ico_path is not None else f"{target},0"
    return (
        str(target),
        f'"{main_py}"',
        str(repo_root),
        icon_loc,
    )


def create_desktop_shortcut(
    pets_dir: Path,
    *,
    desktop_dir: Path | None = None,
    name: str = DEFAULT_SHORTCUT_NAME,
) -> Path:
    """Create Desktop Pet.lnk on Windows Desktop (or desktop_dir) and return its path."""
    if sys.platform != "win32":
        raise RuntimeError("Desktop shortcut creation is only supported on Windows.")

    target, arguments, working_dir, icon_loc = build_shortcut_target(pets_dir)
    ps_script = (
        "$ErrorActionPreference = 'Stop'; "
        "$desktop = if ($env:DP_DESKTOP) { $env:DP_DESKTOP } "
        "else { [Environment]::GetFolderPath('Desktop') }; "
        "$lnkPath = Join-Path $desktop $env:DP_SHORTCUT_NAME; "
        "$wsh = New-Object -ComObject WScript.Shell; "
        "$sc = $wsh.CreateShortcut($lnkPath); "
        "$sc.TargetPath = $env:DP_TARGET; "
        "if ($env:DP_ARGS) { $sc.Arguments = $env:DP_ARGS }; "
        "$sc.WorkingDirectory = $env:DP_WORKDIR; "
        "$sc.IconLocation = $env:DP_ICON; "
        "$sc.Description = 'Desktop Pet Platform - Kuro & Friends'; "
        "$sc.Save(); "
        "Write-Output $lnkPath"
    )
    env = dict(os.environ)
    env["DP_TARGET"] = target
    env["DP_ARGS"] = arguments
    env["DP_WORKDIR"] = working_dir
    env["DP_ICON"] = icon_loc
    env["DP_SHORTCUT_NAME"] = name
    if desktop_dir is not None:
        desktop_dir.mkdir(parents=True, exist_ok=True)
        env["DP_DESKTOP"] = str(desktop_dir.resolve())
    else:
        env.pop("DP_DESKTOP", None)

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    res = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
        env=env,
        capture_output=True,
        text=True,
        creationflags=creationflags,
        timeout=15,
    )
    if res.returncode != 0:
        err = (res.stderr or res.stdout or "PowerShell error").strip()
        raise RuntimeError(err)

    created = Path(res.stdout.strip().splitlines()[-1])
    if not created.is_file():
        raise RuntimeError(f"Shortcut file was not created at {created}")
    return created
