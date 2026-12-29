"""Data models, loader, and validator for desktop pet definitions."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

VALID_CATEGORIES = ("normal", "anime")
VALID_SHAPE_TYPES = ("oval", "rect", "polygon", "arc", "line", "text")
VALID_FRAME_STATES = ("idle", "walk", "happy", "sleep")
OPTIONAL_SPRITE_STATES = ("drag", "fall", "land", "pet", "feed")
ALL_SPRITE_STATES = VALID_FRAME_STATES + OPTIONAL_SPRITE_STATES
HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
PET_ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


@dataclass(frozen=True)
class ShapeSpec:
    """Single vector primitive drawn on the pet canvas."""

    type: str
    coords: list[float]
    fill: str = ""
    outline: str = ""
    width: float = 1.0
    start: float = 0.0
    extent: float = 180.0
    style: str = "arc"
    text: str = ""
    font_size: int = 12


@dataclass(frozen=True)
class BehaviorConfig:
    """Movement and interaction parameters for a pet."""

    walk_speed: float = 2.2
    hop_height: int = 8
    idle_bob: int = 3
    frame_interval_ms: int = 240
    idle_interval_ms: int = 2600
    move_chance: float = 0.55
    sleep_after_seconds: int = 90


@dataclass(frozen=True)
class ChatStyle:
    """Visual styling for a pet's speech bubble."""

    bg: str = "#FFFDF7"
    fg: str = "#2D2A32"
    border: str = "#E0A458"
    accent: str = "#FFD166"
    badge: str = "🐾"


def default_chat_style(category: str) -> ChatStyle:
    """Return a sensible default chatbox theme based on pet category."""
    if category == "anime":
        return ChatStyle(
            bg="#211D35",
            fg="#FFF3C4",
            border="#8A63D2",
            accent="#80FFDB",
            badge="✦",
        )
    return ChatStyle(
        bg="#FFF8EB",
        fg="#3D2B1F",
        border="#E08E45",
        accent="#FFD166",
        badge="🐾",
    )


@dataclass(frozen=True)
class PetDefinition:
    """Complete declarative specification for a desktop pet."""

    id: str
    name: str
    category: str
    species: str
    origin: str
    created_date: str
    description: str
    canvas_size: tuple[int, int]
    frames: dict[str, list[list[ShapeSpec]]]
    quotes: dict[str, list[str]]
    behavior: BehaviorConfig = field(default_factory=BehaviorConfig)
    chat_style: ChatStyle = field(default_factory=ChatStyle)
    palette: dict[str, str] = field(default_factory=dict)
    sprites: dict[str, list[Path]] = field(default_factory=dict)
    i18n: dict[str, dict[str, Any]] = field(default_factory=dict)
    source_path: Path | None = None

    def localized_text(self, lang: str, field_name: str) -> str:
        """Return localized metadata field (name, species, origin, description) if available."""
        loc = self.i18n.get(lang, {})
        val = loc.get(field_name)
        if isinstance(val, str) and val.strip():
            return val.strip()
        return str(getattr(self, field_name))

    def localized_quotes(self, lang: str, quote_key: str) -> list[str]:
        """Return localized quotes for a state, falling back to default quotes."""
        loc_quotes = self.i18n.get(lang, {}).get("quotes", {})
        if isinstance(loc_quotes, dict):
            lines = loc_quotes.get(quote_key)
            if isinstance(lines, list) and lines:
                return [str(line) for line in lines]
        return self.quotes[quote_key]


class PetValidationError(ValueError):
    """Raised when a pet.json file fails schema validation."""


def _require_non_empty_str(data: dict[str, Any], key: str, ctx: str) -> str:
    val = data.get(key)
    if not isinstance(val, str) or not val.strip():
        raise PetValidationError(f"{ctx}: '{key}' must be a non-empty string")
    return val.strip()


