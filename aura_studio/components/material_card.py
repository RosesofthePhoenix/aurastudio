from __future__ import annotations

from dash import html

from aura_studio.utils import aura_session


def _tag_meta(material: dict) -> tuple[str, str]:
    name = str(material.get('name') or 'material').lower()
    if 'gold' in name:
        return 'gold', 'Liquid gold'
    if 'obsidian' in name:
        return 'obsidian', 'Obsidian'
    if 'stone' in name or 'gem' in name:
        return 'gem', 'Gem'
    if 'thread' in name or 'silk' in name:
        return 'thread', 'Thread'
    if 'fabric' in name or 'veil' in name:
        return 'fabric', 'Fabric'
    return 'material', 'Aura material'


def build_material_card(session_id: str, material: dict, delete_id_type: str | None = None) -> html.Div:
    tone, label = _tag_meta(material)
    src = aura_session.resolve_asset_src(session_id, material)
    mime = str(material.get('mime') or '')
    if src and mime.startswith('image/'):
        media = html.Img(src=src, className='material-card-image')
    elif mime == 'application/pdf':
        media = html.Div('PDF', className='material-card-placeholder')
    elif src:
        media = html.Div('File', className='material-card-placeholder')
    else:
        media = html.Div('Aura Material', className='material-card-placeholder')
    delete_button = (
        html.Button(
            '×',
            id={'type': delete_id_type, 'index': material.get('id')},
            className='material-card-delete',
            n_clicks=0,
            title='Remove material',
        )
        if delete_id_type
        else None
    )
    return html.Div(
        [
            html.Div([media, delete_button], className='material-card-frame'),
            html.Div(
                [
                    html.Div(material.get('name') or 'Unnamed material', className='material-card-title'),
                    html.Div(material.get('mime') or 'Uploaded asset', className='material-card-meta'),
                    html.Div(label, className=f'material-card-tag material-card-tag-{tone}'),
                    html.Div('Entering the veil.', className='material-card-whisper aura-script'),
                ],
                className='material-card-body',
            ),
        ],
        className=f'material-card glass-card material-card-{tone}',
    )


def build_material_gallery(session_id: str, materials: list[dict], delete_id_type: str | None = None) -> html.Div:
    if not materials:
        return html.Div('No materials have entered the veil yet.', className='aura-empty-state glass-card')
    return html.Div([build_material_card(session_id, material, delete_id_type=delete_id_type) for material in materials], className='material-gallery')
