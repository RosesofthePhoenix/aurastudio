from __future__ import annotations

from dash import ALL, Input, Output, State, callback, dcc, html, no_update
import dash_bootstrap_components as dbc

from aura_studio.app_state import registry
from aura_studio.components.material_card import build_material_gallery
from aura_studio.utils import aura_session


layout = dbc.Container(
    [
        dcc.Store(id='as-archive-selected-store', storage_type='session'),
        html.Div(
            [
                html.Div('Revelations Archive', className='page-title'),
                html.Div('Filter every ritual session and reopen the full creative replay.', className='page-subtitle'),
            ],
            className='page-headline glass-card',
        ),
        html.Div(
            [
                dbc.Input(id='as-archive-query', placeholder='Search piece or intention', className='aura-input'),
                dbc.Input(id='as-archive-client', placeholder='Filter by client', className='aura-input'),
                dbc.Input(id='as-archive-material', placeholder='Filter by material', className='aura-input'),
                dbc.Input(id='as-archive-min-flow', type='number', min=0, step=0.5, placeholder='Min Flow', className='aura-input'),
                dbc.Input(id='as-archive-min-hce', type='number', min=0, step=1, placeholder='Min HCE', className='aura-input'),
                dbc.Button('Refresh', id='as-archive-refresh', className='ghost-btn', n_clicks=0),
            ],
            className='archive-filter-row glass-card',
        ),
        html.Div(id='as-archive-status', className='page-status'),
        html.Div(
            [
                html.Div(id='as-archive-grid', className='archive-grid'),
                html.Div(id='as-archive-detail', className='glass-card archive-detail-card'),
            ],
            className='archive-main-grid',
        ),
    ],
    fluid=True,
    className='page-container aura-page',
)


def _phase_label(manifest: dict) -> str:
    phase = str(manifest.get('phase') or 'creative_veil').replace('_', ' ').title()
    return phase


def _archive_card(manifest: dict) -> html.Div:
    summary = manifest.get('metric_summary') or {}
    concept = aura_session.archive_preview_concept(manifest)
    src = aura_session.resolve_asset_src(manifest.get('session_id') or '', concept)
    media = html.Img(src=src, className='archive-card-image') if src else html.Div('Aura', className='archive-card-image archive-card-image-fallback')
    subtitle = manifest.get('client_name') or ('Vision Chamber exploration' if manifest.get('phase') == 'vision_chamber' else 'Private commission')
    return html.Div(
        [
            media,
            html.Div(manifest.get('piece_name') or 'Untitled Aura Piece', className='archive-card-title'),
            html.Div(subtitle, className='archive-card-subtitle'),
            html.Div(_phase_label(manifest), className='concept-status-chip concept-status-chip-subtle'),
            html.Div(f"Peak HCE {float(summary.get('peak_hce') or 0.0):.1f} | Peak Flow {float(summary.get('peak_flow') or 0.0):.1f}", className='archive-card-metrics'),
            dbc.Button('Replay Session', id={'type': 'as-archive-open', 'index': manifest.get('session_id')}, className='ghost-btn', n_clicks=0),
        ],
        className='archive-card glass-card',
    )


