import json
import math
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import dash_bootstrap_components as dbc
import plotly.graph_objects as go
from dash import Input, Output, State, callback, clientside_callback, dcc, html, ctx, no_update

from resonance_director import config
from resonance_director.app_state import registry
from resonance_director.engine import storage
from resonance_director.ui.components.annotation_panel import render_annotation_panel
from resonance_director.ui.components.metric_orbs import build_metric_orbs
from resonance_director.ui.components.timeline_plot import make_timeline_figure
from resonance_director.utils.annotations import append_annotation, build_annotation, load_annotations
from resonance_director.utils.exports import generate_exports


def _clamp(val: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, val))


def _fmt(val: object, scale: float = 1.0) -> str:
    try:
        return f"{float(val) * scale:.3f}"
    except Exception:
        return "—"


def _safe_float(value: object) -> Optional[float]:
    try:
        return float(value)
    except Exception:
        return None


def _interpret_x(value: Optional[float]) -> Tuple[str, str, str]:
    if value is None:
        return "No data", "No attention data yet.", "unknown"
    if value < 1.3:
        return "Drifting Risk", "Attention low — viewer zoning.", "low"
    if value < 1.7:
        return "Steady Engagement", "Attention holding — engaged.", "mid"
    return "Locked In", "Attention high — viewer hooked.", "high"


def _interpret_q(value: Optional[float]) -> Tuple[str, str, str]:
    if value is None:
        return "No data", "No resonance data yet.", "unknown"
    if value < 0.001:
        return "Flat Feel", "Emotional richness low — scene distant.", "low"
    if value < 0.009:
        return "Flat Feel", "Emotional richness low — scene distant.", "low"
    if value < 0.07:
        return "Building Depth", "Immersion rising — feels alive.", "mid"
    if value < 0.3:
        return "Resonant Lift", "Immersion deepening — emotion blooming.", "midhigh"
    return "Vivid Payoff", "Deep resonance — emotionally charged.", "high"


def _interpret_hce(value: Optional[float]) -> Tuple[str, str, str]:
    if value is None:
        return "No data", "No transcendence data yet.", "unknown"
    if value < 2:
        return "Quiet Build", "No lift yet — setup phase.", "low"
    if value < 5:
        return "Subtle Elevation", "Harmony emerging.", "mid"
    if value < 10:
        return "Magic Rising", "Resonance climbing — chills approaching.", "midhigh"
    if value < 20:
        return "Goosebumps Zone", "Magical moment — audience elevated.", "high"
    return "Peak Portal", "Transcendent — signature chills resonance.", "peak"


def _interpret_flow(value: Optional[float]) -> Tuple[str, str, str]:
    if value is None:
        return "No data", "No flow data yet.", "unknown"
    if value < 2:
        return "Low Flow", "Immersion not holding yet.", "low"
    if value < 4:
        return "Building Flow", "Resonance rising, not locked.", "mid"
    if value < 7:
        return "Resonance Lock", "Sustained immersion and lock-in.", "high"
    return "Flow Peak", "Exceptional sustained resonance.", "peak"


def _metric_header(metric: str, value: Optional[float], label: str, level: str) -> html.Div:
    return html.Div(
        [
            html.Div(metric, className="metric-name"),
            html.Div(_fmt(value), className="metric-value"),
            html.Div(label, className=f"metric-badge metric-{metric.lower()} level-{level}"),
        ],
        className="metric-header",
    )


def _add_glow_trace(fig: go.Figure, x, y, name: str, color: str) -> None:
    fig.add_trace(
        go.Scatter(
            x=x,
            y=y,
            mode="lines",
            name=name,
            line=dict(color=color, width=6),
            opacity=0.18,
            hoverinfo="skip",
            showlegend=False,
        )
    )
    fig.add_trace(
        go.Scatter(
            x=x,
            y=y,
            mode="lines",
            name=name,
            line=dict(color=color, width=2),
            hovertemplate=f"{name}: %{{y:.3f}}<br>t=%{{x:.2f}}s<br>%{{text}}<extra></extra>",
            text=[],
        )
    )


