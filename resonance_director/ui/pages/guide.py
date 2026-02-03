import dash_bootstrap_components as dbc
import plotly.graph_objects as go
from dash import Input, Output, State, callback, ctx, dcc, html


def _build_metric_table() -> html.Table:
    rows = [
        {
            "metric": "X",
            "tracks": ["Neural Drive & Attention Engine"],
            "range": "~1.0 - 2.5",
            "interpretation": [
                "Viewer is hooked and alert. High X = audience locked in, no zoning out.",
            ],
            "unique": [
                "Reliable attention truth—tells you if viewers stay engaged, even in quiet beats.",
            ],
        },
        {
            "metric": "Q",
            "tracks": ["Emotional Richness & Immersive Feel"],
            "range": "0 - 2.5+",
            "interpretation": [
                "Scene feels charged and alive. High Q = raw emotional depth and resonance.",
            ],
            "unique": [
                'Captures "what it feels like"—the bridge from focus to emotional impact. Real-time proxy for immersion.',
            ],
        },
        {
            "metric": "HCE",
            "tracks": ["Peak Harmony & Magic Moments"],
            "range": "0.01 - 500+ (bursts/plateaus)",
            "interpretation": [
                'Profound emotional payoff—goosebumps, chills, "wow" beats.',
            ],
            "unique": [
                "Flags signature moments that make scenes legendary and memorable. Your go-to for chills and impact.",
            ],
        },
        {
            "metric": "Resonance Flow",
            "tracks": ["Sustained Immersion & Lock-In"],
            "range": "0 - 100+",
            "interpretation": [
                "Prolonged emotional hold—audience captive for minutes. High Flow = rhythmic lock-in that feels unskippable.",
            ],
            "unique": [
                "The pacing breakthrough: turns charged scenes into unforgettable sustains. Gold band shows exactly where viewers stay hooked—rewatchability secret.",
            ],
        },
    ]

    def _cell(lines):
        return html.Td([html.Div(line) for line in lines])

    return html.Table(
        [
            html.Thead(
                html.Tr(
                    [
                        html.Th("Metric"),
                        html.Th("What It Tracks"),
                        html.Th("Typical Range"),
                        html.Th("Everyday Interpretation (For Directors)"),
                        html.Th("Why It Changes Everything"),
                    ]
                )
            ),
            html.Tbody(
                [
                    html.Tr(
                        [
                            html.Td(row["metric"]),
                            _cell(row["tracks"]),
                            html.Td(row["range"]),
                            _cell(row["interpretation"]),
                            _cell(row["unique"]),
                        ]
                    )
                    for row in rows
                ]
            ),
        ],
        className="guide-table",
    )


def _demo_series(metric: str):
    if metric == "hooked":
        ys = [1.05, 1.1, 1.12, 1.18, 1.3, 1.45, 1.6, 1.78, 2.05, 1.85, 1.72, 1.6]
        color = "#00f5ff"
        caption = "Viewer Hooked – Strong attention hold."
        spike_idx = None
    elif metric == "depth":
        ys = [0.02, 0.03, 0.04, 0.06, 0.08, 0.11, 0.15, 0.2, 0.26, 0.3, 0.28, 0.24]
        color = "#ff4fd8"
        caption = "Emotional depth rising."
        spike_idx = None
    elif metric == "magic":
        ys = [0.3, 0.4, 0.5, 0.8, 1.2, 2.0, 4.5, 7.5, 9.0, 6.0, 4.0, 3.0]
        color = "#fff2d6"
        caption = "Peak harmony approaching."
        spike_idx = None
    elif metric == "portal":
        ys = [0.4, 0.35, 0.5, 0.6, 0.9, 1.2, 3.5, 9.0, 16.0, 6.0, 3.0, 2.0]
        color = "#fff2d6"
        caption = "Signature goosebump moment."
        spike_idx = 8
    elif metric == "lock":
        ys = [1.2, 1.6, 2.4, 3.3, 4.1, 4.8, 5.2, 5.3, 5.2, 5.0, 4.6, 4.2]
        color = "#ffd700"
        caption = "Viewer Locked In – Sustained immersion holding strong."
        spike_idx = None
    else:
        ys = [2.0, 2.4, 3.2, 4.0, 5.0, 6.2, 7.0, 7.4, 7.2, 7.0, 6.6, 6.2]
        color = "#ffd700"
        caption = "Exceptional sustained resonance."
        spike_idx = None
    return ys, color, caption, spike_idx


