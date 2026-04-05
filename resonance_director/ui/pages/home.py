import mimetypes
import time
from pathlib import Path

import dash_bootstrap_components as dbc
from dash import Input, Output, State, callback, dcc, html, no_update

from resonance_director import config
from resonance_director.app_state import registry
from resonance_director.utils.subtitles import ensure_subtitle_vtt


VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}

PORTAL_CARDS = [
    {
        "title": "Director Module",
        "subtitle": "Live Resonance Sessions",
        "href": "/playback",
        "icon": "PLAY",
    },
    {
        "title": "Review Module",
        "subtitle": "Deep Resonance Analysis",
        "href": "/review",
        "icon": "REVIEW",
    },
    {
        "title": "Reels Module",
        "subtitle": "Chills Reels & Trailers",
        "href": "/reels",
        "icon": "REELS",
    },
    {
        "title": "Compare Module",
        "subtitle": "Cut Comparison",
        "href": "/compare",
        "icon": "A/B",
    },
    {
        "title": "Guide",
        "subtitle": "Metrics & Workflow Guide",
        "href": "/guide",
        "icon": "GUIDE",
    },
]


def _list_video_files() -> list[Path]:
    video_dir = config.RESONANCE_VIDEO_DIR
    if not video_dir.exists():
        return []
    files = [p for p in video_dir.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTS]
    return sorted(files, key=lambda p: p.name.lower())


def _build_video_options(files: list[Path]) -> list[dict]:
    return [{"label": path.name, "value": path.name} for path in files]


layout = dbc.Container(
    [
        html.Div(
            [
                html.Div("Resonance Studio", className="studio-hero-title"),
                html.Div("Hollywood Resonance Track Suite", className="studio-hero-subtitle"),
            ],
            className="studio-hero glass-card",
        ),
        html.Div(
            [
                dcc.Link(
                    [
                        html.Div(
                            [
                                html.Div(card["icon"], className="portal-icon"),
                                html.Div(card["title"], className="portal-title"),
                                html.Div(card["subtitle"], className="portal-subtitle"),
                            ],
                            className="portal-card",
                        )
                    ],
                    href=card["href"],
                    className="portal-card-link",
                )
                for card in PORTAL_CARDS
            ],
            className="portal-grid",
        ),
        dbc.Row(
            [
                dbc.Col(
                    [
                        html.Div(
                            [
                                html.Div("Start a Director Session", className="section-title"),
                                html.Div(
                                    "Select a video, then launch a live resonance session.",
                                    className="section-subtitle",
                                ),
                                html.Div(
                                    [
                                        html.Div("Video Library", className="summary-label"),
                                        dcc.Dropdown(
                                            id="rd-video-select",
                                            options=[],
                                            placeholder="Select a video…",
                                            className="video-select",
                                            clearable=True,
                                        ),
                                        html.Div(id="rd-video-folder", className="upload-subtitle"),
                                        dbc.Button(
                                            "Refresh List",
                                            id="rd-video-refresh",
                                            className="ghost-btn video-refresh-btn",
                                            n_clicks=0,
                                        ),
                                    ],
                                    className="upload-zone",
                                ),
                                html.Div(id="rd-upload-status", className="upload-status"),
                                dbc.Button(
                                    "Start Session",
                                    id="rd-start-session",
                                    className="glow-btn start-session-btn",
                                    n_clicks=0,
                                ),
                                html.Div(id="rd-session-status", className="session-status"),
                            ],
                            className="glass-card hero-card",
                        )
                    ],
                    md=8,
                ),
                dbc.Col(
                    [
                        html.Div(
                            [
                                html.Div("Muse Status", className="status-title"),
                                html.Div(id="rd-muse-status", className="status-orb"),
                                html.Div(id="rd-muse-status-text", className="status-text"),
                            ],
                            className="glass-card status-card",
                        ),
                        html.Div(
                            [
                                html.Div("Signal Quality", className="status-title"),
                                html.Div(id="rd-signal-status", className="status-orb secondary"),
                                html.Div(id="rd-signal-status-text", className="status-text"),
                            ],
                            className="glass-card status-card",
                        ),
                    ],
                    md=4,
                ),
            ],
            className="g-4",
        ),
    ],
    fluid=True,
    className="page-container",
)