def _build_metric_figure(
    rows: List[Dict[str, object]],
    key: str,
    color: str,
    current_time: Optional[float],
    metric_label: str,
    interpreter,
    focus_time: Optional[float] = None,
    scale: float = 1.0,
) -> go.Figure:
    x_vals = [_safe_float(r.get("video_time")) for r in rows]
    y_vals = [_safe_float(r.get(key)) for r in rows]
    clean = [(x, y) for x, y in zip(x_vals, y_vals) if x is not None and y is not None]
    xs = [x for x, _ in clean]
    raw_ys = [y for _, y in clean]
    ys = [y * scale for y in raw_ys] if scale != 1.0 else raw_ys
    texts = [interpreter(y)[1] for y in raw_ys]

    fig = go.Figure()
    _add_glow_trace(fig, xs, ys, metric_label, color)
    if fig.data:
        fig.data[1].text = texts
    if current_time is not None:
        fig.add_vline(
            x=current_time,
            line_width=1,
            line_dash="solid",
            line_color="rgba(255, 255, 255, 0.5)",
        )
    if focus_time is not None:
        fig.add_vline(
            x=focus_time,
            line_width=2,
            line_dash="dot",
            line_color="rgba(255, 255, 255, 0.25)",
        )
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=170,
        margin=dict(l=10, r=10, t=16, b=24),
        showlegend=False,
        xaxis=dict(title="", showgrid=True, gridcolor="rgba(255,255,255,0.05)"),
        yaxis=dict(title="", showgrid=True, gridcolor="rgba(255,255,255,0.05)"),
    )
    return fig


def _empty_metric_figure(message: str) -> go.Figure:
    fig = go.Figure()
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=170,
        margin=dict(l=10, r=10, t=16, b=24),
    )
    fig.add_annotation(text=message, xref="paper", yref="paper", x=0.5, y=0.5, showarrow=False)
    return fig


def _nearest_row(rows: List[Dict[str, object]], target: Optional[float]) -> Optional[Dict[str, object]]:
    if target is None or not rows:
        return rows[-1] if rows else None
    best = None
    best_diff = float("inf")
    for row in rows:
        t_val = _safe_float(row.get("video_time"))
        if t_val is None:
            continue
        diff = abs(t_val - target)
        if best is None or diff < best_diff:
            best = row
            best_diff = diff
    return best


def _aggregate_scene_locked(history: Dict[str, List[object]], bucket_sec: float = 0.25) -> List[Dict[str, object]]:
    video_times = history.get("video_time", [])
    active_flags = history.get("video_active", [])
    xs = history.get("X", [])
    flows = history.get("Flow", [])
    qs = history.get("Q_vibe_focus", []) or history.get("Q_abs", [])
    hces = history.get("HCE", [])
    valids = history.get("valid", [])
    buckets: Dict[float, Dict[str, object]] = {}

    for idx, raw_time in enumerate(video_times):
        vtime = _safe_float(raw_time)
        if vtime is None:
            continue
        if idx < len(active_flags) and not bool(active_flags[idx]):
            continue
        key = math.floor(vtime / bucket_sec) * bucket_sec
        bucket = buckets.setdefault(
            key,
            {
                "video_time": key,
                "x_sum": 0.0,
                "flow_sum": 0.0,
                "q_sum": 0.0,
                "hce_sum": 0.0,
                "valid_count": 0,
                "n_samples": 0,
            },
        )
        if idx < len(xs):
            x_val = _safe_float(xs[idx])
            if x_val is not None:
                bucket["x_sum"] += x_val
        if idx < len(flows):
            flow_val = _safe_float(flows[idx])
            if flow_val is not None:
                bucket["flow_sum"] += flow_val
        if idx < len(qs):
            q_val = _safe_float(qs[idx])
            if q_val is not None:
                bucket["q_sum"] += q_val
        if idx < len(hces):
            h_val = _safe_float(hces[idx])
            if h_val is not None:
                bucket["hce_sum"] += h_val
        bucket["n_samples"] += 1
        if idx < len(valids) and bool(valids[idx]):
            bucket["valid_count"] += 1

    aggregated: List[Dict[str, object]] = []
    for key in sorted(buckets.keys()):
        bucket = buckets[key]
        n_samples = int(bucket["n_samples"])
        if n_samples <= 0:
            continue
        aggregated.append(
            {
                "video_time": bucket["video_time"],
                "x_mean": bucket["x_sum"] / n_samples,
                "flow_mean": bucket["flow_sum"] / n_samples,
                "q_mean": bucket["q_sum"] / n_samples,
                "hce_mean": bucket["hce_sum"] / n_samples,
                "valid_pct": (bucket["valid_count"] / n_samples) * 100.0,
                "n_samples": n_samples,
            }
        )
    return aggregated


