from dash import Input, Output
import dash_bootstrap_components as dbc

from . import guide, home, playback, review

PAGES = [
    {"name": "Home", "path": "/", "layout": home.layout},
    {"name": "Playback", "path": "/playback", "layout": playback.layout},
    {"name": "Review", "path": "/review", "layout": review.layout},
    {"name": "Guide", "path": "/guide", "layout": guide.layout},
]

PAGE_MAP = {page["path"]: page for page in PAGES}


def register_page_callbacks(app):
    @app.callback(Output("page-content", "children"), Input("url", "pathname"))
    def render_page_content(pathname: str):
        if not pathname:
            return PAGE_MAP["/"]["layout"]
        page = PAGE_MAP.get(pathname)
        if page:
            return page["layout"]
        return dbc.Container(
            [dbc.Alert(f"404: {pathname} not found", color="danger", className="mt-3")],
            fluid=True,
            className="page-container",
        )


__all__ = ["PAGES", "register_page_callbacks"]
