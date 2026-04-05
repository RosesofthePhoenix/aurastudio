"""Configuration constants and default paths for Resonance Studio."""

import re
from datetime import datetime
from pathlib import Path
from typing import List, Tuple

# Project root inferred from this file's location.
ROOT_DIR = Path(__file__).resolve().parent.parent

# Standalone paths (Resonance-specific)
RESONANCE_SESSIONS_DIR = ROOT_DIR / "resonance_sessions"
RESONANCE_SESSIONS_CURRENT_DIR = RESONANCE_SESSIONS_DIR / "current"
RESONANCE_SESSIONS_RUNS_DIR = RESONANCE_SESSIONS_DIR / "sessions"
RESONANCE_SUBTITLE_DIR = RESONANCE_SESSIONS_DIR / "subtitles"
RESONANCE_DATA_DIR = ROOT_DIR / "data"
RESONANCE_BASELINES_DIR = ROOT_DIR / "baselines"
RESONANCE_PROFILE_DIR = ROOT_DIR / "resonance_profiles"
RESONANCE_VIDEO_DIR = ROOT_DIR / "resonance_videos"

RESONANCE_STATE_STREAM_PATH = RESONANCE_SESSIONS_CURRENT_DIR / "state_stream.ndjson"
RESONANCE_PLAYBACK_LOG_PATH = RESONANCE_SESSIONS_CURRENT_DIR / "playback_state.ndjson"
RESONANCE_ANNOTATIONS_PATH = RESONANCE_SESSIONS_CURRENT_DIR / "annotations.json"
RESONANCE_PEAKS_PATH = RESONANCE_SESSIONS_CURRENT_DIR / "peaks.json"
RESONANCE_SCENE_LOCKED_PATH = RESONANCE_SESSIONS_CURRENT_DIR / "scene_locked.json"
RESONANCE_EXPORT_CSV = RESONANCE_SESSIONS_CURRENT_DIR / "resonance_track.csv"
RESONANCE_EXPORT_PNG = RESONANCE_SESSIONS_CURRENT_DIR / "resonance_plot.png"
RESONANCE_THUMB_DIR = RESONANCE_SESSIONS_CURRENT_DIR / "thumbnails"

RESONANCE_DB_PATH = RESONANCE_DATA_DIR / "resonance.db"
BASELINE_DEFAULT_PATH = RESONANCE_BASELINES_DIR / "baseline_global_muse_v1_revised.json"

DEFAULT_PROFILE = "Resonance Demo"

# Visualization defaults
CANONICAL_Q: str = "vibe_focus"
NEUROMETRICS_Q_OPTIONS: List[str] = ["vibe_focus", "vibe", "abs", "vibe_focus_e"]
HCE_PEAK_THRESHOLD: float = 40.0
Q_DISPLAY_SCALE: float = 10.0

# App runtime
APP_PORT = int(__import__("os").environ.get("RESONANCE_PORT", "8061"))


def ensure_required_paths() -> None:
    """Create required runtime directories if they do not exist."""
    for path in {
        RESONANCE_SESSIONS_CURRENT_DIR,
        RESONANCE_SESSIONS_RUNS_DIR,
        RESONANCE_DATA_DIR,
        RESONANCE_BASELINES_DIR,
        RESONANCE_PROFILE_DIR,
        RESONANCE_THUMB_DIR,
        RESONANCE_VIDEO_DIR,
        RESONANCE_SUBTITLE_DIR,
    }:
        path.mkdir(parents=True, exist_ok=True)


def _slugify(value: str) -> str:
    base = Path(value).stem if value else "session"
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", base.strip().lower()).strip("_")
    return slug or "session"