def _detail_panel(manifest: dict | None) -> html.Div:
    manifest = manifest or {}
    if not manifest:
        return html.Div('Choose a ritual session to replay its images, concepts, materials, and timeline.', className='aura-empty-state')
    concept = aura_session.archive_preview_concept(manifest)
    src = aura_session.resolve_asset_src(manifest.get('session_id') or '', concept)
    timeline = aura_session.timeline_preview(manifest, limit=8)
    summary = manifest.get('metric_summary') or {}
    aura_map = manifest.get('aura_map') or {}
    store = aura_session.session_store_payload(manifest)
    materials = manifest.get('materials') or aura_session.workspace_materials(manifest, 'vision_chamber')
    lookbook = list(manifest.get('lookbook_ideas') or [])
    media = html.Img(src=src, className='archive-detail-image') if src else html.Div('No preview available.', className='aura-empty-state')
    material_gallery = build_material_gallery(manifest.get('session_id') or '', materials[:4]) if materials else html.Div('No materials were captured for this ritual.', className='aura-empty-state glass-card')
    return html.Div(
        [
            html.Div('Session replay', className='section-eyebrow'),
            html.Div(manifest.get('piece_name') or 'Aura Session', className='summary-title'),
            html.Div(manifest.get('client_name') or ('Vision Chamber exploration' if manifest.get('phase') == 'vision_chamber' else 'Private commission'), className='summary-copy'),
            html.Div(_phase_label(manifest), className='concept-status-chip concept-status-chip-subtle'),
            html.Div(f"Peak HCE {float(summary.get('peak_hce') or 0.0):.1f} | Peak Flow {float(summary.get('peak_flow') or 0.0):.1f}", className='archive-card-metrics'),
            html.Div(aura_map.get('archetypal_signature') or 'Nocturne Oracle', className='archive-detail-signature'),
            media,
            html.Div(concept.get('title') or 'Selected concept', className='archive-detail-concept-title'),
            html.Div((manifest.get('delivery') or {}).get('revelation_summary') or '', className='summary-copy'),
            html.Div('Material memory', className='section-eyebrow'),
            material_gallery,
            html.Div('Lookbook ideas', className='section-eyebrow'),
            html.Ul([html.Li(item.get('title') or 'Saved fragment') for item in lookbook[-5:]], className='timeline-list') if lookbook else html.Div('No Lookbook Ideas were saved for this session.', className='summary-copy'),
            html.Div('Timeline', className='section-eyebrow'),
            html.Ul([html.Li(item.get('note') or '') for item in timeline], className='timeline-list'),
            html.Div(
                [
                    dbc.Button('Open Session Replay', id='as-archive-enter-session', className='glow-btn', n_clicks=0),
                    html.A(store.get('revelation_url') or '', href=store.get('revelation_path') or '#', className='invite-link', target='_blank'),
                ],
                className='archive-replay-actions',
            ),
        ]
    )


@callback(
    Output('as-archive-grid', 'children'),
    Output('as-archive-status', 'children'),
    Input('as-archive-refresh', 'n_clicks'),
    Input('as-archive-query', 'value'),
    Input('as-archive-client', 'value'),
    Input('as-archive-material', 'value'),
    Input('as-archive-min-flow', 'value'),
    Input('as-archive-min-hce', 'value'),
)
def update_archive(_refresh, query, client, material, min_flow, min_hce):
    manifests = registry.aura_engine.list_archive(
        {
            'query': query or '',
            'client': client or '',
            'material': material or '',
            'min_flow': min_flow or 0.0,
            'min_hce': min_hce or 0.0,
        }
    )
    if not manifests:
        return html.Div('No archived rituals match the current filters.', className='aura-empty-state glass-card'), 'Archive is empty for these filters.'
    return [_archive_card(manifest) for manifest in manifests], f'{len(manifests)} ritual sessions found.'


@callback(
    Output('as-archive-selected-store', 'data'),
    Output('as-session-store', 'data', allow_duplicate=True),
    Input({'type': 'as-archive-open', 'index': ALL}, 'n_clicks'),
    prevent_initial_call=True,
)
def select_archive_session(_clicks):
    from dash import ctx

    if not any((click or 0) > 0 for click in (_clicks or [])):
        return no_update, no_update
    triggered = ctx.triggered_id
    if not triggered:
        return no_update, no_update
    session_id = triggered.get('index') if isinstance(triggered, dict) else None
    manifest = aura_session.load_manifest(session_id)
    if not manifest:
        return no_update, no_update
    store = aura_session.session_store_payload(manifest)
    return store, store


@callback(
    Output('as-archive-detail', 'children'),
    Input('as-archive-selected-store', 'data'),
    State('as-session-store', 'data'),
)
def hydrate_archive_detail(selected_store, session_store):
    store = selected_store or session_store
    manifest = aura_session.load_manifest((store or {}).get('session_dir'))
    return _detail_panel(manifest)


@callback(
    Output('as-url', 'pathname', allow_duplicate=True),
    Input('as-archive-enter-session', 'n_clicks'),
    prevent_initial_call=True,
)
def enter_selected_session(n_clicks):
    if not n_clicks:
        return no_update
    return '/creative-veil'
