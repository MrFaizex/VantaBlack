"""Constants, default settings and the settings file."""
from __future__ import annotations

import json
import re
from pathlib import Path
from language import LANG_DEFAULT, NATIVE_DARK_DEFAULT


ENGINES = {
    "Google": "https://www.google.com/search?q={}",
    "Yandex": "https://yandex.com/search/?text={}",
    "DuckDuckGo": "https://duckduckgo.com/?q={}",
}

FALLBACK_CHROME_VERSION = "143.0.0.0"
VERSION_URL = (
    "https://versionhistory.googleapis.com/v1/chrome/platforms/win/channels/"
    "stable/versions?pageSize=1&order_by=version%20desc"
)
CRED_MARK = "__VANTABLACK_CRED__"
APP_VERSION = "1.14.0"
TAB = {"max": 220}
ANIM = {"on": True, "scale": 100}
ASSETS: dict = {}

DEFAULTS = {
    # general
    "home_mode": "start_page", "home_url": "", "default_zoom": 100,
    # appearance
    "radius": 10, "ui_font_size": 13, "tab_max_width": 220, "animations": True, "anim_speed": 100,
    # search
    "engine": "DuckDuckGo", "custom_engine_name": "", "custom_engine_url": "",
    # privacy
    "adblock": True, "custom_block": "", "block_allowlist": "", "send_gpc": True,
    "persist_cookies": False, "clear_cookies_on_exit": False, "block_third_party_cookies": False,
    "force_dark": True, "javascript": True, "webrtc_public_only": True,
    "plugins": True, "pdf_viewer": True, "local_storage": True,
    # identity
    "ua_mode": "auto", "ua_fixed_version": "", "ua_custom": "", "spoof_hints": True,
    "accept_language": "en-US,en;q=0.9", "auto_update_ua": False,
    # language passed to sites / search engines
    "language": LANG_DEFAULT, "ui_language": "auto", "lang_spoof_js": True, "lang_search": True,
    # dark mode: sites that keep their own dark theme
    "native_dark_sites": NATIVE_DARK_DEFAULT,
    "ext_prompted": False, "accent": "#FF3B30", "vertical_tabs": False, "black_search": True, "antifp": True, "boost_on": False, "boost": ["video", "copy", "cookies"], "startup_anim": True,
    "chrome_version": FALLBACK_CHROME_VERSION, "version_checked": 0,
    # network route
    "route_mode": "off", "tor_path": "",
    "proxy_type": "socks5", "proxy_host": "", "proxy_port": "", "proxy_user": "",
    "route_match_language": True, "route_spoof_timezone": False,
    "route_block_webrtc": True, "route_verify_ip": True,
    # passwords / downloads
    "check_updates": False, "update_checked": 0,
    "offer_save_passwords": True, "offer_autofill": True,
    "ask_download_location": True, "download_dir": "",
}
KEEP_ON_RESET = ("chrome_version", "version_checked", "update_checked")
MIGRATE_KEYS = {
    "block_trackers": "adblock", "javascript_enabled": "javascript",
    "remember_cookies": "persist_cookies", "dark_mode": "force_dark",
}
IP_CHECK_URLS = ["https://ipinfo.io/json", "https://api.country.is/"]


def dur(ms: int) -> int:
    return 1 if not ANIM["on"] else max(1, int(ms * ANIM["scale"] / 100))


def engine_map(config) -> dict:
    engines = dict(ENGINES)
    url = (config.get("custom_engine_url") or "").strip()
    if "{}" in url and url.startswith(("http://", "https://")):
        engines[(config.get("custom_engine_name") or "").strip() or "Custom"] = url
    return engines


def parse_hosts(text: str) -> set:
    out = set()
    for line in (text or "").splitlines():
        line = line.strip().lower()
        if not line or line.startswith("#"):
            continue
        line = re.sub(r"^[a-z]+://", "", line).split("/")[0].split(":")[0]
        if line:
            out.add(line)
    return out


def normalize_version(text):
    m = re.fullmatch(r"\s*(\d{2,3})(?:\.(\d+))?(?:\.(\d+))?(?:\.(\d+))?\s*", text or "")
    if not m:
        return None
    return ".".join(g or "0" for g in m.groups())


def resolve_identity(config):
    """Return (full_chrome_version, user_agent_string) for the current settings."""
    mode = config.get("ua_mode")
    base = config.get("chrome_version") or FALLBACK_CHROME_VERSION
    ua = None
    if mode == "fixed":
        base = normalize_version(config.get("ua_fixed_version")) or base
    elif mode == "custom":
        custom = (config.get("ua_custom") or "").strip()
        if custom:
            ua = custom
            m = re.search(r"Chrome/(\d+)", custom)
            if m:
                base = f"{m.group(1)}.0.0.0"
    return base, (ua or ua_string(base))


def ua_string(full_version: str) -> str:
    major = full_version.split(".")[0]
    return (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        f"(KHTML, like Gecko) Chrome/{major}.0.0.0 Safari/537.36"
    )


# --------------------------------------------------------------------------- #
# Config, key management, encrypted storage
# --------------------------------------------------------------------------- #
class Config:
    def __init__(self, path: Path):
        self.path = path
        self.data = dict(DEFAULTS)
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                self.data.update(loaded)
                for old, new in MIGRATE_KEYS.items():
                    if old in loaded and new not in loaded:
                        self.data[new] = loaded[old]
                    self.data.pop(old, None)
                # Older versions only had a raw Accept-Language field.
                if "language" not in loaded and loaded.get("accept_language") not in (
                    None, "", DEFAULTS["accept_language"]
                ):
                    self.data["language"] = "custom"
        except (OSError, ValueError):
            pass

    def get(self, key):
        return self.data.get(key, DEFAULTS.get(key))

    def set(self, key, value):
        self.data[key] = value
        self.save()

    def update(self, mapping: dict):
        self.data.update(mapping)
        self.save()

    def reset(self):
        for key, value in DEFAULTS.items():
            if key not in KEEP_ON_RESET:
                self.data[key] = value
        self.save()

    def save(self):
        try:
            self.path.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
        except OSError:
            pass