def _parse_shape(raw: Any, ctx: str) -> ShapeSpec:
    if not isinstance(raw, dict):
        raise PetValidationError(f"{ctx}: shape must be an object")
    shape_type = raw.get("type")
    if shape_type not in VALID_SHAPE_TYPES:
        raise PetValidationError(
            f"{ctx}: shape type '{shape_type}' must be one of {VALID_SHAPE_TYPES}"
        )

    coords = raw.get("coords")
    if not isinstance(coords, list) or not all(isinstance(n, (int, float)) for n in coords):
        raise PetValidationError(f"{ctx}: 'coords' must be a list of numbers")

    min_coords = 2 if shape_type == "text" else 4
    if len(coords) < min_coords:
        raise PetValidationError(
            f"{ctx}: '{shape_type}' requires at least {min_coords} coordinates"
        )
    if shape_type == "polygon" and (len(coords) < 6 or len(coords) % 2 != 0):
        raise PetValidationError(f"{ctx}: 'polygon' requires >= 6 even coordinates")

    return ShapeSpec(
        type=shape_type,
        coords=[float(c) for c in coords],
        fill=str(raw.get("fill", "")),
        outline=str(raw.get("outline", "")),
        width=float(raw.get("width", 1.0)),
        start=float(raw.get("start", 0.0)),
        extent=float(raw.get("extent", 180.0)),
        style=str(raw.get("style", "arc")),
        text=str(raw.get("text", "")),
        font_size=int(raw.get("font_size", 12)),
    )


def _sprite_sort_key(path: Path) -> tuple[int, str]:
    """Sort sprite frames naturally so walk_2 comes before walk_10."""
    stem = path.stem
    if "_" in stem:
        suffix = stem.rsplit("_", 1)[1]
        if suffix.isdigit():
            return (int(suffix), stem)
    return (-1, stem)


def _resolve_sprites(
    raw_sprites: Any, pet_dir: Path | None, pet_id: str
) -> dict[str, list[Path]]:
    """Parse explicit sprite paths or auto-discover sprites/<state>*.png."""
    sprites: dict[str, list[Path]] = {}
    if raw_sprites is not None:
        if not isinstance(raw_sprites, dict):
            raise PetValidationError(f"{pet_id}: 'sprites' must be an object")
        for state, entries in raw_sprites.items():
            if state not in ALL_SPRITE_STATES:
                raise PetValidationError(
                    f"{pet_id}: sprites['{state}'] must be one of {ALL_SPRITE_STATES}"
                )
            if not isinstance(entries, list) or not entries:
                raise PetValidationError(
                    f"{pet_id}: sprites['{state}'] must be a non-empty list of PNG paths"
                )
            resolved_list: list[Path] = []
            for item in entries:
                if not isinstance(item, str) or not item.strip():
                    raise PetValidationError(
                        f"{pet_id}: sprite path in '{state}' must be a non-empty string"
                    )
                if pet_dir is None:
                    resolved_list.append(Path(item))
                    continue
                base = pet_dir.resolve()
                candidate = (base / item).resolve()
                if base not in candidate.parents and candidate != base:
                    raise PetValidationError(
                        f"{pet_id}: sprite path '{item}' escapes pet directory"
                    )
                if not candidate.is_file():
                    raise PetValidationError(
                        f"{pet_id}: sprite file not found: {candidate}"
                    )
                resolved_list.append(candidate)
            sprites[state] = resolved_list
        return sprites

    if pet_dir is not None:
        sprites_dir = pet_dir / "sprites"
        if sprites_dir.is_dir():
            for state in ALL_SPRITE_STATES:
                matches = sorted(
                    (
                        p
                        for p in sprites_dir.iterdir()
                        if p.is_file()
                        and p.suffix.lower() == ".png"
                        and (p.stem == state or p.stem.startswith(f"{state}_"))
                    ),
                    key=_sprite_sort_key,
                )
                if matches:
                    sprites[state] = matches
    return sprites


