from __future__ import annotations

import json
import math
import mimetypes
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import dash_bootstrap_components as dbc
from dash import ALL, Patch, Input, Output, State, callback, clientside_callback, dcc, html, ctx, no_update

from resonance_director import config
from resonance_director.app_state import registry
from resonance_director.engine import storage
from resonance_director.ui.components.timeline_plot import make_timeline_figure
from resonance_director.utils.exports import write_scene_locked_aggregate
from resonance_director.utils.insights_cache import cache_path, load_cache, save_cache
from resonance_director.utils.twelvelabs_client import chat_with_context, summarize_window
from resonance_director.utils.video_thumbs import generate_thumbnail

_PEAK_LIMIT = 8
_PEAK_MIN_GAP = 10.0
_PEAK_WINDOW_SEC = 12.0
_FULL_SPECTRUM_PEAKS = 5
_FLOW_LOCK_THRESHOLD = 4.0
_FLOW_LOCK_MIN_SEC = 10.0
_PROMPT_WINDOW_SEC = 30.0
_PROMPT_MAX_POINTS = 20
_PROMPT_DIGITS = 3


def _safe_float(value: object) -> Optional[float]:
    try:
        return float(value)
    except Exception:
        return None


def _format_time(seconds: Optional[float]) -> str:
    if seconds is None:
        return "-"
    total = int(max(0.0, seconds))
    mins = total // 60
    secs = total % 60
    return f"{mins}:{secs:02d}"


def _format_value(value: Optional[float], digits: int = 3, scale: float = 1.0) -> str:
    if value is None:
        return "-"
    return f"{value * scale:.{digits}f}"


def _format_datetime(value: Optional[float]) -> str:
    if not value:
        return "-"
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


def _scene_locked_path(session_dir: Optional[Path]) -> Path:
    if session_dir:
        return Path(session_dir) / "scene_locked.json"
    return config.RESONANCE_SCENE_LOCKED_PATH


def _load_scene_locked_rows(session_dir: Optional[Path]) -> Tuple[List[Dict[str, object]], Optional[float]]:
    path = _scene_locked_path(session_dir)
    if not path.exists():
        return [], None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return [], None
    return payload.get("rows", []) or [], _safe_float(payload.get("bucket_sec"))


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


def _build_series(rows: List[Dict[str, object]]) -> Tuple[List[float], Dict[str, List[object]]]:
    t_vals: List[float] = []
    x_vals: List[object] = []
    q_vals: List[object] = []
    hce_vals: List[object] = []
    flow_vals: List[object] = []
    for row in rows:
        t_val = _safe_float(row.get("video_time"))
        if t_val is None:
            continue
        t_vals.append(t_val)
        x_vals.append(row.get("x_mean"))
        q_vals.append(row.get("q_mean"))
        hce_vals.append(row.get("hce_mean"))
        flow_vals.append(row.get("flow_mean"))
    series = {
        "X": x_vals,
        "Q_vibe_focus": q_vals,
        "HCE": hce_vals,
        "Flow": flow_vals,
    }
    return t_vals, series


def _compute_y_range(series: Dict[str, List[object]]) -> Optional[Tuple[float, float]]:
    values: List[float] = []
    for val in series.get("X", []):
        if val is None:
            continue
        values.append(float(val))
    for val in series.get("HCE", []):
        if val is None:
            continue
        values.append(float(val))
    for val in series.get("Flow", []):
        if val is None:
            continue
        values.append(float(val))
    for val in series.get("Q_vibe_focus", []):
        if val is None:
            continue
        values.append(float(val) * config.Q_DISPLAY_SCALE)
    if not values:
        return None
    y_min = min(values)
    y_max = max(values)
    if math.isclose(y_min, y_max):
        y_max = y_min + 1.0
    padding = max(0.1, (y_max - y_min) * 0.1)
    return y_min - padding, y_max + padding


def _normalize_basis(value: Optional[str]) -> str:
    if not value:
        return "full"
    cleaned = str(value).strip().lower()
    if cleaned in {"full", "full spectrum", "full_spectrum", "all", "all metrics", "all_metrics"}:
        return "full"
    return cleaned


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
    threshold: float = _FLOW_LOCK_THRESHOLD,
    min_sec: float = _FLOW_LOCK_MIN_SEC,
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


def _top_peak(rows: List[Dict[str, object]], key: str) -> Optional[Dict[str, object]]:
    best_row = None
    best_val = float("-inf")
    for row in rows:
        val = _safe_float(row.get(key))
        if val is None:
            continue
        if val > best_val:
            best_val = val
            best_row = row
    if not best_row:
        return None
    return {
        "value": _safe_float(best_row.get(key)),
        "time": _safe_float(best_row.get("video_time")),
    }


def _rows_from_series(t_vals: List[float], series: Dict[str, List[object]]) -> List[Dict[str, object]]:
    rows: List[Dict[str, object]] = []
    x_vals = series.get("X", [])
    q_vals = series.get("Q_vibe_focus", [])
    hce_vals = series.get("HCE", [])
    flow_vals = series.get("Flow", [])
    for idx, t_val in enumerate(t_vals):
        rows.append(
            {
                "video_time": t_val,
                "x_mean": x_vals[idx] if idx < len(x_vals) else None,
                "q_mean": q_vals[idx] if idx < len(q_vals) else None,
                "hce_mean": hce_vals[idx] if idx < len(hce_vals) else None,
                "flow_mean": flow_vals[idx] if idx < len(flow_vals) else None,
            }
        )
    return rows


def _build_metrics_summary(rows: List[Dict[str, object]]) -> Dict[str, object]:
    if not rows:
        return {}
    avg_x = _weighted_mean(rows, "x_mean")
    avg_q = _weighted_mean(rows, "q_mean")
    avg_hce = _weighted_mean(rows, "hce_mean")
    avg_flow = _weighted_mean(rows, "flow_mean")
    valid_pct = _overall_valid_pct(rows)
    top_x = _top_peak(rows, "x_mean")
    top_q = _top_peak(rows, "q_mean")
    top_hce = _top_peak(rows, "hce_mean")
    top_flow = _top_peak(rows, "flow_mean")
    flow_segments = _flow_segments(rows)
    total_dwell = sum(end - start for start, end in flow_segments)
    longest_seg = max(flow_segments, key=lambda seg: seg[1] - seg[0]) if flow_segments else None
    avg_flow_duration = (total_dwell / len(flow_segments)) if flow_segments else None
    flow_peaks = _top_peaks_spaced(rows, "flow_mean", limit=5, min_gap=_PEAK_MIN_GAP)
    flow_peak_count = len(flow_peaks)
    flow_peak_val = _safe_float(flow_peaks[0].get("flow_mean")) if flow_peaks else None
    t_vals = [_safe_float(r.get("video_time")) for r in rows if _safe_float(r.get("video_time")) is not None]
    span = (max(t_vals) - min(t_vals)) if t_vals else None
    dwell_pct = (total_dwell / span * 100.0) if span and span > 0 else None
    return {
        "avg_x": avg_x,
        "avg_q": avg_q,
        "avg_hce": avg_hce,
        "avg_flow": avg_flow,
        "valid_pct": valid_pct,
        "top_x": top_x,
        "top_q": top_q,
        "top_hce": top_hce,
        "top_flow": top_flow,
        "flow_segments": flow_segments,
        "flow_total_dwell": total_dwell,
        "flow_dwell_pct": dwell_pct,
        "flow_longest": {
            "start": longest_seg[0],
            "end": longest_seg[1],
            "duration": (longest_seg[1] - longest_seg[0]),
        } if longest_seg else None,
        "flow_avg_duration": avg_flow_duration,
        "flow_peak_count": flow_peak_count,
        "flow_peak_value": flow_peak_val,
        "flow_threshold": _FLOW_LOCK_THRESHOLD,
        "flow_min_sec": _FLOW_LOCK_MIN_SEC,
        "q_scale": config.Q_DISPLAY_SCALE,
    }


