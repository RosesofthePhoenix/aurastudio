from __future__ import annotations

import dash_bootstrap_components as dbc
from dash import html

from aura_studio.utils import aura_session


def _metric_value(value: object, precision: int = 2) -> str:
    try:
        return f'{float(value):.{precision}f}'
    except Exception:
        return f'{0.0:.{precision}f}'


def _progress(value: object, max_value: float) -> float:
    try:
        number = float(value)
    except Exception:
        number = 0.0
    return max(0.0, min(1.0, number / max_value))


def _overlay(metrics: dict | None) -> html.Div:
    metrics = metrics or {}
    ring_progress = _progress(metrics.get('hce'), 18.0)
    flow_progress = _progress(metrics.get('flow'), 7.0)
    return html.Div(
        [
            html.Div(className='concept-overlay-sheen'),
            html.Div(
                [
                    html.Div('HCE / ACE', className='concept-ring-label'),
                    html.Div(_metric_value(metrics.get('hce')), className='concept-ring-value'),
                ],
                className='concept-overlay-ring',
                style={'--mini-ring-progress': f'{ring_progress * 360:.1f}deg'},
            ),
            html.Div(
                [
                    html.Div('Q', className='concept-q-label'),
                    html.Div(_metric_value(metrics.get('q'), precision=3), className='concept-q-value'),
                ],
                className='concept-q-badge',
            ),
            html.Div(
                [
                    html.Div('Resonance Flow', className='concept-flow-label'),
                    html.Div(className='concept-flow-track', children=[html.Div(className='concept-flow-fill', style={'width': f'{flow_progress * 100:.1f}%'})]),
                    html.Div(_metric_value(metrics.get('flow')), className='concept-flow-value'),
                ],
                className='concept-flow-bar',
            ),
        ],
        className='concept-media-overlay',
    )


def _badges(item: dict) -> html.Div:
    backend = str(item.get('assistant_backend') or 'OpenAI').strip()
    model_label = str(item.get('model_label') or backend).strip()
    status = str(item.get('status') or 'ready').replace('-', ' ')
    media_type = str(item.get('media_type') or 'image').upper()
    return html.Div(
        [
            html.Div(model_label, className='concept-status-chip'),
            html.Div(media_type, className='concept-status-chip concept-status-chip-subtle'),
            html.Div(status.title(), className='concept-status-chip concept-status-chip-subtle'),
        ],
        className='concept-card-badges',
    )


def _card_class(base_class: str, item_id: str | None, selected_id: str | None, highlight_ids: list[str] | None) -> str:
    classes = [base_class, 'glass-card']
    if item_id and item_id == selected_id:
        classes.append('selected')
    if item_id and item_id in set(highlight_ids or []):
        classes.append('concept-fresh')
    return ' '.join(classes)


def _media_preview(session_id: str, item: dict, image_class: str) -> html.Div:
    src = aura_session.resolve_asset_src(session_id, item)
    mime = str(item.get('mime') or '')
    if mime.startswith('image/') and src:
        return html.Div(
            [
                html.Img(src=src, className=image_class),
                _overlay(item.get('metrics') or {}),
            ],
            className='concept-card-media',
        )
    label = 'PDF Lookbook' if mime == 'application/pdf' else 'Generated Asset'
    return html.Div(
        [
            html.Div(label, className='concept-card-placeholder'),
        ],
        className='concept-card-media concept-card-media-document',
    )


def _build_actions(
    item_id: str | None,
    *,
    select_id_type: str | None = None,
    select_button_label: str = 'Select Concept',
    open_id_type: str | None = None,
    open_button_label: str = 'Open Full Resolution',
    save_id_type: str | None = None,
    save_button_label: str = 'Save to Lookbook Ideas',
    open_scope: str = 'default',
    save_scope: str = 'default',
) -> list:
    actions = []
    if select_id_type and item_id:
        actions.append(
            dbc.Button(
                select_button_label,
                id={'type': select_id_type, 'index': item_id},
                className='ghost-btn concept-select-btn',
                n_clicks=0,
            )
        )
    if open_id_type and item_id:
        actions.append(
            dbc.Button(
                open_button_label,
                id={'type': open_id_type, 'item_id': item_id, 'scope': open_scope},
                className='ghost-btn concept-open-btn',
                n_clicks=0,
            )
        )
    if save_id_type and item_id:
        actions.append(
            dbc.Button(
                save_button_label,
                id={'type': save_id_type, 'item_id': item_id, 'scope': save_scope},
                className='glow-btn concept-save-btn',
                n_clicks=0,
            )
        )
    return actions


