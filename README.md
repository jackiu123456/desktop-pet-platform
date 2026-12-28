# Python Desktop Pet Platform

[![Download DesktopPet.exe](https://img.shields.io/badge/Download-DesktopPet.exe%20(Windows)-2ea44f?style=for-the-badge&logo=windows)](https://github.com/jackiu123456/desktop-pet-platform/releases/latest/download/DesktopPet.exe)

👉 **[One-Click Download DesktopPet.exe — 下載後雙擊即可使用(include three pets)](https://github.com/jackiu123456/desktop-pet-platform/releases/latest/download/DesktopPet.exe)**

> **How to use (Windows)**: Click the link above to download `DesktopPet.exe`, then double-click it to launch Kuro on your taskbar right away (if Windows SmartScreen asks, click *More info → Run anyway*).  
> Developers / Source code: **[Download Source ZIP](https://github.com/jackiu123456/desktop-pet-platform/archive/refs/heads/main.zip)** (`pip install -r requirements.txt` → `start_pet.bat` or `python main.py`).

A lightweight Python (`tkinter` + `Pillow`) desktop pet platform where each pet is defined declaratively in `pets/<pet-id>/pet.json` with pixel-art PNG sprites or vector fallback.

## Features

- **Frameless transparent overlay** (`always-on-top`), grounded cleanly on top of the Windows taskbar
- **Autonomous & physical behavior**: smooth taskbar walking (`walk_0..7`), calm idle poses (`idle_0..5`), drag-up floating (`fall_0..1`) & squishy landing (`land_0..1`), sleep-until-click, and character-themed speech bubbles
- **3×2 circular bubble right-click menu**: Pet (`♥`), Treat (`★`), Nap / Wake (`☾`/`☀`), Switch Pet (`🐾`), Bilingual toggle (`🌐` 繁體中文 / English), and Quit (`✕`)
- **Included pets**: `kuro-neko-spirit` (Anime), `mochi-shiba` (Normal), and `yuzu-capybara` (Normal)
- **Extensible registry**: drop any validated `pets/<pet-id>/pet.json` + `sprites/` folder into `pets/` and switch to it from the right-click menu

## Setup & Usage

Requires Python 3.10+ with standard-library `tkinter` (bundled with standard Windows Python installers).

```powershell
pip install -r requirements.txt

# Launch the default pet (or specify --pet / --lang)
python main.py --pet kuro-neko-spirit --lang zh-TW

# Launch at 1.25x scale
python main.py --pet mochi-shiba --scale 1.25

# List discovered pets
python main.py --list

# Validate all pet definitions
python main.py --validate

# Run unit tests
python -m unittest discover -s tests
```

## Pet Schema (`pets/<pet-id>/pet.json`)

Each pet directory under `pets/` must match its `"id"` field (lowercase `kebab-case`) and include:
- Metadata: `id`, `name`, `category` (`"normal"` or `"anime"`), `species`, `origin`, `created_date`, `description`
- `canvas_size`: `[width, height]` between `64` and `320`
- `palette`: hex color dictionary (`#RRGGBB`)
- `behavior`: `walk_speed`, `hop_height`, `idle_bob`, `frame_interval_ms`, `move_chance`, `sleep_after_seconds`
- `quotes`: non-empty lists for `idle`, `click`, `feed`, `pet`, `sleep`
- **Artwork** (either or both):
  - **PNG Sprites** (recommended for high-detail art, requires `pillow`): place transparent PNG files in `pets/<pet-id>/sprites/` named `idle_0.png`, `walk_0.png`, `happy_0.png`, `sleep_0.png` (plus optional `fall_0.png`, `land_0.png`, `pet_0.png`, and `feed_0.png`, auto-discovered), or specify `"sprites": {"idle": ["sprites/idle_0.png"], ...}` in `pet.json`.
  - **Vector Frames** (`frames`): non-empty frame lists for `idle`, `walk`, `happy`, `sleep`, each containing vector shapes (`oval`, `rect`, `polygon`, `arc`, `line`, `text`). Used automatically when no PNG sprite is present for a state.
