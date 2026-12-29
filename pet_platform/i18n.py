"""Bilingual localization (English & Traditional Chinese) for Desktop Pet Platform."""

from __future__ import annotations

SUPPORTED_LANGUAGES = ("zh-TW", "en")

TRANSLATIONS: dict[str, dict[str, str]] = {
    "en": {
        "app_title": "Desktop Pet - {name}",
        "cat_normal": "Normal",
        "cat_anime": "Anime",
        "greet": "{name} ({category}) is here!",
        "bubble_pet": "Pet",
        "bubble_feed": "Treat",
        "bubble_nap": "Nap",
        "bubble_wake": "Wake",
        "bubble_pets": "Pets",
        "bubble_gallery": "Gallery",
        "bubble_sleep_cfg": "Timer",
        "bubble_lang": "繁中/EN",
        "bubble_quit": "Quit",
        "bubble_summon_all": "Summon All ({count})",
        "bubble_dismiss_others": "Only Keep Me",
        "summoned_all_msg": "Everyone is here to play! 🐾",
        "dismissed_others_msg": "Just the two of us now~",
        "reload_pets": "Reload Pets",
        "bubble_shortcut": "Desktop Icon",
        "shortcut_created_msg": "Desktop shortcut ready! 🖥",
        "shortcut_failed_msg": "Couldn't create shortcut.",
        "loaded_pets": "Loaded {count} pets!",
        "lang_switched": "Switched to English!",
        "gallery_title": "Desktop Pet Gallery",
        "gallery_header": "Installed Pets ({count}) — Happiness {happiness}% | Fullness {fullness}%",
        "gallery_origin": "Origin",
        "gallery_added": "Added",
        "gallery_summon": "Summon",
        "gallery_lang_btn": "Switch to 繁體中文",
        "sleep_cfg_title": "Sleep Timer Settings",
        "sleep_duration_label": "When put to sleep, sleep for:",
        "sleep_until_click": "Until I click the pet (never auto-wake)",
        "sleep_timed_minutes": "Timed (minutes):",
        "auto_sleep_label": "Auto-sleep when idle:",
        "auto_sleep_off": "Off (manual sleep only)",
        "auto_sleep_minutes": "After idle (minutes):",
        "sleep_save": "Save",
        "sleep_save_and_nap": "Save & Sleep Now",
        "sleep_saved_msg": "Sleep settings saved!",
        "sleep_invalid_msg": "Please enter a positive number of minutes.",
        "warnings_title": "Pet Load Warnings",
    },
    "zh-TW": {
        "app_title": "桌面寵物 - {name}",
        "cat_normal": "日常萌寵",
        "cat_anime": "動漫角色",
        "greet": "{name}（{category}）登場！",
        "bubble_pet": "摸頭",
        "bubble_feed": "餵食",
        "bubble_nap": "睡覺",
        "bubble_wake": "叫醒",
        "bubble_pets": "寵物",
        "bubble_gallery": "圖鑑",
        "bubble_sleep_cfg": "睡眠設定",
        "bubble_lang": "EN/繁中",
        "bubble_quit": "離開",
        "bubble_summon_all": "召喚全部 ({count})",
        "bubble_dismiss_others": "只留這隻",
        "summoned_all_msg": "大家一起出來玩囉！🐾",
        "dismissed_others_msg": "其他夥伴先回去休息囉～",
        "reload_pets": "重新載入寵物",
        "bubble_shortcut": "建立桌面圖示",
        "shortcut_created_msg": "桌面捷徑已建立好囉！🖥",
        "shortcut_failed_msg": "建立桌面圖示失敗…",
        "loaded_pets": "已載入 {count} 隻寵物！",
        "lang_switched": "已切換為繁體中文！",
        "gallery_title": "桌面寵物圖鑑",
        "gallery_header": "已收錄寵物（{count} 隻）— 開心度 {happiness}% | 飽足度 {fullness}%",
        "gallery_origin": "來源",
        "gallery_added": "新增日期",
        "gallery_summon": "召喚",
        "gallery_lang_btn": "Switch to English",
        "sleep_cfg_title": "睡眠時間設定",
        "sleep_duration_label": "讓牠睡覺時，要睡多久：",
        "sleep_until_click": "一直睡到我點擊牠為止（不會自己醒）",
        "sleep_timed_minutes": "定時睡眠（分鐘）：",
        "auto_sleep_label": "未互動多久後自動睡覺：",
        "auto_sleep_off": "關閉（只用手動讓牠睡）",
        "auto_sleep_minutes": "閒置分鐘數：",
        "sleep_save": "儲存設定",
        "sleep_save_and_nap": "儲存並馬上睡覺",
        "sleep_saved_msg": "睡眠設定已儲存！",
        "sleep_invalid_msg": "請輸入大於 0 的數字（分鐘）。",
        "warnings_title": "寵物載入警告",
    },
}