def _metric_definitions() -> str:
    return (
        "You are Resonance Insights - analyzing viewer brain response + scene details.\n"
        "Metrics:\n"
        "- X (~1.0-2.5): Attention hook - viewer locked in or drifting. Reliable scaffold for engagement.\n"
        "- HCE (0.01-500+ bursts): Peak harmony - goosebumps/chills moments. Flags legendary beats.\n"
        "- Resonance Flow (0-100+): Sustained lock-in - viewer captive for minutes (gold band). "
        "Pacing breakthrough for rewatchability.\n"
        "Hierarchy: X (hook) -> HCE (magic) -> Resonance Flow (hold).\n"
    )


def _format_summary_stats(summary: Dict[str, object]) -> str:
    if not summary:
        return "Session summary: unavailable."
    avg_x = _format_value(summary.get("avg_x"))
    avg_hce = _format_value(summary.get("avg_hce"))
    avg_flow = _format_value(summary.get("avg_flow"))
    dwell = summary.get("flow_dwell_pct")
    dwell_label = f"{dwell:.1f}%" if isinstance(dwell, (int, float)) else "-"
    return (
        "Session summary: "
        f"Avg X {avg_x}, Avg HCE {avg_hce}, Avg Flow {avg_flow}, "
        f"Flow dwell {dwell_label}."
    )


def _format_peak_list(peaks: List[Dict[str, object]], basis: str, limit: int = 4) -> str:
    basis = _normalize_basis(basis)
    if basis == "full":
        grouped: Dict[str, List[Dict[str, object]]] = {"x": [], "hce": [], "flow": []}
        for peak in peaks or []:
            peak_basis = _normalize_basis(peak.get("basis") or "")
            if peak_basis in grouped:
                grouped[peak_basis].append(peak)
        labels = {"x": "X", "hce": "HCE", "flow": "Flow"}
        parts = []
        for metric_key in ("x", "hce", "flow"):
            metric_peaks = sorted(grouped.get(metric_key) or [], key=lambda p: p.get("rank") or 0)
            items = []
            for peak in metric_peaks[:limit]:
                t_val = _format_time(peak.get("video_time"))
                if metric_key == "flow":
                    value = _format_value(peak.get("flow_mean"))
                elif metric_key == "x":
                    value = _format_value(peak.get("x_mean"))
                else:
                    value = _format_value(peak.get("hce_mean"))
                items.append(f"{t_val}={value}")
            if items:
                parts.append(f"{labels[metric_key]} {', '.join(items)}")
        if not parts:
            return "Top peaks: unavailable."
        return "Top peaks (Full Spectrum): " + "; ".join(parts)
    items = []
    for peak in (peaks or [])[:limit]:
        t_val = _format_time(peak.get("video_time"))
        if basis == "flow":
            value = _format_value(peak.get("flow_mean"))
        elif basis == "x":
            value = _format_value(peak.get("x_mean"))
        else:
            value = _format_value(peak.get("hce_mean"))
        items.append(f"{t_val}={value}")
    if not items:
        return "Top peaks: unavailable."
    return f"Top peaks ({_basis_label(basis)}): " + ", ".join(items)


def _basis_label(basis: Optional[str]) -> str:
    basis = _normalize_basis(basis)
    if basis == "x":
        return "X"
    if basis == "flow":
        return "Resonance Flow"
    if basis == "hce":
        return "HCE"
    if basis == "full":
        return "Full Spectrum"
    return basis.upper() if basis else "Peak"


def _basis_short_label(basis: Optional[str]) -> str:
    basis = _normalize_basis(basis)
    if basis == "x":
        return "X"
    if basis == "flow":
        return "Flow"
    if basis == "hce":
        return "HCE"
    if basis == "full":
        return "Full Spectrum"
    return basis.upper() if basis else "Peak"


def _round_value(value: Optional[float], digits: int = _PROMPT_DIGITS) -> Optional[float]:
    if value is None:
        return None
    try:
        return round(float(value), digits)
    except Exception:
        return None


def _window_bounds(center: float, window_sec: float) -> Tuple[float, float]:
    start = max(0.0, float(center) - (window_sec / 2.0))
    end = float(center) + (window_sec / 2.0)
    return start, end


def _window_averages(
    series_store: Dict[str, object],
    start: float,
    end: float,
) -> Dict[str, Optional[float]]:
    t_vals = (series_store or {}).get("t") or []
    series = (series_store or {}).get("series") or {}
    x_vals = series.get("X") or []
    hce_vals = series.get("HCE") or []
    flow_vals = series.get("Flow") or []
    sums = {"x": 0.0, "hce": 0.0, "flow": 0.0}
    counts = {"x": 0, "hce": 0, "flow": 0}
    for idx, t_val in enumerate(t_vals):
        t_float = _safe_float(t_val)
        if t_float is None or t_float < start or t_float > end:
            continue
        x_val = _safe_float(x_vals[idx] if idx < len(x_vals) else None)
        if x_val is not None:
            sums["x"] += x_val
            counts["x"] += 1
        hce_val = _safe_float(hce_vals[idx] if idx < len(hce_vals) else None)
        if hce_val is not None:
            sums["hce"] += hce_val
            counts["hce"] += 1
        flow_val = _safe_float(flow_vals[idx] if idx < len(flow_vals) else None)
        if flow_val is not None:
            sums["flow"] += flow_val
            counts["flow"] += 1
    return {
        "avg_x": (sums["x"] / counts["x"]) if counts["x"] else None,
        "avg_hce": (sums["hce"] / counts["hce"]) if counts["hce"] else None,
        "avg_flow": (sums["flow"] / counts["flow"]) if counts["flow"] else None,
    }


def _extract_time_seconds(text: Optional[str]) -> Optional[float]:
    if not text:
        return None
    match = re.search(r"\b(\d{1,2}):(\d{2})(?::(\d{2}))?\b", text)
    if match:
        h_val = match.group(1)
        m_val = match.group(2)
        s_val = match.group(3)
        try:
            if s_val is not None:
                hours = int(h_val)
                minutes = int(m_val)
                seconds = int(s_val)
                return float(hours * 3600 + minutes * 60 + seconds)
            minutes = int(h_val)
            seconds = int(m_val)
            return float(minutes * 60 + seconds)
        except Exception:
            return None
    match = re.search(r"\b(\d+(?:\.\d+)?)\s*s(?:ec(?:ond)?s?)?\b", text.lower())
    if match:
        try:
            return float(match.group(1))
        except Exception:
            return None
    return None


