import time
import subprocess
import platform
import shutil

try:
    import psutil
    _PSUTIL = True
except ImportError:
    _PSUTIL = False

_SYSTEM = platform.system()

_APP_ALIASES: dict[str, dict[str, str]] = {

    # ── Browsers ──────────────────────────────────────────────────────────
    "chrome":             {"Windows": "chrome",                  "Darwin": "Google Chrome",        "Linux": "google-chrome"},
    "google chrome":      {"Windows": "chrome",                  "Darwin": "Google Chrome",        "Linux": "google-chrome"},
    "firefox":            {"Windows": "firefox",                 "Darwin": "Firefox",              "Linux": "firefox"},
    "edge":               {"Windows": "msedge",                  "Darwin": "Microsoft Edge",       "Linux": "microsoft-edge"},
    "brave":              {"Windows": "brave",                   "Darwin": "Brave Browser",        "Linux": "brave-browser"},
    "safari":             {"Windows": "msedge",                  "Darwin": "Safari",               "Linux": "firefox"},
    "opera":              {"Windows": "opera",                   "Darwin": "Opera",                "Linux": "opera"},
    "thorium":            {"Windows": "thorium",                 "Darwin": "Thorium",              "Linux": "thorium-browser"},
    "librewolf":          {"Windows": "librewolf",               "Darwin": "LibreWolf",            "Linux": "librewolf"},

    # ── Messaging ─────────────────────────────────────────────────────────
    "whatsapp":           {"Windows": "WhatsApp",                "Darwin": "WhatsApp",             "Linux": "whatsapp"},
    "telegram":           {"Windows": "Telegram",                "Darwin": "Telegram",             "Linux": "telegram"},
    "discord":            {"Windows": "Discord",                 "Darwin": "Discord",              "Linux": "discord"},
    "slack":              {"Windows": "Slack",                   "Darwin": "Slack",                "Linux": "slack"},
    "zoom":               {"Windows": "Zoom",                    "Darwin": "zoom.us",              "Linux": "zoom"},
    "teams":              {"Windows": "msteams",                 "Darwin": "Microsoft Teams",      "Linux": "teams"},
    "skype":              {"Windows": "skype",                   "Darwin": "Skype",                "Linux": "skype"},
    "signal":             {"Windows": "signal",                  "Darwin": "Signal",               "Linux": "signal"},

    # ── Media ─────────────────────────────────────────────────────────────
    "spotify":            {"Windows": "Spotify",                 "Darwin": "Spotify",              "Linux": "spotify"},
    "vlc":                {"Windows": "vlc",                     "Darwin": "VLC",                  "Linux": "vlc"},
    "netflix":            {"Windows": "Netflix",                 "Darwin": "Netflix",              "Linux": "firefox"},
    "mimusic":            {"Windows": "mimusic",                 "Darwin": "MIMUSIC",              "Linux": "mimusic-app"},
    "obs":                {"Windows": "obs64",                   "Darwin": "OBS",                  "Linux": "obs"},
    "obs studio":         {"Windows": "obs64",                   "Darwin": "OBS Studio",           "Linux": "obs"},

    # ── Code Editors / IDEs ───────────────────────────────────────────────
    "cursor":             {"Windows": "cursor",                  "Darwin": "Cursor",               "Linux": "/usr/share/cursor/cursor"},
    "cursor ide":         {"Windows": "cursor",                  "Darwin": "Cursor",               "Linux": "/usr/share/cursor/cursor"},
    "vscode":             {"Windows": "code",                    "Darwin": "Visual Studio Code",   "Linux": "code"},
    "visual studio code": {"Windows": "code",                    "Darwin": "Visual Studio Code",   "Linux": "code"},
    "code":               {"Windows": "code",                    "Darwin": "Visual Studio Code",   "Linux": "code"},
    "postman":            {"Windows": "Postman",                 "Darwin": "Postman",              "Linux": "postman"},
    "figma":              {"Windows": "Figma",                   "Darwin": "Figma",                "Linux": "figma"},
    "blender":            {"Windows": "blender",                 "Darwin": "Blender",              "Linux": "blender"},

    # ── Terminals ─────────────────────────────────────────────────────────
    "terminal":           {"Windows": "wt",                      "Darwin": "Terminal",             "Linux": "x-terminal-emulator"},
    "kitty":              {"Windows": "kitty",                   "Darwin": "kitty",                "Linux": "kitty"},
    "terminator":         {"Windows": "terminator",              "Darwin": "terminator",           "Linux": "terminator"},
    "cmd":                {"Windows": "cmd.exe",                 "Darwin": "Terminal",             "Linux": "bash"},
    "powershell":         {"Windows": "powershell.exe",          "Darwin": "Terminal",             "Linux": "bash"},

    # ── Office / Productivity ─────────────────────────────────────────────
    "word":               {"Windows": "winword",                 "Darwin": "Microsoft Word",       "Linux": "libreoffice --writer"},
    "excel":              {"Windows": "excel",                   "Darwin": "Microsoft Excel",      "Linux": "libreoffice --calc"},
    "powerpoint":         {"Windows": "powerpnt",                "Darwin": "Microsoft PowerPoint", "Linux": "libreoffice --impress"},
    "libreoffice":        {"Windows": "soffice",                 "Darwin": "LibreOffice",          "Linux": "libreoffice"},
    "notepad":            {"Windows": "notepad.exe",             "Darwin": "TextEdit",             "Linux": "xed"},
    "textedit":           {"Windows": "notepad.exe",             "Darwin": "TextEdit",             "Linux": "xed"},
    "notion":             {"Windows": "Notion",                  "Darwin": "Notion",               "Linux": "notion"},
    "obsidian":           {"Windows": "Obsidian",                "Darwin": "Obsidian",             "Linux": "obsidian"},
    "capcut":             {"Windows": "CapCut",                  "Darwin": "CapCut",               "Linux": "capcut"},

    # ── System / Files ────────────────────────────────────────────────────
    "explorer":           {"Windows": "explorer.exe",            "Darwin": "Finder",               "Linux": "nemo"},
    "file explorer":      {"Windows": "explorer.exe",            "Darwin": "Finder",               "Linux": "nemo"},
    "finder":             {"Windows": "explorer.exe",            "Darwin": "Finder",               "Linux": "nemo"},
    "files":              {"Windows": "explorer.exe",            "Darwin": "Finder",               "Linux": "nemo"},
    "nemo":               {"Windows": "explorer.exe",            "Darwin": "Finder",               "Linux": "nemo"},
    "task manager":       {"Windows": "taskmgr.exe",             "Darwin": "Activity Monitor",     "Linux": "gnome-system-monitor"},
    "monitor":            {"Windows": "taskmgr.exe",             "Darwin": "Activity Monitor",     "Linux": "gnome-system-monitor"},
    "settings":           {"Windows": "ms-settings:",            "Darwin": "System Preferences",   "Linux": "cinnamon-settings"},
    "calculator":         {"Windows": "calc.exe",                "Darwin": "Calculator",           "Linux": "gnome-calculator"},
    "paint":              {"Windows": "mspaint.exe",             "Darwin": "Preview",              "Linux": "drawing"},
    "screenshot":         {"Windows": "snippingtool.exe",        "Darwin": "Screenshot",           "Linux": "gnome-screenshot"},

    # ── Social / Entertainment ────────────────────────────────────────────
    "instagram":          {"Windows": "Instagram",               "Darwin": "Instagram",            "Linux": "firefox"},
    "tiktok":             {"Windows": "TikTok",                  "Darwin": "TikTok",               "Linux": "firefox"},

    # ── Games ─────────────────────────────────────────────────────────────
    "steam":              {"Windows": "steam",                   "Darwin": "Steam",                "Linux": "steam"},
    "epic":               {"Windows": "EpicGamesLauncher",       "Darwin": "Epic Games Launcher",  "Linux": "legendary"},
    "epic games":         {"Windows": "EpicGamesLauncher",       "Darwin": "Epic Games Launcher",  "Linux": "legendary"},
}


