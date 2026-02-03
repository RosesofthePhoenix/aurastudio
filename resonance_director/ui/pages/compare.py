from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Tuple

import dash_bootstrap_components as dbc
import plotly.graph_objects as go
from dash import Input, Output, State, callback, dcc, html, no_update

from resonance_director import config
from resonance_director.engine import storage
from resonance_director.ui.pages import review as review_page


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
        data = __import__("json").loads(path.read_text(encoding="utf-8"))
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


def _add_line(fig: go.Figure, xs, ys, color: str, name: str, dash: Optional[str] = None) -> None:
    fig.add_trace(
        go.Scatter(
            x=xs,
            y=ys,
            mode="lines",
            line=dict(color=color, width=2, dash=dash),
            name=name,
            hovertemplate=f"{name}: %{{y:.3f}}<br>t=%{{x:.2f}}s<extra></extra>",
        )
    )


layout = dbc.Container(
    [
        html.Div("Compare Module – A/B Analysis", className="section-title"),
        html.Div("Overlay two sessions and compare Resonance Flow + Peaks.", className="section-subtitle"),
        html.Div(
            [
                html.Div("Cut A", className="summary-label"),
                dcc.Dropdown(
                    id="rd-compare-a",
                    options=[],
                    placeholder="Select session A…",
                    className="session-select",
                    clearable=False,
                ),
                html.Div("Cut B", className="summary-label"),
                dcc.Dropdown(
                    id="rd-compare-b",
                    options=[],
                    placeholder="Select session B…",
                    className="session-select",
                    clearable=False,
                ),
            ],
            className="glass-card compare-controls",
        ),
        html.Div(
            [dcc.Graph(id="rd-compare-graph", config={"displayModeBar": False})],
            className="glass-card",
        ),
        html.Div(
            [html.Div("Delta Stats", className="section-title"), html.Div(id="rd-compare-deltas", className="glass-card")],
            className="compare-deltas",
        ),
        dbc.Row(
            [
                dbc.Col(
                    [
                        html.Div("Cut A Peaks", className="section-title"),
                        html.Div(id="rd-compare-peaks-a", className="summary-peaks"),
                    ],
                    md=6,
                ),
                dbc.Col(
                    [
                        html.Div("Cut B Peaks", className="section-title"),
                        html.Div(id="rd-compare-peaks-b", className="summary-peaks"),
                    ],
                    md=6,
                ),
            ],
            className="g-4",
        ),
    ],
    fluid=True,
    className="page-container",
)


@callback(
    Output("rd-compare-a", "options"),
    Output("rd-compare-b", "options"),
    Output("rd-compare-a", "value"),
    Output("rd-compare-b", "value"),
    Input("url", "pathname"),
    State("rd-compare-a", "value"),
    State("rd-compare-b", "value"),
)
def refresh_compare_sessions(pathname, current_a, current_b):
    if pathname != "/compare":
        return no_update, no_update, no_update, no_update
    sessions = storage.list_sessions()
    options = [
        {"label": review_page._format_session_label(session), "value": session.get("session_id")}
        for session in sessions
        if session.get("session_id")
    ]
    values = {opt["value"] for opt in options}
    value_a = current_a if current_a in values else (options[0]["value"] if options else None)
    value_b = current_b if current_b in values else (options[1]["value"] if len(options) > 1 else value_a)
    return options, options, value_a, value_b


