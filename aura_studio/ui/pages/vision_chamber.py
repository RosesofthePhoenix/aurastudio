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
    'clarify': 'Hold this exactly as written and organize it into a cleaner brief.',
    'materials': 'Clarify the materials and execution notes without changing the vision.',
    'silhouette': 'Refine the silhouette language but stay completely true to the current direction.',
    'visualize': 'Show me this as a concept.',
}


def _default_media_modal_store() -> dict:
    return {'open': False, 'item_id': '', 'zoom': 1.0}


layout = dbc.Container(
    [
        dcc.Store(id='as-vision-generation-store', data={'highlight_ids': [], 'nonce': 0}),
        dcc.Store(id='as-vision-media-modal-store', data=_default_media_modal_store()),
        html.Div(
            [
                html.Div(
                    [
                        html.Div('Vision Chamber', className='page-title'),
                        html.Div('A private conversational sanctuary for clarifying, holding, and slowly refining Val’s vision.', className='page-subtitle'),
                    ],
                    className='page-headline',
                ),
                html.Div(id='as-vision-provider-badge', className='provider-badge'),
            ],
            className='creative-header glass-card',
        ),
        html.Div(id='as-vision-live-metrics', className='page-section'),
        html.Div(
            [
                html.Div(
                    [
                        html.Div('Conversations', className='section-eyebrow'),
                        html.Div('Each chamber thread keeps its own materials, generated studies, and text history.', className='summary-copy'),
                        dbc.Button('New Conversation', id='as-new-vision-conversation', className='glow-btn', n_clicks=0),
                        html.Div(id='as-vision-conversation-list', className='vision-conversation-list'),
                        html.Hr(className='vision-rail-divider'),
                        html.Div('Exploration Materials', className='section-eyebrow'),
                        html.Div(id='as-vision-library-meta', className='summary-copy'),
                        dcc.Upload(
                            id='as-vision-material-upload',
                            className='aura-upload-zone',
                            children=html.Div('Drag photos or files here to gather stones, fabrics, fragments, references, and PDFs for this conversation.'),
                            multiple=True,
                        ),
                        html.Div(id='as-vision-material-gallery', className='page-section'),
                    ],
                    className='glass-card vision-material-rail',
                ),
                html.Div(
                    [
                        html.Div(
                            [
                                html.Div('Conversation', className='section-eyebrow'),
                                html.Div('Private, slow, and faithful to your exact direction.', className='summary-copy'),
                                html.Div(id='as-vision-command-copy', className='summary-copy vision-chat-copy'),
                            ],
                            className='vision-chat-header',
                        ),
                        html.Div(id='as-vision-prompt-summary', className='vision-chat-context aura-script'),
                        html.Div(id='as-vision-response', className='vision-chat-thread'),
                        html.Div(
                            [
                                dbc.Textarea(
                                    id='as-vision-refinement',
                                    placeholder='Tell the companion exactly what to hold, clarify, refine, visualize, or turn into a full PDF lookbook...',
                                    className='aura-textarea vision-chat-input',
                                ),
                                html.Div(
                                    [
                                        dbc.Button('Ask Companion', id='as-vision-ask', className='glow-btn', n_clicks=0),
                                        dbc.Button('Show This as a Concept', id='as-vision-visualize', className='ghost-btn', n_clicks=0),
                                        dbc.Button('Build Full PDF Lookbook', id='as-vision-build-pdf', className='ghost-btn', n_clicks=0),
                                    ],
                                    className='vision-chat-actions',
                                ),
                                html.Div(
                                    [
                                        dbc.Button(label, id={'type': 'as-vision-suggestion', 'index': key}, className='ghost-btn vision-suggestion-btn', n_clicks=0)
                                        for key, label in SUGGESTIONS.items()
                                    ],
                                    className='vision-suggestion-row',
                                ),
                            ],
                            id='as-vision-chat-composer',
                            className='vision-chat-composer',
                        ),
                    ],
                    id='as-vision-chat-shell',
                    className='glass-card vision-chat-shell vision-chat-shell-static',
                ),
                html.Div(
                    [
                        html.Div(
                            [
                                html.Div('Current Concept', className='section-eyebrow'),
                                html.Div(id='as-vision-selected-concept', className='concept-loading-shell'),
                            ],
                            className='vision-selected-shell',
                        ),
                        html.Div(
                            [
                                html.Div('Generated Fragments', className='section-eyebrow'),
                                html.Div('Concepts appear only when you explicitly ask to visualize what you have named.', className='summary-copy'),
                                html.Div(id='as-vision-concept-gallery', className='page-section concept-loading-shell'),
                            ],
                            className='vision-fragments-shell',
                        ),
                        html.Div(
                            [
                                html.Div('Generated Lookbooks', className='section-eyebrow'),
                                html.Div('PDF lookbooks appear here when you explicitly ask for a complete downloadable document.', className='summary-copy'),
                                html.Div(id='as-vision-document-gallery', className='vision-document-gallery'),
                            ],
                            className='vision-lookbook-shell',
                        ),
                    ],
                    className='glass-card vision-results-rail',
                ),
            ],
            className='vision-chamber-grid',
        ),
        html.Div(id='as-vision-status', className='page-status'),
        html.Div(
            [
                html.Div('Saved Concepts / Lookbook Ideas', className='section-eyebrow'),
                html.Div('Saved items persist across sessions so the chamber can support long-range research and future collection study.', className='summary-copy'),
                html.Div(id='as-lookbook-ideas', className='vision-lookbook-grid'),
            ],
            className='glass-card vision-saved-library-shell',
        ),
        dbc.Modal(
            [
                dbc.ModalHeader(
                    [
                        html.Div('Full Resolution Viewer', className='section-eyebrow'),
                        html.Div(
                            [
                                dbc.Button('-', id='as-vision-media-zoom-out', className='ghost-btn aura-media-zoom-btn', n_clicks=0),
                                dbc.Button('Reset', id='as-vision-media-reset', className='ghost-btn aura-media-zoom-btn', n_clicks=0),
                                dbc.Button('+', id='as-vision-media-zoom-in', className='ghost-btn aura-media-zoom-btn', n_clicks=0),
                            ],
                            className='aura-media-zoom-controls',
                        ),
                    ],
                    close_button=False,
                ),
                dbc.ModalBody(id='as-vision-media-modal-body', className='aura-media-modal-body'),
                dbc.ModalFooter(dbc.Button('Close', id='as-vision-media-close', className='ghost-btn', n_clicks=0)),
            ],
            id='as-vision-media-modal',
            is_open=False,
            size='xl',
            centered=True,
            scrollable=True,
            className='aura-media-modal',
        ),
    ],
    fluid=True,
    className='page-container aura-page vision-chamber-page',
)