def _slice_history(history: dict, span_s: float = 300.0) -> Tuple[List[int], dict]:
    t = history.get("t", [])
    if not t:
        return [], {}
    t_max = t[-1]
    cutoff = t_max - span_s
    idx = [i for i, tv in enumerate(t) if tv >= cutoff]
    if not idx:
        return [], {}

    def take(key):
        arr = history.get(key, [])
        return [arr[i] for i in idx if i < len(arr)]

    sliced = {k: take(k) for k in history.keys()}
    sliced["t"] = [t[i] for i in idx]
    return idx, sliced


def _compute_peaks(t: List[float], hce: List[object], threshold: float) -> List[dict]:
    peaks = []
    last_t = -999.0
    for tv, hv in zip(t, hce):
        try:
            h_val = float(hv)
        except Exception:
            continue
        if h_val < threshold:
            continue
        if tv - last_t < 4.0:
            continue
        peaks.append({"video_time": tv, "hce": h_val})
        last_t = tv
    return list(reversed(peaks[-8:]))


layout = dbc.Container(
    [
        dcc.Store(id="rd-subtitle-store", storage_type="session", data={"enabled": False}),
        html.Div(id="rd-subtitle-ack", style={"display": "none"}),
        dcc.Store(id="rd-metric-focus-store", storage_type="session"),
        dbc.Row(
            [
                dbc.Col(
                    [
                        html.Div(
                            [
                                html.Div("Director Module – Live Resonance Session", className="section-title"),
                                html.Div(
                                    "Live video playback synced with resonance metrics.",
                                    className="section-subtitle",
                                ),
                            ],
                            className="section-header",
                        ),
                        html.Div(
                            [
                                html.Div(
                                    [
                                        dbc.Button(
                                            "Fullscreen",
                                            id="rd-fullscreen-btn",
                                            className="glow-btn fullscreen-btn",
                                            n_clicks=0,
                                        ),
                                        dbc.Button(
                                            "Enable Subtitles",
                                            id="rd-subtitle-toggle",
                                            className="ghost-btn subtitle-toggle-btn",
                                            n_clicks=0,
                                        ),
                                    ],
                                    className="fullscreen-row",
                                ),
                                html.Video(
                                    id="rd-video",
                                    className="rd-video-player",
                                    controls=True,
                                    preload="metadata",
                                    children=[
                                        html.Track(
                                            id="rd-video-subs",
                                            kind="subtitles",
                                            src="",
                                            srcLang="en",
                                            label="English",
                                        )
                                    ],
                                ),
                                html.Div(id="rd-video-status", className="video-status"),
                            ],
                            className="video-shell glass-card",
                        ),
                        build_metric_orbs(),
                        html.Div(
                            [
                                dcc.Graph(id="rd-timeline-graph", config={"displayModeBar": False}),
                                html.Div(id="rd-hce-flare", className="hce-flare"),
                                html.Div(id="rd-validity-fog", className="validity-fog"),
                            ],
                            className="timeline-shell glass-card",
                        ),
                        html.Div(
                            [
                                html.Div("Annotations", className="section-title"),
                                html.Div(
                                    "Click the timeline to pin a note.",
                                    id="rd-annotation-target",
                                    className="annotation-target",
                                ),
                                dcc.Textarea(
                                    id="rd-annotation-input",
                                    className="annotation-input",
                                    placeholder="Add a note… (e.g. Felt chills here)",
                                    value="",
                                ),
                                html.Div(
                                    [
                                        dbc.Button(
                                            "Save Note",
                                            id="rd-annotation-save",
                                            className="glow-btn annotation-btn",
                                            n_clicks=0,
                                        ),
                                        dbc.Button(
                                            "Felt chills here",
                                            id="rd-annotation-quick-chills",
                                            className="ghost-btn",
                                            n_clicks=0,
                                        ),
                                        dbc.Button(
                                            "Goosebumps moment",
                                            id="rd-annotation-quick-goose",
                                            className="ghost-btn",
                                            n_clicks=0,
                                        ),
                                    ],
                                    className="annotation-actions",
                                ),
                                html.Div(id="rd-annotation-status", className="annotation-status"),
                                html.Div(id="rd-annotation-list", className="annotation-list-wrap"),
                            ],
                            className="annotation-panel glass-card",
                        ),
                        html.Div(
                            [
                                dbc.Button(
                                    "Export Resonance Track",
                                    id="rd-export-btn",
                                    className="glow-btn export-btn",
                                    n_clicks=0,
                                ),
                                html.Div(id="rd-export-status", className="export-status"),
                                html.Div("Export from Resonance Studio", className="export-status"),
                            ],
                            className="export-row",
                        ),
                    ],
                    md=8,
                ),
                dbc.Col(
                    [
                        html.Div(
                            dbc.Button(
                                "Hide Metrics",
                                id="rd-metric-toggle",
                                className="ghost-btn metric-toggle-btn",
                                n_clicks=0,
                            ),
                            className="metric-toggle-row",
                        ),
                        dbc.Collapse(
                            html.Div(
                                [
                                    html.Div("Scene-Locked Metrics", className="section-title"),
                                    html.Div(
                                        [
                                            html.Div(id="rd-playback-x-header", className="metric-header"),
                                            dcc.Graph(
                                                id="rd-playback-x-graph",
                                                config={"displayModeBar": False},
                                            ),
                                            html.Div(id="rd-playback-hce-header", className="metric-header"),
                                            dcc.Graph(
                                                id="rd-playback-hce-graph",
                                                config={"displayModeBar": False},
                                            ),
                                            html.Div(id="rd-playback-flow-header", className="metric-header"),
                                            dcc.Graph(
                                                id="rd-playback-flow-graph",
                                                config={"displayModeBar": False},
                                            ),
                                            html.Div(id="rd-playback-q-header", className="metric-header"),
                                            dcc.Graph(
                                                id="rd-playback-q-graph",
                                                config={"displayModeBar": False},
                                            ),
                                        ],
                                        className="metric-stack",
                                    ),
                                ],
                                className="glass-card",
                            ),
                            id="rd-metric-collapse",
                            is_open=True,
                        ),
                    ],
                    md=4,
                ),
            ],
            className="g-4",
        )
    ],
    fluid=True,
    className="page-container",
)