def _prompt_mentions_selected_peak(text: Optional[str]) -> bool:
    if not text:
        return False
    lowered = text.lower()
    return any(token in lowered for token in ("this peak", "selected peak", "this moment", "that moment"))


def _focus_peak_from_prompt(
    prompt: Optional[str],
    peaks: List[Dict[str, object]],
    selected_peak: Optional[Dict[str, object]],
) -> Optional[Dict[str, object]]:
    time_sec = _extract_time_seconds(prompt)
    if time_sec is not None:
        return _nearest_peak(peaks, time_sec)
    if selected_peak and _prompt_mentions_selected_peak(prompt):
        return selected_peak
    return None


def _downsample_indices(count: int, max_points: int) -> List[int]:
    if count <= max_points:
        return list(range(count))
    step = max(1, math.ceil(count / max_points))
    return list(range(0, count, step))


def _slice_series_window(
    series_store: Dict[str, object],
    start: float,
    end: float,
) -> Dict[str, List[object]]:
    series_store = series_store or {}
    t_vals = series_store.get("t") or []
    series = series_store.get("series") or {}
    x_vals = series.get("X") or []
    hce_vals = series.get("HCE") or []
    flow_vals = series.get("Flow") or []
    window_t: List[object] = []
    window_x: List[object] = []
    window_hce: List[object] = []
    window_flow: List[object] = []
    for idx, t_val in enumerate(t_vals):
        t_float = _safe_float(t_val)
        if t_float is None or t_float < start or t_float > end:
            continue
        window_t.append(_round_value(t_float))
        window_x.append(_round_value(x_vals[idx] if idx < len(x_vals) else None))
        window_hce.append(_round_value(hce_vals[idx] if idx < len(hce_vals) else None))
        window_flow.append(_round_value(flow_vals[idx] if idx < len(flow_vals) else None))
    indices = _downsample_indices(len(window_t), _PROMPT_MAX_POINTS)
    window_t = [window_t[i] for i in indices]
    window_x = [window_x[i] for i in indices]
    window_hce = [window_hce[i] for i in indices]
    window_flow = [window_flow[i] for i in indices]
    return {
        "t": window_t,
        "X": window_x,
        "HCE": window_hce,
        "Flow": window_flow,
    }


def _build_window_payload_dict(
    series_store: Dict[str, object],
    summary: Dict[str, object],
    basis: str,
    start: float,
    end: float,
    include_summary: bool = True,
) -> Dict[str, object]:
    arrays = _slice_series_window(series_store, start, end)
    payload = {
        "basis": basis,
        "window": {
            "start": _round_value(start, 2),
            "end": _round_value(end, 2),
            "points": len(arrays.get("t") or []),
            "max_points": _PROMPT_MAX_POINTS,
        },
        "q_scale": config.Q_DISPLAY_SCALE,
        "arrays": arrays,
    }
    if include_summary:
        payload["summary"] = summary or {}
    return payload


def _build_window_payload_json(payload: Dict[str, object]) -> str:
    return json.dumps(payload, ensure_ascii=True)


def _build_chat_payload(
    series_store: Dict[str, object],
    summary: Dict[str, object],
    basis: str,
    peak: Optional[Dict[str, object]],
    context_summary: Optional[str] = None,
) -> str:
    windows = []
    if peak:
        center = _safe_float(peak.get("video_time")) or 0.0
        start, end = _window_bounds(center, _PROMPT_WINDOW_SEC)
        windows.append(
            _build_window_payload_dict(
                series_store,
                summary,
                basis,
                start,
                end,
                include_summary=False,
            )
        )
    payload = {
        "basis": basis,
        "summary": summary or {},
        "windows": windows,
    }
    if context_summary:
        payload["peak_context"] = context_summary
    return json.dumps(payload, ensure_ascii=True)


def _estimate_token_count(text: str) -> Tuple[int, str]:
    if not text:
        return 0, "estimate"
    try:
        import tiktoken  # type: ignore
    except Exception:
        tiktoken = None
    if tiktoken is not None:
        try:
            encoding = tiktoken.get_encoding("cl100k_base")
            return len(encoding.encode(text)), "cl100k_base"
        except Exception:
            pass
    tokens = re.findall(r"\w+|[^\w\s]", text)
    return len(tokens), "estimate"


def _prompt_preamble(summary_stats: Dict[str, object], peaks: List[Dict[str, object]], basis: str) -> str:
    return "\n".join(
        [
            _metric_definitions().strip(),
            _format_summary_stats(summary_stats),
            _format_peak_list(peaks, basis, limit=5),
            "If query mentions a specific peak, focus on it. Otherwise, analyze whole session/film.",
        ]
    )


def _compose_peak_prompt(
    peak: Dict[str, object],
    peaks: List[Dict[str, object]],
    basis: str,
    summary: Dict[str, object],
    series_store: Dict[str, object],
    window_start: float,
    window_end: float,
) -> str:
    preamble = _prompt_preamble(summary, peaks, basis)
    peak_basis = _normalize_basis(peak.get("basis") or basis)
    window_stats = _window_averages(series_store or {}, window_start, window_end)
    window_summary = (
        "Metrics window summary: "
        f"Avg X {_format_value(window_stats.get('avg_x'))}, "
        f"Avg HCE {_format_value(window_stats.get('avg_hce'))}, "
        f"Avg Flow {_format_value(window_stats.get('avg_flow'))}."
    )
    return (
        f"{preamble}\n"
        f"Peak basis: {_basis_label(peak_basis)}. "
        f"Window: {window_start:.2f}s-{window_end:.2f}s.\n"
        f"{window_summary}\n"
        "Describe what happens in this window + key visual/dialogue elements. Cite timestamps in mm:ss."
    )


def _compose_chat_prompt(
    prompt: str,
    series_store: Dict[str, object],
    peaks: List[Dict[str, object]],
    basis: str,
    selected_peak: Optional[Dict[str, object]],
    contexts: Dict[str, object],
) -> str:
    summary_stats = (series_store or {}).get("summary") or {}
    preamble = _prompt_preamble(summary_stats, peaks, basis)
    focus_peak = _focus_peak_from_prompt(prompt, peaks, selected_peak)
    focus_block = ""
    if focus_peak:
        focus_basis = _normalize_basis(focus_peak.get("basis") or basis)
        focus_time = _format_time(focus_peak.get("video_time"))
        window_start, window_end = _window_bounds(
            _safe_float(focus_peak.get("video_time")) or 0.0, _PROMPT_WINDOW_SEC
        )
        window_stats = _window_averages(series_store or {}, window_start, window_end)
        focus_block = (
            f"Peak focus: {_basis_label(focus_basis)} at {focus_time}. "
            f"Window: {window_start:.2f}s-{window_end:.2f}s.\n"
            "Metrics window summary: "
            f"Avg X {_format_value(window_stats.get('avg_x'))}, "
            f"Avg HCE {_format_value(window_stats.get('avg_hce'))}, "
            f"Avg Flow {_format_value(window_stats.get('avg_flow'))}.\n"
        )
    return (
        f"{preamble}\n"
        f"{focus_block}"
        f"User question: {prompt or ''}"
    )


