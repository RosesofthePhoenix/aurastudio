from __future__ import annotations

import time

from dash import ALL, Input, Output, State, callback, ctx, dcc, html, no_update
import dash_bootstrap_components as dbc

from aura_studio.app_state import registry
from aura_studio.components.concept_media_panel import build_concept_gallery, build_featured_concept, build_media_gallery
from aura_studio.components.material_card import build_material_gallery
from aura_studio.components.metric_rings import build_metric_rings
from aura_studio.utils import aura_session

SUGGESTIONS = {
    'veil': 'Make the veil longer and more cathedral-like.',
    'obsidian': 'Add sharper obsidian fracture lines and protective edges.',
    'mineral': 'Increase mineral translucence and Bolivianita sparkle.',
    'armor': 'Make the silhouette feel more protective and exoskeletal.',
}


def _default_media_modal_store() -> dict:
    return {'open': False, 'item_id': '', 'zoom': 1.0}


layout = dbc.Container(
    [
        dcc.Store(id='as-assistant-panel-store', data={'open': False}),
        dcc.Store(id='as-creative-generation-store', data={'highlight_ids': [], 'nonce': 0}),
        dcc.Store(id='as-creative-media-modal-store', data=_default_media_modal_store()),
        html.Div(
            [
                html.Div(
                    [
                        html.Div('Creative Veil', className='page-title'),
                        html.Div('Upload fragments, visualize the field, and refine the strongest concept in ritual time.', className='page-subtitle'),
                    ],
                    className='page-headline',
                ),
                html.Div(id='as-provider-badge', className='provider-badge'),
            ],
            className='creative-header glass-card',
        ),
        html.Div(id='as-creative-live-metrics', className='page-section'),
        html.Div(
            [
                html.Div(
                    [
                        html.Div('Material Library', className='section-eyebrow'),
                        html.Div(id='as-creative-library-meta', className='summary-copy'),
                        dcc.Upload(
                            id='as-material-upload',
                            className='aura-upload-zone',
                            children=html.Div('Drag photos or files here to add stones, fabrics, threads, PDFs, and references.'),
                            multiple=True,
                        ),
                        html.Div(id='as-material-gallery', className='page-section'),
                    ],
                    className='glass-card creative-library',
                ),
                html.Div(
                    [
                        html.Div('Veil Canvas', className='section-eyebrow'),
                        html.Div(id='as-creative-intention-summary', className='creative-intention-summary aura-script'),
                        html.Div(id='as-featured-concept', className='creative-stage concept-loading-shell'),
                    ],
                    className='glass-card creative-canvas',
                ),
                html.Div(
                    [
                        html.Div('OpenAI Concept Studies', className='section-eyebrow'),
                        html.Div(id='as-creative-command-copy', className='summary-copy'),
                        html.Div(id='as-concept-gallery', className='page-section concept-loading-shell'),
                    ],
                    className='glass-card creative-results',
                ),
            ],
            className='creative-grid',
        ),
        html.Div(
            [
                dbc.Textarea(
                    id='as-creative-refinement',
                    placeholder='Name the silhouette move, material refinement, visual request, or lookbook request you want held exactly.',
                    className='aura-textarea creative-refinement',
                ),
                dbc.Button('Visualize the Field', id='as-visualize-field', className='glow-btn visualise-btn', n_clicks=0),
                dbc.Button('Move to Production', id='as-move-production', className='ghost-btn', n_clicks=0),
            ],
            className='creative-command-bar glass-card',
        ),
        html.Div(id='as-creative-status', className='page-status'),
        html.Div(
            [
                dbc.Button('Creative Companion', id='as-assistant-orb', className='assistant-orb-btn', n_clicks=0),
                html.Div(
                    [
                        html.Div('Creative Companion', className='section-eyebrow'),
                        html.Div('Type a refinement, visual request, or full PDF lookbook request in the field below.', className='summary-copy'),
                        html.Div('Text ritual active. The companion can clarify, visualize, and assemble lookbooks from your current field.', id='as-assistant-status', className='assistant-status'),
                        html.Div(
                            [
                                dbc.Button('Ask Companion', id='as-assistant-ask', className='glow-btn assistant-ask-btn', n_clicks=0),
                            ],
                            className='assistant-action-row',
                        ),
                        html.Div(id='as-assistant-response', className='assistant-response-card'),
                        html.Div('Refinement prompts', className='section-eyebrow assistant-prompts-label'),
                        html.Div(
                            [
                                dbc.Button(label, id={'type': 'as-assistant-suggestion', 'index': key}, className='ghost-btn assistant-suggestion-btn', n_clicks=0)
                                for key, label in SUGGESTIONS.items()
                            ],
                            className='assistant-suggestion-grid',
                        ),
                    ],
                    id='as-assistant-panel',
                    className='assistant-panel',
                ),
            ],
            className='assistant-orb-shell',
        ),
        dbc.Modal(
            [
                dbc.ModalHeader(
                    [
                        html.Div('Full Resolution Viewer', className='section-eyebrow'),
                        html.Div(
                            [
                                dbc.Button('-', id='as-creative-media-zoom-out', className='ghost-btn aura-media-zoom-btn', n_clicks=0),
                                dbc.Button('Reset', id='as-creative-media-reset', className='ghost-btn aura-media-zoom-btn', n_clicks=0),
                                dbc.Button('+', id='as-creative-media-zoom-in', className='ghost-btn aura-media-zoom-btn', n_clicks=0),
                            ],
                            className='aura-media-zoom-controls',
                        ),
                    ],
                    close_button=False,
                ),
                dbc.ModalBody(id='as-creative-media-modal-body', className='aura-media-modal-body'),
                dbc.ModalFooter(
                    dbc.Button('Close', id='as-creative-media-close', className='ghost-btn', n_clicks=0),
                ),
            ],
            id='as-creative-media-modal',
            is_open=False,
            size='xl',
            centered=True,
            scrollable=True,
            className='aura-media-modal',
        ),
    ],
    fluid=True,
    className='page-container aura-page',
)


