from __future__ import annotations

from dash import Input, Output, State, callback, ctx, dcc, html, no_update
import dash_bootstrap_components as dbc

from aura_studio.app_state import registry
from aura_studio.components.material_card import build_material_gallery
from aura_studio.components.metric_rings import build_metric_rings
from aura_studio.utils import ritual_templates


PRODUCTION_OPTIONS = [
    {'label': 'Shape and veil geometry aligned', 'value': 'geometry'},
    {'label': 'Materials seated without tension', 'value': 'materials'},
    {'label': 'Gem placement feels coherent', 'value': 'gems'},
    {'label': 'Final silhouette carries protection', 'value': 'protection'},
]


layout = dbc.Container(
    [
        html.Div(
            [
                html.Div('Production Ritual', className='page-title'),
                html.Div('Stay with the build as matter catches up to the field.', className='page-subtitle'),
            ],
            className='page-headline glass-card',
        ),
        html.Div(id='as-production-metrics', className='page-section'),
        html.Div(id='as-production-banner', className='live-banner glass-card'),
        html.Div(
            [
                html.Div(
                    [
                        dcc.Checklist(id='as-production-checklist', options=PRODUCTION_OPTIONS, className='aura-checklist'),
                        dbc.Textarea(id='as-production-note', placeholder='Construction notes, timestamps, or voice-note transcript', className='aura-textarea mb-3 aura-textarea-lg'),
                        dcc.Upload(
                            id='as-production-upload',
                            className='aura-upload-zone production-upload-zone',
                            children=html.Div('Drop timestamped progress photos here or tap to add them.'),
                            multiple=True,
                        ),
                        html.Div(
                            [
                                dbc.Button('Save Progress', id='as-production-save', className='ghost-btn', n_clicks=0),
                                dbc.Button('I feel resonance', id='as-production-log', className='glow-btn', n_clicks=0),
                                dbc.Button('Move to Calibration', id='as-production-next', className='ghost-btn', n_clicks=0),
                            ],
                            className='button-row',
                        ),
                        html.Div(id='as-production-status', className='page-status'),
                    ],
                    className='glass-card aura-form-card',
                ),
                html.Div(
                    [
                        html.Div(id='as-production-summary', className='aura-summary-card-content'),
                        html.Div(id='as-production-log-feed', className='production-log-feed'),
                        html.Div(id='as-production-photo-gallery', className='page-section'),
                    ],
                    className='glass-card aura-summary-card',
                ),
            ],
            className='two-column-grid',
        ),
    ],
    fluid=True,
    className='page-container aura-page',
)


def _summary(manifest: dict | None) -> html.Div:
    manifest = manifest or {}
    production = manifest.get('production') or {}
    logs = production.get('quick_logs') or []
    if not manifest:
        return html.Div('Production notes will collect here as the piece is built.', className='aura-empty-state')
    return html.Div(
        [
            html.Div(manifest.get('piece_name') or 'Untitled Aura Piece', className='summary-title'),
            html.Div(f"Checklist completed: {len(production.get('checklist') or [])}/{len(PRODUCTION_OPTIONS)}", className='summary-copy'),
            html.Div(f"Resonance logs: {len(logs)}", className='summary-copy'),
        ]
    )


def _log_feed(manifest: dict | None) -> html.Div:
    manifest = manifest or {}
    logs = (manifest.get('production') or {}).get('quick_logs') or []
    if not logs:
        return html.Div('Quick resonance logs will appear here.', className='summary-copy')
    return html.Div([html.Div(entry.get('note') or 'I feel resonance.', className='timeline-item') for entry in logs[-5:]])


@callback(
    Output('as-production-metrics', 'children'),
    Output('as-production-banner', 'children'),
    Input('as-live-metrics-store', 'data'),
)
def update_production_metrics(metrics):
    metrics = metrics or {}
    flow = float(metrics.get('flow') or 0.0)
    reminder = ritual_templates.production_prompt_lines()[0 if flow < 3 else 1 if flow < 5 else 2]
    banner = html.Div([html.Div('Gentle reminder', className='live-banner-title'), html.Div(reminder, className='live-banner-copy')])
    return build_metric_rings(metrics, variant='default'), banner


@callback(
    Output('as-production-checklist', 'value'),
    Output('as-production-note', 'value'),
    Output('as-production-summary', 'children'),
    Output('as-production-log-feed', 'children'),
    Output('as-production-photo-gallery', 'children'),
    Input('as-session-store', 'data'),
)
def hydrate_production(session_store):
    manifest = registry.aura_engine.load_manifest(session_store)
    if not manifest:
        empty = html.Div('No production ritual is active yet.', className='aura-empty-state')
        return [], '', _summary({}), _log_feed({}), empty
    production = manifest.get('production') or {}
    photos = production.get('photos') or []
    gallery = build_material_gallery(manifest.get('session_id') or '', photos) if photos else html.Div('Production photos will appear here as the build progresses.', className='aura-empty-state glass-card')
    return production.get('checklist') or [], production.get('notes') or '', _summary(manifest), _log_feed(manifest), gallery


@callback(
    Output('as-session-store', 'data', allow_duplicate=True),
    Output('as-production-status', 'children', allow_duplicate=True),
    Input('as-production-upload', 'contents'),
    State('as-production-upload', 'filename'),
    State('as-session-store', 'data'),
    prevent_initial_call=True,
)
def upload_progress_photos(contents, filenames, session_store):
    if not contents:
        return no_update, no_update
    content_list = contents if isinstance(contents, list) else [contents]
    filename_list = filenames if isinstance(filenames, list) else [filenames]
    store, manifest = registry.aura_engine.save_progress_photos(session_store, filename_list, content_list)
    count = len((manifest.get('production') or {}).get('photos') or [])
    return store, f'{count} production images are now part of the ritual record.'


@callback(
    Output('as-session-store', 'data', allow_duplicate=True),
    Output('as-production-status', 'children'),
    Output('as-url', 'pathname', allow_duplicate=True),
    Input('as-production-save', 'n_clicks'),
    Input('as-production-log', 'n_clicks'),
    Input('as-production-next', 'n_clicks'),
    State('as-session-store', 'data'),
    State('as-production-checklist', 'value'),
    State('as-production-note', 'value'),
    prevent_initial_call=True,
)
def save_production(_save, _log, _next, session_store, checklist, note):
    triggered = ctx.triggered_id
    if not triggered:
        return no_update, no_update, no_update
    click_counts = {
        'as-production-save': _save,
        'as-production-log': _log,
        'as-production-next': _next,
    }
    if not (click_counts.get(str(triggered)) or 0):
        return no_update, no_update, no_update
    felt_resonance = triggered == 'as-production-log'
    store, _manifest = registry.aura_engine.save_production_state(session_store, checklist or [], note or '', felt_resonance=felt_resonance)
    if triggered == 'as-production-next':
        return store, 'Production ritual saved. Moving to calibration...', '/calibration'
    if felt_resonance:
        return store, 'Resonance log recorded.', no_update
    return store, 'Production progress saved.', no_update