def _normalize(raw: str) -> str:
    key = raw.lower().strip()

    if key in _APP_ALIASES:
        return _APP_ALIASES[key].get(_SYSTEM, raw)

    for alias_key, os_map in _APP_ALIASES.items():
        if alias_key in key or key in alias_key:
            return os_map.get(_SYSTEM, raw)

    return raw  

def _launch_windows(app_name: str) -> bool:

    if shutil.which(app_name) or shutil.which(app_name.split(".")[0]):
        try:
            subprocess.Popen(
                app_name,
                shell=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            time.sleep(1.5)
            return True
        except Exception as e:
            print(f"[open_app] subprocess failed: {e}")

    if ":" in app_name:
        try:
            subprocess.Popen(f"start {app_name}", shell=True)
            time.sleep(1.0)
            return True
        except Exception:
            pass

    try:
        import pyautogui
        pyautogui.PAUSE = 0.1
        pyautogui.press("win")
        time.sleep(0.7)
        pyautogui.write(app_name, interval=0.05)
        time.sleep(0.9)
        pyautogui.press("enter")
        time.sleep(2.5)
        return True
    except Exception as e:
        print(f"[open_app] Start Menu search failed: {e}")

    return False


def _launch_macos(app_name: str) -> bool:

    try:
        result = subprocess.run(
            ["open", "-a", app_name],
            capture_output=True, timeout=8
        )
        if result.returncode == 0:
            time.sleep(1.0)
            return True
    except Exception:
        pass

    try:
        result = subprocess.run(
            ["open", "-a", f"{app_name}.app"],
            capture_output=True, timeout=8
        )
        if result.returncode == 0:
            time.sleep(1.0)
            return True
    except Exception:
        pass

    binary = shutil.which(app_name) or shutil.which(app_name.lower())
    if binary:
        try:
            subprocess.Popen(
                [binary],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
            time.sleep(1.0)
            return True
        except Exception:
            pass

    try:
        import pyautogui
        pyautogui.hotkey("command", "space")
        time.sleep(0.6)
        pyautogui.write(app_name, interval=0.05)
        time.sleep(0.8)
        pyautogui.press("enter")
        time.sleep(1.5)
        return True
    except Exception as e:
        print(f"[open_app] Spotlight failed: {e}")

    return False


def _run_exec_command(exec_cmd: str) -> bool:
    import re
    import subprocess
    # Clean up placeholders like %u, %U, %f, %F, %k, %v
    cleaned_cmd = re.sub(r'%[fFuUdDnNiIcckKvV]', '', exec_cmd).strip()
    try:
        subprocess.Popen(
            cleaned_cmd,
            shell=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True
        )
        return True
    except Exception as e:
        print(f"[open_app] Error executing cleaned command '{cleaned_cmd}': {e}")
        return False

def _parse_desktop_entry(file_path: str) -> dict:
    """
    Parses a .desktop file and returns the [Desktop Entry] fields as a dict.
    Only reads the [Desktop Entry] section, ignoring [Desktop Action ...] and others.
    """
    import os
    entry = {}
    in_desktop_entry = False
    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                line = line.strip()
                if line.startswith("["):
                    # Toggle section tracking
                    in_desktop_entry = (line == "[Desktop Entry]")
                    continue
                if not in_desktop_entry:
                    continue
                if "=" in line and not line.startswith("#"):
                    key, _, value = line.partition("=")
                    key = key.strip()
                    # Only store the base key (no locale suffix like Name[es])
                    if "[" not in key:
                        entry[key] = value.strip()
    except Exception:
        pass
    return entry


def _find_and_launch_desktop_file(app_name: str) -> bool:
    import os
    
    search_paths = [
        os.path.expanduser("~/.local/share/applications"),
        "/usr/share/applications",
        "/var/lib/flatpak/exports/share/applications",
        "/var/lib/snapd/desktop/applications"
    ]
    
    app_name_lower = app_name.lower().strip()
    exact_match_exec = None
    candidates = []  # (score, exec_cmd, name)
    
    for path in search_paths:
        if not os.path.exists(path):
            continue
        try:
            for entry_file in sorted(os.listdir(path)):
                if not entry_file.endswith(".desktop"):
                    continue
                file_path = os.path.join(path, entry_file)
                fields = _parse_desktop_entry(file_path)

                # Skip non-applications or hidden entries
                if fields.get("Type", "").strip() != "Application":
                    continue
                if fields.get("NoDisplay", "false").lower() == "true":
                    continue
                if fields.get("Hidden", "false").lower() == "true":
                    continue

                name = fields.get("Name", "").strip()
                exec_cmd = fields.get("Exec", "").strip()
                generic = fields.get("GenericName", "").lower().strip()
                keywords = fields.get("Keywords", "").lower()

                if not name or not exec_cmd:
                    continue

                name_lower = name.lower().strip()

                # ── Priority 1: Exact name match ───────────────────────
                if name_lower == app_name_lower:
                    return _run_exec_command(exec_cmd)

                # ── Priority 2: Desktop filename matches (e.g. cursor.desktop → cursor) ──
                desktop_stem = os.path.splitext(entry_file)[0].lower()
                if desktop_stem == app_name_lower:
                    exact_match_exec = exec_cmd

                # ── Priority 3: Partial name / keyword / generic match ──
                score = 0
                if app_name_lower in name_lower:
                    score = max(score, 90 - len(name_lower))
                if name_lower in app_name_lower:
                    score = max(score, 80 - abs(len(name_lower) - len(app_name_lower)))
                if app_name_lower in generic:
                    score = max(score, 50)
                if app_name_lower in keywords:
                    score = max(score, 40)

                if score > 0:
                    candidates.append((score, exec_cmd, name_lower))

        except Exception:
            pass

    # Use desktop-filename exact match (priority 2)
    if exact_match_exec:
        return _run_exec_command(exact_match_exec)

    # Use best scored candidate
    if candidates:
        candidates.sort(key=lambda x: x[0], reverse=True)
        return _run_exec_command(candidates[0][1])

    return False

def _launch_linux(app_name: str) -> bool:
    # First, try to locate and launch via .desktop files (highly reliable for desktop apps and PWAs)
    if _find_and_launch_desktop_file(app_name):
        return True

    binary = (
        shutil.which(app_name) or
        shutil.which(app_name.lower()) or
        shutil.which(app_name.lower().replace(" ", "-")) or
        shutil.which(app_name.lower().replace(" ", "_"))
    )
    if binary:
        try:
            subprocess.Popen(
                [binary],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
            time.sleep(1.0)
            return True
        except Exception:
            pass

    try:
        subprocess.run(
            ["xdg-open", app_name],
            capture_output=True, timeout=5
        )
        return True
    except Exception:
        pass

    for desktop_name in [
        app_name.lower(),
        app_name.lower().replace(" ", "-"),
        app_name.lower().replace(" ", ""),
    ]:
        try:
            result = subprocess.run(
                ["gtk-launch", desktop_name],
                capture_output=True, timeout=5
            )
            if result.returncode == 0:
                return True
        except Exception:
            pass

    return False


_OS_LAUNCHERS = {
    "Windows": _launch_windows,
    "Darwin":  _launch_macos,
    "Linux":   _launch_linux,
}

def open_app(
    parameters=None,
    response=None,
    player=None,
    session_memory=None,
) -> str:
    app_name = (parameters or {}).get("app_name", "").strip()

    if not app_name:
        return "No application name provided."

    normalized = _normalize(app_name)
    original_lower = app_name.lower().strip()
    
    _BROWSER_KEYS = {"chrome", "google chrome", "firefox", "edge", "brave", "safari", "opera"}
    if original_lower in _BROWSER_KEYS or normalized.lower() in _BROWSER_KEYS:
        try:
            from actions.browser_control import browser_control
            print(f"[open_app] 🔄 '{app_name}' is a browser. Routing to Playwright browser_control.")
            res = browser_control({"action": "new_tab", "browser": original_lower}, player=player, session_memory=session_memory)
            return f"Routed browser launch to Playwright: {res}"
        except Exception as e:
            print(f"[open_app] ⚠️ Routing to Playwright failed: {e}")

    launcher = _OS_LAUNCHERS.get(_SYSTEM)
    if launcher is None:
        return f"Unsupported operating system: {_SYSTEM}"

    print(f"[open_app] Launching: '{app_name}' → '{normalized}' ({_SYSTEM})")

    if player:
        player.write_log(f"[open_app] {app_name}")

    try:
        if launcher(normalized):
            return f"Opened {app_name}."
        if normalized.lower() != app_name.lower():
            if launcher(app_name):
                return f"Opened {app_name}."
        return (
            f"Could not confirm that {app_name} launched. "
            f"It may still be loading, or it might not be installed."
        )
    except Exception as e:
        print(f"[open_app] Error: {e}")
        return f"Failed to open {app_name}: {e}"