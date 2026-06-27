"""
Music Control — Herramienta de Jarvis para controlar reproductores de música.

Dos modos de operación:
1. MPRIS (DBus): Control básico universal (play/pause/next/prev/volume/status)
   — Funciona con cualquier reproductor que soporte MPRIS2 (Spotify, MIMUSIC, VLC, etc.)
2. MIMUSIC API: Control avanzado exclusivo de MIMUSIC (search, play song, playlists, favorites)
   — Se comunica vía HTTP con el servidor local de MIMUSIC en puerto 21592.
"""

import json
import subprocess
import urllib.request
import urllib.error
from typing import Optional

# ─── Configuración ───────────────────────────────────────────────
MIMUSIC_API_BASE = "http://127.0.0.1:21592"
MIMUSIC_PLAYER_NAME = "mimusic"
DEFAULT_TIMEOUT = 5  # segundos


# ─── Capa MPRIS (playerctl) ─────────────────────────────────────

def _playerctl(command: str, player: str = "", args: list[str] | None = None) -> tuple[bool, str]:
    """
    Ejecuta un comando playerctl.
    Returns: (success, output_or_error)
    """
    cmd = ["playerctl"]
    if player:
        cmd += ["-p", player]
    cmd.append(command)
    if args:
        cmd.extend(args)

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=5
        )
        output = result.stdout.strip()
        error = result.stderr.strip()

        if result.returncode == 0:
            return True, output
        else:
            return False, error or f"playerctl exited with code {result.returncode}"
    except FileNotFoundError:
        return False, "playerctl not installed. Install it with: sudo apt install playerctl"
    except subprocess.TimeoutExpired:
        return False, "playerctl command timed out"
    except Exception as e:
        return False, f"playerctl error: {e}"


def _mpris_play(player: str = "") -> str:
    ok, msg = _playerctl("play", player)
    return "Playing." if ok else f"Could not play: {msg}"


def _mpris_pause(player: str = "") -> str:
    ok, msg = _playerctl("pause", player)
    return "Paused." if ok else f"Could not pause: {msg}"


def _mpris_toggle(player: str = "") -> str:
    ok, msg = _playerctl("play-pause", player)
    return "Toggled play/pause." if ok else f"Could not toggle: {msg}"


def _mpris_next(player: str = "") -> str:
    ok, msg = _playerctl("next", player)
    return "Skipped to next track." if ok else f"Could not skip: {msg}"


def _mpris_previous(player: str = "") -> str:
    ok, msg = _playerctl("previous", player)
    return "Went to previous track." if ok else f"Could not go back: {msg}"


def _mpris_stop(player: str = "") -> str:
    ok, msg = _playerctl("stop", player)
    return "Stopped playback." if ok else f"Could not stop: {msg}"


def _mpris_volume(level: int, player: str = "") -> str:
    """Set volume 0-100 via playerctl (expects 0.0-1.0)."""
    vol = max(0, min(100, level)) / 100.0
    ok, msg = _playerctl("volume", player, [str(vol)])
    return f"Volume set to {level}%." if ok else f"Could not set volume: {msg}"


def _mpris_status(player: str = "") -> str:
    """Get current playback status and metadata."""
    ok_status, status = _playerctl("status", player)
    ok_title, title = _playerctl("metadata", player, ["title"])
    ok_artist, artist = _playerctl("metadata", player, ["artist"])

    if not ok_status:
        return f"No active media player found. {status}"

    parts = [f"Status: {status}"]
    if ok_title and title:
        parts.append(f"Title: {title}")
    if ok_artist and artist:
        parts.append(f"Artist: {artist}")

    return " | ".join(parts)


def _mpris_list_players() -> str:
    """List all active MPRIS players."""
    ok, output = _playerctl("--list-all")
    if ok and output:
        players = output.split("\n")
        return f"Active players: {', '.join(players)}"
    return "No active media players found."


# ─── Capa MIMUSIC API (HTTP) ────────────────────────────────────