def _assistant_badge_text(manifest: dict | None) -> str:
    manifest = manifest or {}
    concepts = aura_session.workspace_concepts(manifest, 'vision_chamber')
    documents = aura_session.workspace_documents(manifest, 'vision_chamber')
    saved_count = len(registry.aura_engine.load_saved_lookbook())
    conversation_count = len(aura_session.vision_conversations(manifest))
    return f'OpenAI | {conversation_count} conversations | {len(concepts)} fragments | {len(documents)} lookbooks | {saved_count} saved items'


def _prompt_summary(manifest: dict | None) -> str:
    manifest = manifest or {}
    active = aura_session.active_vision_conversation(manifest)
    text = active.get('prompt') or manifest.get('intention_text') or 'Begin by naming the direction exactly as you want it held.'
    return str(text)[:320]


def _generation_highlights(generation_store: dict | None) -> list[str]:
    return [str(item) for item in ((generation_store or {}).get('highlight_ids') or []) if item]


def _conversation_list(manifest: dict | None) -> html.Div:
    manifest = manifest or {}
    active = aura_session.active_vision_conversation(manifest)
    active_id = str(active.get('id') or '')
    buttons = []
    for conversation in aura_session.vision_conversations(manifest):
        conversation_id = str(conversation.get('id') or '')
        classes = 'ghost-btn vision-conversation-btn'
        if conversation_id == active_id:
            classes += ' active'
        buttons.append(
            dbc.Button(
                conversation.get('title') or 'Conversation',
                id={'type': 'as-vision-switch-conversation', 'index': conversation_id},
                className=classes,
                n_clicks=0,
            )
        )
    if not buttons:
        return html.Div('No conversations are open yet.', className='aura-empty-state glass-card')
    return html.Div(buttons, className='vision-conversation-stack')