def _assistant_badge_text(manifest: dict | None) -> str:
    manifest = manifest or {}
    count = len(aura_session.workspace_concepts(manifest, 'creative_veil'))
    docs = len(aura_session.workspace_documents(manifest, 'creative_veil'))
    return f'OpenAI | {count} concept studies | {docs} generated lookbooks'


def _intention_summary(manifest: dict | None) -> str:
    manifest = manifest or {}
    text = manifest.get('intention_text') or manifest.get('client_intention_text') or 'Begin by naming what the piece is meant to protect, reveal, or carry.'
    return str(text)[:320]


def _generation_highlights(generation_store: dict | None) -> list[str]:
    return [str(item) for item in ((generation_store or {}).get('highlight_ids') or []) if item]


def _entry_media(manifest: dict, entry: dict, workspace: str = 'creative_veil') -> list[dict]:
    media_ids = list(((entry.get('meta') or {}).get('generated_item_ids') or []))
    items = []
    for item_id in media_ids:
        item = aura_session.find_workspace_item(manifest, str(item_id), workspace=workspace)
        if item:
            items.append(item)
    return items


def _chat_history_component(manifest: dict | None) -> html.Div:
    manifest = manifest or {}
    history = aura_session.workspace_chat_history(manifest, 'creative_veil')
    if not history:
        return html.Div('The Creative Companion will answer here once you ask for a refinement reading.', className='summary-copy')
    session_id = manifest.get('session_id') or ''
    bubbles = []
    for entry in history[-8:]:
        role = str(entry.get('role') or 'assistant').lower()
        text = str(entry.get('text') or '').strip()
        media_items = _entry_media(manifest, entry, workspace='creative_veil')
        meta = entry.get('meta') or {}
        meta_bits = []
        if role != 'user' and meta.get('assistant_backend'):
            meta_bits.append(str(meta.get('assistant_backend')))
        if role != 'user' and media_items:
            meta_bits.append(', '.join(sorted({str(item.get('media_type') or 'image').upper() for item in media_items})))
        bubbles.append(
            html.Div(
                [
                    html.Div('Val' if role == 'user' else 'Companion', className='assistant-chat-role'),
                    dcc.Markdown(text, className='assistant-response-copy') if text else None,
                    (
                        build_media_gallery(
                            session_id,
                            media_items,
                            open_id_type='as-open-creative-media',
                            open_button_label='Open Full Resolution',
                            open_scope=f'creative-chat-{entry.get("id")}',
                            empty_text='',
                            gallery_class='assistant-inline-media',
                        )
                        if media_items
                        else None
                    ),
                    html.Div(' • '.join(meta_bits), className='assistant-chat-meta') if meta_bits else None,
                ],
                className=f'assistant-chat-bubble assistant-chat-bubble-{"user" if role == "user" else "assistant"}',
            )
        )
    return html.Div(bubbles, className='assistant-chat-history')