def _next_session_number(slug: str) -> int:
    if not RESONANCE_SESSIONS_RUNS_DIR.exists():
        return 1
    pattern = re.compile(rf".*_{re.escape(slug)}_session_(\d+)$")
    max_n = 0
    for entry in RESONANCE_SESSIONS_RUNS_DIR.iterdir():
        if not entry.is_dir():
            continue
        match = pattern.match(entry.name)
        if match:
            try:
                max_n = max(max_n, int(match.group(1)))
            except Exception:
                continue
    return max_n + 1


def create_session_dir(video_name: str) -> Tuple[Path, int, str]:
    """Create a new per-video session directory and return it with session number and slug."""
    ensure_required_paths()
    slug = _slugify(video_name)
    session_number = _next_session_number(slug)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    session_dir = RESONANCE_SESSIONS_RUNS_DIR / f"{ts}_{slug}_session_{session_number:02d}"
    session_dir.mkdir(parents=True, exist_ok=True)
    return session_dir, session_number, slug


def set_session_dir(session_dir: Path) -> None:
    """Point all session-bound paths to the provided session directory."""
    global RESONANCE_SESSIONS_CURRENT_DIR
    global RESONANCE_STATE_STREAM_PATH
    global RESONANCE_PLAYBACK_LOG_PATH
    global RESONANCE_ANNOTATIONS_PATH
    global RESONANCE_PEAKS_PATH
    global RESONANCE_SCENE_LOCKED_PATH
    global RESONANCE_EXPORT_CSV
    global RESONANCE_EXPORT_PNG
    global RESONANCE_THUMB_DIR

    RESONANCE_SESSIONS_CURRENT_DIR = Path(session_dir)
    RESONANCE_STATE_STREAM_PATH = RESONANCE_SESSIONS_CURRENT_DIR / "state_stream.ndjson"
    RESONANCE_PLAYBACK_LOG_PATH = RESONANCE_SESSIONS_CURRENT_DIR / "playback_state.ndjson"
    RESONANCE_ANNOTATIONS_PATH = RESONANCE_SESSIONS_CURRENT_DIR / "annotations.json"
    RESONANCE_PEAKS_PATH = RESONANCE_SESSIONS_CURRENT_DIR / "peaks.json"
    RESONANCE_SCENE_LOCKED_PATH = RESONANCE_SESSIONS_CURRENT_DIR / "scene_locked.json"
    RESONANCE_EXPORT_CSV = RESONANCE_SESSIONS_CURRENT_DIR / "resonance_track.csv"
    RESONANCE_EXPORT_PNG = RESONANCE_SESSIONS_CURRENT_DIR / "resonance_plot.png"
    RESONANCE_THUMB_DIR = RESONANCE_SESSIONS_CURRENT_DIR / "thumbnails"
    ensure_required_paths()


__all__ = [
    "ROOT_DIR",
    "RESONANCE_SESSIONS_DIR",
    "RESONANCE_SESSIONS_CURRENT_DIR",
    "RESONANCE_SESSIONS_RUNS_DIR",
    "RESONANCE_SUBTITLE_DIR",
    "RESONANCE_DATA_DIR",
    "RESONANCE_BASELINES_DIR",
    "RESONANCE_PROFILE_DIR",
    "RESONANCE_VIDEO_DIR",
    "RESONANCE_STATE_STREAM_PATH",
    "RESONANCE_PLAYBACK_LOG_PATH",
    "RESONANCE_ANNOTATIONS_PATH",
    "RESONANCE_PEAKS_PATH",
    "RESONANCE_SCENE_LOCKED_PATH",
    "RESONANCE_EXPORT_CSV",
    "RESONANCE_EXPORT_PNG",
    "RESONANCE_THUMB_DIR",
    "RESONANCE_DB_PATH",
    "BASELINE_DEFAULT_PATH",
    "DEFAULT_PROFILE",
    "CANONICAL_Q",
    "NEUROMETRICS_Q_OPTIONS",
    "HCE_PEAK_THRESHOLD",
    "Q_DISPLAY_SCALE",
    "APP_PORT",
    "ensure_required_paths",
    "create_session_dir",
    "set_session_dir",
]
