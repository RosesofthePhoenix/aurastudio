from __future__ import annotations

import dash_bootstrap_components as dbc
from dash import Input, Output, State, callback, ctx, html, no_update

from aura_studio import config
from aura_studio.app_state import registry
from aura_studio.components.metric_rings import build_metric_rings


def _hero_media() -> html.Div:
    if config.UYUNI_VIDEO_URL:
        media = html.Video(src=config.UYUNI_VIDEO_URL, autoPlay=True, loop=True, muted=True, preload='auto', className='portal-video')
    else:
        media = html.Div(className='portal-video-fallback')
    return html.Div([media, html.Div(className='portal-video-overlay')], className='portal-media-shell')


layout = dbc.Container(
    [
        html.Div(
            [
                _hero_media(),
                html.Div(
                    [
                        html.Div('Uyuni dusk transmission', className='portal-atmosphere-pill'),
                        html.Div('Aura Portal', className='section-eyebrow'),
                        html.Div(id='as-portal-greeting', className='portal-greeting'),
                        html.Div('A', className='portal-monogram'),
                        html.Div('Where consciousness meets matter.', className='portal-tagline aura-script'),
                        html.Div(id='as-portal-phrase', className='portal-whisper aura-script'),
                        html.Div('Protect the slowness. Enter only when the field begins to bloom.', className='portal-stage-note'),
                        html.Div(id='as-portal-rings', className='portal-rings-wrap'),
                        html.Div(
                            [
                                html.Div(
                                    [
                                        html.Div('Begin Intention Invocation', className='ritual-card-title'),
                                        html.Div('Open a new ritual, map the words, and reveal the Aura Map.', className='ritual-card-copy'),
                                        dbc.Button('Enter', id='as-portal-begin', className='glow-btn', n_clicks=0),
                                    ],
                                    className='ritual-card glass-card',
                                ),
                                html.Div(
                                    [
                                        html.Div('Enter Creative Veil', className='ritual-card-title'),
                                        html.Div('Upload stones, fabrics, and fragments, then visualize the field.', className='ritual-card-copy'),
                                        dbc.Button('Visualize', id='as-portal-veil', className='ghost-btn', n_clicks=0),
                                    ],
                                    className='ritual-card glass-card',
                                ),
                                html.Div(
                                    [
                                        html.Div('Prepare Delivery Ceremony', className='ritual-card-title'),
                                        html.Div('Generate the note, private reveal, and closing ritual for the client.', className='ritual-card-copy'),
                                        dbc.Button('Seal', id='as-portal-delivery', className='ghost-btn', n_clicks=0),
                                    ],
                                    className='ritual-card glass-card',
                                ),
                            ],
                            className='ritual-card-grid portal-card-grid',
                        ),
                    ],
                    className='portal-hero-content',
                ),
            ],
            className='portal-hero-stage glass-card',
        ),
    ],
    fluid=True,
    className='page-container aura-page portal-page',
)


@callback(
    Output('as-portal-rings', 'children'),
    Output('as-portal-phrase', 'children'),
    Output('as-portal-greeting', 'children'),
    Input('as-live-metrics-store', 'data'),
)
def update_portal(metrics):
    metrics = metrics or {}
    hce = float(metrics.get('hce') or 0.0)
    flow = float(metrics.get('flow') or 0.0)
    q = float(metrics.get('q') or 0.0)
    if hce >= 10 or flow >= 5:
        phrase = 'Transcendent harmony is present. This is a strong moment for material selection.'
    elif q >= 0.1 or flow >= 2.5:
        phrase = 'The aura is gathering coherence. Let the next move arrive instead of forcing it.'
    else:
        phrase = 'The field is quiet and opening. Stay with the slowness.'
    greeting = f'Current field: {hce:.1f} HCE, {flow:.1f} Flow, {q:.3f} Q.'
    return build_metric_rings(metrics, variant='hero'), phrase, greeting


@callback(
    Output('as-session-store', 'data', allow_duplicate=True),
    Output('as-url', 'pathname', allow_duplicate=True),
    Input('as-portal-begin', 'n_clicks'),
    Input('as-portal-veil', 'n_clicks'),
    Input('as-portal-delivery', 'n_clicks'),
    State('as-session-store', 'data'),
    prevent_initial_call=True,
)
def portal_actions(_begin, _veil, _delivery, session_store):
    triggered = ctx.triggered_id
    if not triggered:
        return no_update, no_update
    click_counts = {
        'as-portal-begin': _begin,
        'as-portal-veil': _veil,
        'as-portal-delivery': _delivery,
    }
    if not (click_counts.get(str(triggered)) or 0):
        return no_update, no_update
    if triggered == 'as-portal-begin':
        new_store = registry.aura_engine.ensure_design_session(None, phase='intention', seed='Aura Invocation')
        return new_store, '/intention'
    if triggered == 'as-portal-veil':
        new_store = registry.aura_engine.ensure_design_session(session_store, phase='creative_veil', seed='Creative Veil')
        return new_store, '/creative-veil'
    if triggered == 'as-portal-delivery':
        new_store = registry.aura_engine.ensure_design_session(session_store, phase='delivery', seed='Delivery Ceremony')
        return new_store, '/delivery'
    return no_update, no_update
