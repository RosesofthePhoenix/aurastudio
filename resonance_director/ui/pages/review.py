import json
import math
import mimetypes
import re
import time
from datetime import datetime
from collections import deque
import threading
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import dash_bootstrap_components as dbc
import plotly.graph_objects as go
from dash import Input, Output, State, callback, clientside_callback, dcc, html, ctx, no_update

from resonance_director import config
from resonance_director.app_state import registry
from resonance_director.engine import storage
from resonance_director.ui.components.annotation_panel import render_annotation_panel
from resonance_director.ui.components.timeline_plot import make_timeline_figure
from resonance_director.utils.exports import generate_exports, load_state_rows, write_scene_locked_aggregate
from resonance_director.utils.video_thumbs import generate_thumbnail, generate_clip


_DEBUG_REVIEW_ONCE = {"done": False}
_THUMB_QUEUE = deque()
_THUMB_QUEUE_LOCK = threading.Lock()
_THUMB_WORKER_ACTIVE = {"running": False}
_THUMB_QUEUE_KEYS = set()
_PREVIEW_PRE_SEC = 12.0
_PREVIEW_POST_SEC = 12.0
_PREVIEW_CLIP_WIDTH = 480
_CLIP_QUEUE = deque()
_CLIP_QUEUE_LOCK = threading.Lock()
_CLIP_WORKER_ACTIVE = {"running": False}
_CLIP_QUEUE_KEYS = set()


def _safe_float(value: object) -> Optional[float]:
    try:
        return float(value)
    except Exception:
        return None


def _format_value(value: Optional[float], digits: int = 3, scale: float = 1.0) -> str:
    if value is None:
        return "—"
    return f"{value * scale:.{digits}f}"


def _format_time(seconds: Optional[float]) -> str:
    if seconds is None:
        return "—"
    total = int(max(0.0, seconds))
    mins = total // 60
    secs = total % 60
    return f"{mins}:{secs:02d}"


def _format_datetime(value: Optional[float]) -> str:
    if not value:
        return "—"
    try:
        return datetime.fromtimestamp(float(value)).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return "—"


def _format_session_label(session: Dict[str, object]) -> str:
    video_name = session.get("video_name") or Path(str(session.get("video_path") or "")).name or "Session"
    start_ts = _safe_float(session.get("start_ts") or session.get("created_at"))
    date_label = _format_datetime(start_ts)
    session_number = session.get("session_number")
    if session_number:
        return f"{video_name} — {date_label} — session {session_number}"
    return f"{video_name} — {date_label}"


def _preview_stat(label: str, value: str) -> html.Div:
    return html.Div(
        [
            html.Div(label, className="session-preview-label"),
            html.Div(value, className="session-preview-value"),
        ],
        className="session-preview-stat",
    )


def _clip_slug(video_path: Optional[Path]) -> str:
    if not video_path:
        return "preview"
    stem = Path(str(video_path)).stem
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", stem.strip().lower()).strip("_")
    return slug or "preview"


def _find_local_video(video_ref: Optional[str]) -> Optional[Path]:
    if not video_ref:
        return None
    name = Path(str(video_ref)).name
    candidate = config.RESONANCE_VIDEO_DIR / name
    if candidate.exists():
        return candidate
    name_lower = name.lower()
    try:
        for entry in config.RESONANCE_VIDEO_DIR.iterdir():
            if entry.is_file() and entry.name.lower() == name_lower:
                return entry
    except Exception:
        return None
    return None


def _repair_session_paths(session_id: Optional[str], session: Dict[str, object]) -> Dict[str, object]:
    if not session_id or not session:
        return session or {}
    session_dir_val = session.get("session_dir")
    if session_dir_val:
        local_candidate = config.RESONANCE_SESSIONS_RUNS_DIR / Path(str(session_dir_val)).name
        if local_candidate.exists() and str(local_candidate) != str(session_dir_val):
            storage.update_session_dir(session_id, str(local_candidate))
            session["session_dir"] = str(local_candidate)
    video_path_val = session.get("video_path")
    video_hint = session.get("video_name") or (Path(str(video_path_val)).name if video_path_val else None)
    local_video = _find_local_video(video_hint)
    if local_video and (not video_path_val or not Path(str(video_path_val)).exists() or str(local_video) != str(video_path_val)):
        storage.upsert_session_video(session_id, str(local_video))
        session["video_path"] = str(local_video)
    return session


def _session_query(session_id: Optional[str]) -> str:
    if not session_id:
        return ""
    return f"?session_id={session_id}"


def _cache_query(session_id: Optional[str], cache_tag: Optional[str]) -> str:
    params = []
    if session_id:
        params.append(f"session_id={session_id}")
    if cache_tag:
        params.append(f"cache={cache_tag}")
    return f"?{'&'.join(params)}" if params else ""


def _enqueue_thumbnail(video_path: Optional[Path], out_path: Path, t_sec: float, width: int = 260) -> None:
    if not video_path or not video_path.exists():
        return
    key = (str(out_path), float(t_sec), int(width))
    with _THUMB_QUEUE_LOCK:
        if key in _THUMB_QUEUE_KEYS:
            return
        _THUMB_QUEUE.append((video_path, out_path, float(t_sec), int(width), key))
        _THUMB_QUEUE_KEYS.add(key)
        if not _THUMB_WORKER_ACTIVE["running"]:
            _THUMB_WORKER_ACTIVE["running"] = True
            threading.Thread(target=_thumb_worker, daemon=True).start()


def _thumb_worker() -> None:
    while True:
        with _THUMB_QUEUE_LOCK:
            if not _THUMB_QUEUE:
                _THUMB_WORKER_ACTIVE["running"] = False
                return
            video_path, out_path, t_sec, width, key = _THUMB_QUEUE.popleft()
            _THUMB_QUEUE_KEYS.discard(key)
        if out_path.exists():
            continue
        try:
            generate_thumbnail(video_path, out_path, t_sec, width=width)
        except Exception:
            continue


def _enqueue_preview_clip(
    video_path: Optional[Path],
    out_path: Path,
    peak_time: float,
    pre_sec: float = _PREVIEW_PRE_SEC,
    post_sec: float = _PREVIEW_POST_SEC,
    width: int = _PREVIEW_CLIP_WIDTH,
) -> None:
    if not video_path or not video_path.exists():
        return
    if out_path.exists():
        return
    start = max(0.0, float(peak_time) - float(pre_sec))
    duration = max(0.1, float(pre_sec) + float(post_sec))
    key = (str(out_path), float(start), float(duration), int(width))
    with _CLIP_QUEUE_LOCK:
        if key in _CLIP_QUEUE_KEYS:
            return
        _CLIP_QUEUE.append((video_path, out_path, start, duration, int(width), key))
        _CLIP_QUEUE_KEYS.add(key)
        if not _CLIP_WORKER_ACTIVE["running"]:
            _CLIP_WORKER_ACTIVE["running"] = True
            threading.Thread(target=_clip_worker, daemon=True).start()


def _clip_worker() -> None:
    while True:
        with _CLIP_QUEUE_LOCK:
            if not _CLIP_QUEUE:
                _CLIP_WORKER_ACTIVE["running"] = False
                return
            video_path, out_path, start, duration, width, key = _CLIP_QUEUE.popleft()
            _CLIP_QUEUE_KEYS.discard(key)
        if out_path.exists():
            continue
        try:
            generate_clip(video_path, out_path, start, duration, width=width)
        except Exception:
            continue


def _apply_session_config(session_id: Optional[str]) -> Dict[str, object]:
    if not session_id:
        return {}
    session = storage.get_session(session_id)
    if not session:
        return {}
    session = _repair_session_paths(session_id, session)
    session_dir = session.get("session_dir")
    if session_dir:
        try:
            config.set_session_dir(Path(session_dir))
        except Exception:
            pass
    video_path = session.get("video_path")
    if video_path:
        vp = Path(video_path)
        if vp.exists():
            registry.playback_state.video_path = vp
            registry.playback_state.video_mimetype = (
                mimetypes.guess_type(str(vp))[0] or "video/mp4"
            )
    return session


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


def _scene_locked_path(session_dir: Optional[Path]) -> Path:
    if session_dir:
        return Path(session_dir) / "scene_locked.json"
    return config.RESONANCE_SCENE_LOCKED_PATH


def _load_scene_locked_rows(
    session_dir: Optional[Path] = None,
) -> Tuple[List[Dict[str, object]], Optional[float]]:
    path = _scene_locked_path(session_dir)
    if not path.exists():
        return [], None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return [], None
    return payload.get("rows", []) or [], _safe_float(payload.get("bucket_sec"))


def _load_annotations_for_session(session_dir: Optional[Path]) -> List[Dict[str, object]]:
    if session_dir:
        path = Path(session_dir) / "annotations.json"
    else:
        path = config.RESONANCE_ANNOTATIONS_PATH
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    return list(payload.get("annotations", []) or [])


def _maybe_write_scene_locked(session_dir: Optional[Path], bucket_sec: float = 0.25) -> None:
    path = _scene_locked_path(session_dir)
    if path.exists():
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            if payload.get("rows"):
                return
        except Exception:
            pass
    try:
        write_scene_locked_aggregate(bucket_sec=bucket_sec)
    except Exception:
        pass