def validate_pet_dict(
    data: Any, expected_id: str | None = None, pet_dir: Path | None = None
) -> PetDefinition:
    """Validate raw JSON data and construct a PetDefinition."""
    if not isinstance(data, dict):
        raise PetValidationError("Root JSON value must be an object")

    pet_id = _require_non_empty_str(data, "id", "pet")
    if not PET_ID_RE.match(pet_id):
        raise PetValidationError(f"pet: 'id' ('{pet_id}') must be lowercase kebab-case")
    if expected_id and pet_id != expected_id:
        raise PetValidationError(
            f"pet: 'id' ('{pet_id}') must match directory name ('{expected_id}')"
        )

    name = _require_non_empty_str(data, "name", pet_id)
    category = _require_non_empty_str(data, "category", pet_id).lower()
    if category not in VALID_CATEGORIES:
        raise PetValidationError(
            f"{pet_id}: 'category' must be one of {VALID_CATEGORIES}, got '{category}'"
        )

    species = _require_non_empty_str(data, "species", pet_id)
    origin = _require_non_empty_str(data, "origin", pet_id)
    created_date = _require_non_empty_str(data, "created_date", pet_id)
    description = _require_non_empty_str(data, "description", pet_id)

    raw_size = data.get("canvas_size", [140, 140])
    if (
        not isinstance(raw_size, list)
        or len(raw_size) != 2
        or not all(isinstance(v, int) and 64 <= v <= 320 for v in raw_size)
    ):
        raise PetValidationError(f"{pet_id}: 'canvas_size' must be [width, height] in 64..320")

    sprites = _resolve_sprites(data.get("sprites"), pet_dir, pet_id)
    has_all_sprites = all(state in sprites for state in VALID_FRAME_STATES)

    raw_frames = data.get("frames")
    frames: dict[str, list[list[ShapeSpec]]] = {}
    if raw_frames is None:
        if not has_all_sprites:
            raise PetValidationError(
                f"{pet_id}: 'frames' is required unless all states have PNG 'sprites'"
            )
    else:
        if not isinstance(raw_frames, dict):
            raise PetValidationError(f"{pet_id}: 'frames' must be an object")
        for state in VALID_FRAME_STATES:
            state_frames = raw_frames.get(state)
            if not isinstance(state_frames, list) or not state_frames:
                if state in sprites:
                    continue
                raise PetValidationError(
                    f"{pet_id}: frames['{state}'] must be a non-empty list of frames"
                )
            parsed_state_frames: list[list[ShapeSpec]] = []
            for idx, frame in enumerate(state_frames):
                if not isinstance(frame, list) or not frame:
                    raise PetValidationError(
                        f"{pet_id}: frames['{state}'][{idx}] must be a non-empty list of shapes"
                    )
                parsed_state_frames.append(
                    [_parse_shape(shape, f"{pet_id}.frames.{state}[{idx}]") for shape in frame]
                )
            frames[state] = parsed_state_frames

    raw_quotes = data.get("quotes")
    if not isinstance(raw_quotes, dict):
        raise PetValidationError(f"{pet_id}: 'quotes' must be an object")
    quotes: dict[str, list[str]] = {}
    for q_key in ("idle", "click", "feed", "pet", "sleep"):
        lines = raw_quotes.get(q_key)
        if not isinstance(lines, list) or not lines or not all(
            isinstance(line, str) and line.strip() for line in lines
        ):
            raise PetValidationError(
                f"{pet_id}: quotes['{q_key}'] must be a non-empty list of strings"
            )
        quotes[q_key] = [line.strip() for line in lines]

    raw_behavior = data.get("behavior", {})
    if not isinstance(raw_behavior, dict):
        raise PetValidationError(f"{pet_id}: 'behavior' must be an object")
    behavior = BehaviorConfig(
        walk_speed=float(raw_behavior.get("walk_speed", 2.2)),
        hop_height=int(raw_behavior.get("hop_height", 8)),
        idle_bob=int(raw_behavior.get("idle_bob", 3)),
        frame_interval_ms=int(raw_behavior.get("frame_interval_ms", 240)),
        idle_interval_ms=int(raw_behavior.get("idle_interval_ms", 2600)),
        move_chance=float(raw_behavior.get("move_chance", 0.55)),
        sleep_after_seconds=int(raw_behavior.get("sleep_after_seconds", 90)),
    )

    base_style = default_chat_style(category)
    raw_chat = data.get("chat_style", {})
    if not isinstance(raw_chat, dict):
        raise PetValidationError(f"{pet_id}: 'chat_style' must be an object")
    chat_style = ChatStyle(
        bg=str(raw_chat.get("bg", base_style.bg)),
        fg=str(raw_chat.get("fg", base_style.fg)),
        border=str(raw_chat.get("border", base_style.border)),
        accent=str(raw_chat.get("accent", base_style.accent)),
        badge=str(raw_chat.get("badge", base_style.badge)),
    )

    raw_palette = data.get("palette", {})
    if not isinstance(raw_palette, dict):
        raise PetValidationError(f"{pet_id}: 'palette' must be an object")
    palette: dict[str, str] = {}
    for k, v in raw_palette.items():
        if not isinstance(k, str) or not isinstance(v, str) or not HEX_COLOR_RE.match(v):
            raise PetValidationError(
                f"{pet_id}: palette['{k}'] must be a 6-digit hex color like #FFAA00"
            )
        palette[k] = v

    raw_i18n = data.get("i18n", {})
    if not isinstance(raw_i18n, dict):
        raise PetValidationError(f"{pet_id}: 'i18n' must be an object")
    i18n: dict[str, dict[str, Any]] = {}
    for lang_code, payload in raw_i18n.items():
        if not isinstance(lang_code, str) or not isinstance(payload, dict):
            raise PetValidationError(f"{pet_id}: i18n['{lang_code}'] must be an object")
        i18n[lang_code] = payload

    return PetDefinition(
        id=pet_id,
        name=name,
        category=category,
        species=species,
        origin=origin,
        created_date=created_date,
        description=description,
        canvas_size=(raw_size[0], raw_size[1]),
        frames=frames,
        quotes=quotes,
        behavior=behavior,
        chat_style=chat_style,
        palette=palette,
        sprites=sprites,
        i18n=i18n,
    )


