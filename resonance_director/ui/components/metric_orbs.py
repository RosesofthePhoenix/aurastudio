from dash import html


def build_metric_orbs() -> html.Div:
    return html.Div(
        [
            html.Div(
                [
                    html.Div("X", className="metric-orb-label"),
                    html.Div(id="rd-orb-x-value", className="metric-orb-value"),
                ],
                id="rd-orb-x",
                className="metric-orb metric-orb-x",
            ),
            html.Div(
                [
                    html.Div("Q", className="metric-orb-label"),
                    html.Div(id="rd-orb-q-value", className="metric-orb-value"),
                ],
                id="rd-orb-q",
                className="metric-orb metric-orb-q",
            ),
            html.Div(
                [
                    html.Div("HCE", className="metric-orb-label"),
                    html.Div(id="rd-orb-hce-value", className="metric-orb-value"),
                ],
                id="rd-orb-hce",
                className="metric-orb metric-orb-hce",
            ),
        ],
        className="metric-orb-row",
    )


__all__ = ["build_metric_orbs"]
