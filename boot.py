"""Start-up configuration: paths, network route and Chromium flags. Import before anything from Qt."""
from __future__ import annotations

import json
import os
import re
import socket
import sys
from pathlib import Path
from i18n import I18N, ui_language


APP_NAME = "Vantablack"
BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
DATA_DIR = Path(
    os.environ.get("VANTABLACK_DATA")
    or (Path(os.environ.get("APPDATA") or (Path.home() / ".local" / "share")) / APP_NAME)
)

# --------------------------------------------------------------------------- #
# Chromium flags - must be set before Qt WebEngine is initialised.
# --------------------------------------------------------------------------- #
PERF_FLAGS = [
    "--enable-gpu-rasterization",
    "--enable-zero-copy",
    "--enable-smooth-scrolling",
]
CHROMIUM_FLAGS = [
    "--disable-features=OptimizationHints,Translate,MediaRouter,"
    "InterestFeedContentSuggestions,AutofillServerCommunication",
    "--disable-background-networking",
    "--disable-sync",
    "--disable-component-update",
    "--disable-domain-reliability",
    "--disable-client-side-phishing-detection",
    "--no-pings",
    "--no-default-browser-check",
    "--metrics-recording-only",
] + PERF_FLAGS
# Dark mode is split in two on purpose:
#   * these flags make Chromium report prefers-color-scheme: dark, so sites that ship their
#     own dark theme (Google, Yandex, DuckDuckGo, Bing ...) render it natively;
#   * algorithmic inversion (ForceDarkMode) is applied per page, and skipped for those sites.
# Forcing inversion on top of a native dark theme is what made search engines glitch.
DARK_FLAGS = ["--force-dark-mode", "--blink-settings=preferredColorScheme=1"]


def _early_force_dark() -> bool:
    try:
        data = json.loads((DATA_DIR / "settings.json").read_text(encoding="utf-8"))
        return bool(data.get("force_dark", data.get("dark_mode", True)))
    except Exception:
        return True


if _early_force_dark():
    CHROMIUM_FLAGS += DARK_FLAGS

def _early_settings() -> dict:
    try:
        data = json.loads((DATA_DIR / "settings.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def compute_route(data: dict) -> dict:
    """Decide the network route for this session. Fails CLOSED: if the route is
    selected but misconfigured, traffic is pointed at a dead proxy, never direct."""
    mode = data.get("route_mode", "off")
    route = {"mode": "off", "proxy_url": "", "tor_port": 0, "error": ""}
    if mode == "tor_nl":
        port = _free_port()
        route.update(mode="tor_nl", proxy_url=f"socks5://127.0.0.1:{port}", tor_port=port)
    elif mode == "proxy":
        ptype = data.get("proxy_type") if data.get("proxy_type") in ("socks5", "http") else "socks5"
        host = str(data.get("proxy_host") or "").strip()
        port = str(data.get("proxy_port") or "").strip()
        if host and re.fullmatch(r"[A-Za-z0-9._-]+", host) and port.isdigit() and 0 < int(port) < 65536:
            route.update(mode="proxy", proxy_url=f"{ptype}://{host}:{port}")
        else:
            route.update(
                mode="proxy", proxy_url="socks5://127.0.0.1:9",
                error="The proxy host or port is not set correctly",
            )
    return route


ROUTE = compute_route(_early_settings())
if ROUTE["proxy_url"]:
    CHROMIUM_FLAGS += [
        f"--proxy-server={ROUTE['proxy_url']}",
        "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
    ]

_early = _early_settings()
I18N["lang"] = ui_language(_early)
CHROMIUM_FLAGS.append("--lang=ru" if I18N["lang"] == "ru" else "--lang=en-US")

_existing = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "").strip()
os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (_existing + " " + " ".join(CHROMIUM_FLAGS)).strip()