def _entry_media(manifest: dict, entry: dict) -> list[dict]:
    media_ids = list(((entry.get('meta') or {}).get('generated_item_ids') or []))
    items = []
    for item_id in media_ids:
        item = aura_session.find_workspace_item(manifest, str(item_id), workspace='vision_chamber')
        if item:
            items.append(item)
    return items


def _chat_history_component(manifest: dict | None) -> html.Div:
    manifest = manifest or {}
    history = aura_session.workspace_chat_history(manifest, 'vision_chamber')
    if not history:
        return html.Div(
            [
                html.Div('Aura is listening.', className='assistant-chat-role'),
                html.Div(
                    'Type into the chamber and the companion will organize, refine, visualize, or assemble documents without drifting away from Val’s original direction.',
                    className='summary-copy',
                ),
            ],
            className='vision-chat-empty glass-card',
        )
    session_id = manifest.get('session_id') or ''
    bubbles = []
    for entry in history[-18:]:
        role = str(entry.get('role') or 'assistant').lower()
        text = str(entry.get('text') or '').strip()
        media_items = _entry_media(manifest, entry)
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
                            open_id_type='as-open-vision-media',
                            save_id_type='as-save-lookbook-item',
                            save_button_label='Save to Lookbook Ideas',
                            open_scope=f'vision-chat-open-{entry.get("id")}',
                            save_scope=f'vision-chat-save-{entry.get("id")}',
                            gallery_class='assistant-inline-media',
                            empty_text='',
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


def _find_any_media_item(manifest: dict, item_id: str) -> dict:
    item = aura_session.find_workspace_item(manifest, item_id, workspace='vision_chamber')
    if item:
        return item
    for entry in registry.aura_engine.load_saved_lookbook():
        if entry.get('idea_id') == item_id or entry.get('source_item_id') == item_id:
            return entry
    return {}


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
            html.Div(item.get('note') or item.get('field_note') or '', className='summary-copy aura-script'),
            html.Div(media, className='aura-media-canvas'),
            html.A('Open asset in a new tab', href=src, target='_blank', className='invite-link'),
        ]
    )


def _coerce_prompt(current_value: str, mode: str) -> str:
    base = str(current_value or '').strip()
    if mode == 'visualize':
        if not base:
            return 'Show me this as a concept.'
        lowered = base.lower()
        if 'concept' in lowered or 'visualize' in lowered or 'image' in lowered or 'render' in lowered:
            return base
        return f'{base} Show me this as a concept.'
    if mode == 'pdf':
        if not base:
            return 'Create a full PDF lookbook for this direction.'
        lowered = base.lower()
        if 'pdf' in lowered and 'lookbook' in lowered:
            return base
        return f'{base} Create a full PDF lookbook for this direction.'
    return base


@callback(
    Output('as-vision-live-metrics', 'children'),
    Input('as-live-metrics-store', 'data'),
)
def update_vision_metrics(metrics):
    return build_metric_rings(metrics or {}, variant='default')


