"""Site language presets and the list of sites that have their own dark theme."""
from __future__ import annotations

import json
import re


# --------------------------------------------------------------------------- #
# Language presets: one choice is passed to sites in every channel they can read
#   (Accept-Language header, navigator.language(s), search-engine language parameters).
# key: (label, primary tag, accept-language, navigator.languages, google hl, yandex lang, ddg kl)
# --------------------------------------------------------------------------- #
LANGUAGES = {
    "ru": ("Русский", "ru-RU", "ru-RU,ru;q=0.9,en;q=0.8", ["ru-RU", "ru", "en"], "ru", "ru", "ru-ru"),
    "en-US": ("English (US)", "en-US", "en-US,en;q=0.9", ["en-US", "en"], "en", "en", "us-en"),
    "en-GB": ("English (UK)", "en-GB", "en-GB,en;q=0.9", ["en-GB", "en"], "en", "en", "uk-en"),
    "nl": ("Nederlands", "nl-NL", "nl-NL,nl;q=0.9,en;q=0.8", ["nl-NL", "nl", "en"], "nl", "en", "nl-nl"),
    "de": ("Deutsch", "de-DE", "de-DE,de;q=0.9,en;q=0.8", ["de-DE", "de", "en"], "de", "en", "de-de"),
    "fr": ("Français", "fr-FR", "fr-FR,fr;q=0.9,en;q=0.8", ["fr-FR", "fr", "en"], "fr", "en", "fr-fr"),
    "es": ("Español", "es-ES", "es-ES,es;q=0.9,en;q=0.8", ["es-ES", "es", "en"], "es", "en", "es-es"),
    "uk": ("Українська", "uk-UA", "uk-UA,uk;q=0.9,ru;q=0.8,en;q=0.7", ["uk-UA", "uk", "ru", "en"], "uk", "uk", "ua-uk"),
    "pl": ("Polski", "pl-PL", "pl-PL,pl;q=0.9,en;q=0.8", ["pl-PL", "pl", "en"], "pl", "en", "pl-pl"),
    "tr": ("Türkçe", "tr-TR", "tr-TR,tr;q=0.9,en;q=0.8", ["tr-TR", "tr", "en"], "tr", "en", "tr-tr"),
}
LANG_DEFAULT = "ru"


def language_profile(data: dict, route_mode: str = "off") -> dict:
    """What to tell websites about the language. A Dutch route (with the 'look Dutch'
    option on) wins over the preset, so the language never contradicts the exit country."""
    if route_mode != "off" and data.get("route_match_language", True):
        key = "nl"
    else:
        key = data.get("language", LANG_DEFAULT)
    if key == "custom":
        accept = str(data.get("accept_language") or "").strip() or LANGUAGES[LANG_DEFAULT][2]
        tags = []
        for part in accept.split(","):
            tag = part.split(";")[0].strip()
            if re.fullmatch(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*", tag) and tag not in tags:
                tags.append(tag)
        tags = tags or list(LANGUAGES[LANG_DEFAULT][3])
        base = tags[0].split("-")[0].lower()
        return {"key": "custom", "primary": tags[0], "accept": accept, "tags": tags,
                "hl": base, "yandex": base if base in ("ru", "uk", "en") else "en", "kl": "wt-wt"}
    if key not in LANGUAGES:
        key = LANG_DEFAULT
    _label, primary, accept, tags, hl, ylang, kl = LANGUAGES[key]
    return {"key": key, "primary": primary, "accept": accept, "tags": list(tags),
            "hl": hl, "yandex": ylang, "kl": kl}


def localize_search_url(url: str, engine: str, lang: dict, dark: bool = False) -> str:
    """Add the language parameter to the built-in engines (never to a custom engine)."""
    sep = "&" if "?" in url else "?"
    if engine == "Google":
        return f"{url}{sep}hl={lang['hl']}"
    if engine == "Yandex":
        return f"{url}{sep}lang={lang['yandex']}"
    if engine == "DuckDuckGo":
        return f"{url}{sep}kl={lang['kl']}" + ("&kae=d" if dark else "")
    return url


LANG_JS = """(function(){try{
var L=Object.freeze(__LANGS__);
Object.defineProperty(Navigator.prototype,"languages",{get:function(){return L;},configurable:true});
Object.defineProperty(Navigator.prototype,"language",{get:function(){return L[0];},configurable:true});
}catch(e){}})();"""


def lang_js(lang: dict) -> str:
    return LANG_JS.replace("__LANGS__", json.dumps(lang["tags"]))


# --------------------------------------------------------------------------- #
# Dark mode policy: which sites keep their own dark theme
# --------------------------------------------------------------------------- #
NATIVE_DARK_DEFAULT = """# Sites that already ship a good dark theme (no inversion applied). One per line.
bing.com
duckduckgo.com
search.brave.com
ecosia.org
startpage.com
youtube.com
github.com
wikipedia.org
reddit.com
""".strip()
NATIVE_DARK_PATTERNS = (
    r"(^|\.)google\.[a-z]{2,3}(\.[a-z]{2})?$",
    r"(^|\.)yandex\.[a-z]{2,3}(\.[a-z]{2})?$",
    r"(^|\.)ya\.ru$",
)


def suffix_in(host: str, hosts) -> bool:
    parts = host.split(".")
    return any(".".join(parts[i:]) in hosts for i in range(len(parts)))


def uses_native_dark(host: str, extra=frozenset()) -> bool:
    host = (host or "").lower().strip(".")
    if not host:
        return False
    if any(re.search(pat, host) for pat in NATIVE_DARK_PATTERNS):
        return True
    return bool(extra) and suffix_in(host, extra)