@callback(
    Output("rd-compare-graph", "figure"),
    Output("rd-compare-deltas", "children"),
    Output("rd-compare-peaks-a", "children"),
    Output("rd-compare-peaks-b", "children"),
    Input("rd-compare-a", "value"),
    Input("rd-compare-b", "value"),
    State("url", "pathname"),
)
def update_compare(a_id, b_id, pathname):
    if pathname != "/compare":
        return no_update, no_update, no_update, no_update
    if not a_id or not b_id:
        empty_fig = go.Figure()
        empty_fig.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
        return empty_fig, "Select two sessions to compare.", "", ""

    session_a = storage.get_session(a_id) or {}
    session_b = storage.get_session(b_id) or {}
    session_a = review_page._repair_session_paths(a_id, session_a)
    session_b = review_page._repair_session_paths(b_id, session_b)
    dir_a = Path(str(session_a.get("session_dir"))) if session_a.get("session_dir") else None
    dir_b = Path(str(session_b.get("session_dir"))) if session_b.get("session_dir") else None
    rows_a = _load_scene_locked_rows(dir_a)
    rows_b = _load_scene_locked_rows(dir_b)

    def series(rows, key):
        xs = [_safe_float(r.get("video_time")) for r in rows]
        ys = [_safe_float(r.get(key)) for r in rows]
        clean = [(x, y) for x, y in zip(xs, ys) if x is not None and y is not None]
        return [x for x, _ in clean], [y for _, y in clean]

    fig = go.Figure()
    for metric, color in [("x_mean", "#00f5ff"), ("q_mean", "#ff4fd8"), ("hce_mean", "#fff2d6"), ("flow_mean", "#ffd700")]:
        xs_a, ys_a = series(rows_a, metric)
        xs_b, ys_b = series(rows_b, metric)
        if metric == "flow_mean":
            label = "Resonance Flow"
        else:
            label = metric.replace("_mean", "").upper()
        if xs_a:
            _add_line(fig, xs_a, ys_a, color, f"{label} A", dash=None)
        if xs_b:
            _add_line(fig, xs_b, ys_b, color, f"{label} B", dash="dash")
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=320,
        margin=dict(l=10, r=10, t=20, b=20),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0.02),
        xaxis=dict(title="Time (s)"),
        yaxis=dict(title="Metric"),
    )

    def flow_stats(rows):
        flow_vals = [_safe_float(r.get("flow_mean")) for r in rows]
        flow_vals = [v for v in flow_vals if v is not None]
        avg_flow = sum(flow_vals) / len(flow_vals) if flow_vals else None
        peak_flow = max(flow_vals) if flow_vals else None
        segments = _flow_segments(rows)
        total_dwell = sum(end - start for start, end in segments)
        times = [_safe_float(r.get("video_time")) for r in rows]
        times = [t for t in times if t is not None]
        duration = max(times) if times else None
        dwell_pct = (total_dwell / duration) * 100.0 if duration else None
        score_norm = 10.0
        score_scale = min((avg_flow or 0.0) / score_norm, 1.0) if avg_flow is not None else 0.0
        score = (dwell_pct or 0.0) * score_scale if dwell_pct is not None else None
        return avg_flow, peak_flow, total_dwell, dwell_pct, score

    avg_a, peak_a, dwell_a, dwell_pct_a, score_a = flow_stats(rows_a)
    avg_b, peak_b, dwell_b, dwell_pct_b, score_b = flow_stats(rows_b)

    def delta(val_a, val_b, suffix=""):
        if val_a in (None, 0) or val_b is None:
            return "—"
        return f"{((val_b - val_a) / val_a) * 100:.1f}%{suffix}"

    hce_a = len(review_page._top_peaks_spaced(rows_a, "hce_mean", limit=6, min_gap=10.0))
    hce_b = len(review_page._top_peaks_spaced(rows_b, "hce_mean", limit=6, min_gap=10.0))

    ratio = (dwell_b / dwell_a) if dwell_a else None
    ratio_label = f"{ratio:.1f}×" if ratio is not None else "—"
    summary_line = f"Cut B sustains Resonance Flow {ratio_label} longer than Cut A."

    delta_panel = html.Div(
        [
            html.Div(summary_line, className="summary-subtitle"),
            html.Div(
                [
                    html.Div(f"Avg Resonance Flow Δ: {delta(avg_a, avg_b)}", className="review-line"),
                    html.Div(f"Peak Resonance Flow Δ: {delta(peak_a, peak_b)}", className="review-line"),
                    html.Div(f"Resonance Flow Dwell Δ: {delta(dwell_a, dwell_b)}", className="review-line"),
                    html.Div(f"Sustained Immersion Δ: {delta(score_a, score_b)}", className="review-line"),
                    html.Div(f"HCE Portal Count Δ: {delta(hce_a, hce_b)}", className="review-line"),
                ]
            ),
        ],
        className="compare-delta-panel",
    )

    video_a = _resolve_video_path(session_a)
    video_b = _resolve_video_path(session_b)
    peaks_a = review_page._build_review_peak_cards(
        rows_a,
        "hce_mean",
        "HCE",
        "#fff2d6",
        review_page._interpret_hce,
        "Peak Portal",
        asset_root=dir_a,
        video_path=video_a,
        generate_thumbs=True,
        generate_graphs=True,
        session_id=a_id,
        min_gap=10.0,
        cache_tag="compare-a",
    )
    peaks_b = review_page._build_review_peak_cards(
        rows_b,
        "hce_mean",
        "HCE",
        "#fff2d6",
        review_page._interpret_hce,
        "Peak Portal",
        asset_root=dir_b,
        video_path=video_b,
        generate_thumbs=True,
        generate_graphs=True,
        session_id=b_id,
        min_gap=10.0,
        cache_tag="compare-b",
    )

    return fig, delta_panel, peaks_a, peaks_b


__all__ = ["layout"]