def _debug_review_once(
    selected_session_id: Optional[str],
    session_id: Optional[str],
    summary: Dict[str, object],
    session_dir: Optional[Path],
    scene_rows: List[Dict[str, object]],
    bucket_sec: Optional[float],
) -> None:
    if _DEBUG_REVIEW_ONCE["done"]:
        return
    _DEBUG_REVIEW_ONCE["done"] = True
    try:
        path = _scene_locked_path(session_dir)
        path_exists = path.exists()
        size = path.stat().st_size if path_exists else 0
        mtime = path.stat().st_mtime if path_exists else 0.0
        parse_ok = False
        rows_len = None
        payload_bucket = None
        if path_exists:
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
                parse_ok = True
                rows_len = len(payload.get("rows") or [])
                payload_bucket = payload.get("bucket_sec")
            except Exception:
                parse_ok = False
        print(
            "[review-debug] selected_session_id="
            f"{selected_session_id} session_id={session_id} "
            f"summary_keys={list(summary.keys()) if summary else []} "
            f"session_dir={str(session_dir) if session_dir else None} "
            f"path={str(path)} exists={path_exists} size={size} mtime={mtime:.3f} "
            f"json_ok={parse_ok} payload_rows={rows_len} payload_bucket={payload_bucket} "
            f"rows_loaded={len(scene_rows)} bucket={bucket_sec} "
            f"config_scene_path={config.RESONANCE_SCENE_LOCKED_PATH}"
        )
    except Exception as exc:
        print(f"[review-debug] failed to log debug info: {exc}")


def _weighted_mean(rows: List[Dict[str, object]], key: str) -> Optional[float]:
    total = 0.0
    count = 0
    for row in rows:
        val = _safe_float(row.get(key))
        n_samples = int(row.get("n_samples") or 0)
        if val is None or n_samples <= 0:
            continue
        total += val * n_samples
        count += n_samples
    return (total / count) if count else None


def _overall_valid_pct(rows: List[Dict[str, object]]) -> Optional[float]:
    valid_total = 0.0
    count = 0
    for row in rows:
        n_samples = int(row.get("n_samples") or 0)
        if n_samples <= 0:
            continue
        valid_pct = _safe_float(row.get("valid_pct"))
        if valid_pct is None:
            continue
        valid_total += (valid_pct / 100.0) * n_samples
        count += n_samples
    return (valid_total / count) * 100.0 if count else None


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
            if in_seg:
                if start is not None and t_val - start >= min_sec:
                    segments.append((start, t_val))
            in_seg = False
            start = None
        last_t = t_val
    if in_seg and start is not None and last_t is not None:
        if last_t - start >= min_sec:
            segments.append((start, last_t))
    return segments


def _top_peaks(rows: List[Dict[str, object]], key: str, limit: int = 5) -> List[Dict[str, object]]:
    def score(row: Dict[str, object]) -> float:
        return _safe_float(row.get(key)) or float("-inf")

    sorted_rows = sorted(rows, key=score, reverse=True)
    return [r for r in sorted_rows if _safe_float(r.get(key)) is not None][:limit]


def _top_peaks_spaced(
    rows: List[Dict[str, object]],
    key: str,
    limit: int = 5,
    min_gap: Optional[float] = None,
) -> List[Dict[str, object]]:
    if not min_gap or min_gap <= 0:
        return _top_peaks(rows, key, limit=limit)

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


def _resolve_video_path() -> Optional[Path]:
    video_path = registry.playback_state.video_path
    if video_path and video_path.exists():
        return video_path
    session_id = registry.state_engine.get_session_id()
    summary = storage.export_session_summary(session_id)
    video_ref = summary.get("video_path") if summary else None
    if video_ref:
        path = Path(video_ref)
        if path.exists():
            return path
    return None


def _write_peak_graph(
    out_path: Path,
    rows: List[Dict[str, object]],
    metric_key: str,
    color: str,
    peak_time: float,
    peak_value: float,
    window_s: float = 6.0,
    width: int = 340,
    height: int = 170,
    value_scale: float = 1.0,
) -> None:
    if out_path.exists():
        return
    window_rows = [
        r
        for r in rows
        if _safe_float(r.get("video_time")) is not None
        and abs(_safe_float(r.get("video_time")) - peak_time) <= window_s
    ]
    if not window_rows:
        return
    xs = [_safe_float(r.get("video_time")) for r in window_rows]
    ys = [_safe_float(r.get(metric_key)) for r in window_rows]
    clean = [(x, y) for x, y in zip(xs, ys) if x is not None and y is not None]
    if not clean:
        return
    xs = [x for x, _ in clean]
    ys = [y for _, y in clean]
    graph_ys = [y * value_scale for y in ys] if value_scale != 1.0 else ys
    marker_val = peak_value * value_scale if value_scale != 1.0 else peak_value
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=xs, y=graph_ys, mode="lines", line=dict(color=color, width=2)))
    fig.add_trace(
        go.Scatter(
            x=[peak_time],
            y=[marker_val],
            mode="markers",
            marker=dict(color=color, size=6, line=dict(width=1, color="#ffffff")),
        )
    )
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=height,
        width=width,
        margin=dict(l=10, r=10, t=10, b=10),
        xaxis=dict(showgrid=False, showticklabels=False),
        yaxis=dict(showgrid=False, showticklabels=False),
        showlegend=False,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fig.write_image(str(out_path))
    except Exception:
        pass


def _build_peak_graph_figure(
    rows: List[Dict[str, object]],
    metric_key: str,
    color: str,
    peak_time: float,
    peak_value: float,
    window_s: float = 6.0,
    width: int = 240,
    height: int = 136,
    value_scale: float = 1.0,
) -> go.Figure:
    window_rows = [
        r
        for r in rows
        if _safe_float(r.get("video_time")) is not None
        and abs(_safe_float(r.get("video_time")) - peak_time) <= window_s
    ]
    xs = [_safe_float(r.get("video_time")) for r in window_rows]
    ys = [_safe_float(r.get(metric_key)) for r in window_rows]
    clean = [(x, y) for x, y in zip(xs, ys) if x is not None and y is not None]
    if not clean:
        return _empty_metric_figure("No data")
    xs = [x for x, _ in clean]
    ys = [y for _, y in clean]
    graph_ys = [y * value_scale for y in ys] if value_scale != 1.0 else ys
    marker_val = peak_value * value_scale if value_scale != 1.0 else peak_value
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=xs, y=graph_ys, mode="lines", line=dict(color=color, width=2)))
    fig.add_trace(
        go.Scatter(
            x=[peak_time],
            y=[marker_val],
            mode="markers",
            marker=dict(color=color, size=6, line=dict(width=1, color="#ffffff")),
        )
    )
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=height,
        width=width,
        margin=dict(l=10, r=10, t=10, b=10),
        xaxis=dict(showgrid=False, showticklabels=False),
        yaxis=dict(showgrid=False, showticklabels=False),
        showlegend=False,
    )
    return fig


def _build_summary_timeline_figure(
    xs: List[float],
    ys: List[float],
    color: str,
    peak_time: Optional[float],
    peak_value: Optional[float],
    width: int = 240,
    height: int = 136,
) -> go.Figure:
    if not xs or not ys:
        return _empty_metric_figure("No data")
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", line=dict(color=color, width=2), hoverinfo="skip"))
    if peak_time is not None:
        fig.add_vline(
            x=peak_time,
            line_width=1,
            line_dash="solid",
            line_color="rgba(255, 255, 255, 0.6)",
        )
        if peak_value is not None:
            fig.add_trace(
                go.Scatter(
                    x=[peak_time],
                    y=[peak_value],
                    mode="markers",
                    marker=dict(color=color, size=6, line=dict(width=1, color="#ffffff")),
                    hoverinfo="skip",
                )
            )
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=height,
        width=width,
        margin=dict(l=8, r=8, t=8, b=8),
        showlegend=False,
        xaxis=dict(showgrid=True, showticklabels=False, zeroline=False, fixedrange=True),
        yaxis=dict(showgrid=True, showticklabels=False, zeroline=False, fixedrange=True),
    )
    return fig


