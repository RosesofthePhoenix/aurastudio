from __future__ import annotations

import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import re

import dash_bootstrap_components as dbc
from dash import Input, Output, State, callback, dcc, html, no_update

from resonance_director import config
from resonance_director.engine import storage
from resonance_director.utils.exports import write_scene_locked_aggregate
from resonance_director.utils.reels import build_reel


def _safe_float(value: object) -> Optional[float]:
    try:
        return float(value)
    except Exception:
        return None


def _load_scene_locked_rows(session_dir: Optional[Path]) -> List[Dict[str, object]]:
    if not session_dir:
        return []
    path = Path(session_dir) / "scene_locked.json"
    if not path.exists():
        return []
    try:
        payload = path.read_text(encoding="utf-8")
        data = __import__("json").loads(payload)
        return list(data.get("rows") or [])
    except Exception:
        return []


def _flow_segments(
    rows: List[Dict[str, object]],
    threshold: float = 4.0,
    min_sec: float = 10.0,
) -> List[Tuple[float, float]]:
    segments: List[Tuple[float, float]] = []
    if not rows:
        return segments
    in_seg = False
    start = None
    last_t = None
    for row in rows:
        t_val = _safe_float(row.get("video_time"))
        f_val = _safe_float(row.get("flow_mean"))
        if t_val is None or f_val is None:
            if in_seg and start is not None and last_t is not None:
                if last_t - start >= min_sec:
                    segments.append((start, last_t))
            in_seg = False
            start = None
            continue
        if f_val >= threshold:
            if not in_seg:
                in_seg = True
                start = t_val
        else:
            if in_seg and start is not None and t_val - start >= min_sec:
                segments.append((start, t_val))
            in_seg = False
            start = None
        last_t = t_val
    if in_seg and start is not None and last_t is not None:
        if last_t - start >= min_sec:
            segments.append((start, last_t))
    return segments


def _top_peaks_spaced(
    rows: List[Dict[str, object]],
    key: str,
    limit: int,
    min_gap: float,
) -> List[Dict[str, object]]:
    def score(row: Dict[str, object]) -> float:
        return _safe_float(row.get(key)) or float("-inf")

    sorted_rows = sorted(rows, key=score, reverse=True)
    selected: List[Dict[str, object]] = []
    for row in sorted_rows:
        val = _safe_float(row.get(key))
        if val is None:
            continue
        t_val = _safe_float(row.get("video_time"))
        if t_val is None:
            continue
        if any(abs(t_val - (_safe_float(r.get("video_time")) or 0.0)) < min_gap for r in selected):
            continue
        selected.append(row)
        if len(selected) >= limit:
            break
    return selected


def _resolve_video_path(session: Dict[str, object]) -> Optional[Path]:
    video_path = session.get("video_path")
    if video_path:
        candidate = Path(str(video_path))
        if candidate.exists():
            return candidate
    video_name = session.get("video_name") or (Path(str(video_path)).name if video_path else None)
    if video_name:
        candidate = config.RESONANCE_VIDEO_DIR / video_name
        if candidate.exists():
            return candidate
    return None


def _slugify(value: str) -> str:
    safe = re.sub(r"[^a-z0-9]+", "-", value.lower())
    return safe.strip("-") or "reel"


