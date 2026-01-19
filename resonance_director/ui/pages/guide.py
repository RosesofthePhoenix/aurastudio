import dash_bootstrap_components as dbc
from dash import html


def _build_metric_table() -> html.Table:
    rows = [
        {
            "metric": "X",
            "tracks": ["Neural Drive & Attention Engine"],
            "range": "~1.0 - 2.5",
            "interpretation": [
                "Energized focus and momentum. High X = audience alert, hooked, invested—no zoning out.",
            ],
            "unique": [
                "Reliable scaffold telling you if viewers are locked in, even through quiet beats. Attention truth.",
            ],
        },
        {
            "metric": "Q",
            "tracks": ["Emotional Richness & Immersive Feel"],
            "range": "0.01 - 0.5+",
            "interpretation": [
                "Vivid aliveness and depth. High Q = scene feels charged, resonant, emotionally alive.",
            ],
            "unique": [
                'Captures "what it feels like"—the bridge from focus to heart.',
                "Closest real-time proxy for audience immersion.",
            ],
        },
        {
            "metric": "HCE",
            "tracks": ["Transcendent Harmony & Magic Moments"],
            "range": "0.01 - 500+ (bursts/plateaus)",
            "interpretation": [
                'Profound awe where depth outpaces drive. Spikes/plateaus = goosebumps, chills, "mind-blown" resonance.',
            ],
            "unique": [
                "Flags legendary beats that elevate scenes from good to unforgettable—your North Star for emotional payoffs.",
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


layout = dbc.Container(
    [
        html.Div(
            [
                html.Div("Resonance Metrics: The Secret to Audience Magic", className="guide-hero-title"),
                html.Div(
                    "Core Metrics Overview (What They Measure)",
                    className="guide-hero-subtitle",
                ),
            ],
            className="guide-hero glass-card",
        ),
        html.Div(_build_metric_table(), className="guide-card glass-card"),
        html.Div(
            [
                html.Div("Hierarchy", className="section-title"),
                html.Ul(
                    [
                        html.Li("X → The Hook: Stable drive that keeps eyes glued (necessary for attention)."),
                        html.Li("Q → The Feel: Adds vivid emotional richness—transforms drive into lived experience."),
                        html.Li("HCE → The Magic: Rare transcendent unity—the chills moments directors chase."),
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
                    "Traditional tools give coarse scores. Resonance Director delivers three layered, "
                    "second-by-second insights:",
                    className="guide-paragraph",
                ),
                html.Ul(
                    [
                        html.Li("X reveals if audience is paying attention or drifting."),
                        html.Li("Q reveals how deeply they feel (resonance with character, shot beauty)."),
                        html.Li(
                            "HCE flags transcendent beats—chills, tears, lasting impact (what separates blockbusters from forgettable)."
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
                        html.Div(
                            [
                                html.Span("Locked In", className="metric-badge metric-x level-high"),
                                html.Span("Viewer Locked In", className="guide-badge-text"),
                            ],
                            className="guide-badge-item",
                        ),
                        html.Div(
                            [
                                html.Span("Vivid Payoff", className="metric-badge metric-q level-high"),
                                html.Span("Emotional Payoff Building", className="guide-badge-text"),
                            ],
                            className="guide-badge-item",
                        ),
                        html.Div(
                            [
                                html.Span("Goosebumps Portal", className="metric-badge metric-hce level-peak"),
                                html.Span("Signature goosebump moment.", className="guide-badge-text"),
                            ],
                            className="guide-badge-item",
                        ),
                    ],
                    className="guide-badges",
                ),
            ],
            className="guide-card glass-card",
        ),
    ],
    fluid=True,
    className="page-container guide-page",
)


__all__ = ["layout"]
