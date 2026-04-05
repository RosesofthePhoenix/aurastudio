from __future__ import annotations

import math

import dash_bootstrap_components as dbc
import plotly.graph_objects as go
from dash import Input, Output, State, callback, dcc, html

from aura_studio.app_state import registry
from aura_studio.components.metric_rings import build_metric_rings
from aura_studio.utils import aura_session


layout = dbc.Container(
    [
        html.Div(
            [
                html.Div('Live Consciousness Field', className='page-title'),
                html.Div('A slow, sculptural view of the live field while Val works.', className='page-subtitle'),
            ],
            className='page-headline glass-card',
        ),
        html.Div(id='as-live-banner', className='live-banner glass-card'),
        html.Div(id='as-live-rings', className='page-section'),
        html.Div(
            [
                html.Div(
                    [
                        html.Div('Field Wave', className='section-eyebrow'),
                        dcc.Graph(id='as-live-graph', config={'displayModeBar': False}, className='aura-graph'),
                    ],
                    className='live-wave-card glass-card',
                ),
                html.Div(id='as-live-consultation', className='glass-card live-consultation'),
            ],
            className='live-field-grid',
        ),
    ],
    fluid=True,
    className='page-container aura-page',
)


def _series(history: dict, key: str, multiplier: float = 1.0):
    values = history.get(key) or []
    return [float(value or 0.0) * multiplier for value in values[-60:]]


def _wave_figure(history: dict) -> go.Figure:
    t_series = history.get('t') or []
    if t_series:
        x = [float(point) - float(t_series[-1]) for point in t_series[-60:]]
        flow = _series(history, 'Flow')
        hce = _series(history, 'HCE', multiplier=0.18)
        q = _series(history, 'Q_vibe_focus', multiplier=18.0)
    else:
        x = [index for index in range(-59, 1)]
        flow = [3.2 + math.sin(index / 5.5) * 0.7 for index in range(60)]
        hce = [1.4 + math.sin(index / 7.0) * 0.35 for index in range(60)]
        q = [1.8 + math.cos(index / 6.5) * 0.28 for index in range(60)]

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=x,
            y=flow,
            mode='lines',
            line=dict(color='rgba(212,160,23,0.95)', width=4, shape='spline', smoothing=1.2),
            fill='tozeroy',
            fillcolor='rgba(212,160,23,0.12)',
            hovertemplate='Flow %{y:.2f}<extra></extra>',
            name='Flow',
        )
    )
    fig.add_trace(
        go.Scatter(
            x=x,
            y=q,
            mode='lines',
            line=dict(color='rgba(168,212,232,0.82)', width=3, shape='spline', smoothing=1.2),
            hovertemplate='Q %{y:.2f}<extra></extra>',
            name='Q',
        )
    )
    fig.add_trace(
        go.Scatter(
            x=x,
            y=hce,
            mode='lines',
            line=dict(color='rgba(245,240,232,0.5)', width=2.5, shape='spline', smoothing=1.1),
            hovertemplate='HCE %{y:.2f}<extra></extra>',
            name='HCE',
        )
    )
    fig.add_vline(x=0, line_width=1.5, line_color='rgba(245,240,232,0.35)')
    fig.update_layout(
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)',
        margin=dict(l=10, r=10, t=10, b=10),
        height=420,
        showlegend=False,
        xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
        yaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
    )
    return fig


def _build_consultation_panel(session_store: dict | None, metrics: dict) -> html.Div:
    manifest = aura_session.load_manifest((session_store or {}).get('session_dir'))
    consultation = manifest.get('consultation') or {}
    client_proxy = consultation.get('client_proxy') or {}
    if not client_proxy:
        return html.Div('Client consultation mode will appear here after Intention Invocation.', className='aura-empty-state')
    return html.Div(
        [
            html.Div('Live Consultation Mode', className='section-eyebrow'),
            html.Div(f"Client archetype: {client_proxy.get('archetype', 'Nocturne Oracle')}", className='consultation-title'),
            html.Div(f"Match score: {client_proxy.get('match_score', 0):.1f}", className='consultation-score'),
            html.Div(
                [
                    html.Div(
                        [
                            html.Div('Designer', className='consultation-panel-title'),
                            html.Div(f"Flow {float(metrics.get('flow') or 0.0):.1f}", className='consultation-chip'),
                            html.Div(f"HCE {float(metrics.get('hce') or 0.0):.1f}", className='consultation-chip'),
                        ],
                        className='consultation-panel glass-card',
                    ),
                    html.Div(
                        [
                            html.Div('Client Proxy', className='consultation-panel-title'),
                            html.Div(f"Flow {float(client_proxy.get('flow') or 0.0):.1f}", className='consultation-chip'),
                            html.Div(f"HCE {float(client_proxy.get('hce') or 0.0):.1f}", className='consultation-chip'),
                        ],
                        className='consultation-panel glass-card',
                    ),
                ],
                className='consultation-panel-grid',
            ),
        ]
    )


@callback(
    Output('as-live-rings', 'children'),
    Output('as-live-banner', 'children'),
    Output('as-live-graph', 'figure'),
    Output('as-live-consultation', 'children'),
    Input('as-live-metrics-store', 'data'),
    State('as-session-store', 'data'),
)
def update_live_field(metrics, session_store):
    metrics = metrics or {}
    history = registry.aura_engine.current_history()
    figure = _wave_figure(history)
    hce = float(metrics.get('hce') or 0.0)
    flow = float(metrics.get('flow') or 0.0)
    if hce >= 10:
        title = 'HCE / ACE bloom active'
        copy = 'Transcendent harmony detected. This is a potent moment for gem or silhouette decisions.'
    elif flow >= 4:
        title = 'Resonance lock rising'
        copy = 'Sustained immersion is building. Stay with the current line of inquiry.'
    else:
        title = 'Field still opening'
        copy = 'Protect the aura and let the graph breathe before making structural changes.'
    banner = html.Div([html.Div(title, className='live-banner-title'), html.Div(copy, className='live-banner-copy')])
    return build_metric_rings(metrics, variant='hero'), banner, figure, _build_consultation_panel(session_store, metrics)