def _build_demo_figure(metric: str, step: int) -> go.Figure:
    ys, color, _caption, spike_idx = _demo_series(metric)
    xs = list(range(len(ys)))
    max_step = max(1, min(step, len(xs)))
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=xs[:max_step],
            y=ys[:max_step],
            mode="lines",
            line=dict(color=color, width=3),
            fill="tozeroy",
            fillcolor="rgba(255,255,255,0.05)",
            hoverinfo="skip",
        )
    )
    if spike_idx is not None and max_step > spike_idx:
        fig.add_vline(
            x=xs[spike_idx],
            line_width=2,
            line_dash="solid",
            line_color="rgba(255, 215, 0, 0.85)",
        )
    fig.update_layout(
        template="plotly_dark",
        height=180,
        margin=dict(l=10, r=10, t=10, b=10),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        showlegend=False,
    )
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig


layout = dbc.Container(
    [
        html.Div(
            [
                html.Div("Resonance Studio Guide", className="guide-hero-kicker"),
                html.Div("Resonance Metrics: The Secret to Audience Magic", className="guide-hero-title"),
                html.Div("Core Metrics Overview (What They Measure)", className="guide-hero-subtitle"),
            ],
            className="guide-hero glass-card",
        ),
        html.Div(_build_metric_table(), className="guide-card glass-card"),
        html.Div(
            [
                html.Div("Hierarchy", className="section-title"),
                html.Ul(
                    [
                        html.Li("X → The Hook: Stable drive that keeps eyes glued."),
                        html.Li("Q → The Feel: Adds raw emotional richness—turns drive into lived experience."),
                        html.Li("HCE → The Magic: Peak harmony bursts—the chills moments directors chase."),
                        html.Li("Resonance Flow → The Hold: Sustained lock-in—keeps them captive for minutes at a time."),
                    ],
                    className="guide-list",
                ),
            ],
            className="guide-card glass-card",
        ),
        html.Div(
            [
                html.Div(
                    "Why These Metrics Are Perfect for Hollywood Resonance Track",
                    className="section-title",
                ),
                html.P(
                    "Traditional tools give blunt scores. Resonance Studio suite (Director module) delivers four "
                    "layered, second-by-second insights:",
                    className="guide-paragraph",
                ),
                html.Ul(
                    [
                        html.Li("X reveals if audience is paying attention or drifting."),
                        html.Li("Q reveals how deeply they feel (resonance with character, shot beauty)."),
                        html.Li(
                            "HCE flags peak harmony beats—chills, tears, lasting impact (what separates blockbusters from forgettable)."
                        ),
                        html.Li(
                            "Resonance Flow reveals sustained hold—the pacing magic that keeps audiences captive."
                        ),
                    ],
                    className="guide-list",
                ),
                html.Div(style={"height": "8px"}),
                html.P(
                    "(Reliability-gated for clean data in real screenings.)",
                    className="guide-paragraph",
                ),
            ],
            className="guide-card glass-card",
        ),
        html.Div(
            [
                html.Div("Example Badges", className="section-title"),
                html.Div(
                    [
                        html.Button(
                            [
                                html.Span("Hooked", className="metric-badge metric-x level-high"),
                                html.Span("Viewer Hooked – Strong attention hold.", className="guide-badge-text"),
                            ],
                            id="rd-guide-badge-hooked",
                            n_clicks=0,
                            className="guide-badge-item guide-badge-button",
                        ),
                        html.Button(
                            [
                                html.Span("Building Depth", className="metric-badge metric-q level-mid"),
                                html.Span("Emotional depth rising.", className="guide-badge-text"),
                            ],
                            id="rd-guide-badge-depth",
                            n_clicks=0,
                            className="guide-badge-item guide-badge-button",
                        ),
                        html.Button(
                            [
                                html.Span("Magic Rising", className="metric-badge metric-hce level-midhigh"),
                                html.Span("Peak harmony approaching.", className="guide-badge-text"),
                            ],
                            id="rd-guide-badge-magic",
                            n_clicks=0,
                            className="guide-badge-item guide-badge-button",
                        ),
                        html.Button(
                            [
                                html.Span("Peak Harmony Portal", className="metric-badge metric-hce level-peak"),
                                html.Span("Signature goosebump moment.", className="guide-badge-text"),
                            ],
                            id="rd-guide-badge-portal",
                            n_clicks=0,
                            className="guide-badge-item guide-badge-button",
                        ),
                        html.Button(
                            [
                                html.Span("Resonance Lock", className="metric-badge metric-flow level-high"),
                                html.Span("Viewer Locked In – Sustained immersion holding strong.", className="guide-badge-text"),
                            ],
                            id="rd-guide-badge-lock",
                            n_clicks=0,
                            className="guide-badge-item guide-badge-button",
                        ),
                        html.Button(
                            [
                                html.Span("Flow Peak", className="metric-badge metric-flow level-peak"),
                                html.Span("Exceptional sustained resonance.", className="guide-badge-text"),
                            ],
                            id="rd-guide-badge-flow-peak",
                            n_clicks=0,
                            className="guide-badge-item guide-badge-button",
                        ),
                    ],
                    className="guide-badges",
                ),
                html.Div(
                    "Viewer Hooked – Strong attention hold.",
                    id="rd-guide-demo-caption",
                    className="guide-demo-caption",
                ),
            ],
            className="guide-card glass-card",
        ),
        html.Div(
            [
                dcc.Store(id="rd-guide-demo-store", data={"metric": "hooked", "frame": 0, "run_id": 0}),
                dcc.Interval(id="rd-guide-demo-interval", interval=140, n_intervals=0, disabled=True),
                dcc.Graph(
                    id="rd-guide-demo-graph",
                    figure=_build_demo_figure("hooked", 1),
                    config={"displayModeBar": False},
                    className="guide-demo-graph",
                    style={"height": "180px"},
                ),
            ],
            className="guide-demo-card glass-card",
        ),
    ],
    fluid=True,
    className="page-container guide-page",
)


