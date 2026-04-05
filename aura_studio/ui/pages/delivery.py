from __future__ import annotations

from urllib.parse import parse_qs

from dash import Input, Output, State, callback, ctx, dcc, html, no_update
import dash_bootstrap_components as dbc

from aura_studio.app_state import registry
from aura_studio.utils import aura_session


layout = dbc.Container(
    [
        html.Div(
            [
                html.Div('Delivery Ceremony', className='page-title'),
                html.Div('The final energetic note, packaging ritual, and private revelation live here.', className='page-subtitle'),
            ],
            className='page-headline glass-card',
        ),
        html.Div(
            [
                dbc.Button('Prepare Ceremony', id='as-prepare-delivery', className='glow-btn', n_clicks=0),
                dbc.Button('Seal the Ceremony', id='as-seal-delivery', className='ghost-btn', n_clicks=0),
            ],
            className='button-row',
        ),
        html.Div(id='as-delivery-status', className='page-status'),
        html.Div(id='as-delivery-seal', className='delivery-seal glass-card'),
        html.Div(
            [
                html.Div(
                    [
                        html.Div(id='as-delivery-summary'),
                        dcc.Checklist(id='as-delivery-checklist', persistence=True, persistence_type='session', className='aura-checklist mt-3'),
                    ],
                    className='glass-card aura-summary-card',
                ),
                html.Div(id='as-delivery-note', className='glass-card aura-note-card'),
            ],
            className='two-column-grid',
        ),
        html.Div(id='as-delivery-links', className='glass-card aura-links-card'),
    ],
    fluid=True,
    className='page-container aura-page',
)


def _link_block(title: str, note: str, href: str, path: str) -> html.Div:
    return html.Div(
        [
            html.Div(title, className='summary-title'),
            html.Div(note, className='invite-link-note'),
            html.A(href or '', href=path or '#', className='invite-link', target='_blank'),
        ],
        className='delivery-link-block',
    )


def _build_links(manifest: dict | None) -> html.Div:
    manifest = manifest or {}
    if not manifest:
        return html.Div('Prepare the ceremony to generate private delivery links.', className='aura-empty-state')
    store = aura_session.session_store_payload(manifest)
    return html.Div(
        [
            html.Div('Private Client Links', className='section-eyebrow'),
            html.Div(
                [
                    _link_block('Client invitation', 'For the original invocation ritual.', store.get('client_invite_url') or '', store.get('client_invite_path') or '#'),
                    _link_block('Private revelation', 'For the final reveal and integration ritual.', store.get('revelation_url') or '', store.get('revelation_path') or '#'),
                ],
                className='delivery-link-stack',
            ),
        ]
    )


@callback(
    Output('as-delivery-summary', 'children'),
    Output('as-delivery-note', 'children'),
    Output('as-delivery-links', 'children'),
    Output('as-delivery-checklist', 'options'),
    Output('as-delivery-checklist', 'value'),
    Output('as-delivery-seal', 'children'),
    Output('as-delivery-seal', 'className'),
    Input('as-session-store', 'data'),
)
def hydrate_delivery(session_store):
    manifest = registry.aura_engine.load_manifest(session_store)
    if not manifest:
        empty = html.Div('The delivery ritual will appear once the piece is ready.', className='aura-empty-state')
        return empty, empty, empty, [], [], 'Wax seal waiting', 'delivery-seal glass-card'
    delivery = manifest.get('delivery') or {}
    options = [{'label': step, 'value': step} for step in delivery.get('packaging_steps') or []]
    value = delivery.get('completed_steps') or []
    summary = html.Div(
        [
            html.Div('Packaging ritual', className='section-eyebrow'),
            html.Div(delivery.get('revelation_summary') or 'Prepare the ceremony to generate the final revelation.', className='summary-copy'),
        ]
    )
    note = html.Pre(delivery.get('note') or 'A handwritten note draft will appear here.', className='delivery-note-pre')
    seal_text = 'Wax seal active' if delivery.get('sealed') else 'Wax seal waiting'
    seal_class = 'delivery-seal glass-card sealed' if delivery.get('sealed') else 'delivery-seal glass-card'
    return summary, note, _build_links(manifest), options, value, seal_text, seal_class


@callback(
    Output('as-session-store', 'data', allow_duplicate=True),
    Output('as-delivery-status', 'children'),
    Input('as-prepare-delivery', 'n_clicks'),
    Input('as-seal-delivery', 'n_clicks'),
    State('as-session-store', 'data'),
    State('as-delivery-checklist', 'value'),
    prevent_initial_call=True,
)
def update_delivery(_prepare, _seal, session_store, checklist):
    triggered = ctx.triggered_id
    click_counts = {
        'as-prepare-delivery': _prepare,
        'as-seal-delivery': _seal,
    }
    if not (click_counts.get(str(triggered)) or 0):
        return no_update, no_update
    if triggered == 'as-prepare-delivery':
        store, _manifest = registry.aura_engine.build_delivery(session_store)
        return store, 'Delivery Ceremony prepared. Private reveal links are now live.'
    if triggered == 'as-seal-delivery':
        store, _manifest = registry.aura_engine.save_delivery_state(session_store, checklist or [], seal_now=True)
        return store, 'Delivery Ceremony sealed.'
    return no_update, no_update


def render_revelation(search: str | None):
    token = parse_qs((search or '').lstrip('?')).get('token', [None])[0]
    manifest = aura_session.find_manifest_by_token(token or '', 'revelation_token')
    if not manifest:
        return dbc.Container([html.Div('This revelation link is no longer available.', className='aura-empty-state glass-card')], fluid=True, className='page-container aura-page')
    delivery = manifest.get('delivery') or {}
    concept = aura_session.selected_concept(manifest)
    src = aura_session.resolve_asset_src(manifest.get('session_id') or '', concept)
    prompts = delivery.get('integration_prompts') or []
    timeline = aura_session.timeline_preview(manifest, limit=6)
    return dbc.Container(
        [
            html.Div(manifest.get('piece_name') or 'Aura Revelation', className='revelation-title'),
            html.Div(delivery.get('revelation_summary') or '', className='revelation-summary glass-card'),
            html.Img(src=src, className='revelation-image glass-card') if src else html.Div('No visual replay available.', className='aura-empty-state glass-card'),
            html.Pre(delivery.get('note') or '', className='delivery-note-pre glass-card revelation-note'),
            html.Div([html.Div('How to integrate this piece', className='section-eyebrow'), html.Ul([html.Li(item) for item in prompts], className='timeline-list')], className='glass-card'),
            html.Div([html.Div('Creation highlights', className='section-eyebrow'), html.Ul([html.Li(item.get('note') or '') for item in timeline], className='timeline-list')], className='glass-card'),
        ],
        fluid=True,
        className='page-container aura-page aura-revelation-page',
    )
