from typing import List, Optional

from dash import html


def render_peak_panel(peaks: List[dict]) -> html.Div:
    if not peaks:
        return html.Div(
            "No peaks yet.",
            className="peak-panel-empty",
        )

    cards = []
    for peak in peaks:
        thumb = peak.get("thumbnail_url")
        t_video = peak.get("video_time")
        hce = peak.get("hce")
        label = f"{t_video:.1f}s" if isinstance(t_video, (int, float)) else "—"
        val = f"{hce:.1f}" if isinstance(hce, (int, float)) else "n/a"
        cards.append(
            html.Div(
                [
                    html.Img(src=thumb, className="peak-thumb") if thumb else html.Div(className="peak-thumb placeholder"),
                    html.Div(
                        [
                            html.Div("HCE Peak", className="peak-title"),
                            html.Div(f"t={label}", className="peak-time"),
                            html.Div(f"HCE {val}", className="peak-value"),
                        ],
                        className="peak-meta",
                    ),
                ],
                className="peak-card glass-card",
            )
        )

    return html.Div(cards, className="peak-panel-list")


__all__ = ["render_peak_panel"]