PAIR_GREETINGS: dict[tuple[str, str], dict[str, list[tuple[str, str]]]] = {
    ("kuro-neko-spirit", "mochi-shiba"): {
        "zh-TW": [
            ("別靠太近啦 ☽", "汪！小黑好帥！🐾"),
            ("靈火不是玩具 ✦", "一起巡邏嗎？🐾"),
        ],
        "en": [
            ("Back off, puppy ☽", "Woof! Cool bell! 🐾"),
            ("Not a toy... ✦", "Stroll together? 🐾"),
        ],
    },
    ("kuro-neko-spirit", "yuzu-capybara"): {
        "zh-TW": [
            ("橘子蠻香的 ☽", "借你聞聞～🍊"),
            ("這也能發呆？", "嗯，很舒服～🍊"),
        ],
        "en": [
            ("Nice citrus... ☽", "*chill vibes* 🍊"),
            ("Still daydreaming?", "Always cozy~ 🍊"),
        ],
    },
    ("mochi-shiba", "yuzu-capybara"): {
        "zh-TW": [
            ("橘子好香！🐾", "別碰掉囉～🍊"),
            ("汪！好朋友！", "慢慢散步吧～🍊"),
        ],
        "en": [
            ("Smells fresh! 🐾", "Careful, Mochi~ 🍊"),
            ("Best buddies! 🐾", "Slow strolls~ 🍊"),
        ],
    },
}


def get_pair_greeting(lang: str, pet_a_id: str, pet_b_id: str) -> tuple[str, str]:
    """Return a localized (line_for_a, line_for_b) greeting for two pets meeting."""
    import random

    norm = normalize_language(lang)
    key = (pet_a_id, pet_b_id)
    rev_key = (pet_b_id, pet_a_id)
    if key in PAIR_GREETINGS:
        lines = PAIR_GREETINGS[key].get(norm) or PAIR_GREETINGS[key]["en"]
        return random.choice(lines)
    if rev_key in PAIR_GREETINGS:
        lines = PAIR_GREETINGS[rev_key].get(norm) or PAIR_GREETINGS[rev_key]["en"]
        b_line, a_line = random.choice(lines)
        return (a_line, b_line)
    if norm == "zh-TW":
        return ("嗨！在這邊散步嗎？✦", "對呀，一起逛逛桌面吧！🐾")
    return ("Hey there, taskbar friend! ✦", "Hi! Let's stroll together! 🐾")


def normalize_language(lang: str | None) -> str:
    """Normalize user language code to 'zh-TW' or 'en'."""
    if not lang:
        return "zh-TW"
    low = lang.strip().lower()
    if low in ("en", "en-us", "en-gb", "english"):
        return "en"
    if low in ("zh", "zh-tw", "zh_tw", "zh-hant", "tc"):
        return "zh-TW"
    return "zh-TW"


def tr(lang: str, key: str, **kwargs: object) -> str:
    """Look up a localized UI string and format placeholders."""
    norm = normalize_language(lang)
    table = TRANSLATIONS.get(norm, TRANSLATIONS["en"])
    template = table.get(key) or TRANSLATIONS["en"].get(key, key)
    return template.format(**kwargs) if kwargs else template