clientside_callback(
    """
    function(n, store) {
        const video = document.getElementById("rd-video");
        const data = Object.assign({}, store || {});
        if (!video) {
            return data;
        }
        data.currentTime = video.currentTime || 0;
        data.duration = video.duration || 0;
        data.paused = !!video.paused;
        data.readyState = video.readyState || 0;
        return data;
    }
    """,
    Output("rd-playback-store", "data", allow_duplicate=True),
    Input("rd-playback-interval", "n_intervals"),
    State("rd-playback-store", "data"),
    prevent_initial_call=True,
)


clientside_callback(
    """
    function(store, playback) {
        const video = document.getElementById("rd-video");
        const track = document.getElementById("rd-video-subs");
        if (!video || !track) {
            return "";
        }
        const enabled = !!(store && store.enabled);
        const hasSubs = !!(playback && playback.subtitle_src);
        track.dataset.rdEnabled = enabled ? "1" : "0";
        track.dataset.rdHasSubs = hasSubs ? "1" : "0";

        const applyMode = () => {
            const tracks = video.textTracks;
            if (!tracks) {
                return;
            }
            const wantEnabled = track.dataset.rdEnabled === "1";
            const wantSubs = track.dataset.rdHasSubs === "1";
            for (let i = 0; i < tracks.length; i += 1) {
                tracks[i].mode = "disabled";
            }
            if (!wantEnabled || !wantSubs) {
                return;
            }
            if (track.track) {
                track.track.mode = "showing";
                return;
            }
            if (tracks.length > 0) {
                tracks[0].mode = "showing";
            }
        };

        applyMode();
        if (!track.dataset.rdHooked) {
            track.dataset.rdHooked = "1";
            track.addEventListener("load", applyMode);
            video.addEventListener("loadedmetadata", applyMode);
        }
        return "";
    }
    """,
    Output("rd-subtitle-ack", "children"),
    Input("rd-subtitle-store", "data"),
    Input("rd-playback-store", "data"),
)


@callback(
    Output("rd-emit-store", "data"),
    Input("rd-playback-store", "data"),
    prevent_initial_call=True,
)
def sync_video_state(playback_store):
    if not playback_store:
        return no_update
    registry.state_engine.update_video_state(
        playback_store.get("currentTime"),
        playback_store.get("paused"),
        playback_store.get("readyState"),
    )
    return no_update


