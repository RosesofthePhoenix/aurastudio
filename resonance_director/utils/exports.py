from __future__ import annotations

import csv
import json
import math
import time
from pathlib import Path
from typing import Dict, List, Optional

import plotly.graph_objects as go

from resonance_director import config
from resonance_director.utils.video_thumbs import generate_thumbnail


def _read_ndjson(path: Path) -> List[Dict[str, object]]:
    if not path.exists():
        return []
    rows: List[Dict[str, object]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except Exception:
                continue
    return rows


def _safe_float(value: object) -> Optional[float]:
    try:
        return float(value)
    except Exception:
        return None


def load_state_rows() -> List[Dict[str, object]]:
    return _read_ndjson(config.RESONANCE_STATE_STREAM_PATH)


def _write_csv(rows: List[Dict[str, object]], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "ts_unix",
                "t_session",
                "X",
                "Q_scaled",
                "HCE",
                "Resonance Flow",
                "valid",
                "quality_conf",
            ]
        )
        for row in rows:
            rel = row.get("t_session")
            rel_val = float(rel) if rel is not None else None
            rel_block = row.get("reliability") or {}
            writer.writerow(
                [
                    row.get("ts_unix"),
                    rel_val,
                    row.get("X"),
                    (row.get("Q_vibe_focus") or row.get("Q_abs") or 0.0) * config.Q_DISPLAY_SCALE,
                    row.get("HCE"),
                    row.get("Flow"),
                    rel_block.get("valid"),
                    rel_block.get("quality_conf"),
                ]
            )


def _timeline_plot(rows: List[Dict[str, object]], out_path: Path) -> bool:
    if not rows:
        return False
    t = [float(r.get("t_session") or 0.0) for r in rows]
    x_vals = [float(r.get("X") or 0.0) for r in rows]
    q_vals = [
        float((r.get("Q_vibe_focus") or r.get("Q_abs") or 0.0)) * config.Q_DISPLAY_SCALE
        for r in rows
    ]
    h_vals = [float(r.get("HCE") or 0.0) for r in rows]
    f_vals = [float(r.get("Flow") or 0.0) for r in rows]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=t, y=x_vals, mode="lines", name="X", line=dict(color="#00f5ff", width=3)))
    fig.add_trace(
        go.Scatter(x=t, y=q_vals, mode="lines", name="Q (x10)", line=dict(color="#ff4fd8", width=3))
    )
    fig.add_trace(go.Scatter(x=t, y=h_vals, mode="lines", name="HCE", line=dict(color="#fff2d6", width=3)))
    fig.add_trace(go.Scatter(x=t, y=f_vals, mode="lines", name="Resonance Flow", line=dict(color="#ffd700", width=3)))
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=20, r=20, t=20, b=20),
        height=320,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0.02),
        xaxis=dict(title="Time (s)"),
        yaxis=dict(title="Metric"),
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fig.write_image(str(out_path))
        return True
    except Exception:
        return False


def _detect_peaks(rows: List[Dict[str, object]], threshold: float) -> List[Dict[str, object]]:
    peaks: List[Dict[str, object]] = []
    last_peak_t = -999.0
    for row in rows:
        t_session = float(row.get("t_session") or 0.0)
        hce = float(row.get("HCE") or 0.0)
        if hce < threshold:
            continue
        if t_session - last_peak_t < 4.0:
            continue
        peaks.append(
            {
                "ts_unix": row.get("ts_unix"),
                "t_session": t_session,
                "video_time": t_session,
                "hce": hce,
                "x": row.get("X"),
                "q": (row.get("Q_vibe_focus") or row.get("Q_abs") or 0.0) * config.Q_DISPLAY_SCALE,
            }
        )
        last_peak_t = t_session
    return peaks


def _bucket_key(video_time: float, bucket_sec: float) -> float:
    return math.floor(video_time / bucket_sec) * bucket_sec


def write_scene_locked_aggregate(bucket_sec: float = 0.25) -> List[Dict[str, object]]:
    rows = _read_ndjson(config.RESONANCE_STATE_STREAM_PATH)
    buckets: Dict[float, Dict[str, object]] = {}
    for row in rows:
        video_time = _safe_float(row.get("video_time"))
        video_active = row.get("video_active")
        if video_time is None or not bool(video_active):
            continue
        key = _bucket_key(video_time, bucket_sec)
        bucket = buckets.setdefault(
            key,
            {
                "video_time": key,
                "x_sum": 0.0,
                "q_sum": 0.0,
                "hce_sum": 0.0,
                "flow_sum": 0.0,
                "n_samples": 0,
                "valid_count": 0,
            },
        )
        x_val = _safe_float(row.get("X"))
        q_val = _safe_float(row.get("Q_vibe_focus") or row.get("Q_abs"))
        h_val = _safe_float(row.get("HCE"))
        f_val = _safe_float(row.get("Flow"))
        if x_val is not None:
            bucket["x_sum"] += x_val
        if q_val is not None:
            bucket["q_sum"] += q_val
        if h_val is not None:
            bucket["hce_sum"] += h_val
        if f_val is not None:
            bucket["flow_sum"] += f_val
        bucket["n_samples"] += 1
        valid = row.get("valid")
        if valid is None:
            valid = (row.get("reliability") or {}).get("valid")
        if bool(valid):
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
                "q_mean": bucket["q_sum"] / n_samples,
                "hce_mean": bucket["hce_sum"] / n_samples,
                "flow_mean": bucket["flow_sum"] / n_samples,
                "valid_pct": (bucket["valid_count"] / n_samples) * 100.0,
                "n_samples": n_samples,
            }
        )

    payload = {
        "generated_at": time.time(),
        "bucket_sec": bucket_sec,
        "rows": aggregated,
    }
    config.RESONANCE_SCENE_LOCKED_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = config.RESONANCE_SCENE_LOCKED_PATH.with_suffix(".tmp")
    with tmp_path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    tmp_path.replace(config.RESONANCE_SCENE_LOCKED_PATH)
    return aggregated


def generate_exports(video_path: Optional[Path] = None) -> Dict[str, object]:
    rows = _read_ndjson(config.RESONANCE_STATE_STREAM_PATH)
    if not rows:
        return {"rows": 0, "peaks": 0}

    _write_csv(rows, config.RESONANCE_EXPORT_CSV)
    _timeline_plot(rows, config.RESONANCE_EXPORT_PNG)

    peaks = _detect_peaks(rows, config.HCE_PEAK_THRESHOLD)
    peak_payload: List[Dict[str, object]] = []
    for idx, peak in enumerate(peaks):
        thumb_path = None
        if video_path and video_path.exists():
            thumb_path = config.RESONANCE_THUMB_DIR / f"peak_{idx:03d}.png"
            generate_thumbnail(video_path, thumb_path, peak["t_session"])
        peak_payload.append(
            {
                **peak,
                "thumbnail": str(thumb_path) if thumb_path and thumb_path.exists() else None,
            }
        )

    config.RESONANCE_PEAKS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with config.RESONANCE_PEAKS_PATH.open("w", encoding="utf-8") as f:
        json.dump({"peaks": peak_payload}, f, indent=2)

    return {"rows": len(rows), "peaks": len(peaks)}


__all__ = ["generate_exports", "load_state_rows", "write_scene_locked_aggregate"]