def load_pet_file(pet_json_path: Path) -> PetDefinition:
    """Load and validate a single pet.json file."""
    try:
        raw = json.loads(pet_json_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PetValidationError(f"{pet_json_path}: invalid JSON ({exc})") from exc

    pet = validate_pet_dict(
        raw, expected_id=pet_json_path.parent.name, pet_dir=pet_json_path.parent
    )
    return PetDefinition(
        id=pet.id,
        name=pet.name,
        category=pet.category,
        species=pet.species,
        origin=pet.origin,
        created_date=pet.created_date,
        description=pet.description,
        canvas_size=pet.canvas_size,
        frames=pet.frames,
        quotes=pet.quotes,
        behavior=pet.behavior,
        chat_style=pet.chat_style,
        palette=pet.palette,
        sprites=pet.sprites,
        i18n=pet.i18n,
        source_path=pet_json_path,
    )


def discover_pets(pets_dir: Path) -> tuple[list[PetDefinition], list[tuple[Path, str]]]:
    """Scan pets/<pet-id>/pet.json and return valid pets plus any load errors."""
    pets: list[PetDefinition] = []
    errors: list[tuple[Path, str]] = []
    if not pets_dir.exists():
        return pets, errors

    for entry in sorted(pets_dir.iterdir()):
        if not entry.is_dir():
            continue
        pet_file = entry / "pet.json"
        if not pet_file.exists():
            continue
        try:
            pets.append(load_pet_file(pet_file))
        except PetValidationError as exc:
            errors.append((pet_file, str(exc)))

    return pets, errors