@callback(
    Output("rd-video", "src"),
    Output("rd-video-status", "children"),
    Input("rd-playback-store", "data"),
)
def update_video_src(playback_store):
    if not playback_store:
        return None, "No video loaded yet."
    src = playback_store.get("video_src")
    name = playback_store.get("filename")
    if not src:
        return None, "No video loaded yet."
    return src, f"Loaded: {name}" if name else "Video ready."


@callback(
    Output("rd-video-subs", "src"),
    Input("rd-playback-store", "data"),
)
def update_subtitle_src(playback_store):
    if not playback_store:
        return ""
    return playback_store.get("subtitle_src") or ""


@callback(
    Output("rd-subtitle-toggle", "children"),
    Output("rd-subtitle-toggle", "className"),
    Output("rd-subtitle-toggle", "disabled"),
    Input("rd-subtitle-store", "data"),
    Input("rd-playback-store", "data"),
)
def update_subtitle_ui(subtitle_store, playback_store):
    subtitle_store = subtitle_store or {}
    enabled = bool(subtitle_store.get("enabled"))
    subtitle_src = playback_store.get("subtitle_src") if playback_store else None
    if not subtitle_src:
        return "Subtitles: Unavailable", "ghost-btn subtitle-toggle-btn", True
    label = "Subtitles: On" if enabled else "Enable Subtitles"
    class_name = (
        "ghost-btn subtitle-toggle-btn is-active"
        if enabled
        else "ghost-btn subtitle-toggle-btn"
    )
    return label, class_name, False


@callback(
    Output("rd-subtitle-store", "data", allow_duplicate=True),
    Input("rd-subtitle-toggle", "n_clicks"),
    State("rd-subtitle-store", "data"),
    prevent_initial_call=True,
)
def toggle_subtitles(_n, subtitle_store):
    subtitle_store = subtitle_store or {"enabled": False}
    enabled = bool(subtitle_store.get("enabled"))
    subtitle_store["enabled"] = not enabled
    return subtitle_store


@callback(
    Output("rd-orb-x-value", "children"),
    Output("rd-orb-q-value", "children"),
    Output("rd-orb-hce-value", "children"),
    Output("rd-orb-x", "style"),
    Output("rd-orb-q", "style"),
    Output("rd-orb-hce", "style"),
    Output("rd-timeline-graph", "figure"),
    Output("rd-hce-flare", "style"),
    Output("rd-validity-fog", "style"),
    Output("rd-annotation-list", "children"),
    Input("rd-live-interval", "n_intervals"),
    State("rd-playback-store", "data"),
    State("rd-session-store", "data"),
)
def update_live_view(_n, playback_store, session_store):
    latest = registry.state_engine.get_latest() or {}
    history = registry.state_engine.get_history() or {}
    _, sliced = _slice_history(history, span_s=300.0)
    t = sliced.get("t", [])

    x_val = latest.get("X")
    q_val = latest.get("Q_vibe_focus") or latest.get("Q_abs")
    h_val = latest.get("HCE")

    x_level = _clamp((float(x_val) / 3.0) if x_val is not None else 0.0)
    q_level = _clamp((float(q_val) / 0.3) if q_val is not None else 0.0)
    h_level = _clamp((float(h_val) / 80.0) if h_val is not None else 0.0)

    orb_x_style = {"--orb-level": f"{x_level:.3f}"}
    orb_q_style = {"--orb-level": f"{q_level:.3f}"}
    orb_h_style = {"--orb-level": f"{h_level:.3f}"}

    playback_time = None
    duration = None
    if playback_store:
        playback_time = playback_store.get("currentTime")
        duration = playback_store.get("duration")

    aligned = False
    if session_store and t:
        eeg_t0 = float(session_store.get("eeg_t0") or 0.0)
        video_t0 = float(session_store.get("video_t0") or 0.0)
        t_aligned = [float(tv) - eeg_t0 + video_t0 for tv in t]
        sliced["t"] = t_aligned
        t = t_aligned
        aligned = True

    annotations = load_annotations()
    fig = make_timeline_figure(
        t,
        sliced,
        playback_time if aligned else None,
        annotations=annotations,
        q_scale=config.Q_DISPLAY_SCALE,
    )

    flare_style = {"display": "none"}
    fog_style = {"display": "none"}
    if playback_time is not None and duration:
        try:
            pct = max(0.0, min(100.0, (float(playback_time) / float(duration)) * 100.0))
        except Exception:
            pct = 0.0
        if h_val is not None and float(h_val) >= config.HCE_PEAK_THRESHOLD:
            flare_style = {"left": f"{pct:.2f}%"}
    validity = (latest.get("reliability") or {}).get("valid")
    if validity is False:
        fog_style = {"display": "block"}

    return (
        _fmt(x_val),
        _fmt(q_val, scale=config.Q_DISPLAY_SCALE),
        _fmt(h_val, scale=1.0),
        orb_x_style,
        orb_q_style,
        orb_h_style,
        fig,
        flare_style,
        fog_style,
        render_annotation_panel(annotations),
    )