def _build_peak_cards(
    rows: List[Dict[str, object]],
    metric_key: str,
    metric_label: str,
    color: str,
    interpreter,
    badge_label: str,
    peaks: Optional[List[Dict[str, object]]] = None,
    thumb_width: int = 300,
    large_thumb: bool = False,
    asset_root: Optional[Path] = None,
    video_path: Optional[Path] = None,
    generate_thumbs: bool = True,
    generate_graphs: bool = True,
    session_id: Optional[str] = None,
    value_scale: float = 1.0,
) -> List[html.Div]:
    peaks = peaks or _top_peaks(rows, metric_key, limit=5)
    if not peaks:
        return [html.Div("No peaks yet.", className="summary-peak-empty")]
    asset_root = asset_root or config.RESONANCE_SESSIONS_CURRENT_DIR
    video_path = video_path or _resolve_video_path()
    report_dir = asset_root / "report_assets"
    thumb_dir = report_dir / "thumbs"
    graph_dir = report_dir / "graphs"
    thumb_dir.mkdir(parents=True, exist_ok=True)
    graph_dir.mkdir(parents=True, exist_ok=True)

    cards = []
    for idx, peak in enumerate(peaks):
        peak_time = _safe_float(peak.get("video_time")) or 0.0
        peak_value = _safe_float(peak.get(metric_key)) or 0.0
        label, detail, level = interpreter(peak_value)
        thumb_path = thumb_dir / f"report_{metric_label.lower()}_{idx:02d}_thumb.png"
        graph_path = graph_dir / f"report_{metric_label.lower()}_{idx:02d}_graph.png"
        if generate_thumbs and video_path and video_path.exists() and not thumb_path.exists():
            try:
                generate_thumbnail(video_path, thumb_path, peak_time, width=thumb_width)
            except Exception:
                pass
        if generate_graphs:
            _write_peak_graph(graph_path, rows, metric_key, color, peak_time, peak_value, value_scale=value_scale)

        query = _session_query(session_id)
        thumb_src = (
            f"/resonance/export/report_assets/thumbs/{thumb_path.name}{query}"
            if thumb_path.exists()
            else ""
        )
        graph_src = ""
        graph_valid = graph_path.exists()
        if graph_valid:
            try:
                graph_valid = graph_path.stat().st_size > 0
            except Exception:
                graph_valid = False
        if graph_valid:
            graph_src = f"/resonance/export/report_assets/graphs/{graph_path.name}{query}"
        if graph_src:
            graph_node = html.Img(src=graph_src, className="pdf-peak-graph")
        else:
            graph_height = 190 if large_thumb else 170
            graph_fig = _build_peak_graph_figure(
                rows,
                metric_key,
                color,
                peak_time,
                peak_value,
                window_s=6.0,
                width=300,
                height=graph_height,
                value_scale=value_scale,
            )
            graph_node = dcc.Graph(
                figure=graph_fig,
                config={"displayModeBar": False},
                className="pdf-peak-graph",
                style={"width": "100%", "height": f"{graph_height}px"},
            )

        card_class = f"pdf-peak-card level-{level}"
        if large_thumb:
            card_class += " hce-card"
        cards.append(
            html.Div(
                [
                    html.Div(
                        [
                            html.Div(f"{metric_label} Peak", className="pdf-peak-title"),
                            html.Div(badge_label, className=f"pdf-peak-badge level-{level}"),
                        ],
                        className="pdf-peak-header",
                    ),
                    html.Div(
                        [
                            html.Img(src=thumb_src, className="pdf-peak-thumb"),
                            graph_node,
                        ],
                        className="pdf-peak-body",
                    ),
                    html.Div(
                        f"{_format_time(peak_time)} · {metric_label}={_format_value(peak_value, scale=value_scale)}",
                        className="pdf-peak-meta",
                    ),
                    html.Div(f"{label} — {detail}", className="pdf-peak-detail"),
                ],
                className=card_class,
            )
        )
    return cards


def _build_preview_shell(
    thumb_node,
    clip_src: str,
    shell_class: str,
    preview_key: Optional[str] = None,
) -> html.Div:
    children = [thumb_node]
    if clip_src:
        children.append(
            html.Video(
                className="preview-thumb-video",
                muted=True,
                loop=True,
                preload="none",
                **{"data-preview-src": clip_src},
            )
        )
    shell_kwargs = {"data-preview-shell": "1"}
    if preview_key:
        shell_kwargs["key"] = preview_key
        shell_kwargs["data-preview-key"] = preview_key
    return html.Div(
        children,
        className=f"preview-thumb-shell {shell_class}",
        **shell_kwargs,
    )


def _build_review_peak_cards(
    rows: List[Dict[str, object]],
    metric_key: str,
    metric_label: str,
    color: str,
    interpreter,
    badge_label: str,
    asset_root: Optional[Path] = None,
    video_path: Optional[Path] = None,
    generate_thumbs: bool = True,
    generate_graphs: bool = True,
    session_id: Optional[str] = None,
    min_gap: Optional[float] = None,
    cache_tag: Optional[str] = None,
    value_scale: float = 1.0,
) -> List[html.Div]:
    peaks = _top_peaks_spaced(rows, metric_key, limit=5, min_gap=min_gap)
    if not peaks:
        return [html.Div("No peaks yet.", className="summary-peak-empty")]
    asset_root = asset_root or config.RESONANCE_SESSIONS_CURRENT_DIR
    video_path = video_path or _resolve_video_path()
    clip_slug = _clip_slug(video_path)
    asset_dir = asset_root / "review_assets"
    thumb_dir = asset_dir / "thumbs"
    graph_dir = asset_dir / "graphs"
    clip_dir = asset_dir / "clips"
    thumb_dir.mkdir(parents=True, exist_ok=True)
    graph_dir.mkdir(parents=True, exist_ok=True)
    clip_dir.mkdir(parents=True, exist_ok=True)
    xs_vals = [_safe_float(r.get("video_time")) for r in rows]
    ys_vals = [_safe_float(r.get(metric_key)) for r in rows]
    clean = [(x, y) for x, y in zip(xs_vals, ys_vals) if x is not None and y is not None]
    xs = [x for x, _ in clean]
    ys = [y for _, y in clean]
    graph_ys = [y * value_scale for y in ys] if value_scale != 1.0 else ys

    cards: List[html.Div] = []
    for idx, peak in enumerate(peaks):
        peak_time = _safe_float(peak.get("video_time")) or 0.0
        peak_value = _safe_float(peak.get(metric_key)) or 0.0
        label, detail, level = interpreter(peak_value)
        bucket = int(round(float(peak_time)))
        thumb_path = thumb_dir / f"review_{metric_label.lower()}_t{bucket:06d}_thumb.png"
        clip_path = clip_dir / f"preview_{clip_slug}_t{bucket:06d}_a1.mp4"

        if generate_thumbs:
            _enqueue_thumbnail(video_path, thumb_path, peak_time, width=260)
            _enqueue_preview_clip(video_path, clip_path, peak_time)

        query = _cache_query(session_id, cache_tag)
        thumb_src = (
            f"/resonance/export/review_assets/thumbs/{thumb_path.name}{query}"
            if thumb_path.exists()
            else ""
        )
        clip_src = (
            f"/resonance/export/review_assets/clips/{clip_path.name}{query}"
            if video_path and video_path.exists()
            else ""
        )
        thumb_node = (
            html.Img(src=thumb_src, className="summary-peak-thumb preview-thumb-image")
            if thumb_src
            else html.Div(className="summary-peak-thumb preview-thumb-placeholder")
        )
        preview_key = f"{session_id or 'session'}-{metric_label.lower()}-{bucket}"
        preview_shell = _build_preview_shell(
            thumb_node,
            clip_src,
            "summary-peak-thumb-shell",
            preview_key=preview_key,
        )
        if generate_graphs:
            peak_scaled = peak_value * value_scale if value_scale != 1.0 else peak_value
            graph_fig = _build_summary_timeline_figure(
                xs,
                graph_ys,
                color,
                peak_time,
                peak_scaled,
                width=240,
                height=136,
            )
            graph_node = dcc.Graph(
                figure=graph_fig,
                config={"displayModeBar": False},
                className="summary-peak-graph",
                style={"width": "240px", "height": "136px"},
            )
        else:
            graph_node = html.Div(className="summary-peak-graph")

        cards.append(
            html.Div(
                [
                    html.Div(
                        [
                            preview_shell,
                            graph_node,
                            html.Div(
                                [
                                    html.Div(
                                        f"{metric_label}: {_format_value(peak_value, scale=value_scale)} at {_format_time(peak_time)} — {label}",
                                        className="summary-peak-title",
                                    ),
                                    html.Div(badge_label, className=f"summary-peak-badge level-{level}"),
                                    html.Div(detail, className="summary-peak-detail"),
                                ],
                                className="summary-peak-info",
                            ),
                        ],
                        className="summary-peak-row",
                    )
                ],
                className=f"summary-peak-card level-{level}",
            )
        )
    return cards