def _select_peak_times(
    rows: List[Dict[str, object]],
    mode: str,
    target_count: int,
    min_gap: float,
) -> List[Tuple[float, float]]:
    if not rows:
        return []
    if mode == "Resonance Flow Peaks":
        peaks = _top_peaks_spaced(rows, "flow_mean", target_count, min_gap)
        return [(float(p.get("video_time")), float(p.get("flow_mean") or 0.0)) for p in peaks]
    if mode == "X Peaks":
        peaks = _top_peaks_spaced(rows, "x_mean", target_count, min_gap)
        return [(float(p.get("video_time")), float(p.get("x_mean") or 0.0)) for p in peaks]
    if mode == "HCE Peaks":
        peaks = _top_peaks_spaced(rows, "hce_mean", target_count, min_gap)
        return [(float(p.get("video_time")), float(p.get("hce_mean") or 0.0)) for p in peaks]
    if mode == "Longest Resonance Flow Segments":
        segments = _flow_segments(rows)
        segments = sorted(segments, key=lambda seg: seg[1] - seg[0], reverse=True)
        times = []
        for start, end in segments[:target_count]:
            mid = (start + end) / 2.0
            times.append((mid, end - start))
        return times
    if mode == "Blend X + Flow":
        x_count = max(1, target_count // 2)
        flow_count = max(1, target_count - x_count)
        x_peaks = _top_peaks_spaced(rows, "x_mean", x_count, min_gap)
        flow_peaks = _top_peaks_spaced(rows, "flow_mean", flow_count, min_gap)
        return [
            (float(p.get("video_time")), float(p.get("x_mean") or 0.0)) for p in x_peaks
        ] + [
            (float(p.get("video_time")), float(p.get("flow_mean") or 0.0)) for p in flow_peaks
        ]
    if mode == "Blend X + HCE":
        x_count = max(1, target_count // 2)
        hce_count = max(1, target_count - x_count)
        x_peaks = _top_peaks_spaced(rows, "x_mean", x_count, min_gap)
        hce_peaks = _top_peaks_spaced(rows, "hce_mean", hce_count, min_gap)
        return [
            (float(p.get("video_time")), float(p.get("x_mean") or 0.0)) for p in x_peaks
        ] + [
            (float(p.get("video_time")), float(p.get("hce_mean") or 0.0)) for p in hce_peaks
        ]
    # Blend Resonance Flow + HCE
    flow_count = max(1, target_count // 2)
    hce_count = max(1, target_count - flow_count)
    flow_peaks = _top_peaks_spaced(rows, "flow_mean", flow_count, min_gap)
    hce_peaks = _top_peaks_spaced(rows, "hce_mean", hce_count, min_gap)
    combined = [
        (float(p.get("video_time")), float(p.get("flow_mean") or 0.0)) for p in flow_peaks
    ] + [(float(p.get("video_time")), float(p.get("hce_mean") or 0.0)) for p in hce_peaks]
    return combined


layout = dbc.Container(
    [
        html.Div("Reels Module – Chills & Trailers", className="section-title"),
        html.Div(
            "One-click resonance reel built from HCE + Resonance Flow peaks.",
            className="section-subtitle",
        ),
        html.Div(
            [
                html.Div("Session", className="summary-label"),
                dcc.Dropdown(
                    id="rd-reel-session",
                    options=[],
                    placeholder="Select a session…",
                    clearable=False,
                    className="session-select",
                ),
                html.Div("Selection Strategy", className="summary-label"),
                dcc.Dropdown(
                    id="rd-reel-mode",
                    options=[
                        {"label": "Blend Resonance Flow + HCE", "value": "Blend Resonance Flow + HCE"},
                        {"label": "Blend X + Flow", "value": "Blend X + Flow"},
                        {"label": "Blend X + HCE", "value": "Blend X + HCE"},
                        {"label": "Resonance Flow Peaks", "value": "Resonance Flow Peaks"},
                        {"label": "HCE Peaks", "value": "HCE Peaks"},
                        {"label": "X Peaks", "value": "X Peaks"},
                        {"label": "Longest Resonance Flow Segments", "value": "Longest Resonance Flow Segments"},
                    ],
                    value="Blend Resonance Flow + HCE",
                    clearable=False,
                    className="session-select",
                ),
                html.Div("Order", className="summary-label"),
                dcc.Dropdown(
                    id="rd-reel-order",
                    options=[
                        {"label": "Chronological", "value": "Chronological"},
                        {"label": "Intensity Ranked", "value": "Intensity"},
                    ],
                    value="Chronological",
                    clearable=False,
                    className="session-select",
                ),
                html.Div("Target Length", className="summary-label"),
                dcc.Dropdown(
                    id="rd-reel-target",
                    options=[
                        {"label": "Auto (use peaks)", "value": "auto"},
                        {"label": "90s", "value": 90},
                        {"label": "120s", "value": 120},
                    ],
                    value=120,
                    clearable=False,
                    className="session-select",
                ),
                html.Div("Clip Window (pre/post)", className="summary-label"),
                dcc.Dropdown(
                    id="rd-reel-window",
                    options=[
                        {"label": "10s + 10s", "value": 10},
                        {"label": "12s + 12s", "value": 12},
                        {"label": "15s + 15s", "value": 15},
                    ],
                    value=12,
                    clearable=False,
                    className="session-select",
                ),
                html.Div("Crossfade", className="summary-label"),
                dcc.Dropdown(
                    id="rd-reel-crossfade",
                    options=[
                        {"label": "On", "value": 0.6},
                        {"label": "Off", "value": 0.0},
                    ],
                    value=0.6,
                    clearable=False,
                    className="session-select",
                ),
                html.Div("Remaster Mode", className="summary-label"),
                dbc.Checklist(
                    options=[
                        {
                            "label": "Classic Remaster (longer clips, full-film pacing)",
                            "value": "on",
                        }
                    ],
                    value=[],
                    id="rd-reel-remaster",
                    switch=True,
                    className="remaster-toggle",
                ),
                dbc.Checklist(
                    options=[
                        {
                            "label": "Burn reel label into video",
                            "value": "on",
                        }
                    ],
                    value=[],
                    id="rd-reel-burn-label",
                    switch=True,
                    className="remaster-toggle",
                ),
                dbc.Button(
                    "Generate Resonance Reel",
                    id="rd-reel-generate",
                    className="glow-btn reel-generate-btn",
                    n_clicks=0,
                ),
                html.Div(id="rd-reel-status", className="session-status-text"),
            ],
            className="glass-card reel-controls",
        ),
        html.Div(
            [
                html.Div(id="rd-reel-type", className="reel-type-badge"),
                html.Video(
                    id="rd-reel-video",
                    className="rd-reel-video",
                    controls=True,
                    preload="metadata",
                ),
            ],
            className="video-shell glass-card",
        ),
    ],
    fluid=True,
    className="page-container",
)


@callback(
    Output("rd-reel-session", "options"),
    Output("rd-reel-session", "value"),
    Input("url", "pathname"),
    State("rd-reel-session", "value"),
)
def refresh_reel_sessions(pathname, current_value):
    if pathname != "/reels":
        return no_update, no_update
    sessions = storage.list_sessions()
    options = [
        {"label": session.get("video_name") or "Session", "value": session.get("session_id")}
        for session in sessions
        if session.get("session_id")
    ]
    values = {opt["value"] for opt in options}
    value = current_value if current_value in values else (options[0]["value"] if options else None)
    return options, value


@callback(
    Output("rd-reel-status", "children"),
    Output("rd-reel-video", "src"),
    Output("rd-reel-type", "children"),
    Input("rd-reel-generate", "n_clicks"),
    State("rd-reel-session", "value"),
    State("rd-reel-mode", "value"),
    State("rd-reel-order", "value"),
    State("rd-reel-target", "value"),
    State("rd-reel-window", "value"),
    State("rd-reel-crossfade", "value"),
    State("rd-reel-remaster", "value"),
    State("rd-reel-burn-label", "value"),
)
def generate_reel(
    n_clicks,
    session_id,
    mode,
    order,
    target_len,
    window_sec,
    crossfade_sec,
    remaster_mode,
    burn_label,
):
    if not n_clicks:
        return "", no_update, ""
    if not session_id:
        return "Select a session first.", no_update, ""
    session = storage.get_session(session_id)
    if not session:
        return "Session not found.", no_update, ""
    session_dir = session.get("session_dir")
    if not session_dir:
        return "Session directory not found.", no_update, ""
    session_dir = Path(str(session_dir))
    try:
        config.set_session_dir(session_dir)
    except Exception:
        pass
    if not (session_dir / "scene_locked.json").exists():
        try:
            write_scene_locked_aggregate(bucket_sec=0.25)
        except Exception:
            pass
    rows = _load_scene_locked_rows(session_dir)
    if not rows:
        return "No scene-locked data for this session.", no_update, ""
    video_path = _resolve_video_path(session)
    if not video_path or not video_path.exists():
        return "Video file not found for this session.", no_update, ""

    pre_sec = float(window_sec or 12)
    post_sec = float(window_sec or 12)
    clip_duration = pre_sec + post_sec
    min_gap = clip_duration

    target_is_auto = isinstance(target_len, str) and target_len.lower() == "auto"
    target_len_val = None if target_is_auto else int(target_len or 120)

    if remaster_mode:
        pre_sec = max(pre_sec, 18.0)
        post_sec = max(post_sec, 18.0)
        clip_duration = pre_sec + post_sec
        min_gap = clip_duration * 1.5
        if target_len_val is not None:
            target_len_val = max(target_len_val, 150)

    auto_max = 10
    target_count = (
        auto_max if target_len_val is None else max(1, int(round(target_len_val / clip_duration)))
    )

    times = _select_peak_times(rows, mode or "Blend Resonance Flow + HCE", target_count, min_gap)
    if not times:
        return "No peaks available for reel selection.", no_update, ""

    if target_len_val is None:
        target_count = len(times)
    else:
        target_count = min(target_count, len(times))

    if order == "Chronological":
        times = sorted(times, key=lambda item: item[0])
    else:
        times = sorted(times, key=lambda item: item[1], reverse=True)

    segments = []
    for t_val, _score in times[:target_count]:
        start = max(0.0, t_val - pre_sec)
        segments.append((start, clip_duration))

    reel_dir = session_dir / "review_assets" / "reels"
    reel_dir.mkdir(parents=True, exist_ok=True)
    strategy_tag = _slugify(
        f"{mode}_{order}_{target_len_val or 'auto'}_{int(window_sec or 12)}_{'remaster' if remaster_mode else 'std'}"
    )
    reel_name = f"resonance_reel_{strategy_tag}_{int(time.time())}.mp4"
    out_path = reel_dir / reel_name
    clip_dir = reel_dir / f"segments_{strategy_tag}"
    label_map = {
        "X Peaks": "High Attention Reel",
        "Resonance Flow Peaks": "Resonance Flow Reel",
        "HCE Peaks": "Chills Reel",
        "Blend X + Flow": "Balanced Reel: Attention + Hold",
        "Blend X + HCE": "Balanced Reel: Attention + Chills",
        "Blend Resonance Flow + HCE": "Balanced Reel: Hold + Chills",
        "Longest Resonance Flow Segments": "Longest Flow Segments",
    }
    reel_label = label_map.get(mode or "", "Resonance Reel")
    burn_text = reel_label if burn_label else None

    ok = build_reel(
        video_path=video_path,
        segments=segments,
        out_path=out_path,
        clip_dir=clip_dir,
        width=720,
        crossfade_sec=float(crossfade_sec or 0.0),
        text_overlay=burn_text,
    )
    if not ok:
        return "Reel generation failed.", no_update, ""
    query = f"?session_id={session_id}&cache={int(time.time())}"
    src = f"/resonance/export/review_assets/reels/{out_path.name}{query}"
    return f"Reel ready: {out_path.name}", src, reel_label


__all__ = ["layout"]