def _modal_body(session_id: str, item: dict, zoom: float) -> html.Div:
    src = aura_session.resolve_asset_src(session_id, item)
    mime = str(item.get('mime') or '')
    transform = {'transform': f'scale({zoom:.2f})', 'transformOrigin': 'top center'}
    if mime == 'application/pdf':
        media = html.Iframe(src=src, className='aura-media-frame', style=transform)
    else:
        media = html.Img(src=src, className='aura-media-image', style=transform)
    return html.Div(
        [
            html.Div(item.get('title') or 'Generated media', className='summary-title'),
            html.Div(item.get('subtitle') or item.get('analysis') or '', className='summary-copy'),
            html.Div(item.get('field_note') or '', className='summary-copy aura-script'),
            html.Div(media, className='aura-media-canvas'),
            html.A('Open asset in a new tab', href=src, target='_blank', className='invite-link'),
        ]
    )


@callback(
    Output('as-creative-live-metrics', 'children'),
    Input('as-live-metrics-store', 'data'),
)
def update_creative_metrics(metrics):
    return build_metric_rings(metrics or {}, variant='default')


@callback(
    Output('as-material-gallery', 'children'),
    Output('as-concept-gallery', 'children'),
    Output('as-featured-concept', 'children'),
    Output('as-provider-badge', 'children'),
    Output('as-creative-library-meta', 'children'),
    Output('as-creative-intention-summary', 'children'),
    Output('as-creative-command-copy', 'children'),
    Output('as-assistant-response', 'children'),
    Input('as-session-store', 'data'),
    Input('as-creative-generation-store', 'data'),
)
def hydrate_creative_veil(session_store, generation_store):
    manifest = registry.aura_engine.load_manifest(session_store)
    highlight_ids = _generation_highlights(generation_store)
    if not manifest:
        empty = html.Div('Open an intention or upload materials to begin.', className='aura-empty-state glass-card')
        return (
            empty,
            empty,
            empty,
            'OpenAI | 0 concept studies | 0 generated lookbooks',
            '0 materials in the library',
            _intention_summary({}),
            'The field will visualize after the first invocation and material upload.',
            _chat_history_component({}),
        )
    session_id = manifest.get('session_id') or ''
    materials = aura_session.workspace_materials(manifest, 'creative_veil')
    concepts = aura_session.workspace_concepts(manifest, 'creative_veil')
    selected = aura_session.workspace_selected_concept(manifest, 'creative_veil')
    library_meta = f"{len(materials)} materials are waiting in the veil."
    command_copy = 'Use the floating companion panel for precise refinements, in-chat image requests, and full PDF lookbook requests.'
    return (
        build_material_gallery(session_id, materials, delete_id_type='as-delete-material'),
        build_concept_gallery(
            session_id,
            concepts,
            manifest.get('selected_concept_id'),
            highlight_ids=highlight_ids,
            open_id_type='as-open-creative-media',
            open_button_label='Open Full Resolution',
            open_scope='creative-results',
        ),
        build_featured_concept(session_id, selected, highlight_ids=highlight_ids),
        _assistant_badge_text(manifest),
        library_meta,
        _intention_summary(manifest),
        command_copy,
        _chat_history_component(manifest),
    )


