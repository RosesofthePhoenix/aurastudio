from typing import List

from dash import html


def render_annotation_panel(annotations: List[dict]) -> html.Div:
    if not annotations:
        return html.Div("No annotations yet.", className="annotation-empty")

    items = []
    for ann in reversed(annotations[-12:]):
        t_val = ann.get("video_time") if ann.get("video_time") is not None else ann.get("t_session")
        label = f"{t_val:.1f}s" if isinstance(t_val, (int, float)) else "—"
        note = ann.get("note") or ""
        items.append(
            html.Div(
                [
                    html.Div(label, className="annotation-time"),
                    html.Div(note, className="annotation-note"),
                ],
                className="annotation-item",
            )
        )
    return html.Div(items, className="annotation-list")


__all__ = ["render_annotation_panel"]