def build_featured_concept(
    session_id: str,
    concept: dict | None,
    highlight_ids: list[str] | None = None,
    eyebrow_text: str = 'Featured Resonance',
    empty_text: str = 'Select a concept to see the field in focus.',
) -> html.Div:
    concept = concept or {}
    if not concept:
        return html.Div(empty_text, className='aura-empty-state glass-card')
    return html.Div(
        [
            html.Div(eyebrow_text, className='section-eyebrow'),
            html.Div(concept.get('title') or 'Unnamed concept', className='featured-concept-title'),
            html.Div(concept.get('subtitle') or '', className='featured-concept-subtitle'),
            _badges(concept),
            _media_preview(session_id, concept, 'featured-concept-image'),
            html.Div(concept.get('field_note') or '', className='featured-concept-field-note aura-script'),
            html.Div(concept.get('analysis') or '', className='featured-concept-analysis'),
        ],
        className=_card_class('featured-concept', concept.get('id'), concept.get('id'), highlight_ids),
    )


def build_concept_gallery(
    session_id: str,
    concepts: list[dict],
    selected_id: str | None,
    select_id_type: str = 'as-select-concept',
    highlight_ids: list[str] | None = None,
    save_id_type: str | None = None,
    save_button_label: str = 'Save to Lookbook Idea',
    select_button_label: str = 'Select Concept',
    open_id_type: str | None = None,
    open_button_label: str = 'Open Full Resolution',
    open_scope: str = 'default',
    save_scope: str = 'default',
    empty_text: str = 'Visualize the field to generate concept studies.',
) -> html.Div:
    if not concepts:
        return html.Div(empty_text, className='aura-empty-state glass-card')
    cards = []
    for concept in concepts:
        concept_id = concept.get('id')
        actions = _build_actions(
            concept_id,
            select_id_type=select_id_type,
            select_button_label=select_button_label,
            open_id_type=open_id_type,
            open_button_label=open_button_label,
            save_id_type=save_id_type,
            save_button_label=save_button_label,
            open_scope=open_scope,
            save_scope=save_scope,
        )
        cards.append(
            html.Div(
                [
                    _media_preview(session_id, concept, 'concept-card-image'),
                    _badges(concept),
                    html.Div(concept.get('title') or 'Aura concept', className='concept-card-title'),
                    html.Div(concept.get('subtitle') or '', className='concept-card-subtitle'),
                    html.Div(concept.get('field_note') or '', className='concept-card-field-note'),
                    html.Div(actions, className='concept-card-actions') if actions else None,
                ],
                className=_card_class('concept-card', concept_id, selected_id, highlight_ids),
            )
        )
    return html.Div(cards, className='concept-gallery')


def build_media_gallery(
    session_id: str,
    items: list[dict],
    *,
    open_id_type: str,
    save_id_type: str | None = None,
    save_button_label: str = 'Save to Lookbook Ideas',
    open_button_label: str = 'Open Full Resolution',
    empty_text: str = 'No generated media has arrived yet.',
    gallery_class: str = 'saved-media-gallery',
    open_scope: str = 'default',
    save_scope: str = 'default',
) -> html.Div:
    if not items:
        return html.Div(empty_text, className='aura-empty-state glass-card')
    cards = []
    for item in items:
        item_id = item.get('id') or item.get('idea_id') or item.get('source_item_id')
        actions = _build_actions(
            item_id,
            open_id_type=open_id_type,
            open_button_label=open_button_label,
            save_id_type=save_id_type,
            save_button_label=save_button_label,
            open_scope=open_scope,
            save_scope=save_scope,
        )
        cards.append(
            html.Div(
                [
                    _media_preview(session_id, item, 'concept-card-image'),
                    _badges(item),
                    html.Div(item.get('title') or 'Saved Aura study', className='concept-card-title'),
                    html.Div(item.get('subtitle') or '', className='concept-card-subtitle'),
                    html.Div(item.get('note') or item.get('field_note') or '', className='concept-card-field-note'),
                    html.Div(actions, className='concept-card-actions'),
                ],
                className='concept-card glass-card',
            )
        )
    return html.Div(cards, className=gallery_class)