@callback(
    Output("rd-metric-collapse", "is_open"),
    Output("rd-metric-toggle", "children"),
    Input("rd-metric-toggle", "n_clicks"),
    State("rd-metric-collapse", "is_open"),
)
def toggle_metric_panel(n_clicks, is_open):
    if not n_clicks:
        return True, "Hide Metrics"
    next_state = not is_open
    return next_state, "Hide Metrics" if next_state else "Show Metrics"


@callback(
    Output("rd-metric-focus-store", "data"),
    Input("rd-playback-x-graph", "clickData"),
    Input("rd-playback-q-graph", "clickData"),
    Input("rd-playback-hce-graph", "clickData"),
    Input("rd-playback-flow-graph", "clickData"),
    State("rd-metric-focus-store", "data"),
    prevent_initial_call=True,
)
def update_metric_focus(x_click, q_click, hce_click, flow_click, store):
    store = store or {}
    click_data = x_click or q_click or hce_click or flow_click
    if not click_data:
        return store
    point = (click_data.get("points") or [{}])[0]
    t_val = point.get("x")
    if t_val is None:
        return store
    store.update({"time": float(t_val)})
    return store


@callback(
    Output("rd-playback-x-header", "children"),
    Output("rd-playback-q-header", "children"),
    Output("rd-playback-hce-header", "children"),
    Output("rd-playback-flow-header", "children"),
    Output("rd-playback-x-graph", "figure"),
    Output("rd-playback-q-graph", "figure"),
    Output("rd-playback-hce-graph", "figure"),
    Output("rd-playback-flow-graph", "figure"),
    Input("rd-live-interval", "n_intervals"),
    State("rd-playback-store", "data"),
    State("rd-metric-focus-store", "data"),
)
def update_scene_locked_panel(_n, playback_store, focus_store):
    history = registry.state_engine.get_history() or {}
    scene_rows = _aggregate_scene_locked(history, bucket_sec=0.25)
    current_time = _safe_float((playback_store or {}).get("currentTime"))
    focus_time = _safe_float((focus_store or {}).get("time"))

    if not scene_rows:
        empty_header_x = _metric_header("X", None, "No data", "unknown")
        empty_header_q = _metric_header("Q", None, "No data", "unknown")
        empty_header_h = _metric_header("HCE", None, "No data", "unknown")
        empty_header_f = _metric_header("Resonance Flow", None, "No data", "unknown")
        empty_fig = _empty_metric_figure("No scene data yet")
        return empty_header_x, empty_header_q, empty_header_h, empty_header_f, empty_fig, empty_fig, empty_fig, empty_fig

    current_row = _nearest_row(scene_rows, current_time)
    x_val = _safe_float((current_row or {}).get("x_mean"))
    q_val = _safe_float((current_row or {}).get("q_mean"))
    h_val = _safe_float((current_row or {}).get("hce_mean"))
    f_val = _safe_float((current_row or {}).get("flow_mean"))

    x_label, _x_detail, x_level = _interpret_x(x_val)
    q_label, _q_detail, q_level = _interpret_q(q_val)
    h_label, _h_detail, h_level = _interpret_hce(h_val)
    f_label, _f_detail, f_level = _interpret_flow(f_val)

    x_header = _metric_header("X", x_val, x_label, x_level)
    q_header = _metric_header("Q", (q_val * config.Q_DISPLAY_SCALE) if q_val is not None else None, q_label, q_level)
    h_header = _metric_header("HCE", h_val, h_label, h_level)
    f_header = _metric_header("Resonance Flow", f_val, f_label, f_level)

    x_fig = _build_metric_figure(scene_rows, "x_mean", "#00f5ff", current_time, "X", _interpret_x, focus_time)
    q_fig = _build_metric_figure(
        scene_rows,
        "q_mean",
        "#ff4fd8",
        current_time,
        "Q",
        _interpret_q,
        focus_time,
        scale=config.Q_DISPLAY_SCALE,
    )
    h_fig = _build_metric_figure(scene_rows, "hce_mean", "#fff2d6", current_time, "HCE", _interpret_hce, focus_time)
    f_fig = _build_metric_figure(scene_rows, "flow_mean", "#ffd700", current_time, "Resonance Flow", _interpret_flow, focus_time)

    return x_header, q_header, h_header, f_header, x_fig, q_fig, h_fig, f_fig


