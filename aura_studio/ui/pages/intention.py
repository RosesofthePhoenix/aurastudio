from __future__ import annotations

from urllib.parse import parse_qs

import dash_bootstrap_components as dbc
from dash import Input, Output, State, callback, html, no_update

from aura_studio import config
from aura_studio.app_state import registry
from aura_studio.components.metric_rings import build_metric_rings
from aura_studio.utils import aura_session


layout = dbc.Container(
    [
        html.Div(id='as-intention-banner', className='page-banner glass-card'),
        html.Div(id='as-intention-metrics', className='page-section'),
        html.Div(
            [
                html.Div(
                    [
                        html.Div('Intention Invocation', className='page-title'),
                        html.Div('Speak or write what the piece is seeking. Let the words arrive slowly.', className='page-subtitle'),
                        dbc.Input(id='as-piece-name', placeholder='Piece name', className='aura-input mb-3'),
                        dbc.Input(id='as-client-name', placeholder='Client name', className='aura-input mb-3'),
                        dbc.Textarea(id='as-intention-text', placeholder='What is the piece being called to hold?', className='aura-textarea mb-3 aura-textarea-lg'),
                        dbc.Textarea(id='as-client-words', placeholder='Client words or spoken note transcript', className='aura-textarea mb-3 aura-textarea-lg'),
                        dbc.Input(id='as-client-voice-note', placeholder='Optional voice note URL or note', className='aura-input mb-3'),
                        dbc.Button('Save & Enter Creative Veil', id='as-save-intention', className='glow-btn', n_clicks=0),
                        html.Div(id='as-intention-status', className='page-status'),
                    ],
                    className='glass-card aura-form-card',
                ),
                html.Div(
                    [
                        html.Div('Aura Map', className='section-eyebrow'),
                        html.Div(id='as-aura-map-panel', className='aura-map-panel'),
                    ],
                    className='glass-card aura-map-card',
                ),
                html.Div(
                    [
                        html.Div('Client Experience', className='section-eyebrow'),
                        html.Div(id='as-intention-link-panel', className='invite-link-panel'),
                        html.Div(id='as-intention-client-panel', className='invite-link-panel mt-3'),
                    ],
                    className='glass-card intention-side-card',
                ),
            ],
            className='intention-grid',
        ),
    ],
    fluid=True,
    className='page-container aura-page',
)


def _build_aura_map_panel(aura_map: dict | None) -> html.Div:
    aura_map = aura_map or {}
    if not aura_map:
        return html.Div('Save the invocation to reveal material affinities and archetypal signature.', className='aura-empty-state')
    return html.Div(
        [
            html.Div(aura_map.get('archetypal_signature') or 'Nocturne Oracle', className='aura-map-title'),
            html.Div(aura_map.get('emotional_frequency') or '', className='aura-map-frequency'),
            html.Div(aura_map.get('poetic_text') or '', className='aura-map-poem aura-script'),
            html.Ul([html.Li(item) for item in aura_map.get('material_affinities') or []], className='aura-map-list'),
        ]
    )


def _build_link_panel(store: dict | None) -> html.Div:
    if not store:
        return html.Div('A private client invitation will appear after the first save.', className='aura-empty-state')
    return html.Div(
        [
            html.Div('Private Client Invitation', className='summary-title'),
            html.Div('Send this link to the client so they can write or speak their intention from their phone.', className='invite-link-note'),
            html.A(store.get('client_invite_url') or '', href=store.get('client_invite_path') or '#', className='invite-link', target='_blank'),
            html.Div('Private Revelations link', className='summary-title mt-3'),
            html.Div('This will stay tokenized all the way through delivery.', className='invite-link-note'),
            html.A(store.get('revelation_url') or '', href=store.get('revelation_path') or '#', className='invite-link', target='_blank'),
        ]
    )


def _build_client_panel(store: dict | None, client_mode: str = 'studio') -> html.Div:
    if client_mode == 'invited-client':
        return html.Div(
            [
                html.Div('Your words are arriving inside the Aura Map.', className='summary-title'),
                html.Div('Val will see the poetic map and live consultation proxy without exposing raw EEG data.', className='invite-link-note'),
            ]
        )
    if not store:
        return html.Div('The live consultation and private revelation flow will appear here once the ritual is saved.', className='aura-empty-state')
    return html.Div(
        [
            html.Div('Client Flow', className='summary-title'),
            html.Div('1. Invite the client to write or record their intention.', className='invite-link-note'),
            html.Div('2. Reveal a poetic Aura Map instead of raw data.', className='invite-link-note'),
            html.Div('3. Carry the same tokenized path into the final Revelations page.', className='invite-link-note'),
            html.A(f"{config.PUBLIC_BASE_URL}{store.get('revelation_path') or ''}", href=store.get('revelation_path') or '#', className='invite-link', target='_blank'),
        ]
    )


