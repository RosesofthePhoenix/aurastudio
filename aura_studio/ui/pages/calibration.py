from __future__ import annotations

from dash import Input, Output, State, callback, html, no_update
import dash_bootstrap_components as dbc

from aura_studio.app_state import registry
from aura_studio.components.concept_media_panel import build_featured_concept
from aura_studio.components.metric_rings import build_metric_rings


layout = dbc.Container(
    [
        html.Div(
            [
                html.Div('Resonance Calibration', className='page-title'),
                html.Div('Confirm that the final piece stayed coherent all the way into form.', className='page-subtitle'),
            ],
            className='page-headline glass-card',
        ),
        html.Div(id='as-calibration-rings', className='page-section'),
        html.Div(
            [
                html.Div(id='as-calibration-summary', className='glass-card aura-summary-card'),
                html.Div(id='as-calibration-featured', className='glass-card aura-summary-card'),
            ],
            className='two-column-grid',
        ),
        html.Div(id='as-calibration-timeline', className='glass-card aura-timeline-card'),
        dbc.Button('This piece is ready', id='as-calibration-ready', className='glow-btn', n_clicks=0),
        html.Div(id='as-calibration-status', className='page-status'),
    ],
    fluid=True,
    className='page-container aura-page',
)


@callback(
    Output('as-calibration-summary', 'children'),
    Output('as-calibration-featured', 'children'),
    Output('as-calibration-timeline', 'children'),
    Output('as-calibration-rings', 'children'),
    Input('as-session-store', 'data'),
)
def hydrate_calibration(session_store):
    report = registry.aura_engine.build_calibration(session_store)
    if not report:
        empty = html.Div('Calibration will appear once the piece has moved through production.', className='aura-empty-state')
        return empty, empty, empty, empty
    metric_summary = report.get('metric_summary') or {}
    metrics = {
        'x': metric_summary.get('current_x'),
        'q': metric_summary.get('current_q'),
        'hce': metric_summary.get('peak_hce'),
        'flow': metric_summary.get('peak_flow'),
    }
    aura_map = report.get('aura_map') or {}
    timeline_items = [
        html.Li(
            [html.Span((item.get('phase') or 'phase').replace('_', ' ').title(), className='timeline-phase'), html.Span(item.get('note') or '', className='timeline-note')],
            className='timeline-item',
        )
        for item in report.get('timeline') or []
    ]
    summary = html.Div(
        [
            html.Div(f"Coherence score: {float(report.get('score') or 0.0):.1f}/100", className='summary-title'),
            html.Div(report.get('summary') or '', className='summary-copy'),
            html.Div(aura_map.get('archetypal_signature') or 'Nocturne Oracle', className='summary-copy'),
        ]
    )
    timeline = html.Div([html.Div('Session timeline', className='section-eyebrow'), html.Ul(timeline_items, className='timeline-list')])
    featured = build_featured_concept((session_store or {}).get('session_id') or '', report.get('selected_concept') or {})
    return summary, featured, timeline, build_metric_rings(metrics, variant='default')


@callback(
    Output('as-session-store', 'data', allow_duplicate=True),
    Output('as-url', 'pathname', allow_duplicate=True),
    Output('as-calibration-status', 'children'),
    Input('as-calibration-ready', 'n_clicks'),
    State('as-session-store', 'data'),
    prevent_initial_call=True,
)
def mark_ready(n_clicks, session_store):
    if not n_clicks:
        return no_update, no_update, no_update
    store = registry.aura_engine.ensure_design_session(session_store, phase='delivery', seed='Delivery Ceremony')
    return store, '/delivery', 'Calibration sealed. Delivery Ceremony is ready.'
