from __future__ import annotations

import dash_bootstrap_components as dbc
from dash import Input, Output, State, callback, dcc, html, no_update

from aura_studio import config
from aura_studio.app_state import registry
from aura_studio.utils import ritual_templates


def build_layout() -> html.Div:
    return html.Div(
        [
            html.Div(className='aura-backdrop aura-backdrop-sky'),
            html.Div(className='aura-backdrop aura-backdrop-bloom'),
            html.Div(className='aura-backdrop aura-backdrop-vein'),
            dcc.Location(id='as-url'),
            dcc.Store(id='as-autostart-store', data=False),
            dcc.Store(id='as-session-store', storage_type='session'),
            dcc.Store(id='as-live-metrics-store', data={'x': 0.0, 'q': 0.0, 'hce': 0.0, 'flow': 0.0}),
            dcc.Store(id='as-settings-store-v3', storage_type='session', data={'nonce': 0}),
            dcc.Store(id='as-protect-store', storage_type='session', data={'message': 'Protect the Aura: inhale for four, hold for four, release for six.'}),
            dcc.Store(id='as-toast-store', storage_type='session', data={'open': False}),
            dcc.Interval(id='as-live-interval', interval=1000, n_intervals=0),
            html.Div(
                [
                    html.Div(
                        [
                            html.Div('Aura Studio', className='aura-title'),
                            html.Div('Where consciousness meets matter.', className='aura-subtitle aura-script'),
                            html.Div(id='as-topline', className='aura-topline'),
                        ],
                        className='aura-title-wrap',
                    ),
                    html.Div(id='as-phase-pill', className='aura-phase-pill'),
                    html.Div(
                        [
                            html.Div(
                                [
                                    html.Div('Resonance Flow', className='aura-orb-label'),
                                    html.Div(id='as-top-orb-value', className='aura-orb-value'),
                                ],
                                id='as-top-orb',
                                className='aura-orb-shell',
                            ),
                            dbc.Button('Protect the Aura', id='as-protect-button', className='glow-btn aura-protect-btn', n_clicks=0),
                        ],
                        className='aura-top-actions',
                    ),
                ],
                className='aura-topbar glass-card',
            ),
            html.Div(id='as-protect-message', className='aura-protect-message glass-card'),
            html.Div(id='as-toast-host', className='aura-toast-host'),
            html.Div(id='as-page-content', className='aura-page-shell'),
            html.Div(
                [
                    dbc.Button('Portal', href='/', className='aura-nav-btn'),
                    dbc.Button('Live Field', href='/live-field', className='aura-nav-btn'),
                    dbc.Button('Creative Veil', href='/creative-veil', className='aura-nav-btn aura-nav-primary'),
                    dbc.Button('Vision Chamber', href='/vision-chamber', className='aura-nav-btn'),
                    dbc.Button('Archive', href='/archive', className='aura-nav-btn'),
                    dbc.Button('Settings', href='/settings', className='aura-nav-btn'),
                ],
                className='aura-bottom-nav glass-card',
            ),
        ],
        className='aura-app',
    )


@callback(
    Output('as-autostart-store', 'data'),
    Input('as-live-interval', 'n_intervals'),
    State('as-autostart-store', 'data'),
)
def _autostart_engine(_n, done):
    if done:
        return done
    return True


@callback(
    Output('as-live-metrics-store', 'data'),
    Output('as-topline', 'children'),
    Output('as-top-orb-value', 'children'),
    Output('as-top-orb', 'className'),
    Output('as-phase-pill', 'children'),
    Input('as-live-interval', 'n_intervals'),
    State('as-session-store', 'data'),
)
def _update_global_chrome(_n, session_store):
    if registry.live_engine.get_status().get('running') and session_store and session_store.get('session_id'):
        registry.aura_engine.capture_live_state(session_store)
    metrics = registry.aura_engine.current_metrics()
    flow = float(metrics.get('flow') or 0.0)
    if flow >= 5:
        orb_class = 'aura-orb-shell aura-orb-high'
    elif flow >= 2.5:
        orb_class = 'aura-orb-shell aura-orb-mid'
    else:
        orb_class = 'aura-orb-shell aura-orb-low'
    phase = str((session_store or {}).get('phase') or 'portal').replace('_', ' ').title()
    return metrics, ritual_templates.greeting_line(metrics), f'{flow:.1f}', orb_class, phase


@callback(
    Output('as-protect-store', 'data'),
    Output('as-protect-message', 'children'),
    Input('as-protect-button', 'n_clicks'),
)
def _protect_aura(n_clicks):
    prompts = [
        'Protect the Aura: inhale for four, hold for four, release for six.',
        'Let the room soften. Notice the shoulders, jaw, and hands unclench.',
        'Return only when the piece feels like it is meeting you halfway.',
    ]
    index = (n_clicks or 0) % len(prompts)
    message = prompts[index]
    return {'message': message}, message


@callback(
    Output('as-toast-host', 'children'),
    Input('as-toast-store', 'data'),
)
def _render_toast(toast_store):
    toast_store = toast_store or {}
    if not toast_store.get('open'):
        return None
    actions = []
    if toast_store.get('undo_payload'):
        actions.append(dbc.Button('Undo', id='as-toast-undo', className='glow-btn', n_clicks=0))
    actions.append(dbc.Button('Dismiss', id='as-toast-dismiss', className='ghost-btn', n_clicks=0))
    return dbc.Toast(
        [
            html.Div(str(toast_store.get('message') or ''), className='summary-copy'),
            html.Div(actions, className='aura-toast-actions'),
        ],
        header=str(toast_store.get('title') or 'Aura Studio'),
        is_open=True,
        dismissable=False,
        className='aura-toast glass-card',
    )


@callback(
    Output('as-toast-store', 'data', allow_duplicate=True),
    Input('as-toast-dismiss', 'n_clicks'),
    State('as-toast-store', 'data'),
    prevent_initial_call=True,
)
def _dismiss_toast(n_clicks, toast_store):
    if not (n_clicks or 0):
        return no_update
    next_store = dict(toast_store or {})
    next_store['open'] = False
    next_store['undo_payload'] = None
    return next_store


@callback(
    Output('as-session-store', 'data', allow_duplicate=True),
    Output('as-toast-store', 'data', allow_duplicate=True),
    Input('as-toast-undo', 'n_clicks'),
    State('as-toast-store', 'data'),
    State('as-session-store', 'data'),
    prevent_initial_call=True,
)
def _undo_toast_action(n_clicks, toast_store, session_store):
    if not (n_clicks or 0):
        return no_update, no_update
    payload = (toast_store or {}).get('undo_payload') or {}
    workspace = str(payload.get('workspace') or 'creative_veil')
    material = payload.get('material') or {}
    if material:
        store, _manifest, message = registry.aura_engine.restore_material(session_store, material, workspace=workspace)
        return store, {
            'open': True,
            'title': 'Material Restored',
            'message': message,
            'undo_payload': None,
        }
    return no_update, {'open': False, 'undo_payload': None}