@callback(
    Output("rd-annotation-store", "data"),
    Output("rd-annotation-target", "children"),
    Input("rd-timeline-graph", "clickData"),
    Input("rd-timeline-graph", "hoverData"),
    State("rd-session-store", "data"),
)
def capture_annotation_target(click_data, hover_data, session_store):
    triggered = ctx.triggered_prop_ids or {}
    if "rd-timeline-graph.clickData" in triggered:
        payload = click_data
    elif "rd-timeline-graph.hoverData" in triggered:
        payload = hover_data
    else:
        payload = click_data or hover_data
    if not payload:
        return {}, "Click the timeline to pin a note."
    point = (payload.get("points") or [{}])[0]
    t_val = point.get("x")
    y_val = point.get("y")
    if t_val is None:
        return {}, "Click the timeline to pin a note."
    msg = f"Annotating t={float(t_val):.2f}s"
    payload = {
        "t_session": float(t_val),
        "video_time": float(t_val),
        "y": y_val,
        "eeg_t0": (session_store or {}).get("eeg_t0"),
        "video_t0": (session_store or {}).get("video_t0"),
    }
    return payload, msg


@callback(
    Output("rd-annotation-input", "value", allow_duplicate=True),
    Input("rd-annotation-quick-chills", "n_clicks"),
    Input("rd-annotation-quick-goose", "n_clicks"),
    State("rd-annotation-input", "value"),
    prevent_initial_call=True,
)
def quick_note(chills_clicks, goose_clicks, current_val):
    if not ctx.triggered_id:
        return current_val
    if ctx.triggered_id == "rd-annotation-quick-chills":
        return "Felt chills here"
    if ctx.triggered_id == "rd-annotation-quick-goose":
        return "Goosebumps moment"
    return current_val


@callback(
    Output("rd-annotation-status", "children"),
    Output("rd-annotation-input", "value", allow_duplicate=True),
    Input("rd-annotation-save", "n_clicks"),
    State("rd-annotation-input", "value"),
    State("rd-annotation-store", "data"),
    State("rd-session-store", "data"),
    prevent_initial_call=True,
)
def save_annotation(_n, note, ann_store, session_store):
    if not note:
        return "Type a note before saving.", note
    if not ann_store:
        return "Click the timeline to pick a moment.", note
    latest = registry.state_engine.get_latest() or {}
    entry = build_annotation(
        note=note,
        t_session=ann_store.get("t_session"),
        video_time=ann_store.get("video_time"),
        metrics=latest,
    )
    append_annotation(entry)
    try:
        storage.insert_annotation(
            session_id=(session_store or {}).get("session_id"),
            ts=entry.get("ts_unix"),
            rel_sec=entry.get("t_session") or 0.0,
            video_time=entry.get("video_time"),
            note=note,
        )
    except Exception:
        pass
    return "Annotation saved.", ""


@callback(
    Output("rd-export-status", "children"),
    Output("rd-export-celebrate", "data", allow_duplicate=True),
    Input("rd-export-btn", "n_clicks"),
    prevent_initial_call=True,
)
def export_track(n_clicks):
    if not n_clicks:
        return "", None
    result = generate_exports(registry.playback_state.video_path)
    status = (
        f"Exported {result.get('rows', 0)} samples and {result.get('peaks', 0)} peaks. "
        "Files saved to resonance_sessions/current."
    )
    return status, time.time()


@callback(
    Output("rd-export-celebration", "className"),
    Input("rd-live-interval", "n_intervals"),
    State("rd-export-celebrate", "data"),
)
def update_export_fx(_n, celebrate_ts):
    if not celebrate_ts:
        return "export-celebration"
    try:
        active = time.time() - float(celebrate_ts) < 2.8
    except Exception:
        active = False
    return "export-celebration show" if active else "export-celebration"
