from typing import Dict, List, Optional

import plotly.graph_objects as go

FLOW_LOCK_THRESHOLD = 4.0
FLOW_LOCK_MIN_SEC = 10.0


def _add_glow_trace(fig: go.Figure, x, y, name: str, color: str, width: int = 2) -> None:
    fig.add_trace(
        go.Scatter(
            x=x,
            y=y,
            mode="lines",
            name=name,
            line=dict(color=color, width=width + 6),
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
            line=dict(color=color, width=width),
            hovertemplate=f"{name}: %{{y:.3f}}<br>t=%{{x:.2f}}s",
        )
    )


def make_timeline_figure(
    t: List[float],
    series: Dict[str, List[object]],
    playback_time: Optional[float] = None,
    annotations: Optional[List[Dict[str, object]]] = None,
    q_scale: float = 1.0,
) -> go.Figure:
    fig = go.Figure()
    if not t:
        fig.update_layout(
            template="plotly_dark",
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            margin=dict(l=10, r=10, t=20, b=20),
            height=260,
        )
        fig.add_annotation(
            text="Waiting for live signal...",
            xref="paper",
            yref="paper",
            x=0.5,
            y=0.5,
            showarrow=False,
        )
        return fig

    x_series = series.get("X", [])
    q_series = series.get("Q_vibe_focus", []) or series.get("Q_abs", [])
    hce_series = series.get("HCE", [])
    flow_series = series.get("Flow", [])

    if x_series:
        _add_glow_trace(fig, t, x_series, "X", "#00f5ff", width=2)
    if q_series:
        scaled_q = [
            (float(val) * q_scale if val is not None else None)
            for val in q_series
        ]
        _add_glow_trace(fig, t, scaled_q, "Q", "#ff4fd8", width=2)
    if hce_series:
        _add_glow_trace(fig, t, hce_series, "HCE", "#fff2d6", width=2)
    if flow_series:
        _add_glow_trace(fig, t, flow_series, "Resonance Flow", "#ffd700", width=2)

    if flow_series and t:
        segments = []
        in_seg = False
        seg_start = None
        for tv, fv in zip(t, flow_series):
            if fv is None:
                if in_seg:
                    seg_end = float(tv)
                    if seg_start is not None and seg_end - seg_start >= FLOW_LOCK_MIN_SEC:
                        segments.append((seg_start, seg_end))
                    in_seg = False
                continue
            if float(fv) >= FLOW_LOCK_THRESHOLD:
                if not in_seg:
                    in_seg = True
                    seg_start = float(tv)
            else:
                if in_seg:
                    seg_end = float(tv)
                    if seg_start is not None and seg_end - seg_start >= FLOW_LOCK_MIN_SEC:
                        segments.append((seg_start, seg_end))
                    in_seg = False
        if in_seg and seg_start is not None:
            seg_end = float(t[-1])
            if seg_end - seg_start >= FLOW_LOCK_MIN_SEC:
                segments.append((seg_start, seg_end))

        for start, end in segments:
            fig.add_vrect(
                x0=start,
                x1=end,
                fillcolor="rgba(255, 215, 0, 0.18)",
                line_width=0,
                layer="below",
            )

    if annotations:
        ann_x = []
        ann_y = []
        ann_text = []
        for ann in annotations:
            x = ann.get("video_time") if ann.get("video_time") is not None else ann.get("t_session")
            if x is None:
                continue
            ann_x.append(float(x))
            y = ann.get("hce")
            ann_y.append(float(y) if isinstance(y, (int, float)) else 0.0)
            note = ann.get("note") or ""
            ann_text.append(note)
        if ann_x:
            fig.add_trace(
                go.Scatter(
                    x=ann_x,
                    y=ann_y,
                    mode="markers",
                    name="Annotations",
                    marker=dict(symbol="diamond", size=10, color="#b7f7ff", line=dict(width=1, color="#ffffff")),
                    hovertemplate="Note: %{text}<br>t=%{x:.2f}s",
                    text=ann_text,
                )
            )

    playback_x = float(playback_time) if playback_time is not None else 0.0
    fig.add_shape(
        type="line",
        x0=playback_x,
        x1=playback_x,
        y0=0,
        y1=1,
        xref="x",
        yref="paper",
        line=dict(width=2, dash="solid", color="rgba(255, 255, 255, 0.7)"),
        name="playback-line",
    )

    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=10, r=10, t=20, b=20),
        height=260,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0.02),
        xaxis=dict(title="Time (s)"),
        yaxis=dict(title="Metric"),
    )
    return fig


__all__ = ["make_timeline_figure"]
