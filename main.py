"""CLI and GUI entry point for the Python Desktop Pet Platform."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from pet_platform.models import discover_pets
from pet_platform.shortcut import create_desktop_shortcut


def default_pets_dir() -> Path:
    if getattr(sys, "frozen", False):
        exe_pets = Path(sys.executable).resolve().parent / "pets"
        if exe_pets.is_dir():
            return exe_pets
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass) / "pets"
    return Path(__file__).resolve().parent / "pets"


def cmd_list(pets_dir: Path) -> int:
    pets, errors = discover_pets(pets_dir)
    print(f"Discovered {len(pets)} valid pet(s) in {pets_dir}:")
    for pet in pets:
        print(f"  - {pet.id} [{pet.category}] {pet.name} ({pet.species}) — {pet.origin} [{pet.created_date}]")
    if errors:
        print("\nValidation errors:", file=sys.stderr)
        for path, msg in errors:
            print(f"  ! {path}: {msg}", file=sys.stderr)
        return 1
    return 0


def cmd_validate(pets_dir: Path) -> int:
    pets, errors = discover_pets(pets_dir)
    if errors:
        for path, msg in errors:
            print(f"INVALID {path}: {msg}", file=sys.stderr)
        return 1
    if not pets:
        print(f"No pets found in {pets_dir}", file=sys.stderr)
        return 1
    print(f"OK: {len(pets)} pet(s) validated successfully.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Python Desktop Pet Platform")
    parser.add_argument("--pets-dir", type=Path, default=default_pets_dir())
    parser.add_argument("--pet", type=str, default=None, help="Pet ID to launch")
    parser.add_argument("--scale", type=float, default=1.0, help="Display scale (0.6 - 2.5)")
    parser.add_argument(
        "--lang",
        type=str,
        default=None,
        help="UI language ('zh-TW' or 'en'; defaults to saved setting or zh-TW)",
    )
    parser.add_argument(
        "--all-pets",
        action="store_true",
        help="Launch all available pets together on the taskbar",
    )
    parser.add_argument("--list", action="store_true", help="List available pets and exit")
    parser.add_argument("--validate", action="store_true", help="Validate all pet definitions and exit")
    parser.add_argument(
        "--shortcut",
        action="store_true",
        help="Create a Desktop Pet shortcut icon on the Windows Desktop and exit",
    )
    args = parser.parse_args(argv)

    if args.shortcut:
        lnk = create_desktop_shortcut(args.pets_dir)
        print(f"Created desktop shortcut: {lnk}")
        return 0
    if args.validate:
        return cmd_validate(args.pets_dir)
    if args.list:
        return cmd_list(args.pets_dir)

    from pet_platform.window import DesktopPetApp

    app = DesktopPetApp(
        args.pets_dir,
        initial_pet_id=args.pet,
        scale=args.scale,
        lang=args.lang,
        load_companions=False,
        remember_pet=True,
        all_pets=args.all_pets,
    )
    app.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