@callback(
    Output('as-vision-conversation-list', 'children'),
    Output('as-vision-material-gallery', 'children'),
    Output('as-vision-selected-concept', 'children'),
    Output('as-vision-concept-gallery', 'children'),
    Output('as-vision-document-gallery', 'children'),
    Output('as-lookbook-ideas', 'children'),
    Output('as-vision-provider-badge', 'children'),
    Output('as-vision-library-meta', 'children'),
    Output('as-vision-prompt-summary', 'children'),
    Output('as-vision-command-copy', 'children'),
    Output('as-vision-response', 'children'),
    Input('as-session-store', 'data'),
    Input('as-vision-generation-store', 'data'),
)
def hydrate_vision_chamber(session_store, generation_store):
    manifest = registry.aura_engine.load_manifest(session_store)
    highlight_ids = _generation_highlights(generation_store)
    if not manifest:
        empty = html.Div('Open the chamber by creating a conversation or uploading materials.', className='aura-empty-state glass-card')
        return (
            empty,
            empty,
            empty,
            empty,
            empty,
            html.Div('No Lookbook Ideas have been saved yet.', className='aura-empty-state glass-card'),
            'OpenAI | 0 conversations | 0 fragments | 0 lookbooks | 0 saved items',
            '0 exploration materials in the chamber',
            _prompt_summary({}),
            'Type to clarify the direction, ask explicitly for a concept, or request a full PDF lookbook.',
            _chat_history_component({}),
        )

    session_id = manifest.get('session_id') or ''
    materials = aura_session.workspace_materials(manifest, 'vision_chamber')
    concepts = aura_session.workspace_concepts(manifest, 'vision_chamber')
    documents = aura_session.workspace_documents(manifest, 'vision_chamber')
    selected = aura_session.workspace_selected_concept(manifest, 'vision_chamber')
    saved_library = list(reversed(registry.aura_engine.load_saved_lookbook()))[:12]

    return (
        _conversation_list(manifest),
        build_material_gallery(session_id, materials, delete_id_type='as-vision-delete-material'),
        build_featured_concept(
            session_id,
            selected,
            highlight_ids=highlight_ids,
            eyebrow_text='Current Concept',
            empty_text='Ask the companion to show a concept or select a fragment from the rail.',
        ),
        build_concept_gallery(
            session_id,
            concepts,
            (aura_session.active_vision_conversation(manifest) or {}).get('selected_concept_id'),
            select_id_type='as-vision-select-concept',
            highlight_ids=highlight_ids,
            save_id_type='as-save-lookbook-item',
            save_button_label='Save to Lookbook Ideas',
            select_button_label='Focus Fragment',
            open_id_type='as-open-vision-media',
            open_button_label='Open Full Resolution',
            open_scope='vision-fragments',
            save_scope='vision-fragments',
            empty_text='Ask explicitly to visualize this and concept fragments will appear here.',
        ),
        build_media_gallery(
            session_id,
            documents,
            open_id_type='as-open-vision-media',
            save_id_type='as-save-lookbook-item',
            save_button_label='Save to Lookbook Ideas',
            open_scope='vision-documents',
            save_scope='vision-documents',
            empty_text='No generated lookbooks yet for this conversation.',
            gallery_class='vision-document-grid',
        ),
        build_media_gallery(
            session_id,
            saved_library,
            open_id_type='as-open-vision-media',
            open_scope='vision-saved-library',
            empty_text='No Lookbook Ideas have been saved yet.',
            gallery_class='vision-lookbook-grid',
        ),
        _assistant_badge_text(manifest),
        f'{len(materials)} exploration materials are tied to this active conversation.',
        _prompt_summary(manifest),
        'Type to clarify the direction, ask explicitly for a concept, or request a full PDF lookbook from the same chamber context.',
        _chat_history_component(manifest),
    )


@callback(
    Output('as-session-store', 'data', allow_duplicate=True),
    Output('as-vision-status', 'children', allow_duplicate=True),
    Input('as-new-vision-conversation', 'n_clicks'),
    State('as-session-store', 'data'),
    prevent_initial_call=True,
)
def create_conversation(n_clicks, session_store):
    if not (n_clicks or 0):
        return no_update, no_update
    store, conversation_manifest, conversation = registry.aura_engine.create_vision_conversation(session_store)
    _ = conversation_manifest
    return store, f"{conversation.get('title') or 'Conversation'} is ready inside the chamber."


@callback(
    Output('as-session-store', 'data', allow_duplicate=True),
    Output('as-vision-status', 'children', allow_duplicate=True),
    Input({'type': 'as-vision-switch-conversation', 'index': ALL}, 'n_clicks'),
    State('as-session-store', 'data'),
    prevent_initial_call=True,
)
def switch_conversation(_clicks, session_store):
    if not any((click or 0) > 0 for click in (_clicks or [])):
        return no_update, no_update
    triggered = ctx.triggered_id
    if not triggered:
        return no_update, no_update
    conversation_id = triggered.get('index') if isinstance(triggered, dict) else None
    if not conversation_id:
        return no_update, no_update
    store, _manifest, conversation = registry.aura_engine.switch_vision_conversation(session_store, conversation_id)
    return store, f"{conversation.get('title') or 'Conversation'} is now active."