@callback(
    Output('as-session-store', 'data', allow_duplicate=True),
    Output('as-creative-status', 'children', allow_duplicate=True),
    Input('as-material-upload', 'contents'),
    State('as-material-upload', 'filename'),
    State('as-session-store', 'data'),
    prevent_initial_call=True,
)
def upload_materials(contents, filenames, session_store):
    if not contents:
        return no_update, 'No materials uploaded yet.'
    filenames = filenames or []
    content_list = contents if isinstance(contents, list) else [contents]
    filename_list = filenames if isinstance(filenames, list) else [filenames]
    store, manifest = registry.aura_engine.save_materials(session_store, filename_list, content_list, workspace='creative_veil')
    count = len(manifest.get('materials') or [])
    return store, f'{count} materials are now available in the veil.'


@callback(
    Output('as-session-store', 'data', allow_duplicate=True),
    Output('as-creative-status', 'children', allow_duplicate=True),
    Output('as-creative-generation-store', 'data', allow_duplicate=True),
    Input('as-visualize-field', 'n_clicks'),
    State('as-session-store', 'data'),
    State('as-creative-refinement', 'value'),
    prevent_initial_call=True,
)
def visualize_field(n_clicks, session_store, refinement):
    if not n_clicks:
        return no_update, no_update, no_update
    store, manifest, status = registry.aura_engine.generate_concepts(session_store, refinement or '', workspace='creative_veil')
    concept_ids = [str(item.get('id') or '') for item in aura_session.workspace_concepts(manifest, 'creative_veil') if item.get('id')]
    return store, status, {'highlight_ids': concept_ids, 'nonce': time.time()}


@callback(
    Output('as-session-store', 'data', allow_duplicate=True),
    Output('as-creative-status', 'children', allow_duplicate=True),
    Output('as-creative-generation-store', 'data', allow_duplicate=True),
    Input('as-assistant-ask', 'n_clicks'),
    State('as-session-store', 'data'),
    State('as-creative-refinement', 'value'),
    prevent_initial_call=True,
)
def ask_companion(n_clicks, session_store, refinement):
    if not (n_clicks or 0):
        return no_update, no_update, no_update
    prompt = (refinement or '').strip()
    store, _manifest, result = registry.aura_engine.chat_with_assistant(
        session_store,
        prompt,
        workspace='creative_veil',
        origin='text',
    )
    return store, result.get('status') or 'OpenAI responded.', {'highlight_ids': result.get('fresh_concept_ids') or [], 'nonce': time.time()}


@callback(
    Output('as-session-store', 'data', allow_duplicate=True),
    Output('as-creative-status', 'children', allow_duplicate=True),
    Input({'type': 'as-select-concept', 'index': ALL}, 'n_clicks'),
    State('as-session-store', 'data'),
    prevent_initial_call=True,
)
def select_concept(_clicks, session_store):
    if not any((click or 0) > 0 for click in (_clicks or [])):
        return no_update, no_update
    triggered = ctx.triggered_id
    if not triggered:
        return no_update, no_update
    concept_id = triggered.get('index') if isinstance(triggered, dict) else None
    if not concept_id:
        return no_update, no_update
    store, manifest = registry.aura_engine.select_concept(session_store, concept_id, workspace='creative_veil')
    concept = aura_session.workspace_selected_concept(manifest, 'creative_veil')
    return store, f"{concept.get('title') or 'Concept'} is now carrying the strongest field."


@callback(
    Output('as-session-store', 'data', allow_duplicate=True),
    Output('as-url', 'pathname', allow_duplicate=True),
    Input('as-move-production', 'n_clicks'),
    State('as-session-store', 'data'),
    prevent_initial_call=True,
)
def move_to_production(n_clicks, session_store):
    if not n_clicks:
        return no_update, no_update
    store = registry.aura_engine.ensure_design_session(session_store, phase='production', seed='Production Ritual')
    return store, '/production'


@callback(
    Output('as-session-store', 'data', allow_duplicate=True),
    Output('as-creative-status', 'children', allow_duplicate=True),
    Output('as-toast-store', 'data', allow_duplicate=True),
    Input({'type': 'as-delete-material', 'index': ALL}, 'n_clicks'),
    State('as-session-store', 'data'),
    prevent_initial_call=True,
)
def delete_material(_clicks, session_store):
    if not any((click or 0) > 0 for click in (_clicks or [])):
        return no_update, no_update, no_update
    triggered = ctx.triggered_id
    if not triggered:
        return no_update, no_update, no_update
    material_id = triggered.get('index') if isinstance(triggered, dict) else None
    if not material_id:
        return no_update, no_update, no_update
    store, _manifest, removed, status = registry.aura_engine.delete_material(session_store, material_id, workspace='creative_veil')
    toast = {
        'open': True,
        'title': 'Material Removed',
        'message': f"{removed.get('name') or 'Material'} removed from the veil.",
        'undo_payload': {'workspace': 'creative_veil', 'material': removed},
    }
    return store, status, toast