def _build_side_peak_cards(
    rows: List[Dict[str, object]],
    metric_key: str,
    metric_label: str,
    color: str,
    interpreter,
    badge_label: str,
    asset_root: Optional[Path],
    video_path: Optional[Path],
    session_id: Optional[str],
    min_gap: Optional[float],
    cache_tag: Optional[str],
    limit: int = 8,
    value_scale: float = 1.0,
) -> html.Div:
    peaks = _top_peaks_spaced(rows, metric_key, limit=limit, min_gap=min_gap)
    if not peaks:
        return html.Div("No peaks yet.", className="summary-peak-empty")

    asset_root = asset_root or config.RESONANCE_SESSIONS_CURRENT_DIR
    clip_slug = _clip_slug(video_path)
    asset_dir = asset_root / "review_assets"
    thumb_dir = asset_dir / "thumbs"
    clip_dir = asset_dir / "clips"
    thumb_dir.mkdir(parents=True, exist_ok=True)
    clip_dir.mkdir(parents=True, exist_ok=True)

    xs_vals = [_safe_float(r.get("video_time")) for r in rows]
    ys_vals = [_safe_float(r.get(metric_key)) for r in rows]
    clean = [(x, y) for x, y in zip(xs_vals, ys_vals) if x is not None and y is not None]
    xs = [x for x, _ in clean]
    ys = [y for _, y in clean]
    graph_ys = [y * value_scale for y in ys] if value_scale != 1.0 else ys

    cards: List[html.Div] = []
    for peak in peaks:
        peak_time = _safe_float(peak.get("video_time")) or 0.0
        peak_value = _safe_float(peak.get(metric_key)) or 0.0
        label, detail, level = interpreter(peak_value)

        bucket = int(round(float(peak_time)))
        thumb_path = thumb_dir / f"side_{metric_label.lower()}_t{bucket:06d}_thumb.png"
        clip_path = clip_dir / f"preview_{clip_slug}_t{bucket:06d}_a1.mp4"
        _enqueue_thumbnail(video_path, thumb_path, peak_time, width=180)
        _enqueue_preview_clip(video_path, clip_path, peak_time)

        query = _cache_query(session_id, cache_tag)
        thumb_src = (
            f"/resonance/export/review_assets/thumbs/{thumb_path.name}{query}"
            if thumb_path.exists()
            else ""
        )
        clip_src = (
            f"/resonance/export/review_assets/clips/{clip_path.name}{query}"
            if video_path and video_path.exists()
            else ""
        )
        thumb_node = (
            html.Img(src=thumb_src, className="side-peak-thumb preview-thumb-image")
            if thumb_src
            else html.Div(className="side-peak-thumb preview-thumb-placeholder")
        )
        preview_key = f"{session_id or 'session'}-{metric_label.lower()}-{bucket}"
        preview_shell = _build_preview_shell(
            thumb_node,
            clip_src,
            "side-peak-thumb-shell",
            preview_key=preview_key,
        )

        peak_scaled = peak_value * value_scale if value_scale != 1.0 else peak_value
        graph_fig = _build_summary_timeline_figure(
            xs,
            graph_ys,
            color,
            peak_time,
            peak_scaled,
            width=180,
            height=96,
        )
        graph_node = dcc.Graph(
            figure=graph_fig,
            config={"displayModeBar": False},
            className="side-peak-graph",
            style={"width": "180px", "height": "96px"},
        )

        cards.append(
            html.Div(
                [
                    html.Div(
                        [
                            preview_shell,
                            graph_node,
                            html.Div(
                                [
                                    html.Div(
                                        f"{metric_label}: {_format_value(peak_value, scale=value_scale)} at {_format_time(peak_time)} — {label}",
                                        className="side-peak-title",
                                    ),
                                    html.Div(
                                        badge_label if badge_label else label,
                                        className=f"summary-peak-badge level-{level}",
                                    ),
                                    html.Div(detail, className="side-peak-detail"),
                                ],
                                className="side-peak-info",
                            ),
                        ],
                        className="side-peak-row",
                    )
                ],
                className=f"side-peak-card level-{level}",
            )
        )

    return html.Div(cards, className="side-peak-list")


def _metric_header(metric: str, value: Optional[float], label: str, level: str) -> html.Div:
    return html.Div(
        [
            html.Div(metric, className="metric-name"),
            html.Div(_format_value(value), className="metric-value"),
            html.Div(label, className=f"metric-badge metric-{metric.lower()} level-{level}"),
        ],
        className="metric-header",
    )