@callback(
    Output('as-session-store', 'data', allow_duplicate=True),
    Output('as-vision-status', 'children', allow_duplicate=True),
    Input('as-vision-material-upload', 'contents'),
    State('as-vision-material-upload', 'filename'),
    State('as-session-store', 'data'),
    prevent_initial_call=True,
)
def upload_vision_materials(contents, filenames, session_store):
    if not contents:
        return no_update, 'No exploration materials uploaded yet.'
    filenames = filenames or []
    content_list = contents if isinstance(contents, list) else [contents]
    filename_list = filenames if isinstance(filenames, list) else [filenames]
    store, manifest = registry.aura_engine.save_materials(session_store, filename_list, content_list, workspace='vision_chamber')
    count = len(aura_session.workspace_materials(manifest, 'vision_chamber'))
    return store, f'{count} exploration materials entered the active conversation.'


@callback(
    Output('as-session-store', 'data', allow_duplicate=True),
    Output('as-vision-status', 'children', allow_duplicate=True),
    Output('as-vision-generation-store', 'data', allow_duplicate=True),
    Output('as-vision-refinement', 'value', allow_duplicate=True),
    Input('as-vision-ask', 'n_clicks'),
    Input('as-vision-visualize', 'n_clicks'),
    Input('as-vision-build-pdf', 'n_clicks'),
    State('as-session-store', 'data'),
    State('as-vision-refinement', 'value'),
    prevent_initial_call=True,
)
def ask_vision_companion(ask_clicks, visualize_clicks, pdf_clicks, session_store, refinement):
    triggered = ctx.triggered_id
    if triggered == 'as-vision-ask' and not (ask_clicks or 0):
        return no_update, no_update, no_update, no_update
    if triggered == 'as-vision-visualize' and not (visualize_clicks or 0):
        return no_update, no_update, no_update, no_update
    if triggered == 'as-vision-build-pdf' and not (pdf_clicks or 0):
        return no_update, no_update, no_update, no_update

    mode = 'ask'
    if triggered == 'as-vision-visualize':
        mode = 'visualize'
    elif triggered == 'as-vision-build-pdf':
        mode = 'pdf'
    prompt = _coerce_prompt(refinement or '', mode)
    store, _manifest, result = registry.aura_engine.chat_with_assistant(
        session_store,
        prompt,
        workspace='vision_chamber',
        origin='text',
    )
    next_value = '' if mode != 'ask' else no_update
    return store, result.get('status') or 'OpenAI responded.', {'highlight_ids': result.get('fresh_concept_ids') or [], 'nonce': time.time()}, next_value


@callback(
    Output('as-session-store', 'data', allow_duplicate=True),
    Output('as-vision-status', 'children', allow_duplicate=True),
    Input({'type': 'as-vision-select-concept', 'index': ALL}, 'n_clicks'),
    State('as-session-store', 'data'),
    prevent_initial_call=True,
)
def select_vision_concept(_clicks, session_store):
    if not any((click or 0) > 0 for click in (_clicks or [])):
        return no_update, no_update
    triggered = ctx.triggered_id
    if not triggered:
        return no_update, no_update
    concept_id = triggered.get('index') if isinstance(triggered, dict) else None
    if not concept_id:
        return no_update, no_update
    store, manifest = registry.aura_engine.select_concept(session_store, concept_id, workspace='vision_chamber')
    concept = aura_session.workspace_selected_concept(manifest, 'vision_chamber')
    return store, f"{concept.get('title') or 'Concept'} is now leading the chamber."