def _top_peaks_spaced(
    rows: List[Dict[str, object]],
    key: str,
    limit: int = 5,
    min_gap: Optional[float] = None,
) -> List[Dict[str, object]]:
    if not min_gap or min_gap <= 0:
        sorted_rows = sorted(rows, key=lambda r: _safe_float(r.get(key)) or float("-inf"), reverse=True)
        return [r for r in sorted_rows if _safe_float(r.get(key)) is not None][:limit]
    sorted_rows = sorted(rows, key=lambda r: _safe_float(r.get(key)) or float("-inf"), reverse=True)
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


def _build_peaks(rows: List[Dict[str, object]], basis: Optional[str]) -> List[Dict[str, object]]:
    basis = _normalize_basis(basis)
    if basis == "full":
        peaks: List[Dict[str, object]] = []
        metric_keys = {"x": "x_mean", "hce": "hce_mean", "flow": "flow_mean"}
        for metric, key in metric_keys.items():
            selected = _top_peaks_spaced(rows, key, limit=_FULL_SPECTRUM_PEAKS, min_gap=_PEAK_MIN_GAP)
            for rank, row in enumerate(selected, start=1):
                t_val = _safe_float(row.get("video_time"))
                if t_val is None:
                    continue
                bucket = int(round(t_val))
                peak_id = f"{metric}_peak_{bucket:06d}"
                peaks.append(
                    {
                        "peak_id": peak_id,
                        "rank": rank,
                        "video_time": t_val,
                        "start_time": max(0.0, t_val - (_PEAK_WINDOW_SEC / 2.0)),
                        "end_time": t_val + (_PEAK_WINDOW_SEC / 2.0),
                        "x_mean": _safe_float(row.get("x_mean")),
                        "q_mean": _safe_float(row.get("q_mean")),
                        "hce_mean": _safe_float(row.get("hce_mean")),
                        "flow_mean": _safe_float(row.get("flow_mean")),
                        "basis": metric,
                    }
                )
        return sorted(peaks, key=lambda p: p.get("video_time") or 0.0)
    key_map = {"hce": "hce_mean", "flow": "flow_mean", "x": "x_mean"}
    key = key_map.get(basis, "hce_mean")
    selected = _top_peaks_spaced(rows, key, limit=_PEAK_LIMIT, min_gap=_PEAK_MIN_GAP)
    peaks: List[Dict[str, object]] = []
    for rank, row in enumerate(selected, start=1):
        t_val = _safe_float(row.get("video_time"))
        if t_val is None:
            continue
        bucket = int(round(t_val))
        peak_id = f"peak_{bucket:06d}"
        peaks.append(
            {
                "peak_id": peak_id,
                "rank": rank,
                "video_time": t_val,
                "start_time": max(0.0, t_val - (_PEAK_WINDOW_SEC / 2.0)),
                "end_time": t_val + (_PEAK_WINDOW_SEC / 2.0),
                "x_mean": _safe_float(row.get("x_mean")),
                "q_mean": _safe_float(row.get("q_mean")),
                "hce_mean": _safe_float(row.get("hce_mean")),
                "flow_mean": _safe_float(row.get("flow_mean")),
                "basis": basis,
            }
        )
    return sorted(peaks, key=lambda p: p.get("video_time") or 0.0)


def _nearest_peak(peaks: List[Dict[str, object]], target: Optional[float]) -> Optional[Dict[str, object]]:
    if not peaks or target is None:
        return peaks[0] if peaks else None
    best = None
    best_diff = float("inf")
    for peak in peaks:
        t_val = _safe_float(peak.get("video_time"))
        if t_val is None:
            continue
        diff = abs(t_val - target)
        if best is None or diff < best_diff:
            best = peak
            best_diff = diff
    return best


def _resolve_session_dir(session_id: Optional[str]) -> Optional[Path]:
    if not session_id:
        return None
    session = storage.get_session(session_id)
    session_dir = session.get("session_dir") if session else None
    if session_dir:
        return Path(str(session_dir))
    return None


def _resolve_video_path(session_id: Optional[str]) -> Optional[Path]:
    if session_id:
        summary = storage.export_session_summary(session_id)
    else:
        summary = {}
    video_ref = summary.get("video_path") if summary else None
    if video_ref:
        path = Path(str(video_ref))
        if path.exists():
            return path
    return None


def _build_context_summary(peaks: List[Dict[str, object]], contexts: Dict[str, object], basis: str) -> str:
    lines = []
    for peak in peaks[:6]:
        peak_id = peak.get("peak_id")
        context_key = f"{basis}:{peak_id}" if peak_id else None
        if context_key:
            context = (contexts or {}).get(context_key) or (contexts or {}).get(peak_id) or {}
        else:
            context = {}
        summary = context.get("summary") or ""
        quote = context.get("quote") or ""
        quote_time = context.get("quote_time") or ""
        basis_val = None
        if basis == "flow":
            basis_val = peak.get("flow_mean")
        elif basis == "x":
            basis_val = peak.get("x_mean")
        else:
            basis_val = peak.get("hce_mean")
        line = (
            f"- t={_format_time(peak.get('video_time'))} "
            f"Basis={basis} "
            f"BasisValue={_format_value(basis_val)} "
            f"HCE={_format_value(peak.get('hce_mean'))} "
            f"Flow={_format_value(peak.get('flow_mean'))} "
            f"Summary={summary} "
            f"Quote={quote} "
            f"QuoteTime={quote_time}"
        )
        lines.append(line)
    return "\n".join(lines)


def _truncate_text(text: str, max_len: int = 240) -> str:
    if not text:
        return ""
    if len(text) <= max_len:
        return text
    return text[: max_len - 3].rstrip() + "..."