def _mimusic_request(endpoint: str, method: str = "GET", body: dict | None = None) -> tuple[bool, dict | str]:
    """
    Envía una petición HTTP al servidor local de MIMUSIC.
    Returns: (success, response_data_or_error)
    """
    url = f"{MIMUSIC_API_BASE}{endpoint}"

    try:
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            req = urllib.request.Request(url, data=data, method=method)
            req.add_header("Content-Type", "application/json")
        else:
            req = urllib.request.Request(url, method=method)

        with urllib.request.urlopen(req, timeout=DEFAULT_TIMEOUT) as resp:
            response_text = resp.read().decode("utf-8")
            try:
                return True, json.loads(response_text)
            except json.JSONDecodeError:
                return True, response_text
    except urllib.error.URLError as e:
        return False, f"MIMUSIC is not running or API server not available: {e.reason}"
    except Exception as e:
        return False, f"MIMUSIC API error: {e}"


def _is_mimusic_api_available() -> bool:
    """Check if MIMUSIC API server is reachable."""
    try:
        ok, _ = _mimusic_request("/health")
        return ok
    except Exception:
        return False


def _ensure_mimusic_running() -> str:
    """Launch MIMUSIC if it's not running."""
    if _is_mimusic_api_available():
        return ""  # Already running

    # Try to launch via binary directly (most reliable)
    import shutil
    launched = False
    for cmd in ["mimusic-app", "/usr/bin/mimusic-app"]:
        if shutil.which(cmd) or (__import__("os").path.exists(cmd)):
            try:
                subprocess.Popen(
                    [cmd],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True
                )
                launched = True
                break
            except Exception:
                pass

    if not launched:
        # Fall back to gtk-launch
        try:
            subprocess.Popen(
                ["gtk-launch", "MIMUSIC"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True
            )
            launched = True
        except Exception:
            pass

    if not launched:
        return "Could not launch MIMUSIC."

    # Wait for API to become available (up to 10 seconds)
    import time
    for _ in range(20):
        time.sleep(0.5)
        if _is_mimusic_api_available():
            return ""
    return "MIMUSIC_NOT_READY"  # Special sentinel — caller will try fallback


def _play_with_ytdlp_mpv(query: str) -> str:
    """
    Fallback: search YouTube with yt-dlp and play the first result via mpv.
    Used when MIMUSIC API is not available.
    """
    import shutil
    import json as _json

    if not shutil.which("yt-dlp") and not shutil.which("youtube-dl"):
        return (
            "Could not play music: MIMUSIC API is not available and yt-dlp is not installed. "
            "Please rebuild MIMUSIC or install yt-dlp."
        )
    if not shutil.which("mpv"):
        return (
            "Could not play music: MIMUSIC API is not available and mpv is not installed. "
            "Please rebuild MIMUSIC or install mpv."
        )

    ytdlp_bin = "yt-dlp" if shutil.which("yt-dlp") else "youtube-dl"

    try:
        # Search YouTube and get first result URL + title
        search_result = subprocess.run(
            [
                ytdlp_bin,
                f"ytsearch1:{query}",
                "--dump-json",
                "--no-playlist",
                "--quiet",
            ],
            capture_output=True,
            text=True,
            timeout=20,
        )
        if search_result.returncode != 0 or not search_result.stdout.strip():
            return f"No results found for '{query}' on YouTube."

        info = _json.loads(search_result.stdout.strip().split("\n")[0])
        title = info.get("title", query)
        artist = info.get("uploader", "")
        video_id = info.get("id", "")
        url = info.get("webpage_url", f"https://www.youtube.com/watch?v={video_id}")

        # Play with mpv in background (audio only, no window)
        subprocess.Popen(
            [
                "mpv",
                "--no-video",
                "--ytdl-format=bestaudio/best",
                f"--title=Jarvis: {title}",
                url,
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )

        artist_str = f" by {artist}" if artist else ""
        return f"Now playing via mpv: {title}{artist_str}  (MIMUSIC API not available — using fallback player)"

    except subprocess.TimeoutExpired:
        return "YouTube search timed out. Please try again."
    except Exception as e:
        return f"Fallback playback failed: {e}"


def _mimusic_search_and_play(query: str) -> str:
    """Search for a song on YouTube via MIMUSIC and play the first result."""
    launch_result = _ensure_mimusic_running()

    # If MIMUSIC API is ready, use it
    if not launch_result:
        ok, data = _mimusic_request("/search-and-play", method="POST", body={"query": query})
        if ok:
            if isinstance(data, dict):
                title = data.get("title", "unknown")
                artist = data.get("artist", "unknown")
                return f"Now playing in MIMUSIC: {title} by {artist}"
            return f"Playing in MIMUSIC: {data}"
        # API returned error — fall through to mpv fallback
        print(f"[music_control] MIMUSIC API returned error, using mpv fallback")

    # Fallback: play directly via mpv + yt-dlp
    return _play_with_ytdlp_mpv(query)


def _mimusic_search(query: str) -> str:
    """Search for songs on YouTube via MIMUSIC."""
    launch_msg = _ensure_mimusic_running()
    if launch_msg:
        return launch_msg

    ok, data = _mimusic_request(f"/search?q={urllib.request.quote(query)}")
    if ok and isinstance(data, list):
        if not data:
            return "No results found."
        lines = []
        for i, song in enumerate(data[:10], 1):
            title = song.get("title", "?")
            artist = song.get("artist", "?")
            dur = song.get("durationSecs", 0)
            mins, secs = divmod(dur, 60)
            lines.append(f"{i}. {title} — {artist} ({mins}:{secs:02d})")
        return "Search results:\n" + "\n".join(lines)
    return f"Search failed: {data}"


def _mimusic_now_playing() -> str:
    """Get what's currently playing in MIMUSIC."""
    ok, data = _mimusic_request("/now-playing")
    if ok and isinstance(data, dict):
        status = "playing" if not data.get("paused", True) else "paused"
        title = data.get("title", "Nothing")
        artist = data.get("artist", "")
        position = data.get("position", 0)
        duration = data.get("duration", 0)

        pos_m, pos_s = divmod(int(position), 60)
        dur_m, dur_s = divmod(int(duration), 60)

        if title == "Nothing" or not title:
            return "Nothing is currently playing in MIMUSIC."
        parts = [f"Currently {status}: {title}"]
        if artist:
            parts[0] += f" by {artist}"
        parts.append(f"Position: {pos_m}:{pos_s:02d} / {dur_m}:{dur_s:02d}")
        return " | ".join(parts)
    return f"Could not get now playing info: {data}"


def _mimusic_list_favorites() -> str:
    """List favorite songs in MIMUSIC library."""
    ok, data = _mimusic_request("/favorites")
    if ok and isinstance(data, list):
        if not data:
            return "No favorites saved yet."
        lines = []
        for i, song in enumerate(data[:15], 1):
            title = song.get("title", "?")
            artist = song.get("artist", "?")
            lines.append(f"{i}. {title} — {artist}")
        return f"Favorites ({len(data)} total):\n" + "\n".join(lines)
    return f"Could not list favorites: {data}"


def _mimusic_list_playlists() -> str:
    """List all playlists in MIMUSIC."""
    ok, data = _mimusic_request("/playlists")
    if ok and isinstance(data, list):
        if not data:
            return "No playlists created yet."
        lines = [f"{p.get('id')}. {p.get('name', '?')}" for p in data]
        return f"Playlists ({len(data)}):\n" + "\n".join(lines)
    return f"Could not list playlists: {data}"


def _mimusic_play_playlist(playlist_name: str) -> str:
    """Play a playlist by name."""
    launch_msg = _ensure_mimusic_running()
    if launch_msg:
        return launch_msg

    ok, data = _mimusic_request("/play-playlist", method="POST", body={"name": playlist_name})
    if ok:
        return f"Playing playlist: {playlist_name}"
    return f"Could not play playlist: {data}"


def _mimusic_list_history() -> str:
    """List recently played songs."""
    ok, data = _mimusic_request("/history")
    if ok and isinstance(data, list):
        if not data:
            return "No listening history yet."
        lines = []
        for i, song in enumerate(data[:10], 1):
            title = song.get("title", "?")
            artist = song.get("artist", "?")
            lines.append(f"{i}. {title} — {artist}")
        return f"Recently played:\n" + "\n".join(lines)
    return f"Could not get history: {data}"


# ─── Punto de entrada principal ──────────────────────────────────

def music_control(
    parameters: dict = None,
    response=None,
    player=None,
    session_memory=None,
    speak=None,
) -> str:
    """
    Herramienta principal de control de música para Jarvis.

    Parámetros:
        action: La acción a realizar
        query: Consulta de búsqueda (para search, play)
        volume: Nivel de volumen 0-100 (para volume)
        target: Player específico (mimusic, spotify, etc.) — opcional
        playlist_name: Nombre de la playlist (para play_playlist)
    """
    params = parameters or {}
    action = params.get("action", "status").lower().strip()
    query = params.get("query", "").strip()
    volume = params.get("volume", 50)
    target = params.get("target", "").lower().strip()
    playlist_name = params.get("playlist_name", "").strip()

    print(f"[music_control] 🎵 Action: {action}, Query: {query}, Target: {target}")

    if player:
        player.write_log(f"[music_control] {action}")

    # ─── Acciones que SIEMPRE usan la API de MIMUSIC ───────────
    mimusic_exclusive = {
        "search_and_play", "search", "now_playing", "favorites",
        "playlists", "play_playlist", "history",
    }

    if action in mimusic_exclusive:
        if action == "search_and_play":
            if not query:
                return "No search query provided. What song should I play?"
            return _mimusic_search_and_play(query)
        elif action == "search":
            if not query:
                return "No search query provided. What should I search for?"
            return _mimusic_search(query)
        elif action == "now_playing":
            return _mimusic_now_playing()
        elif action == "favorites":
            return _mimusic_list_favorites()
        elif action == "playlists":
            return _mimusic_list_playlists()
        elif action == "play_playlist":
            if not playlist_name:
                return "No playlist name provided. Which playlist should I play?"
            return _mimusic_play_playlist(playlist_name)
        elif action == "history":
            return _mimusic_list_history()

    # ─── Acciones MPRIS (universales o con target) ─────────────
    # Si target es "mimusic", usamos su nombre MPRIS
    mpris_player = ""
    if target == "mimusic":
        mpris_player = MIMUSIC_PLAYER_NAME
    elif target:
        mpris_player = target

    if action == "play":
        # Si hay query, es una solicitud de búsqueda y reproducción
        if query:
            return _mimusic_search_and_play(query)
        return _mpris_play(mpris_player)
    elif action == "pause":
        return _mpris_pause(mpris_player)
    elif action == "toggle":
        return _mpris_toggle(mpris_player)
    elif action == "next":
        return _mpris_next(mpris_player)
    elif action == "previous":
        return _mpris_previous(mpris_player)
    elif action == "stop":
        return _mpris_stop(mpris_player)
    elif action == "volume":
        try:
            vol = int(volume)
        except (ValueError, TypeError):
            vol = 50
        return _mpris_volume(vol, mpris_player)
    elif action == "status":
        # Try MIMUSIC first, then fall back to generic MPRIS
        if _is_mimusic_api_available():
            return _mimusic_now_playing()
        return _mpris_status(mpris_player)
    elif action == "list_players":
        return _mpris_list_players()
    else:
        return f"Unknown music action: {action}. Available: play, pause, toggle, next, previous, stop, volume, status, search_and_play, search, now_playing, favorites, playlists, play_playlist, history, list_players."