def _build_metric_figure(
    rows: List[Dict[str, object]],
    key: str,
    color: str,
    current_time: Optional[float],
    metric_label: str,
    interpreter,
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
    fig.add_trace(
        go.Scatter(
            x=xs,
            y=ys,
            mode="lines",
            line=dict(color=color, width=2),
            text=texts,
            hovertemplate=f"t=%{{x:.2f}}s<br>{metric_label}=%{{y:.3f}}<br>%{{text}}<extra></extra>",
        )
    )
    if current_time is not None:
        fig.add_vline(
            x=current_time,
            line_width=1,
            line_dash="solid",
            line_color="rgba(255, 255, 255, 0.5)",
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


layout = dbc.Container(
    [
        dcc.Interval(id="rd-review-interval", interval=500, n_intervals=0),
        dcc.Store(id="rd-review-playback-store", storage_type="session"),
        dcc.Store(id="rd-preview-audio-store", storage_type="session", data={"enabled": False}),
        html.Div(id="rd-preview-audio-flag", style={"display": "none"}, **{"data-enabled": "0"}),
        html.Div(id="rd-review-scrub-ack", style={"display": "none"}),
        dbc.Row(
            [
                dbc.Col(
                    [
                        html.Div("Review Module – Resonance Analysis", className="section-title"),
                        html.Div(
                            "Explore resonance tracks, peaks, and Flow analysis.",
                            className="section-subtitle",
                        ),
                        html.Div(
                            [
                                html.Div("Session Selector", className="section-title"),
                                dcc.Dropdown(
                                    id="rd-session-select",
                                    options=[],
                                    placeholder="Select a session…",
                                    className="session-select",
                                    clearable=False,
                                ),
                                html.Div(id="rd-session-select-status", className="session-status-text"),
                                html.Div(
                                    [
                                        html.Div("Preview Audio", className="preview-audio-label"),
                                        html.Button(
                                            "Enable Preview Audio",
                                            id="rd-preview-audio-toggle",
                                            className="ghost-btn preview-audio-btn",
                                            n_clicks=0,
                                        ),
                                        html.Div(
                                            "Click once to allow audio on hover.",
                                            className="preview-audio-hint",
                                        ),
                                    ],
                                    className="preview-audio-control",
                                ),
                                html.Div(
                                    [
                                        html.Div("Minimum Peak Spacing", className="peak-spacing-label"),
                                        dcc.Dropdown(
                                            id="rd-peak-spacing",
                                            options=[
                                                {"label": "5s", "value": 5},
                                                {"label": "10s", "value": 10},
                                                {"label": "15s", "value": 15},
                                                {"label": "30s", "value": 30},
                                                {"label": "60s", "value": 60},
                                            ],
                                            value=10,
                                            clearable=False,
                                            className="peak-spacing-select",
                                        ),
                                        html.Div(
                                            "Spacing between top peaks (prevents clustering).",
                                            className="peak-spacing-hint",
                                        ),
                                    ],
                                    className="peak-spacing-control",
                                ),
                            ],
                            className="glass-card session-select-card",
                        ),
                        html.Div(
                            [
                                html.Div("Session Preview", className="section-title"),
                                html.Div(
                                    "Select a session to preview.",
                                    id="rd-session-preview",
                                    className="glass-card session-preview-card",
                                ),
                            ],
                            className="session-preview-block",
                        ),
                        html.Div(
                            [
                                html.Div(id="rd-review-report-title", className="report-title"),
                                html.Div(id="rd-review-summary", className="glass-card review-card"),
                            ],
                            className="review-report-block",
                        ),
                        html.Div(
                            [
                                html.Video(
                                    id="rd-review-video",
                                    className="rd-review-video",
                                    controls=True,
                                    preload="auto",
                                ),
                                html.Div(id="rd-review-video-status", className="video-status"),
                            ],
                            className="video-shell glass-card",
                        ),
                        html.Div(
                            [
                                dcc.Graph(id="rd-review-timeline", config={"displayModeBar": False}),
                                dcc.Slider(
                                    id="rd-review-slider",
                                    min=0,
                                    max=1,
                                    step=0.25,
                                    value=0,
                                    updatemode="mouseup",
                                    className="review-slider",
                                ),
                            ],
                            id="rd-review-timeline-wrap",
                            className="timeline-shell glass-card",
                        ),
                        html.Div(
                            [
                                html.Div("Hover Preview", className="section-title"),
                                html.Div(
                                    [
                                        html.Img(id="rd-review-thumb", className="review-thumb"),
                                        html.Div(id="rd-review-thumb-label", className="review-thumb-label"),
                                    ],
                                    className="review-thumb-shell glass-card",
                                ),
                            ],
                            className="review-preview",
                        ),
                        html.Div(
                            [
                                html.Div(
                                    [
                                        dbc.Button(
                                            "Export Resonance Track",
                                            id="rd-review-export-btn",
                                            className="glow-btn export-btn",
                                            n_clicks=0,
                                        ),
                                        dbc.Button(
                                            "Export Review as PDF",
                                            id="rd-review-export-pdf-btn",
                                            className="glow-btn export-btn",
                                            n_clicks=0,
                                        ),
                                    ],
                                    className="export-row review-export-row",
                                ),
                                html.Div(id="rd-review-export-status", className="export-status"),
                                html.Div(id="rd-review-export-pdf-status", className="export-status"),
                                html.A(
                                    "Download resonance_track.csv",
                                    href="/resonance/export/resonance_track.csv",
                                    className="export-link",
                                ),
                                html.A(
                                    "Download resonance_plot.png",
                                    href="/resonance/export/resonance_plot.png",
                                    className="export-link",
                                ),
                                html.Div("Export from Resonance Studio", className="export-status"),
                            ],
                            className="export-links",
                        ),
                        html.Div(
                            [
                                html.Div(
                                    [
                                        html.Div(
                                            id="rd-review-pdf-report-title",
                                            className="report-title",
                                        ),
                                        html.Div(
                                            id="rd-review-summary-pdf",
                                            className="glass-card review-card",
                                        ),
                                    ],
                                    id="rd-review-pdf-page-1",
                                    className="review-report-block pdf-page",
                                ),
                                html.Div(id="rd-review-pdf-x", className="pdf-page"),
                                html.Div(id="rd-review-pdf-q", className="pdf-page"),
                                html.Div(id="rd-review-pdf-hce-a", className="pdf-page"),
                                html.Div(id="rd-review-pdf-hce-b", className="pdf-page"),
                            ],
                            id="rd-review-pdf-root",
                            className="pdf-capture",
                        ),
                    ],
                    md=8,
                ),
                dbc.Col(
                    [
                        html.Div("Scene-Locked Metrics", className="section-title"),
                        html.Div(
                            [
                                html.Div(id="rd-review-x-header", className="metric-header"),
                                dcc.Graph(id="rd-review-x-graph", config={"displayModeBar": False}),
                                html.Div(id="rd-review-q-header", className="metric-header"),
                                dcc.Graph(id="rd-review-q-graph", config={"displayModeBar": False}),
                                html.Div(id="rd-review-hce-header", className="metric-header"),
                                dcc.Graph(id="rd-review-hce-graph", config={"displayModeBar": False}),
                                html.Div(id="rd-review-flow-header", className="metric-header"),
                                dcc.Graph(id="rd-review-flow-graph", config={"displayModeBar": False}),
                            ],
                            id="rd-review-metric-stack",
                            className="glass-card metric-stack",
                        ),
                        dbc.Tabs(
                            [
                                dbc.Tab(
                                    html.Div(
                                        [
                                            dbc.Tabs(
                                                [
                                                    dbc.Tab(label="HCE", tab_id="hce"),
                                                    dbc.Tab(label="Resonance Flow", tab_id="flow"),
                                                    dbc.Tab(label="Q", tab_id="q"),
                                                    dbc.Tab(label="X", tab_id="x"),
                                                ],
                                                id="rd-review-peaks-metric",
                                                active_tab="hce",
                                                className="peak-metric-tabs",
                                            ),
                                            html.Div(id="rd-review-peaks-content", className="peak-panel"),
                                        ],
                                        className="peak-panel-wrap",
                                    ),
                                    label="Peaks",
                                    tab_id="review-peaks",
                                ),
                                dbc.Tab(
                                    html.Div(id="rd-review-annotations", className="annotation-list-wrap"),
                                    label="Annotations",
                                    tab_id="review-annotations",
                                ),
                            ],
                            id="rd-review-tabs",
                            active_tab="review-peaks",
                            className="review-tabs",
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


@callback(
    Output("rd-session-select", "options"),
    Output("rd-session-select", "value"),
    Input("url", "pathname"),
    State("rd-session-select", "value"),
)
def refresh_session_options(pathname, current_value):
    if pathname != "/review":
        return no_update, no_update
    sessions = storage.list_sessions()
    options = [
        {"label": _format_session_label(session), "value": session.get("session_id")}
        for session in sessions
        if session.get("session_id")
    ]
    values = {opt["value"] for opt in options}
    value = current_value if current_value in values else (options[0]["value"] if options else None)
    return options, value


@callback(
    Output("rd-session-select-status", "children"),
    Input("rd-session-select", "value"),
    State("url", "pathname"),
)
def update_session_status(session_id, pathname):
    if pathname != "/review":
        return no_update
    if not session_id:
        return "No sessions found yet."
    session = storage.get_session(session_id)
    label = _format_session_label(session) if session else "Session not found."
    return f"Viewing: {label}"


@callback(
    Output("rd-session-preview", "children"),
    Input("rd-session-select", "value"),
    State("url", "pathname"),
)
def update_session_preview(session_id, pathname):
    if pathname != "/review":
        return no_update
    if not session_id:
        return "Select a session to preview."

    summary = _apply_session_config(session_id) if session_id else {}
    if not summary and session_id:
        summary = storage.export_session_summary(session_id)
    if summary:
        summary = _repair_session_paths(session_id, summary)

    session_dir = None
    if summary:
        session_dir_val = summary.get("session_dir")
        if session_dir_val:
            session_dir = Path(str(session_dir_val))
    if not session_dir and session_id:
        session_meta = storage.get_session(session_id)
        session_dir_val = session_meta.get("session_dir") if session_meta else None
        if session_dir_val:
            session_dir = Path(str(session_dir_val))

    scene_rows, _bucket = _load_scene_locked_rows(session_dir)
    avg_hce = _weighted_mean(scene_rows, "hce_mean") if scene_rows else None
    peak_row = None
    if scene_rows:
        peak_row = max(
            scene_rows,
            key=lambda row: _safe_float(row.get("hce_mean")) or float("-inf"),
        )
    top_peak_val = _safe_float(peak_row.get("hce_mean")) if peak_row else None
    top_peak_time = _safe_float(peak_row.get("video_time")) if peak_row else None

    video_path = None
    if summary:
        video_ref = summary.get("video_path")
        if video_ref:
            candidate = Path(str(video_ref))
            if candidate.exists():
                video_path = candidate
    if not video_path:
        video_path = _resolve_video_path()

    cover_time = top_peak_time if top_peak_time is not None else 10.0
    asset_root = session_dir or config.RESONANCE_SESSIONS_CURRENT_DIR
    thumb_dir = asset_root / "review_assets" / "thumbs"
    thumb_dir.mkdir(parents=True, exist_ok=True)
    clip_slug = _clip_slug(video_path)
    thumb_path = thumb_dir / f"session_cover_{session_id}_{clip_slug}.png"
    if video_path and video_path.exists():
        _enqueue_thumbnail(video_path, thumb_path, cover_time, width=320)

    query = _cache_query(session_id, f"cover{int(cover_time)}")
    thumb_src = (
        f"/resonance/export/review_assets/thumbs/{thumb_path.name}{query}"
        if thumb_path.exists()
        else ""
    )
    thumb_node = (
        html.Img(src=thumb_src, className="session-preview-thumb")
        if thumb_src
        else html.Div(className="session-preview-thumb placeholder")
    )

    date_label = _format_datetime(summary.get("start_ts") or summary.get("created_at")) if summary else "—"
    avg_hce_label = _format_value(avg_hce) if avg_hce is not None else "—"
    if top_peak_val is not None and top_peak_time is not None:
        peak_label = f"{_format_value(top_peak_val)} at {_format_time(top_peak_time)}"
    else:
        peak_label = "—"

    stats = html.Div(
        [
            _preview_stat("Date", date_label),
            _preview_stat("Avg HCE", avg_hce_label),
            _preview_stat("Top HCE", peak_label),
        ],
        className="session-preview-stats",
    )

    return html.Div([thumb_node, stats], className="session-preview-body")


@callback(
    Output("rd-preview-audio-store", "data"),
    Input("rd-preview-audio-toggle", "n_clicks"),
    State("rd-preview-audio-store", "data"),
    prevent_initial_call=True,
)
def toggle_preview_audio(_n, store):
    enabled = bool((store or {}).get("enabled"))
    return {"enabled": not enabled}


@callback(
    Output("rd-preview-audio-toggle", "children"),
    Output("rd-preview-audio-toggle", "className"),
    Output("rd-preview-audio-flag", "data-enabled"),
    Input("rd-preview-audio-store", "data"),
)
def update_preview_audio_ui(store):
    enabled = bool((store or {}).get("enabled"))
    label = "Preview Audio: On" if enabled else "Enable Preview Audio"
    class_name = "ghost-btn preview-audio-btn is-active" if enabled else "ghost-btn preview-audio-btn"
    return label, class_name, "1" if enabled else "0"


@callback(
    Output("rd-review-report-title", "children"),
    Output("rd-review-pdf-report-title", "children"),
    Output("rd-review-summary", "children"),
    Output("rd-review-summary-pdf", "children"),
    Output("rd-review-annotations", "children"),
    Input("url", "pathname"),
    Input("rd-session-select", "value"),
    Input("rd-peak-spacing", "value"),
)
def update_review(pathname, selected_session_id, peak_spacing):
    if pathname != "/review":
        return (no_update,) * 5
    session_id = selected_session_id or registry.state_engine.get_session_id()
    summary = _apply_session_config(session_id) if session_id else {}
    if not summary and session_id:
        summary = storage.export_session_summary(session_id)
    session_dir = None
    if summary:
        session_dir_val = summary.get("session_dir")
        if session_dir_val:
            session_dir = Path(str(session_dir_val))
    if not session_dir and session_id:
        session_meta = storage.get_session(session_id)
        session_dir_val = session_meta.get("session_dir") if session_meta else None
        if session_dir_val:
            session_dir = Path(str(session_dir_val))
    _maybe_write_scene_locked(session_dir, bucket_sec=0.25)
    asset_root = session_dir or config.RESONANCE_SESSIONS_CURRENT_DIR
    video_path_obj = None
    if summary:
        video_ref = summary.get("video_path")
        if video_ref:
            candidate = Path(str(video_ref))
            if candidate.exists():
                video_path_obj = candidate
    report_title = "Resonance Studio Session Report"
    if summary:
        start_ts = _safe_float(summary.get("start_ts"))
        video_label_path = summary.get("video_path") or "—"
        video_name = (
            Path(str(video_label_path)).name if video_label_path not in ("—", None, "") else "—"
        )
        report_title = f"Resonance Studio Session Report — {video_name}"
        meta = html.Div(
            [
                html.Div(f"Session ID: {summary.get('session_id')}", className="review-line"),
                html.Div(f"Date: {_format_datetime(start_ts)}", className="review-line"),
                html.Div(f"Video: {video_name}", className="review-line"),
            ],
            className="summary-meta",
        )
    else:
        meta = html.Div("No session summary yet.", className="review-line")

    scene_rows, _bucket = _load_scene_locked_rows(session_dir)
    _debug_review_once(selected_session_id, session_id, summary, session_dir, scene_rows, _bucket)
    spacing_sec = _safe_float(peak_spacing) or 10.0
    spacing_tag = f"gap{int(spacing_sec)}"
    if scene_rows:
        avg_x = _weighted_mean(scene_rows, "x_mean")
        avg_q = _weighted_mean(scene_rows, "q_mean")
        avg_hce = _weighted_mean(scene_rows, "hce_mean")
        avg_flow = _weighted_mean(scene_rows, "flow_mean")
        valid_pct = _overall_valid_pct(scene_rows)
        generate_thumbs = True
        generate_graphs = True
        flow_segments = _flow_segments(scene_rows, threshold=4.0, min_sec=10.0)
        flow_peaks = _top_peaks_spaced(scene_rows, "flow_mean", limit=5, min_gap=spacing_sec)
        flow_peak_count = len(flow_peaks)
        flow_peak_val = _safe_float(flow_peaks[0].get("flow_mean")) if flow_peaks else None
        flow_vals = [_safe_float(row.get("flow_mean")) for row in scene_rows]
        flow_vals = [val for val in flow_vals if val is not None]
        peak_flow = max(flow_vals) if flow_vals else None
        times = [_safe_float(row.get("video_time")) for row in scene_rows]
        times = [val for val in times if val is not None]
        total_duration = max(times) if times else None
        total_dwell = sum(end - start for start, end in flow_segments)
        dwell_pct = (total_dwell / total_duration) * 100.0 if total_duration else None
        longest_seg = max(flow_segments, key=lambda seg: seg[1] - seg[0]) if flow_segments else None
        avg_flow_duration = (total_dwell / len(flow_segments)) if flow_segments else None
        score_norm = 10.0
        score_scale = min((avg_flow or 0.0) / score_norm, 1.0) if avg_flow is not None else 0.0
        immersion_score = (dwell_pct or 0.0) * score_scale if dwell_pct is not None else None

        summary_grid = html.Div(
            [
                html.Div(
                    [html.Div("Average X", className="summary-label"), html.Div(_format_value(avg_x), className="summary-value")],
                    className="summary-card",
                ),
                html.Div(
                    [
                        html.Div("Average Q", className="summary-label"),
                        html.Div(_format_value(avg_q, scale=config.Q_DISPLAY_SCALE), className="summary-value"),
                    ],
                    className="summary-card",
                ),
                html.Div(
                    [html.Div("Average HCE", className="summary-label"), html.Div(_format_value(avg_hce), className="summary-value")],
                    className="summary-card",
                ),
                html.Div(
                    [html.Div("Average Resonance Flow", className="summary-label"), html.Div(_format_value(avg_flow), className="summary-value")],
                    className="summary-card",
                ),
                html.Div(
                    [
                        html.Div("Sustained Immersion", className="summary-label"),
                        html.Div(f"{immersion_score:.0f}" if immersion_score is not None else "—", className="summary-value"),
                    ],
                    className="summary-card",
                ),
                html.Div(
                    [
                        html.Div("Valid Windows", className="summary-label"),
                        html.Div(f"{valid_pct:.0f}%" if valid_pct is not None else "—", className="summary-value"),
                    ],
                    className="summary-card",
                ),
            ],
            className="summary-grid",
        )

        if longest_seg:
            longest_label = f"{_format_time(longest_seg[1] - longest_seg[0])} at {_format_time(longest_seg[0])}"
        else:
            longest_label = "—"
        dwell_label = (
            f"{_format_time(total_dwell)} ({dwell_pct:.0f}%)" if dwell_pct is not None else "—"
        )
        avg_dur_label = _format_time(avg_flow_duration) if avg_flow_duration is not None else "—"
        mean_peak_label = (
            f"{_format_value(avg_flow)} / {_format_value(peak_flow)}"
            if avg_flow is not None or peak_flow is not None
            else "—"
        )
        flow_peaks_label = (
            f"{flow_peak_count} · top {_format_value(flow_peak_val)}"
            if flow_peak_count
            else "—"
        )
        flow_summary = html.Div(
            [
                html.Div("Resonance Flow Analysis", className="summary-subtitle"),
                html.Div(
                    [
                        html.Div(
                            [
                                html.Div("Longest Resonance Flow", className="summary-label"),
                                html.Div(longest_label, className="summary-value"),
                            ],
                            className="summary-card",
                        ),
                        html.Div(
                            [
                                html.Div("Resonance Flow Dwell", className="summary-label"),
                                html.Div(dwell_label, className="summary-value"),
                            ],
                            className="summary-card",
                        ),
                        html.Div(
                            [
                                html.Div("Avg Resonance Flow Duration", className="summary-label"),
                                html.Div(avg_dur_label, className="summary-value"),
                            ],
                            className="summary-card",
                        ),
                        html.Div(
                            [
                                html.Div("Mean / Peak Resonance Flow", className="summary-label"),
                                html.Div(mean_peak_label, className="summary-value"),
                            ],
                            className="summary-card",
                        ),
                        html.Div(
                            [
                                html.Div("Resonance Flow Peaks", className="summary-label"),
                                html.Div(flow_peaks_label, className="summary-value"),
                            ],
                            className="summary-card",
                        ),
                    ],
                    className="summary-grid",
                ),
            ],
            className="flow-summary",
        )

        peak_sections = [
            html.Div(
                [
                    html.Div("Top HCE Peaks", className="summary-subtitle"),
                    html.Div(
                        _build_review_peak_cards(
                            scene_rows,
                            "hce_mean",
                            "HCE",
                            "#fff2d6",
                            _interpret_hce,
                            "Transcendent Peak",
                            asset_root=asset_root,
                            video_path=video_path_obj,
                            generate_thumbs=generate_thumbs,
                            generate_graphs=generate_graphs,
                            session_id=session_id,
                            min_gap=spacing_sec,
                            cache_tag=spacing_tag,
                        ),
                        className="summary-peak-cards",
                    ),
                ],
                className="summary-peak-group",
            ),
            html.Div(
                [
                    html.Div("Top Resonance Flow Peaks", className="summary-subtitle"),
                    html.Div(
                        _build_review_peak_cards(
                            scene_rows,
                            "flow_mean",
                            "Resonance Flow",
                            "#ffd700",
                            _interpret_flow,
                            "Resonance Flow",
                            asset_root=asset_root,
                            video_path=video_path_obj,
                            generate_thumbs=generate_thumbs,
                            generate_graphs=generate_graphs,
                            session_id=session_id,
                            min_gap=spacing_sec,
                            cache_tag=spacing_tag,
                        ),
                        className="summary-peak-cards",
                    ),
                ],
                className="summary-peak-group flow-peak-group",
            ),
            html.Div(
                [
                    html.Div("Top X Peaks", className="summary-subtitle"),
                    html.Div(
                        _build_review_peak_cards(
                            scene_rows,
                            "x_mean",
                            "X",
                            "#00f5ff",
                            _interpret_x,
                            "Peak Attention",
                            asset_root=asset_root,
                            video_path=video_path_obj,
                            generate_thumbs=generate_thumbs,
                            generate_graphs=generate_graphs,
                            session_id=session_id,
                            min_gap=spacing_sec,
                            cache_tag=spacing_tag,
                        ),
                        className="summary-peak-cards",
                    ),
                ],
                className="summary-peak-group",
            ),
            html.Div(
                [
                    html.Div("Top Q Peaks", className="summary-subtitle"),
                    html.Div(
                        _build_review_peak_cards(
                            scene_rows,
                            "q_mean",
                            "Q",
                            "#ff4fd8",
                            _interpret_q,
                            "Deep Resonance",
                            asset_root=asset_root,
                            video_path=video_path_obj,
                            generate_thumbs=generate_thumbs,
                            generate_graphs=generate_graphs,
                            session_id=session_id,
                            min_gap=spacing_sec,
                            value_scale=config.Q_DISPLAY_SCALE,
                            cache_tag=spacing_tag,
                        ),
                        className="summary-peak-cards",
                    ),
                ],
                className="summary-peak-group",
            ),
        ]
        peaks_summary = html.Div(peak_sections, className="summary-peaks")
    else:
        summary_grid = html.Div("Scene-locked data not available yet.", className="summary-empty")
        flow_summary = html.Div("", className="summary-peaks")
        peaks_summary = html.Div("", className="summary-peaks")

    content = html.Div([meta, summary_grid, flow_summary, peaks_summary], className="summary-stack")

    annotations = _load_annotations_for_session(session_dir)
    annotations_panel = render_annotation_panel(annotations)
    return report_title, report_title, content, content, annotations_panel


@callback(
    Output("rd-review-peaks-content", "children"),
    Input("url", "pathname"),
    Input("rd-session-select", "value"),
    Input("rd-review-peaks-metric", "active_tab"),
    Input("rd-peak-spacing", "value"),
)
def update_review_peaks_panel(pathname, selected_session_id, metric_tab, peak_spacing):
    if pathname != "/review":
        return no_update
    session_id = selected_session_id or registry.state_engine.get_session_id()
    summary = _apply_session_config(session_id) if session_id else {}
    session_dir = None
    if summary:
        session_dir_val = summary.get("session_dir")
        if session_dir_val:
            session_dir = Path(str(session_dir_val))
    if not session_dir and session_id:
        session_meta = storage.get_session(session_id)
        session_dir_val = session_meta.get("session_dir") if session_meta else None
        if session_dir_val:
            session_dir = Path(str(session_dir_val))
    _maybe_write_scene_locked(session_dir, bucket_sec=0.25)
    scene_rows, _bucket = _load_scene_locked_rows(session_dir)
    if not scene_rows:
        return html.Div("No scene data yet.", className="summary-empty")

    spacing_sec = _safe_float(peak_spacing) or 10.0
    metric_tab = metric_tab or "hce"
    cache_tag = f"gap{int(spacing_sec)}-{metric_tab}"
    video_path = None
    if summary:
        video_ref = summary.get("video_path")
        if video_ref:
            candidate = Path(str(video_ref))
            if candidate.exists():
                video_path = candidate
    if not video_path:
        video_path = _resolve_video_path()

    if metric_tab == "x":
        return _build_side_peak_cards(
            scene_rows,
            "x_mean",
            "X",
            "#00f5ff",
            _interpret_x,
            "Peak Attention",
            asset_root=session_dir,
            video_path=video_path,
            session_id=session_id,
            min_gap=spacing_sec,
            cache_tag=cache_tag,
            limit=8,
        )
    if metric_tab == "q":
        return _build_side_peak_cards(
            scene_rows,
            "q_mean",
            "Q",
            "#ff4fd8",
            _interpret_q,
            "Deep Resonance",
            asset_root=session_dir,
            video_path=video_path,
            session_id=session_id,
            min_gap=spacing_sec,
            cache_tag=cache_tag,
            limit=8,
            value_scale=config.Q_DISPLAY_SCALE,
        )
    if metric_tab == "flow":
        return _build_side_peak_cards(
            scene_rows,
            "flow_mean",
            "Resonance Flow",
            "#ffd700",
            _interpret_flow,
            "Resonance Flow",
            asset_root=session_dir,
            video_path=video_path,
            session_id=session_id,
            min_gap=spacing_sec,
            cache_tag=cache_tag,
            limit=8,
        )
    return _build_side_peak_cards(
        scene_rows,
        "hce_mean",
        "HCE",
        "#fff2d6",
        _interpret_hce,
        "Peak Portal",
        asset_root=session_dir,
        video_path=video_path,
        session_id=session_id,
        min_gap=spacing_sec,
        cache_tag=cache_tag,
        limit=8,
    )


clientside_callback(
    """
    function(n, store) {
        const video = document.getElementById("rd-review-video");
        const data = Object.assign({}, store || {});
        if (!video) {
            return data;
        }
        data.currentTime = video.currentTime || 0;
        data.duration = video.duration || 0;
        data.paused = !!video.paused;
        return data;
    }
    """,
    Output("rd-review-playback-store", "data"),
    Input("rd-review-interval", "n_intervals"),
    State("rd-review-playback-store", "data"),
)

clientside_callback(
    """
    function(store, currentMax) {
        if (!store) {
            return [window.dash_clientside.no_update, window.dash_clientside.no_update];
        }
        const duration = store.duration || currentMax || 1;
        const paused = store.paused === true;
        if (!paused) {
            return [duration, window.dash_clientside.no_update];
        }
        const current = store.currentTime || 0;
        return [duration, current];
    }
    """,
    Output("rd-review-slider", "max"),
    Output("rd-review-slider", "value"),
    Input("rd-review-playback-store", "data"),
    State("rd-review-slider", "max"),
)


clientside_callback(
    """
    function(scrub) {
        const video = document.getElementById("rd-review-video");
        if (video && scrub && scrub.time !== undefined && scrub.time !== null) {
            video.currentTime = scrub.time;
        }
        return "";
    }
    """,
    Output("rd-review-scrub-ack", "children"),
    Input("rd-review-scrub-store", "data"),
)


@callback(
    Output("rd-review-video", "src"),
    Output("rd-review-video-status", "children"),
    Input("rd-session-select", "value"),
    Input("url", "pathname"),
    State("rd-review-video", "src"),
)
def update_review_video_src(selected_session_id, pathname, current_src):
    if pathname != "/review":
        return no_update, no_update
    session_id = selected_session_id or registry.state_engine.get_session_id()
    if selected_session_id:
        _apply_session_config(selected_session_id)
    path = registry.playback_state.video_path
    if not path or not path.exists():
        summary = storage.export_session_summary(session_id) if session_id else {}
        video_path = summary.get("video_path") if summary else None
        if video_path:
            path = Path(video_path)
            if path.exists():
                registry.playback_state.video_path = path
                registry.playback_state.video_mimetype = (
                    mimetypes.guess_type(str(path))[0] or "video/mp4"
                )
    if not path or not path.exists():
        return None, "No video loaded yet."
    target_src = (
        f"/resonance/video?session_id={session_id}" if session_id else "/resonance/video"
    )
    if current_src == target_src:
        return no_update, f"Loaded: {path.name}"
    return target_src, f"Loaded: {path.name}"


@callback(
    Output("rd-review-timeline", "figure"),
    Input("rd-session-select", "value"),
    Input("url", "pathname"),
    State("rd-review-playback-store", "data"),
)
def update_review_timeline(selected_session_id, pathname, playback_store):
    if pathname != "/review":
        return no_update
    session = _apply_session_config(selected_session_id) if selected_session_id else {}
    session_dir = None
    if session:
        session_dir_val = session.get("session_dir")
        if session_dir_val:
            session_dir = Path(str(session_dir_val))
    _maybe_write_scene_locked(session_dir, bucket_sec=0.25)
    rows = load_state_rows()
    scene_rows = [
        row
        for row in rows
        if row.get("video_time") is not None and bool(row.get("video_active"))
    ]
    use_scene = bool(scene_rows)
    rows = scene_rows if use_scene else rows
    orig_rows = rows
    max_points = 1500
    if len(rows) > max_points:
        step = int(math.ceil(len(rows) / max_points))
        rows = rows[::step]
        if orig_rows and rows and rows[-1] is not orig_rows[-1]:
            rows.append(orig_rows[-1])
    if use_scene:
        t = [float(r.get("video_time") or 0.0) for r in rows]
    else:
        t = [float(r.get("t_session") or 0.0) for r in rows]
    series = {
        "X": [r.get("X") for r in rows],
        "Q_vibe_focus": [r.get("Q_vibe_focus") or r.get("Q_abs") for r in rows],
        "HCE": [r.get("HCE") for r in rows],
        "Flow": [r.get("Flow") for r in rows],
    }
    annotations = _load_annotations_for_session(session_dir)
    playback_time = playback_store.get("currentTime") if playback_store else None
    fig = make_timeline_figure(
        t,
        series,
        playback_time=playback_time,
        annotations=annotations,
        q_scale=config.Q_DISPLAY_SCALE,
    )
    return fig


@callback(
    Output("rd-review-x-header", "children"),
    Output("rd-review-q-header", "children"),
    Output("rd-review-hce-header", "children"),
    Output("rd-review-flow-header", "children"),
    Output("rd-review-x-graph", "figure"),
    Output("rd-review-q-graph", "figure"),
    Output("rd-review-hce-graph", "figure"),
    Output("rd-review-flow-graph", "figure"),
    Input("url", "pathname"),
    Input("rd-session-select", "value"),
    Input("rd-review-scrub-store", "data"),
)
def update_scene_locked_panel(pathname, selected_session_id, scrub_store):
    if pathname != "/review":
        return (no_update,) * 8
    session = _apply_session_config(selected_session_id) if selected_session_id else {}
    session_dir = None
    if session:
        session_dir_val = session.get("session_dir")
        if session_dir_val:
            session_dir = Path(str(session_dir_val))
    _maybe_write_scene_locked(session_dir, bucket_sec=0.25)
    scene_rows, _bucket = _load_scene_locked_rows(session_dir)
    current_time = _safe_float((scrub_store or {}).get("time"))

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

    x_fig = _build_metric_figure(scene_rows, "x_mean", "#00f5ff", current_time, "X", _interpret_x)
    q_fig = _build_metric_figure(
        scene_rows,
        "q_mean",
        "#ff4fd8",
        current_time,
        "Q",
        _interpret_q,
        scale=config.Q_DISPLAY_SCALE,
    )
    h_fig = _build_metric_figure(scene_rows, "hce_mean", "#fff2d6", current_time, "HCE", _interpret_hce)
    f_fig = _build_metric_figure(scene_rows, "flow_mean", "#ffd700", current_time, "Resonance Flow", _interpret_flow)

    return x_header, q_header, h_header, f_header, x_fig, q_fig, h_fig, f_fig


@callback(
    Output("rd-review-pdf-x", "children"),
    Output("rd-review-pdf-q", "children"),
    Output("rd-review-pdf-hce-a", "children"),
    Output("rd-review-pdf-hce-b", "children"),
    Input("url", "pathname"),
    Input("rd-session-select", "value"),
    Input("rd-peak-spacing", "value"),
)
def update_review_pdf_pages(pathname, selected_session_id, peak_spacing):
    if pathname != "/review":
        return (no_update,) * 4
    session = _apply_session_config(selected_session_id) if selected_session_id else {}
    session_dir = None
    if session:
        session_dir_val = session.get("session_dir")
        if session_dir_val:
            session_dir = Path(str(session_dir_val))
    asset_root = session_dir or config.RESONANCE_SESSIONS_CURRENT_DIR
    video_path = None
    if session:
        video_ref = session.get("video_path")
        if video_ref:
            candidate = Path(str(video_ref))
            if candidate.exists():
                video_path = candidate
    _maybe_write_scene_locked(session_dir, bucket_sec=0.25)
    scene_rows, _bucket = _load_scene_locked_rows(session_dir)
    if not scene_rows:
        empty = html.Div("No scene data yet.", className="summary-empty")
        return empty, empty, empty, empty

    if not video_path:
        video_path = _resolve_video_path()
    video_name = video_path.name if video_path else "—"
    session_id = selected_session_id or registry.state_engine.get_session_id() or "session"
    date_label = _format_datetime(time.time())

    def page_block(title: str, metric_label: str, cards: List[html.Div]) -> html.Div:
        return html.Div(
            [
                html.Div(f"Resonance Studio Session Report — {video_name}", className="report-title"),
                html.Div(f"{metric_label} Peaks — {title}", className="pdf-page-subtitle"),
                html.Div(f"Session: {session_id}", className="review-line"),
                html.Div(f"Video: {video_name}", className="review-line"),
                html.Div(f"Date: {date_label}", className="review-line"),
                html.Div(cards, className="pdf-peak-list"),
            ],
            className="pdf-page-inner",
        )

    spacing_sec = _safe_float(peak_spacing) or 10.0
    x_peaks = _top_peaks_spaced(scene_rows, "x_mean", limit=5, min_gap=spacing_sec)
    q_peaks = _top_peaks_spaced(scene_rows, "q_mean", limit=5, min_gap=spacing_sec)
    h_peaks = _top_peaks_spaced(scene_rows, "hce_mean", limit=5, min_gap=spacing_sec)

    x_cards = _build_peak_cards(
        scene_rows,
        "x_mean",
        "X",
        "#00f5ff",
        _interpret_x,
        "Peak Attention",
        peaks=x_peaks,
        thumb_width=300,
        large_thumb=False,
        asset_root=asset_root,
        video_path=video_path,
        generate_thumbs=True,
        generate_graphs=True,
        session_id=session_id,
    )
    q_cards = _build_peak_cards(
        scene_rows,
        "q_mean",
        "Q",
        "#ff4fd8",
        _interpret_q,
        "Deep Resonance",
        peaks=q_peaks,
        thumb_width=300,
        large_thumb=False,
        asset_root=asset_root,
        video_path=video_path,
        generate_thumbs=True,
        generate_graphs=True,
        session_id=session_id,
        value_scale=config.Q_DISPLAY_SCALE,
    )
    h_cards = _build_peak_cards(
        scene_rows,
        "hce_mean",
        "HCE",
        "#fff2d6",
        _interpret_hce,
        "Transcendent Peak",
        peaks=h_peaks,
        thumb_width=340,
        large_thumb=True,
        asset_root=asset_root,
        video_path=video_path,
        generate_thumbs=True,
        generate_graphs=True,
        session_id=session_id,
    )
    h_cards_a = h_cards[:3]
    h_cards_b = h_cards[3:]

    return (
        page_block("Top 5", "X", x_cards),
        page_block("Top 5", "Q", q_cards),
        page_block("Top 5 (Part 1)", "HCE", h_cards_a),
        page_block("Top 5 (Part 2)", "HCE", h_cards_b or [html.Div("—", className="summary-empty")]),
    )


@callback(
    Output("rd-review-export-status", "children"),
    Output("rd-export-celebrate", "data", allow_duplicate=True),
    Input("rd-review-export-btn", "n_clicks"),
    State("rd-session-select", "value"),
    prevent_initial_call=True,
)
def export_review_track(n_clicks, selected_session_id):
    if not n_clicks:
        return "", no_update
    if selected_session_id:
        _apply_session_config(selected_session_id)
    result = generate_exports(registry.playback_state.video_path)
    export_dir = config.RESONANCE_SESSIONS_CURRENT_DIR
    status = (
        f"Exported {result.get('rows', 0)} samples and {result.get('peaks', 0)} peaks. "
        f"Files saved to {export_dir}."
    )
    return status, time.time()


clientside_callback(
    """
    function(pdfClicks, sessionData, selectedSessionId) {
        if (!pdfClicks) {
            return [window.dash_clientside.no_update, window.dash_clientside.no_update];
        }
        if (!window.dash_clientside || !window.dash_clientside.resonance_pdf) {
            return ["PDF capture failed — PDF module not available.", Date.now()];
        }
        return window.dash_clientside.resonance_pdf.exportReviewPdf(
            pdfClicks,
            sessionData,
            true,
            selectedSessionId
        );
    }
    """,
    Output("rd-review-export-pdf-status", "children", allow_duplicate=True),
    Output("rd-export-celebrate", "data", allow_duplicate=True),
    Input("rd-review-export-pdf-btn", "n_clicks"),
    State("rd-session-store", "data"),
    State("rd-session-select", "value"),
    prevent_initial_call=True,
)


@callback(
    Output("rd-review-thumb", "src"),
    Output("rd-review-thumb-label", "children"),
    Input("rd-review-timeline", "hoverData"),
    Input("rd-review-x-graph", "hoverData"),
    Input("rd-review-q-graph", "hoverData"),
    Input("rd-review-hce-graph", "hoverData"),
    Input("rd-review-flow-graph", "hoverData"),
    State("rd-session-select", "value"),
)
def update_review_thumb(timeline_hover, x_hover, q_hover, hce_hover, flow_hover, selected_session_id):
    triggered = ctx.triggered_id
    hover_data = None
    metric = None
    interpreter = None
    if selected_session_id:
        _apply_session_config(selected_session_id)
    if triggered == "rd-review-x-graph":
        hover_data = x_hover
        metric = "X"
        interpreter = _interpret_x
    elif triggered == "rd-review-q-graph":
        hover_data = q_hover
        metric = "Q"
        interpreter = _interpret_q
    elif triggered == "rd-review-hce-graph":
        hover_data = hce_hover
        metric = "HCE"
        interpreter = _interpret_hce
    elif triggered == "rd-review-flow-graph":
        hover_data = flow_hover
        metric = "Resonance Flow"
        interpreter = _interpret_flow
    else:
        hover_data = timeline_hover or x_hover or q_hover or hce_hover or flow_hover

    if not hover_data:
        return None, "Hover the timeline for a preview."
    point = (hover_data.get("points") or [{}])[0]
    t_val = point.get("x")
    y_val = _safe_float(point.get("y"))
    if t_val is None:
        return None, "Hover the timeline for a preview."
    video_path = registry.playback_state.video_path
    if not video_path or not video_path.exists():
        session_id = selected_session_id or registry.state_engine.get_session_id()
        summary = storage.export_session_summary(session_id)
        if summary and summary.get("video_path"):
            video_path = Path(summary.get("video_path"))
    if not video_path or not video_path.exists():
        return None, "Video not loaded."
    bucket = int(round(float(t_val)))
    thumb_name = f"hover_{bucket:06d}.png"
    thumb_path = config.RESONANCE_THUMB_DIR / thumb_name
    if not thumb_path.exists():
        generate_thumbnail(video_path, thumb_path, float(t_val))
    if thumb_path.exists():
        label = f"t={float(t_val):.2f}s"
        if metric and interpreter and y_val is not None:
            tag, detail, _level = interpreter(y_val)
            scale = config.Q_DISPLAY_SCALE if metric == "Q" else 1.0
            label = f"{label} · {metric}={_format_value(y_val, scale=scale)} · {tag}"
        query = _session_query(selected_session_id or registry.state_engine.get_session_id())
        return f"/resonance/thumb/{thumb_name}{query}", label
    return None, "Preview unavailable."


@callback(
    Output("rd-review-scrub-store", "data"),
    Input("rd-review-timeline", "clickData"),
    Input("rd-review-slider", "value"),
    Input("rd-review-x-graph", "clickData"),
    Input("rd-review-q-graph", "clickData"),
    Input("rd-review-hce-graph", "clickData"),
    Input("rd-review-flow-graph", "clickData"),
    State("rd-review-scrub-store", "data"),
    State("rd-review-playback-store", "data"),
)
def update_scrub(timeline_click, slider_value, x_click, q_click, hce_click, flow_click, store, playback_store):
    store = store or {}
    if ctx.triggered_id in {"rd-review-timeline", "rd-review-x-graph", "rd-review-q-graph", "rd-review-hce-graph", "rd-review-flow-graph"}:
        click_data = {
            "rd-review-timeline": timeline_click,
            "rd-review-x-graph": x_click,
            "rd-review-q-graph": q_click,
            "rd-review-hce-graph": hce_click,
            "rd-review-flow-graph": flow_click,
        }.get(ctx.triggered_id)
        if click_data:
            point = (click_data.get("points") or [{}])[0]
            t_val = point.get("x")
            if t_val is not None:
                store.update({"time": float(t_val)})
    elif ctx.triggered_id == "rd-review-slider":
        paused = bool((playback_store or {}).get("paused", True))
        if not paused:
            return store
        store.update({"time": float(slider_value or 0.0)})
    return store