@callback(
    Output("rd-guide-demo-store", "data"),
    Output("rd-guide-demo-graph", "figure"),
    Output("rd-guide-demo-caption", "children"),
    Output("rd-guide-demo-interval", "disabled"),
    Input("rd-guide-demo-interval", "n_intervals"),
    Input("rd-guide-badge-hooked", "n_clicks"),
    Input("rd-guide-badge-depth", "n_clicks"),
    Input("rd-guide-badge-magic", "n_clicks"),
    Input("rd-guide-badge-portal", "n_clicks"),
    Input("rd-guide-badge-lock", "n_clicks"),
    Input("rd-guide-badge-flow-peak", "n_clicks"),
    State("rd-guide-demo-store", "data"),
)
def update_guide_demo(_n, hooked_clicks, depth_clicks, magic_clicks, portal_clicks, lock_clicks, flow_peak_clicks, store):
    store = store or {}
    metric = store.get("metric", "hooked")
    frame = int(store.get("frame", 0) or 0)
    run_id = int(store.get("run_id", 0) or 0)
    triggered = ctx.triggered_id

    triggered_ids = {item["prop_id"].split(".")[0] for item in (ctx.triggered or [])}

    if "rd-guide-badge-hooked" in triggered_ids:
        metric = "hooked"
        frame = 0
        run_id += 1
        disabled = False
    elif "rd-guide-badge-depth" in triggered_ids:
        metric = "depth"
        frame = 0
        run_id += 1
        disabled = False
    elif "rd-guide-badge-magic" in triggered_ids:
        metric = "magic"
        frame = 0
        run_id += 1
        disabled = False
    elif "rd-guide-badge-portal" in triggered_ids:
        metric = "portal"
        frame = 0
        run_id += 1
        disabled = False
    elif "rd-guide-badge-lock" in triggered_ids:
        metric = "lock"
        frame = 0
        run_id += 1
        disabled = False
    elif "rd-guide-badge-flow-peak" in triggered_ids:
        metric = "flow_peak"
        frame = 0
        run_id += 1
        disabled = False
    elif triggered == "rd-guide-demo-interval":
        ys, _color, _caption, _spike_idx = _demo_series(metric)
        frame = min(frame + 1, len(ys))
        disabled = frame >= len(ys)
    else:
        disabled = True

    ys, _color, _caption, _spike_idx = _demo_series(metric)
    step = max(1, min(frame + 1, len(ys)))
    fig = _build_demo_figure(metric, step)
    _ys, _color, caption, _spike_idx = _demo_series(metric)
    return {"metric": metric, "frame": frame, "run_id": run_id}, fig, caption, disabled


__all__ = ["layout"]