@callback(
    Output('as-session-store', 'data', allow_duplicate=True),
    Output('as-vision-status', 'children', allow_duplicate=True),
    Input({'type': 'as-save-lookbook-item', 'item_id': ALL, 'scope': ALL}, 'n_clicks'),
    State('as-session-store', 'data'),
    prevent_initial_call=True,
)
def save_lookbook_item(_clicks, session_store):
    if not any((click or 0) > 0 for click in (_clicks or [])):
        return no_update, no_update
    triggered = ctx.triggered_id
    if not triggered:
        return no_update, no_update
    item_id = triggered.get('item_id') if isinstance(triggered, dict) else None
    if not item_id:
        return no_update, no_update
    store, _manifest, status = registry.aura_engine.save_lookbook_item(session_store, str(item_id), workspace='vision_chamber')
    return store, status


@callback(
    Output('as-session-store', 'data', allow_duplicate=True),
    Output('as-vision-status', 'children', allow_duplicate=True),
    Output('as-toast-store', 'data', allow_duplicate=True),
    Input({'type': 'as-vision-delete-material', 'index': ALL}, 'n_clicks'),
    State('as-session-store', 'data'),
    prevent_initial_call=True,
)
def delete_vision_material(_clicks, session_store):
    if not any((click or 0) > 0 for click in (_clicks or [])):
        return no_update, no_update, no_update
    triggered = ctx.triggered_id
    if not triggered:
        return no_update, no_update, no_update
    material_id = triggered.get('index') if isinstance(triggered, dict) else None
    if not material_id:
        return no_update, no_update, no_update
    store, _manifest, removed, status = registry.aura_engine.delete_material(session_store, material_id, workspace='vision_chamber')
    toast = {
        'open': True,
        'title': 'Material Removed',
        'message': f"{removed.get('name') or 'Material'} removed from the active chamber conversation.",
        'undo_payload': {'workspace': 'vision_chamber', 'material': removed},
    }
    return store, status, toast


@callback(
    Output('as-vision-refinement', 'value'),
    Input({'type': 'as-vision-suggestion', 'index': ALL}, 'n_clicks'),
    State('as-vision-refinement', 'value'),
    prevent_initial_call=True,
)
def apply_vision_suggestion(_clicks, current_value):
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
    Output('as-vision-media-modal-store', 'data'),
    Input({'type': 'as-open-vision-media', 'item_id': ALL, 'scope': ALL}, 'n_clicks'),
    Input('as-vision-media-close', 'n_clicks'),
    Input('as-vision-media-zoom-in', 'n_clicks'),
    Input('as-vision-media-zoom-out', 'n_clicks'),
    Input('as-vision-media-reset', 'n_clicks'),
    State('as-vision-media-modal-store', 'data'),
    prevent_initial_call=True,
)
def update_vision_media_modal(_open_clicks, close_clicks, zoom_in_clicks, zoom_out_clicks, reset_clicks, store):
    store = dict(store or _default_media_modal_store())
    triggered = ctx.triggered_id
    if isinstance(triggered, dict):
        item_id = triggered.get('item_id')
        if item_id:
            return {'open': True, 'item_id': item_id, 'zoom': 1.0}
    if triggered == 'as-vision-media-close' and (close_clicks or 0):
        return _default_media_modal_store()
    if triggered == 'as-vision-media-zoom-in' and (zoom_in_clicks or 0):
        store['zoom'] = min(float(store.get('zoom') or 1.0) + 0.2, 3.0)
        return store
    if triggered == 'as-vision-media-zoom-out' and (zoom_out_clicks or 0):
        store['zoom'] = max(float(store.get('zoom') or 1.0) - 0.2, 0.6)
        return store
    if triggered == 'as-vision-media-reset' and (reset_clicks or 0):
        store['zoom'] = 1.0
        return store
    return no_update


@callback(
    Output('as-vision-media-modal', 'is_open'),
    Output('as-vision-media-modal-body', 'children'),
    Input('as-vision-media-modal-store', 'data'),
    State('as-session-store', 'data'),
)
def render_vision_media_modal(store, session_store):
    store = store or _default_media_modal_store()
    if not store.get('open') or not store.get('item_id'):
        return False, None
    manifest = registry.aura_engine.load_manifest(session_store)
    item = _find_any_media_item(manifest, str(store.get('item_id')))
    if not item:
        return False, None
    session_id = item.get('source_session_id') or manifest.get('session_id') or ''
    return True, _modal_body(session_id, item, float(store.get('zoom') or 1.0))