@callback(
    Output('as-intention-metrics', 'children'),
    Input('as-live-metrics-store', 'data'),
)
def update_intention_metrics(metrics):
    return build_metric_rings(metrics or {}, variant='default')


@callback(
    Output('as-intention-banner', 'children'),
    Output('as-piece-name', 'value'),
    Output('as-client-name', 'value'),
    Output('as-intention-text', 'value'),
    Output('as-client-words', 'value'),
    Output('as-client-voice-note', 'value'),
    Output('as-aura-map-panel', 'children'),
    Output('as-intention-link-panel', 'children'),
    Output('as-intention-client-panel', 'children'),
    Input('as-url', 'pathname'),
    Input('as-url', 'search'),
    State('as-session-store', 'data'),
)
def hydrate_intention(pathname, search, session_store):
    if pathname != '/intention':
        return (no_update,) * 9
    token = parse_qs((search or '').lstrip('?')).get('token', [None])[0]
    if token:
        manifest = aura_session.find_manifest_by_token(token, 'client_invite_token')
        if not manifest:
            return 'This private intention link is no longer available.', '', '', '', '', '', _build_aura_map_panel({}), html.Div('Invite not found.', className='aura-empty-state'), html.Div('This private ritual link has expired.', className='aura-empty-state')
        banner = f"Private invitation for {manifest.get('piece_name') or 'Aura piece'}"
        store = aura_session.session_store_payload(manifest)
        return (
            banner,
            manifest.get('piece_name') or '',
            manifest.get('client_name') or '',
            manifest.get('intention_text') or '',
            manifest.get('client_intention_text') or '',
            manifest.get('client_voice_note') or '',
            _build_aura_map_panel(manifest.get('aura_map') or {}),
            html.Div('Your words will update the Aura Map for Val in real time.', className='invite-link-note'),
            _build_client_panel(store, 'invited-client'),
        )
    manifest = registry.aura_engine.load_manifest(session_store)
    if not manifest:
        return (
            'Speak or write what the piece is seeking. Let the words arrive slowly.',
            '',
            '',
            '',
            '',
            '',
            _build_aura_map_panel({}),
            _build_link_panel(session_store),
            _build_client_panel(session_store),
        )
    store = aura_session.session_store_payload(manifest)
    return (
        'Speak or write what the piece is seeking. Let the words arrive slowly.',
        manifest.get('piece_name') or '',
        manifest.get('client_name') or '',
        manifest.get('intention_text') or '',
        manifest.get('client_intention_text') or '',
        manifest.get('client_voice_note') or '',
        _build_aura_map_panel(manifest.get('aura_map') or {}),
        _build_link_panel(store),
        _build_client_panel(store, str(manifest.get('client_mode') or 'studio')),
    )


@callback(
    Output('as-session-store', 'data', allow_duplicate=True),
    Output('as-aura-map-panel', 'children', allow_duplicate=True),
    Output('as-intention-status', 'children'),
    Output('as-intention-link-panel', 'children', allow_duplicate=True),
    Output('as-intention-client-panel', 'children', allow_duplicate=True),
    Output('as-url', 'pathname', allow_duplicate=True),
    Input('as-save-intention', 'n_clicks'),
    State('as-session-store', 'data'),
    State('as-url', 'search'),
    State('as-piece-name', 'value'),
    State('as-client-name', 'value'),
    State('as-intention-text', 'value'),
    State('as-client-words', 'value'),
    State('as-client-voice-note', 'value'),
    prevent_initial_call=True,
)
def save_intention(_n_clicks, session_store, search, piece_name, client_name, intention_text, client_words, voice_note):
    if not (_n_clicks or 0):
        return no_update, no_update, no_update, no_update, no_update, no_update
    token = parse_qs((search or '').lstrip('?')).get('token', [None])[0]
    if token:
        manifest = registry.aura_engine.save_client_intention(token, client_name or '', client_words or '', voice_note or '')
        if not manifest:
            return no_update, _build_aura_map_panel({}), 'Invite not found.', html.Div('Unable to save client invocation.', className='aura-empty-state'), html.Div('Unable to complete this ritual.', className='aura-empty-state'), no_update
        store = aura_session.session_store_payload(manifest)
        return no_update, _build_aura_map_panel(manifest.get('aura_map') or {}), 'Aura Map revealed for Val.', html.Div('Your invocation has been received.', className='invite-link-note'), _build_client_panel(store, 'invited-client'), no_update
    store, manifest = registry.aura_engine.save_intention(
        session_store,
        piece_name or 'Untitled Aura Piece',
        client_name or '',
        intention_text or '',
        client_words or '',
        voice_note or '',
    )
    return store, _build_aura_map_panel(manifest.get('aura_map') or {}), 'Intention saved. Entering Creative Veil...', _build_link_panel(store), _build_client_panel(store, 'studio'), '/creative-veil'
