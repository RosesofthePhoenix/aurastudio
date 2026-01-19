from typing import Dict, List, Optional

import plotly.graph_objects as go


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

    if x_series:
        _add_glow_trace(fig, t, x_series, "X", "#00f5ff", width=2)
    if q_series:
        _add_glow_trace(fig, t, q_series, "Q", "#ff4fd8", width=2)
    if hce_series:
        _add_glow_trace(fig, t, hce_series, "HCE", "#ffd166", width=2)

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

    if playback_time is not None:
        fig.add_vline(
            x=playback_time,
            line_width=2,
            line_dash="solid",
            line_color="rgba(255, 255, 255, 0.7)",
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