layout = dbc.Container(
    [
        dcc.Interval(id="rd-insights-interval", interval=500, n_intervals=0),
        dcc.Store(id="rd-insights-playback-store", storage_type="session"),
        dcc.Store(id="rd-insights-series-store", storage_type="session"),
        dcc.Store(id="rd-insights-peaks-store", storage_type="session"),
        dcc.Store(id="rd-insights-context-store", storage_type="session"),
        dcc.Store(id="rd-insights-selected-store", storage_type="session"),
        dcc.Store(id="rd-insights-index-store", storage_type="session"),
        dcc.Store(id="rd-insights-chat-store", storage_type="session"),
        dcc.Store(id="rd-insights-scrub-store", storage_type="session"),
        html.Div(id="rd-insights-scrub-ack", style={"display": "none"}),
        html.Div(
            [
                dbc.Row(
                    [
                        dbc.Col(
                            [
                                html.Div("Resonance Insights", className="section-title"),
                                html.Div(
                                    "Peak-driven scene understanding with TwelveLabs.",
                                    className="section-subtitle",
                                ),
                            ],
                            md=4,
                        ),
                        dbc.Col(
                            [
                                html.Div("Session Selector", className="section-title"),
                                dcc.Dropdown(
                                    id="rd-insights-session-select",
                                    options=[],
                                    placeholder="Select a session…",
                                    className="session-select",
                                    clearable=False,
                                ),
                                html.Div(id="rd-insights-session-status", className="session-status-text"),
                                html.Div("Peak Basis", className="section-title mt-2"),
                                dcc.Dropdown(
                                    id="rd-insights-peak-basis",
                                    options=[
                                        {"label": "Full Spectrum", "value": "full"},
                                        {"label": "HCE (Chills)", "value": "hce"},
                                        {"label": "Resonance Flow", "value": "flow"},
                                        {"label": "X (Attention)", "value": "x"},
                                    ],
                                    value="full",
                                    clearable=False,
                                    className="session-select insights-basis-select",
                                ),
                            ],
                            md=4,
                        ),
                        dbc.Col(
                            [
                                html.Div("TwelveLabs Index ID", className="section-title"),
                                dcc.Input(
                                    id="rd-insights-index-input",
                                    type="text",
                                    placeholder="Paste TwelveLabs index ID...",
                                    className="insights-index-input",
                                ),
                                html.Div(
                                    [
                                        dbc.Button(
                                            "Link Index",
                                            id="rd-insights-link-btn",
                                            className="ghost-btn",
                                            n_clicks=0,
                                        ),
                                        dbc.Button(
                                            "Generate Peak Cards",
                                            id="rd-insights-generate-btn",
                                            className="glow-btn",
                                            n_clicks=0,
                                        ),
                                        dbc.Button(
                                            "Clear Cache",
                                            id="rd-insights-clear-cache-btn",
                                            className="ghost-btn",
                                            n_clicks=0,
                                        ),
                                    ],
                                    className="insights-index-actions",
                                ),
                                html.Div(id="rd-insights-index-status", className="session-status-text"),
                            ],
                            md=4,
                        ),
                    ],
                    className="g-3",
                )
            ],
            className="glass-card insights-top-bar",
        ),
        dbc.Row(
            [
                dbc.Col(
                    [
                        html.Div("Resonance Timeline", className="section-title"),
                        dcc.Graph(
                            id="rd-insights-timeline",
                            config={"displayModeBar": False, "responsive": False},
                            className="insights-graph",
                            style={"height": "260px"},
                        ),
                        html.Div("Click the timeline to jump to a moment.", className="insights-hint"),
                    ],
                    md=4,
                ),
                dbc.Col(
                    [
                        html.Div(
                            [
                                html.Div(id="rd-insights-overlay", className="insights-overlay"),
                                html.Video(
                                    id="rd-insights-video",
                                    className="rd-video-player",
                                    controls=True,
                                    preload="metadata",
                                ),
                                html.Div(id="rd-insights-video-status", className="video-status"),
                            ],
                            className="video-shell glass-card insights-video-shell",
                        )
                    ],
                    md=4,
                ),
                dbc.Col(
                    [
                        html.Div("Insight Chat", className="section-title"),
                        html.Div(
                            [
                                html.Div(id="rd-insights-chat-log", className="insights-chat-log"),
                                html.Div(
                                    [
                                        dbc.Button(
                                            "Explain top peaks",
                                            id="rd-insights-template-peaks",
                                            className="ghost-btn insights-template-btn",
                                            n_clicks=0,
                                        ),
                                        dbc.Button(
                                            "Why this moment?",
                                            id="rd-insights-template-why",
                                            className="ghost-btn insights-template-btn",
                                            n_clicks=0,
                                        ),
                                        dbc.Button(
                                            "Flow breakdown",
                                            id="rd-insights-template-flow",
                                            className="ghost-btn insights-template-btn",
                                            n_clicks=0,
                                        ),
                                    ],
                                    className="insights-template-row",
                                ),
                                html.Div(
                                    [
                                        dcc.Input(
                                            id="rd-insights-chat-input",
                                            type="text",
                                            placeholder="Ask why a peak happened...",
                                            className="insights-chat-input",
                                        ),
                                        dbc.Button(
                                            "Send",
                                            id="rd-insights-chat-send",
                                            className="glow-btn insights-chat-send",
                                            n_clicks=0,
                                        ),
                                    ],
                                    className="insights-chat-input-row",
                                ),
                                html.Div(id="rd-insights-chat-status", className="session-status-text"),
                                html.Div(id="rd-insights-token-stats", className="session-status-text"),
                            ],
                            className="glass-card insights-chat-card",
                        ),
                    ],
                    md=4,
                ),
            ],
            className="g-4",
        ),
        dbc.Row(
            [
                dbc.Col(
                    [
                        html.Div("Peak-to-Scene Cards", className="section-title"),
                        html.Div(id="rd-insights-card-grid", className="insights-card-grid"),
                    ],
                    md=12,
                )
            ],
            className="mt-4",
        ),
    ],
    fluid=True,
    className="page-container",
)


@callback(
    Output("rd-insights-session-select", "options"),
    Output("rd-insights-session-select", "value"),
    Input("url", "pathname"),
    State("rd-insights-session-select", "value"),
)
def refresh_session_options(pathname, current_value):
    if pathname != "/insights":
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
    Output("rd-insights-session-status", "children"),
    Output("rd-insights-series-store", "data"),
    Output("rd-insights-peaks-store", "data"),
    Output("rd-insights-context-store", "data"),
    Output("rd-insights-selected-store", "data"),
    Output("rd-insights-index-input", "value"),
    Output("rd-insights-index-store", "data"),
    Output("rd-insights-chat-store", "data"),
    Output("rd-insights-index-status", "children"),
    Input("rd-insights-session-select", "value"),
    State("url", "pathname"),
    State("rd-insights-peak-basis", "value"),
)
def load_session_insights(session_id, pathname, basis_value):
    if pathname != "/insights":
        return (
            no_update,
            no_update,
            no_update,
            no_update,
            no_update,
            no_update,
            no_update,
            no_update,
            no_update,
        )
    if not session_id:
        return (
            "No sessions found yet.",
            {},
            [],
            {},
            None,
            "",
            {},
            [],
            "Paste a TwelveLabs index ID to link.",
        )
    summary = _apply_session_config(session_id)
    if not summary:
        summary = storage.export_session_summary(session_id)
    if summary:
        summary = _repair_session_paths(session_id, summary)
    session_dir = None
    if summary:
        session_dir_val = summary.get("session_dir")
        if session_dir_val:
            session_dir = Path(str(session_dir_val))
    if not session_dir:
        session_dir = _resolve_session_dir(session_id)
    _maybe_write_scene_locked(session_dir)
    scene_rows, _bucket = _load_scene_locked_rows(session_dir)
    t_vals, series = _build_series(scene_rows)
    basis = _normalize_basis(basis_value)
    peaks = _build_peaks(scene_rows, basis)
    summary = _build_metrics_summary(scene_rows)
    cache = load_cache(session_dir)
    index_id = cache.get("index_id") or ""
    index_store = {
        "index_id": index_id,
        "video_id": cache.get("video_id"),
    }
    selected = peaks[0] if peaks else None
    status = f"Viewing: {_format_session_label(storage.get_session(session_id))}"
    index_status = "Index linked." if index_id else "Paste a TwelveLabs index ID to link."
    return (
        status,
        {"t": t_vals, "series": series, "summary": summary},
        peaks,
        cache.get("peak_context") or {},
        {"peak_id": selected.get("peak_id"), "time": selected.get("video_time")} if selected else None,
        index_id,
        index_store,
        cache.get("chat") or [],
        index_status,
    )