@callback(
    Output('as-assistant-panel-store', 'data'),
    Input('as-assistant-orb', 'n_clicks'),
    State('as-assistant-panel-store', 'data'),
    prevent_initial_call=True,
)
def toggle_assistant_panel(_clicks, store):
    if not (_clicks or 0):
        return no_update
    opened = bool((store or {}).get('open'))
    return {'open': not opened}


@callback(
    Output('as-assistant-panel', 'className'),
    Input('as-assistant-panel-store', 'data'),
)
def render_assistant_panel(store):
    if (store or {}).get('open'):
        return 'assistant-panel open'
    return 'assistant-panel'


@callback(
    Output('as-creative-refinement', 'value'),
    Input({'type': 'as-assistant-suggestion', 'index': ALL}, 'n_clicks'),
    State('as-creative-refinement', 'value'),
    prevent_initial_call=True,
)
def apply_suggestion(_clicks, current_value):
    if not any((click or 0) > 0 for click in (_clicks or [])):
        return no_update
    triggered = ctx.triggered_id
    if not triggered:
        return no_update
    suggestion_key = triggered.get('index') if isinstance(triggered, dict) else None
    suggestion = SUGGESTIONS.get(str(suggestion_key or ''))
    if not suggestion:
        return no_update
    current_value = (current_value or '').strip()
    if not current_value:
        return suggestion
    return f'{current_value} {suggestion}'


@callback(
    Output('as-creative-media-modal-store', 'data'),
    Input({'type': 'as-open-creative-media', 'item_id': ALL, 'scope': ALL}, 'n_clicks'),
    Input('as-creative-media-close', 'n_clicks'),
    Input('as-creative-media-zoom-in', 'n_clicks'),
    Input('as-creative-media-zoom-out', 'n_clicks'),
    Input('as-creative-media-reset', 'n_clicks'),
    State('as-creative-media-modal-store', 'data'),
    prevent_initial_call=True,
)
def update_creative_media_modal(_open_clicks, close_clicks, zoom_in_clicks, zoom_out_clicks, reset_clicks, store):
    store = dict(store or _default_media_modal_store())
    triggered = ctx.triggered_id
    if isinstance(triggered, dict):
        item_id = triggered.get('item_id')
        if item_id:
            return {'open': True, 'item_id': item_id, 'zoom': 1.0}
    if triggered == 'as-creative-media-close' and (close_clicks or 0):
        return _default_media_modal_store()
    if triggered == 'as-creative-media-zoom-in' and (zoom_in_clicks or 0):
        store['zoom'] = min(float(store.get('zoom') or 1.0) + 0.2, 3.0)
        return store
    if triggered == 'as-creative-media-zoom-out' and (zoom_out_clicks or 0):
        store['zoom'] = max(float(store.get('zoom') or 1.0) - 0.2, 0.6)
        return store
    if triggered == 'as-creative-media-reset' and (reset_clicks or 0):
        store['zoom'] = 1.0
        return store
    return no_update


@callback(
    Output('as-creative-media-modal', 'is_open'),
    Output('as-creative-media-modal-body', 'children'),
    Input('as-creative-media-modal-store', 'data'),
    State('as-session-store', 'data'),
)
def render_creative_media_modal(store, session_store):
    store = store or _default_media_modal_store()
    if not store.get('open') or not store.get('item_id'):
        return False, None
    manifest = registry.aura_engine.load_manifest(session_store)
    item = aura_session.find_workspace_item(manifest, str(store.get('item_id')), workspace='creative_veil')
    if not item:
        return False, None
    session_id = manifest.get('session_id') or ''
    return True, _modal_body(session_id, item, float(store.get('zoom') or 1.0))
