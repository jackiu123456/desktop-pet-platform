# Desktop Pet Platform

A lightweight Windows desktop pet overlay (`tkinter` + `Pillow`) featuring three pixel-art companions who stroll along your taskbar, interact with each other, chat in character-themed cloud-pill bubbles, and remember the last pet you picked.

---

## 1. How to Download / 下載與使用方式

[![Download DesktopPet.exe](https://img.shields.io/badge/Download-DesktopPet.exe%20(Windows)-2ea44f?style=for-the-badge&logo=windows)](https://github.com/jackiu123456/desktop-pet-platform/releases/latest/download/DesktopPet.exe)

👉 **[One-Click Download DesktopPet.exe — 下載後雙擊即可使用 (include three pets)](https://github.com/jackiu123456/desktop-pet-platform/releases/latest/download/DesktopPet.exe)**

### Quick Start (Windows)
1. Click the **Download** link above to save `DesktopPet.exe` (no Python installation required).
2. Double-click `DesktopPet.exe` to launch your pet right on top of the Windows taskbar *(if SmartScreen warns, click **More info → Run anyway**)*.
3. On first launch, a **Desktop Pet** shortcut icon is automatically created on your Windows Desktop *(you can also recreate it anytime via right-click → **Pets → Desktop Icon**)*.
4. **Right-click** the pet to open the 3×2 bubble menu: **Pet (`♥`)** · **Treat (`★`)** · **Nap / Wake (`☾`/`☀`)** · **Pets (`🐾`)** · **繁中/EN (`🌐`)** · **Quit (`✕`)**.
   - Click **Pets → Summon All (3)** to bring all three pets out together!

<details>
<summary><b>Developers / Run from Source Code (原始碼執行)</b></summary>

Download **[Source ZIP](https://github.com/jackiu123456/desktop-pet-platform/archive/refs/heads/main.zip)** or clone this repo (requires Python 3.10+):

```powershell
pip install -r requirements.txt

# Launch the last selected pet (or double-click start_pet.bat)
python main.py

# Create a Desktop shortcut icon with Kuro's pixel icon (or double-click create_desktop_shortcut.bat)
python main.py --shortcut

# Optional flags
python main.py --pet kuro-neko-spirit --lang zh-TW
python main.py --all-pets
python main.py --scale 1.25
python main.py --validate
python -m unittest discover -s tests
```

</details>

---

## 2. Meet the Pets / 三隻桌面寵物介紹

<table>
  <tr>
    <th align="center" width="33%">☽ 小黑 Kuro</th>
    <th align="center" width="33%">🐾 麻糬 Mochi</th>
    <th align="center" width="33%">♨ 柚子 Yuzu</th>
  </tr>
  <tr>
    <td align="center">
      <img src="pets/kuro-neko-spirit/sprites/idle_0.png" width="140" alt="Kuro the Shadow Familiar Cat" />
    </td>
    <td align="center">
      <img src="pets/mochi-shiba/sprites/idle_0.png" width="140" alt="Mochi the Shiba Inu" />
    </td>
    <td align="center">
      <img src="pets/yuzu-capybara/sprites/idle_0.png" width="140" alt="Yuzu the Hot-Spring Capybara" />
    </td>
  </tr>
  <tr>
    <td>
      <b>Category:</b> Anime (動漫角色)<br/>
      <b>Species:</b> Shadow Familiar Cat (暗影使魔貓)<br/>
      A cool tsundere obsidian familiar with golden eyes, a crescent crest, and floating teal wisps. Pretends not to wait for headpats.<br/>
      <b>Signature Move:</b> 8-frame parabolic backflip<br/>
      <b>Favorite Treat:</b> Taiyaki (鯛魚燒)
    </td>
    <td>
      <b>Category:</b> Normal (日常萌寵)<br/>
      <b>Species:</b> Shiba Inu (赤柴犬)<br/>
      An energetic cinnamon Shiba in a cozy red scarf who loves wagging, snacks, and cheering you on during breaks.<br/>
      <b>Signature Move:</b> 8-frame belly-up rollover<br/>
      <b>Favorite Treat:</b> Bone Biscuit (骨頭餅乾)
    </td>
    <td>
      <b>Category:</b> Normal (日常萌寵)<br/>
      <b>Species:</b> Hot-Spring Capybara (溫泉水豚)<br/>
      An ultra-chill zen capybara balancing a fresh yuzu on its head. Brings calm hot-spring vibes right onto your taskbar.<br/>
      <b>Signature Move:</b> 8-frame yuzu toss &amp; nose boop<br/>
      <b>Favorite Treat:</b> Fresh Yuzu (新鮮柚子)
    </td>
  </tr>
</table>

---

## 3. Actions of the Three Pets / 三隻寵物所有動作展示

Each pet ships with **46 native 56×56 pixel-art sprites** across **9 actions** (plus **6 shared 16×16 pixel FX icons**), using crisp nearest-neighbor rendering and smooth ~120 FPS motion updates.

| Action | Frames | Description |
| :--- | :---: | :--- |
| **`idle`** | 10 | Calm rest (`idle_0..1`) + each pet's rare 8-frame signature move (`idle_2..9`: triggers after `16s`, then `65s` cooldown) |
| **`walk`** | 16 | Smooth 16-frame gait along the Windows taskbar (`115ms/frame`) with gentle stopping deceleration |
| **`sleep`** | 4 | Cozy breathing loop with `Zzz` until clicked, dragged, or random 5 / 10 / 15-minute timer finishes |
| **`happy`** | 4 | Joyful bounce played when clicked directly |
| **`feed`** | 4 | 3-bite snack munch animation + full sparkle pose + floating treat pixel FX |
| **`pet`** | 2 | Blissful headpat reaction with floating pixel hearts |
| **`drag`** | 2 | Swaying dangle animation when picked up and dragged with the mouse |
| **`fall`** | 2 | Gravity float/fall animation when dropped above the taskbar |
| **`land`** | 2 | Squishy touchdown recovery onto the taskbar |

### ☽ 小黑 Kuro — 46 Sprites (8-Frame Backflip)

![Kuro Actions Sprite Sheet](docs/images/kuro-actions.png)

### 🐾 麻糬 Mochi — 46 Sprites (8-Frame Belly-Up Roll Over)

![Mochi Actions Sprite Sheet](docs/images/mochi-actions.png)

### ♨ 柚子 Yuzu — 46 Sprites (8-Frame Yuzu Toss & Nose Boop)

![Yuzu Actions Sprite Sheet](docs/images/yuzu-actions.png)

### Shared Pixel FX Icons / 共用像素特效圖示

![Shared Pixel FX Icons](docs/images/shared-fx.png)