@callback(
    Output("rd-insights-peaks-store", "data", allow_duplicate=True),
    Output("rd-insights-selected-store", "data", allow_duplicate=True),
    Input("rd-insights-peak-basis", "value"),
    State("rd-insights-series-store", "data"),
    prevent_initial_call=True,
)
def update_peaks_for_basis(basis_value, series_store):
    series_store = series_store or {}
    t_vals = series_store.get("t") or []
    series = series_store.get("series") or {}
    if not t_vals:
        return no_update, no_update
    rows = _rows_from_series(t_vals, series)
    peaks = _build_peaks(rows, basis_value)
    selected = peaks[0] if peaks else None
    return (
        peaks,
        {"peak_id": selected.get("peak_id"), "time": selected.get("video_time")} if selected else None,
    )


@callback(
    Output("rd-insights-video", "src"),
    Output("rd-insights-video-status", "children"),
    Input("rd-insights-session-select", "value"),
    Input("url", "pathname"),
    State("rd-insights-video", "src"),
)
def update_insights_video_src(session_id, pathname, current_src):
    if pathname != "/insights":
        return no_update, no_update
    if not session_id:
        return None, "No video loaded yet."
    _apply_session_config(session_id)
    path = registry.playback_state.video_path
    if not path or not path.exists():
        path = _resolve_video_path(session_id)
        if path:
            registry.playback_state.video_path = path
            registry.playback_state.video_mimetype = (
                mimetypes.guess_type(str(path))[0] or "video/mp4"
            )
    if not path or not path.exists():
        return None, "No video loaded yet."
    target_src = f"/resonance/video?session_id={session_id}"
    if current_src == target_src:
        return no_update, f"Loaded: {path.name}"
    return target_src, f"Loaded: {path.name}"


