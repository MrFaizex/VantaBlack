# Vantablack

Minimalist desktop browser built with Python, PyQt6 and QtWebEngine. Pure black-and-white
interface with slightly rounded corners, animated tabs and panels, and the incognita emblem as logo.

## Run from source (Windows)

1. Install 64-bit Python 3.15 (3.10 or newer also works).
2. Open a terminal in this folder and run:

   ```bat
   py -3.15 -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   python main.py
   ```

macOS / Linux: `python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt && python main.py`

## Build the Windows executable

Double-click `build_windows.bat` (must be run on Windows). It looks for Python 3.15 first and falls back to any
installed Python 3.10+.

- `build_windows.bat` creates `dist\Vantablack\Vantablack.exe`. Keep the whole `dist\Vantablack`
  folder together; QtWebEngine needs its supporting files.
- `build_windows.bat onefile` creates a single `dist\Vantablack.exe` (slower to start).
- If a `tor\` folder (see below) sits next to the script, it is copied into the build automatically.

## Build on GitHub

Put the contents of this folder at the root of a GitHub repository (including `.github`).
`.github/workflows/build.yml` runs the tests and builds `Vantablack-setup.exe` and a portable zip on every push to
`main` / `master`; download them from the run's **Artifacts**. To publish a release, set `APP_VERSION` in `config.py`
and `AppVersion` in `installer.iss`, commit, then push a matching tag:

```bash
git tag v1.14.0
git push origin v1.14.0
```

## Updates

**Settings > About > Check for updates** asks GitHub for the latest release of the repository the build came from, and
offers to open its page. Nothing is downloaded or installed automatically. The check on start is off by default, runs at
most once a day and never while a network route is on. It needs a public repository, and is inactive when running from
source unless `UPDATE_REPO` in `build_info.py` is set.

## Tests

`pip install -r requirements-dev.txt`, then `python -m pytest`. The window tests run offscreen with a temporary data folder.

## Source layout

| File | Contents |
| --- | --- |
| `main.py` | Entry point: creates the application and the window |
| `boot.py` | Paths, network route, Chromium flags (imported first) |
| `config.py`, `language.py`, `i18n.py` | Settings, site language, interface language |
| `storage.py`, `vault_panel.py`, `vault_lock.py` | Encrypted storage and the password manager |
| `web.py`, `scripts.py`, `network.py`, `extensions.py` | Web profile, injected scripts, Tor / proxy, extensions |
| `window.py`, `widgets.py`, `theme.py`, `settings_dialog.py` | Interface |
| `design.py` | Split view, vertical tabs, black search pages |
| `updates.py`, `build_info.py` | Update check |

## Dutch IP address

A browser cannot change its own IP: your traffic has to leave through a server in the Netherlands.
Vantablack can do this in two ways. Open **Settings > Network** (gear icon) or click the route badge
in the toolbar.

### Option 1 - Tor with Dutch exit nodes (free)

1. Download the **Tor Expert Bundle** for Windows from <https://www.torproject.org/download/tor/>
   and unzip it. You get two folders, `tor` and `data`.
2. Put both folders next to `main.py` (or next to `Vantablack.exe` after building).
   Alternatively, if Tor Browser is installed, Vantablack finds its `tor.exe` automatically, or you
   can pick any `tor.exe` with the Browse button.
3. Settings > Network > *Dutch IP via Tor* > Save, then click **Restart now**.

On every start Vantablack launches its own private Tor client with `ExitNodes {nl}` and
`StrictNodes 1`, waits until it is connected, then verifies the exit country. The toolbar badge shows
`NL · TOR` (white) when a Dutch exit is confirmed, `NL · TOR 55%` while connecting, and `NL ✕` on error.
Tor is slower than a VPN, and some sites (banks, streaming, some login pages) challenge or block Tor exits.

### Option 2 - your own Dutch proxy or VPN proxy

Settings > Network > *A Dutch proxy / VPN proxy that you provide*, then enter type, host and port
(from a VPN or proxy provider that has servers in the Netherlands) and restart.

- Chromium cannot log in to SOCKS5 proxies. Use the provider's HTTP proxy for username/password
  logins (the password is stored encrypted in `network.enc`), or run the provider's VPN app on the PC
  and keep Vantablack on *Direct*.
- Free public proxy lists are deliberately not included: those servers can read and tamper with your traffic.

### Safety design

- **Fails closed.** The route is set when Chromium starts. If Tor or the proxy is down, or the settings are
  invalid, pages simply fail to load; they never fall back to your real IP.
- **WebRTC** is disabled while routed (flag at startup plus a script), so it cannot reveal your real IP.
- DNS is resolved by the proxy / Tor, not by your PC.
- The optional "check my IP" step asks ipinfo.io (fallback: api.country.is) which IP it sees, through the
  route, and warns if the country is not NL. Turn it off with *Verify the exit country*.
- While routed, the online Chrome-version lookup is skipped so nothing is sent outside the route.
- **Look Dutch** options: Dutch `Accept-Language` / `navigator.languages`, and an experimental Amsterdam
  time-zone report (`Intl` and `getTimezoneOffset` only; leave it off if a site shows wrong dates).

## Design

Layered dark interface (near-black shell, lifted surfaces, hairline borders, selectable accent colour) built from the supplied references. The app icon is a layered frosted-glass version of the Vantablack
emblem (`logo.png`, `logo.ico`, `logo_mark.png`). Animations: sliding tab highlight, tab open/close, settings pages
fade in, panel/prompt slides, animated start page. All can be switched off or slowed in **Settings > Appearance**.

## Extensions

**Settings > Extensions** installs Enhancer for YouTube, SponsorBlock, Consent-O-Matic and Decentraleyes. On the
first start the browser offers to set them up; nothing is downloaded until you press INSTALL. The package is fetched
from the Chrome Web Store through the active network route and unpacked into `extensions/` in the data folder.

Limits you should know about:

- QtWebEngine loads **Manifest V3 extensions only** and implements part of the extension API. An extension that is
  still Manifest V2 is refused with a clear message; one that loads may still lack features that need unsupported APIs.
  The status line under each extension shows what happened.
- Extensions require a *named* web profile, so the browser no longer runs off-the-record. To keep the privacy model,
  everything the profile writes (history, cookies, site storage, cache) is wiped at start-up and on exit; only the
  extensions' own settings are kept. While the browser is open, Chromium does keep its history file on disk.

## Dark mode and search engines

Dark mode is applied per page. Google (all country domains), Yandex and `ya.ru` always keep their own dark
theme: Chromium is told the system prefers dark, and Vantablack does **not** invert or restyle those pages a second
time (double darkening was what garbled search results). Other sites are darkened with Chromium's page inversion
plus a pure black background. Add more sites that have their own dark theme under **Settings > Privacy**.
Dark mode now applies instantly; no restart is needed. If Qt cannot report a dark scheme on your system,
Vantablack falls back to darkening every site, so a page never stays white.

## Title bar and animations

The window has its own title bar: tabs, drag area (double-click maximises) and minimise / maximise / close buttons.
Resize from any edge; on Windows 11 the window also gets rounded corners and a shadow. The Settings window uses the
same style. A start-up animation (click to skip), a soft cross-fade between tabs and sliding vault pages can be turned
off in **Settings > Appearance**.

## Page tools

Ctrl+F find on page, F12 developer tools, Ctrl+P save as PDF, Ctrl+M mute tab, Ctrl+Shift+Delete erase cookies and clipboard and close. Camera, microphone and location requests ask first.

## Bookmarks

Ctrl+D adds or removes the page, the star button or Ctrl+Shift+O opens the list. Import the HTML file exported by Chrome, Edge or Firefox. Stored encrypted in `bookmarks.enc` (not covered by the master password).

## Downloads and pinned tabs

Ctrl+J or the arrow button lists this session's downloads (pause, cancel, open folder). Alt+P pins or unpins the current tab; pinned tabs sit on the left, cannot be closed, and last until the browser closes.

## Connection safety

Bad certificates are blocked with an explanation page. Ctrl+Shift+U with the Tor route restarts Tor and erases cookies.

## Turbo mode

Ctrl+E opens it, Ctrl+Shift+B switches it on or off: video speed keys, copy unlock, cookie banner hiding, YouTube focus, night light, reader mode, screenshot. Errors are logged to `error.log` in the data folder. `installer.iss` builds a Windows installer with Inno Setup.

## Shields

Settings > Privacy: fingerprint protection (on by default; turn it off if a site's graphics misbehave) and a button that downloads EasyList and EasyPrivacy. Only their whole-domain rules are applied.

## Isolated tabs and no-trace mode

Ctrl+Shift+N opens a tab with its own in-memory cookies (red dot). While no extension is installed the whole browser runs off the record; after installing the first one, restart to activate it.

## Layout and colour

Alt+S split view, Alt+V vertical tabs. Settings > Appearance: accent colour, pure black on search pages.

In split view the right half has its own address bar; the main toolbar, shortcuts and password autofill act on the left
half. Splitting an isolated tab gives the right half its own isolated cookies. Error messages stay red with any accent.

## Password manager

Open with the key button or Ctrl+Shift+P. Logins for the current site are listed first. Each login has notes, a
strength meter, a reuse warning, a password generator (length and symbols), copy buttons (a copied password is cleared
from the clipboard after 20 seconds) and a leak check against Have I Been Pwned that sends only the first 5 characters
of the password's SHA-1 hash, and only when you press the button. **Import** reads CSV exports from Chrome, Edge,
Firefox or Bitwarden; **Export** writes a plain-text CSV (delete it after use). The vault is encrypted with a key tied
to this install; an optional **master password** (vault panel) adds a second scrypt-keyed layer. It locks after 5 idle minutes or with Ctrl+Shift+L and cannot be recovered.

## Interface language

The browser interface is available in **Russian and English**. By default it follows the language you pick in
**Settings > Language** (Russian for `ru`, English for everything else); you can also choose it explicitly with
*Interface language*. The language also sets the browser engine's own locale (context menus, error pages, PDF
viewer) and the standard Windows dialog buttons. A change applies after a restart, and the browser offers to restart.
Russian strings live in `i18n_ru.py`: add or edit a line there to fix a translation.

## Language

**Settings > Language** holds one choice that is passed to sites in every way they can read it: the
`Accept-Language` header, `navigator.language` / `navigator.languages`, and the language parameter of Google
(`hl`), Yandex (`lang`) and DuckDuckGo (`kl`) searches. With the Dutch route on and *Send Dutch language headers*
ticked, Dutch is used instead so the language never contradicts the exit country. Old settings with a custom
`Accept-Language` are migrated to *Custom*.

## Settings

Everything is under the gear icon: start page, zoom, corner roundness, text size, tab width, animation
speed, search engine (including a custom one), ad/tracker blocking with your own block and allow lists,
cookie behaviour, dark mode, language, JavaScript, WebRTC, browser identity, password prompts, download behaviour,
and the Dutch route. Changes apply instantly except the network route, which needs a restart.
Settings from earlier versions are migrated automatically. Defaults are conservative: cookies are not
remembered and there are no online lookups unless you enable them.

Settings are saved in `%APPDATA%\Vantablack\settings.json`. Disabling cookie persistence clears the
encrypted cookie store. Saved passwords stay in the encrypted vault until you delete them.

## Privacy: realistic limitations

Vantablack is privacy-oriented, not anonymous or untraceable. It keeps no browsing-history database or disk
cache in its off-the-record Chromium profile, and blocks a list of known tracker domains, but it cannot block
every tracker or stop first-party analytics. Websites can still recognise you through logins, browser and
device characteristics, and (without a route) your IP address. Your network operator, DNS resolver and
internet provider can see connection metadata; with a route they see that you use Tor or a proxy. Tor is not
a guarantee of anonymity, and a proxy/VPN provider can see your traffic.

The Chrome-like identity is not a privacy guarantee and can itself add to fingerprint uniqueness. Embedded
Chromium can be identified and may lag behind standalone Chrome security updates; keep the app and its
dependencies updated.

## Data location

Settings, encrypted cookies (only if enabled), the encrypted password vault and the proxy password are in
`%APPDATA%\Vantablack`. Keys live in the Windows credential store when available; otherwise key files with
user-only permissions are used. This protects data at rest against casual access, not against malware or
someone who controls your Windows account.

## Shortcuts

| Shortcut | Action |
| --- | --- |
| Ctrl+T / Ctrl+W | New tab / close tab |
| Ctrl+Tab / Ctrl+Shift+Tab | Next / previous tab |
| Ctrl+L or F6 | Focus address bar |
| F5 / Ctrl+R | Reload |
| Alt+Left / Alt+Right | Back / forward |
| Ctrl+Shift+P | Password vault |
| Ctrl+, | Settings |
| Ctrl+= / Ctrl+- / Ctrl+0 | Zoom in / out / reset |
| Esc | Close prompt, panel, or leave fullscreen |

## Быстрый старт: нидерландский IP

1. Скачайте **Tor Expert Bundle** для Windows с torproject.org и распакуйте: получатся папки `tor` и `data`.
2. Положите обе папки рядом с `main.py` (или рядом с `Vantablack.exe`).
3. В браузере: шестерёнка → **NETWORK** → «Dutch IP via Tor» → Save → **Restart now**.
4. Значок `NL · TOR` в панели загорится белым, когда нидерландский выход подтверждён.

Если у вас есть свой нидерландский прокси или VPN с HTTP-прокси, выберите вариант «A Dutch proxy» и введите хост и порт.
Если маршрут не работает, страницы просто не загружаются, но никогда не открываются с вашего настоящего IP.
