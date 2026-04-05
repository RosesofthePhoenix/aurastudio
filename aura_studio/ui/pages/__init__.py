from dash import Input, Output, no_update
import dash_bootstrap_components as dbc

from . import archive, calibration, creative_veil, delivery, intention, live_field, portal, production, settings, vision_chamber

PAGES = [
    {'name': 'Portal', 'path': '/', 'layout': portal.layout},
    {'name': 'Live Field', 'path': '/live-field', 'layout': live_field.layout},
    {'name': 'Intention', 'path': '/intention', 'layout': intention.layout},
    {'name': 'Creative Veil', 'path': '/creative-veil', 'layout': creative_veil.layout},
    {'name': 'Vision Chamber', 'path': '/vision-chamber', 'layout': vision_chamber.layout},
    {'name': 'Production', 'path': '/production', 'layout': production.layout},
    {'name': 'Calibration', 'path': '/calibration', 'layout': calibration.layout},
    {'name': 'Delivery', 'path': '/delivery', 'layout': delivery.layout},
    {'name': 'Archive', 'path': '/archive', 'layout': archive.layout},
    {'name': 'Settings', 'path': '/settings', 'layout': settings.layout},
]

PAGE_MAP = {page['path']: page for page in PAGES}


def resolve_page_content(pathname: str | None, search: str | None):
    if pathname is None:
        return no_update
    pathname = pathname or '/'
    if pathname == '/revelation':
        return delivery.render_revelation(search)
    page = PAGE_MAP.get(pathname)
    if page:
        return page['layout']
    return dbc.Container(
        [dbc.Alert(f'404: {pathname} not found', color='danger', className='mt-3')],
        fluid=True,
        className='page-container',
    )


def register_page_callbacks(app):
    @app.callback(Output('as-page-content', 'children'), Input('as-url', 'pathname'), Input('as-url', 'search'))
    def render_page_content(pathname: str, search: str):
        return resolve_page_content(pathname, search)