clientside_callback(
    """
    function(n, store) {
        const video = document.getElementById("rd-insights-video");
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
    Output("rd-insights-playback-store", "data"),
    Input("rd-insights-interval", "n_intervals"),
    State("rd-insights-playback-store", "data"),
)


clientside_callback(
    """
    function(scrub) {
        const video = document.getElementById("rd-insights-video");
        if (video && scrub && scrub.time !== undefined && scrub.time !== null) {
            video.currentTime = scrub.time;
        }
        return "";
    }
    """,
    Output("rd-insights-scrub-ack", "children"),
    Input("rd-insights-scrub-store", "data"),
)


@callback(
    Output("rd-insights-timeline", "figure"),
    Input("rd-insights-series-store", "data"),
    Input("rd-insights-session-select", "value"),
    State("rd-insights-selected-store", "data"),
)
def update_timeline(series_store, session_id, selected_store):
    series_store = series_store or {}
    t_vals = series_store.get("t") or []
    series = series_store.get("series") or {}
    playback_time = (selected_store or {}).get("time") or 0.0
    fig = make_timeline_figure(
        t_vals,
        series,
        playback_time=playback_time,
        q_scale=config.Q_DISPLAY_SCALE,
    )
    shapes = list(fig.layout.shapes) if fig.layout.shapes else []
    if shapes:
        shapes = shapes[:-1]
    playhead_shape = dict(
        type="line",
        x0=playback_time,
        x1=playback_time,
        y0=0,
        y1=1,
        xref="x",
        yref="paper",
        line=dict(width=2, dash="solid", color="rgba(255, 255, 255, 0.7)"),
    )
    selected_time = (selected_store or {}).get("time") or playback_time
    selected_shape = dict(
        type="line",
        x0=selected_time,
        x1=selected_time,
        y0=0,
        y1=1,
        xref="x",
        yref="paper",
        line=dict(width=2, dash="dot", color="rgba(255, 215, 0, 0.7)"),
    )
    fig.update_layout(
        shapes=[playhead_shape, selected_shape] + shapes,
        uirevision=session_id or "insights",
        autosize=False,
        height=260,
    )
    y_range = _compute_y_range(series)
    if y_range:
        fig.update_yaxes(autorange=False, range=list(y_range))
    return fig


@callback(
    Output("rd-insights-timeline", "figure", allow_duplicate=True),
    Input("rd-insights-playback-store", "data"),
    State("rd-insights-timeline", "figure"),
    prevent_initial_call=True,
)
def update_playhead(playback_store, figure):
    if not figure:
        return no_update
    shapes = (figure.get("layout") or {}).get("shapes") or []
    if not shapes:
        return no_update
    current_time = _safe_float((playback_store or {}).get("currentTime"))
    if current_time is None:
        return no_update
    patch = Patch()
    patch["layout"]["shapes"][0]["x0"] = current_time
    patch["layout"]["shapes"][0]["x1"] = current_time
    return patch


@callback(
    Output("rd-insights-timeline", "figure", allow_duplicate=True),
    Input("rd-insights-selected-store", "data"),
    State("rd-insights-timeline", "figure"),
    prevent_initial_call=True,
)
def update_selected_line(selected_store, figure):
    if not figure:
        return no_update
    shapes = (figure.get("layout") or {}).get("shapes") or []
    if len(shapes) < 2:
        return no_update
    selected_time = _safe_float((selected_store or {}).get("time"))
    if selected_time is None:
        return no_update
    patch = Patch()
    patch["layout"]["shapes"][1]["x0"] = selected_time
    patch["layout"]["shapes"][1]["x1"] = selected_time
    return patch


@callback(
    Output("rd-insights-selected-store", "data", allow_duplicate=True),
    Output("rd-insights-scrub-store", "data"),
    Input("rd-insights-timeline", "clickData"),
    Input({"type": "rd-insights-jump", "index": ALL}, "n_clicks"),
    State("rd-insights-peaks-store", "data"),
    prevent_initial_call=True,
)
def update_selected_peak(timeline_click, jump_clicks, peaks):
    peaks = peaks or []
    if ctx.triggered_id == "rd-insights-timeline" and timeline_click:
        point = (timeline_click.get("points") or [{}])[0]
        t_val = _safe_float(point.get("x"))
        peak = _nearest_peak(peaks, t_val)
        if peak:
            return {"peak_id": peak.get("peak_id"), "time": peak.get("video_time")}, {"time": t_val}
        return no_update, {"time": t_val}
    if isinstance(ctx.triggered_id, dict) and ctx.triggered_id.get("type") == "rd-insights-jump":
        peak_id = ctx.triggered_id.get("index")
        for peak in peaks:
            if peak.get("peak_id") == peak_id:
                t_val = peak.get("video_time")
                return {"peak_id": peak_id, "time": t_val}, {"time": t_val}
    return no_update, no_update


@callback(
    Output("rd-insights-overlay", "children"),
    Input("rd-insights-selected-store", "data"),
    State("rd-insights-peaks-store", "data"),
    State("rd-insights-context-store", "data"),
    State("rd-insights-peak-basis", "value"),
)
def update_overlay(selected_store, peaks, contexts, basis_value):
    peaks = peaks or []
    if not peaks:
        return html.Div("No peaks available.", className="insights-overlay-text")
    selected_id = (selected_store or {}).get("peak_id")
    selected_peak = next((p for p in peaks if p.get("peak_id") == selected_id), peaks[0])
    basis_label = _basis_short_label(selected_peak.get("basis") or basis_value)
    return html.Div(
        html.Div(
            f"{basis_label} Peak {selected_peak.get('rank')} · t={_format_time(selected_peak.get('video_time'))}",
            className="insights-overlay-title",
        )
    )


@callback(
    Output("rd-insights-card-grid", "children"),
    Input("rd-insights-peaks-store", "data"),
    Input("rd-insights-context-store", "data"),
    Input("rd-insights-selected-store", "data"),
    State("rd-insights-session-select", "value"),
    State("rd-insights-peak-basis", "value"),
)
def render_peak_cards(peaks, contexts, selected_store, session_id, basis_value):
    peaks = peaks or []
    contexts = contexts or {}
    selected_id = (selected_store or {}).get("peak_id")
    basis = _normalize_basis(basis_value)
    if not peaks:
        return html.Div("No peaks found yet.", className="summary-empty")
    _apply_session_config(session_id)
    video_path = registry.playback_state.video_path
    cards = []
    for peak in peaks:
        peak_id = peak.get("peak_id")
        peak_time = peak.get("video_time") or 0.0
        bucket = int(round(float(peak_time)))
        thumb_name = f"insight_{bucket:06d}.png"
        thumb_path = config.RESONANCE_THUMB_DIR / thumb_name
        if video_path and video_path.exists() and not thumb_path.exists():
            generate_thumbnail(video_path, thumb_path, float(peak_time), width=320)
        thumb_src = f"/resonance/thumb/{thumb_name}?session_id={session_id}" if thumb_path.exists() else None

        context_key = f"{basis}:{peak_id}"
        context = contexts.get(context_key) or contexts.get(peak_id) or {}
        summary = context.get("summary") or "Scene summary pending."
        quote = context.get("quote") or ""
        quote_time = context.get("quote_time") or ""
        tags = context.get("tags") or []

        classes = "insights-peak-card"
        if peak_id == selected_id:
            classes += " is-selected"

        basis_label = _basis_short_label(peak.get("basis") or basis)
        cards.append(
            html.Div(
                [
                    html.Div(
                        [
                            html.Div(f"{basis_label} Peak {peak.get('rank')}", className="insights-peak-rank"),
                            html.Div(_format_time(peak_time), className="insights-peak-time"),
                        ],
                        className="insights-peak-header",
                    ),
                    html.Div(
                        [
                            html.Div(f"X { _format_value(peak.get('x_mean')) }", className="insights-peak-metric"),
                            html.Div(f"HCE { _format_value(peak.get('hce_mean')) }", className="insights-peak-metric"),
                            html.Div(f"Flow { _format_value(peak.get('flow_mean')) }", className="insights-peak-metric"),
                        ],
                        className="insights-peak-metrics",
                    ),
                    html.Img(src=thumb_src, className="insights-peak-thumb")
                    if thumb_src
                    else html.Div(className="insights-peak-thumb placeholder"),
                    html.Div(summary, className="insights-peak-summary"),
                    html.Div(
                        f"\"{quote}\" {quote_time}" if quote else "Quote pending.",
                        className="insights-peak-quote",
                    ),
                    html.Div(
                        [html.Span(tag, className="insights-peak-tag") for tag in tags],
                        className="insights-peak-tags",
                    ),
                    dbc.Button(
                        "Jump to time",
                        id={"type": "rd-insights-jump", "index": peak_id},
                        className="ghost-btn insights-peak-jump",
                        n_clicks=0,
                    ),
                ],
                className=classes,
            )
        )
    return cards


@callback(
    Output("rd-insights-index-store", "data", allow_duplicate=True),
    Output("rd-insights-context-store", "data", allow_duplicate=True),
    Output("rd-insights-chat-store", "data", allow_duplicate=True),
    Output("rd-insights-index-status", "children", allow_duplicate=True),
    Input("rd-insights-link-btn", "n_clicks"),
    State("rd-insights-index-input", "value"),
    State("rd-insights-session-select", "value"),
    State("rd-insights-index-store", "data"),
    prevent_initial_call=True,
)
def link_index(_n, index_id, session_id, index_store):
    if not session_id:
        return no_update, no_update, no_update, "Select a session first."
    if not index_id:
        return no_update, no_update, no_update, "Paste a TwelveLabs index ID."
    session_dir = _resolve_session_dir(session_id)
    cache = load_cache(session_dir)
    previous = cache.get("index_id")
    if previous and previous != index_id:
        cache["peak_context"] = {}
        cache["chat"] = []
        cache["video_id"] = None
    cache["index_id"] = index_id
    save_cache(session_dir, cache)
    return (
        {"index_id": index_id, "video_id": cache.get("video_id")},
        cache.get("peak_context") or {},
        cache.get("chat") or [],
        "Index linked.",
    )


@callback(
    Output("rd-insights-context-store", "data", allow_duplicate=True),
    Output("rd-insights-chat-store", "data", allow_duplicate=True),
    Output("rd-insights-index-status", "children", allow_duplicate=True),
    Input("rd-insights-clear-cache-btn", "n_clicks"),
    State("rd-insights-session-select", "value"),
    State("rd-insights-index-store", "data"),
    prevent_initial_call=True,
)
def clear_insights_cache(_n, session_id, index_store):
    if not session_id:
        return no_update, no_update, "Select a session first."
    session_dir = _resolve_session_dir(session_id)
    path = cache_path(session_dir)
    if path and path.exists():
        try:
            path.unlink()
        except Exception:
            pass
    cache = {
        "index_id": (index_store or {}).get("index_id"),
        "video_id": (index_store or {}).get("video_id"),
        "peak_context": {},
        "chat": [],
    }
    save_cache(session_dir, cache)
    return {}, [], "Cache cleared."


@callback(
    Output("rd-insights-context-store", "data", allow_duplicate=True),
    Output("rd-insights-index-store", "data", allow_duplicate=True),
    Output("rd-insights-index-status", "children", allow_duplicate=True),
    Input("rd-insights-generate-btn", "n_clicks"),
    State("rd-insights-session-select", "value"),
    State("rd-insights-peaks-store", "data"),
    State("rd-insights-context-store", "data"),
    State("rd-insights-index-store", "data"),
    State("rd-insights-peak-basis", "value"),
    State("rd-insights-series-store", "data"),
    prevent_initial_call=True,
)
def generate_peak_context(_n, session_id, peaks, contexts, index_store, basis_value, series_store):
    if not session_id:
        return no_update, no_update, "Select a session first."
    index_id = (index_store or {}).get("index_id")
    if not index_id:
        return no_update, no_update, "Paste a TwelveLabs index ID."
    session_dir = _resolve_session_dir(session_id)
    cache = load_cache(session_dir)
    contexts = dict(contexts or {})
    video_id = (index_store or {}).get("video_id") or cache.get("video_id")
    basis = _normalize_basis(basis_value)
    summary = (series_store or {}).get("summary") or {}
    updated = 0
    for peak in (peaks or []):
        peak_id = peak.get("peak_id")
        context_key = f"{basis}:{peak_id}" if peak_id else None
        if not context_key or context_key in contexts:
            continue
        center = _safe_float(peak.get("video_time")) or 0.0
        window_start = float(peak.get("start_time") or 0.0)
        window_end = float(peak.get("end_time") or 0.0)
        prompt = _compose_peak_prompt(
            peak,
            peaks or [],
            basis,
            summary,
            series_store or {},
            window_start,
            window_end,
        )
        result = summarize_window(
            index_id=index_id,
            start_sec=float(peak.get("start_time") or 0.0),
            end_sec=float(peak.get("end_time") or 0.0),
            video_id=video_id,
            prompt=prompt,
            stream=False,
        )
        if not result.get("ok"):
            continue
        video_id = result.get("video_id") or video_id
        contexts[context_key] = {
            "summary": result.get("summary") or "",
            "quote": result.get("quote") or "",
            "quote_time": result.get("quote_time") or "",
            "tags": result.get("tags") or [],
            "start": peak.get("start_time"),
            "end": peak.get("end_time"),
            "window_start": window_start,
            "window_end": window_end,
            "basis": basis,
        }
        updated += 1
    cache["index_id"] = index_id
    cache["video_id"] = video_id
    cache["peak_context"] = contexts
    save_cache(session_dir, cache)
    status = "No new peaks to analyze." if updated == 0 else f"Generated {updated} peak cards."
    return contexts, {"index_id": index_id, "video_id": video_id}, status


@callback(
    Output("rd-insights-chat-input", "value", allow_duplicate=True),
    Input("rd-insights-template-peaks", "n_clicks"),
    Input("rd-insights-template-why", "n_clicks"),
    Input("rd-insights-template-flow", "n_clicks"),
    prevent_initial_call=True,
)
def fill_template(_peaks, _why, _flow):
    if ctx.triggered_id == "rd-insights-template-peaks":
        return "Explain the top resonance peaks and what is happening in each scene."
    if ctx.triggered_id == "rd-insights-template-why":
        return "Why does this moment create such a spike in resonance?"
    if ctx.triggered_id == "rd-insights-template-flow":
        return "Break down the sustained flow moments and what drives them."
    return no_update


@callback(
    Output("rd-insights-chat-store", "data", allow_duplicate=True),
    Output("rd-insights-chat-input", "value", allow_duplicate=True),
    Output("rd-insights-chat-status", "children"),
    Output("rd-insights-index-store", "data", allow_duplicate=True),
    Input("rd-insights-chat-send", "n_clicks"),
    State("rd-insights-chat-input", "value"),
    State("rd-insights-chat-store", "data"),
    State("rd-insights-peaks-store", "data"),
    State("rd-insights-context-store", "data"),
    State("rd-insights-index-store", "data"),
    State("rd-insights-session-select", "value"),
    State("rd-insights-peak-basis", "value"),
    State("rd-insights-series-store", "data"),
    State("rd-insights-selected-store", "data"),
    prevent_initial_call=True,
)
def handle_chat(_n, prompt, chat_store, peaks, contexts, index_store, session_id, basis_value, series_store, selected_store):
    if not prompt:
        return no_update, no_update, "Type a prompt first.", no_update
    if not session_id:
        return no_update, no_update, "Select a session first.", no_update
    index_id = (index_store or {}).get("index_id")
    if not index_id:
        return no_update, no_update, "Paste a TwelveLabs index ID.", no_update
    session_dir = _resolve_session_dir(session_id)
    cache = load_cache(session_dir)
    video_id = (index_store or {}).get("video_id") or cache.get("video_id")
    peaks = peaks or []
    contexts = contexts or {}
    basis = _normalize_basis(basis_value)
    selected_id = (selected_store or {}).get("peak_id")
    selected_peak = next((p for p in peaks if p.get("peak_id") == selected_id), peaks[0] if peaks else None)
    full_prompt = _compose_chat_prompt(
        prompt or "",
        series_store or {},
        peaks or [],
        basis,
        selected_peak,
        contexts or {},
    )
    result = chat_with_context(index_id=index_id, prompt=full_prompt, video_id=video_id, stream=True)
    chat_store = list(chat_store or [])
    chat_store.append({"role": "user", "text": prompt, "ts": time.time()})
    if not result.get("ok"):
        error = result.get("error") or "Unknown error."
        chat_store.append({"role": "assistant", "text": f"Error: {error}", "ts": time.time()})
        return chat_store, "", f"Chat failed: {error}", no_update
    assistant_text = result.get("text") or ""
    chat_store.append({"role": "assistant", "text": assistant_text, "ts": time.time()})
    cache["index_id"] = index_id
    cache["video_id"] = result.get("video_id") or video_id
    cache["chat"] = chat_store
    save_cache(session_dir, cache)
    return chat_store, "", "Response ready.", {"index_id": index_id, "video_id": cache.get("video_id")}


@callback(
    Output("rd-insights-token-stats", "children"),
    Input("rd-insights-chat-input", "value"),
    Input("rd-insights-series-store", "data"),
    Input("rd-insights-peaks-store", "data"),
    Input("rd-insights-selected-store", "data"),
    Input("rd-insights-context-store", "data"),
    Input("rd-insights-peak-basis", "value"),
)
def update_token_stats(prompt, series_store, peaks, selected_store, contexts, basis_value):
    series_store = series_store or {}
    peaks = peaks or []
    if not series_store or not peaks:
        return "Prompt size: unavailable."
    basis = _normalize_basis(basis_value)
    selected_id = (selected_store or {}).get("peak_id")
    selected_peak = next((p for p in peaks if p.get("peak_id") == selected_id), peaks[0] if peaks else None)
    if not selected_peak:
        return "Prompt size: unavailable."
    chat_prompt = _compose_chat_prompt(
        prompt or "",
        series_store,
        peaks,
        basis,
        selected_peak,
        contexts or {},
    )
    chat_tokens, chat_method = _estimate_token_count(chat_prompt)
    chat_chars = len(chat_prompt)
    summary = series_store.get("summary") or {}
    window_start = float(selected_peak.get("start_time") or 0.0)
    window_end = float(selected_peak.get("end_time") or 0.0)
    peak_prompt = _compose_peak_prompt(
        selected_peak,
        peaks,
        basis,
        summary,
        series_store,
        window_start,
        window_end,
    )
    peak_tokens, peak_method = _estimate_token_count(peak_prompt)
    peak_chars = len(peak_prompt)
    method_label = chat_method if chat_method == peak_method else f"{chat_method}/{peak_method}"
    return (
        "Prompt size "
        f"({method_label}): chat {chat_tokens} tokens / {chat_chars} chars, "
        f"peak card {peak_tokens} tokens / {peak_chars} chars."
    )


@callback(
    Output("rd-insights-chat-log", "children"),
    Input("rd-insights-chat-store", "data"),
)
def render_chat_log(chat_store):
    chat_store = chat_store or []
    if not chat_store:
        return html.Div("Start with a prompt to see insights.", className="insights-chat-empty")
    bubbles = []
    for entry in chat_store:
        role = entry.get("role")
        text = entry.get("text") or ""
        classes = "insights-chat-bubble is-user" if role == "user" else "insights-chat-bubble is-assistant"
        bubbles.append(html.Div(text, className=classes))
    return bubbles


__all__ = ["layout"]