@callback(
    Output("rd-video-select", "options"),
    Output("rd-video-select", "value"),
    Output("rd-video-folder", "children"),
    Input("url", "pathname"),
    Input("rd-video-refresh", "n_clicks"),
    State("rd-video-select", "value"),
)
def refresh_video_options(pathname, _n_clicks, current_value):
    if pathname not in ("/", "", None):
        return no_update, no_update, no_update
    options = _build_video_options(_list_video_files())
    valid = {opt["value"] for opt in options}
    value = current_value if current_value in valid else None
    folder_hint = f"Video folder: {config.RESONANCE_VIDEO_DIR}"
    return options, value, folder_hint


@callback(
    Output("rd-upload-status", "children"),
    Output("rd-playback-store", "data", allow_duplicate=True),
    Input("rd-video-select", "value"),
    State("rd-playback-store", "data"),
    prevent_initial_call=True,
)
def handle_video_select(filename, playback_store):
    if not filename:
        return "No video selected yet.", playback_store
    video_dir = config.RESONANCE_VIDEO_DIR.resolve()
    video_path = (video_dir / filename).resolve()
    if not video_path.exists() or not video_path.is_file() or video_dir not in video_path.parents:
        return "Video not found in the library. Click Refresh List.", playback_store
    mimetype = mimetypes.guess_type(str(video_path))[0] or "video/mp4"
    subtitle_src = None
    subtitle_path = ensure_subtitle_vtt(video_path)
    if subtitle_path and subtitle_path.exists():
        subtitle_src = f"/resonance/subtitles/{subtitle_path.name}?ts={time.time()}"
    registry.playback_state.video_path = video_path
    registry.playback_state.video_mimetype = mimetype
    playback_store = playback_store or {}
    playback_store.update(
        {
            "video_src": f"/resonance/video?ts={time.time()}",
            "filename": video_path.name,
            "uploaded_at": time.time(),
            "subtitle_src": subtitle_src,
        }
    )
    return f"Selected {video_path.name}", playback_store


@callback(
    Output("rd-session-store", "data"),
    Output("rd-session-status", "children"),
    Output("url", "pathname"),
    Input("rd-start-session", "n_clicks"),
    State("rd-session-store", "data"),
    State("rd-playback-store", "data"),
    prevent_initial_call=True,
)
def start_session(n_clicks, session_store, playback_store):
    if not n_clicks:
        return session_store, "", no_update
    try:
        video_path = registry.playback_state.video_path
        video_name = (playback_store or {}).get("filename") or (video_path.name if video_path else "session")
        session_dir, session_number, _slug = config.create_session_dir(video_name)
        config.set_session_dir(session_dir)
        if not registry.state_engine.get_status().get("running"):
            registry.state_engine.start(start_session=False)
        session_id = registry.state_engine.begin_session(
            session_dir=session_dir,
            video_name=video_name,
            session_number=session_number,
            video_path=video_path,
        )
        snap = registry.state_engine.get_latest() or {}
        session_store = {
            "started_at": time.time(),
            "session_id": session_id,
            "eeg_t0": float(snap.get("t_session") or 0.0),
            "video_t0": float((playback_store or {}).get("currentTime") or 0.0),
        }
        return session_store, "Session started. Opening Director module…", "/playback"
    except Exception as exc:
        return session_store, f"Failed to start session: {exc}", no_update


@callback(
    Output("rd-muse-status", "className"),
    Output("rd-muse-status-text", "children"),
    Output("rd-signal-status", "className"),
    Output("rd-signal-status-text", "children"),
    Input("rd-live-interval", "n_intervals"),
)
def update_status(_n):
    muse_running = registry.muse_stream_manager.status().get("running")
    engine_status = registry.state_engine.get_status()
    stream_alive = engine_status.get("stream_alive")
    quality_pct = engine_status.get("reliability_pct")

    muse_class = "status-orb ok" if muse_running else "status-orb warn"
    muse_text = "Connected" if muse_running else "Not connected"

    signal_class = "status-orb ok" if stream_alive else "status-orb warn"
    if quality_pct is None:
        signal_text = "Awaiting signal..."
    else:
        signal_text = f"{quality_pct:.0f}% reliable"
    return muse_class, muse_text, signal_class, signal_text
