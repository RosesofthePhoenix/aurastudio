from __future__ import annotations

import mimetypes
from pathlib import Path

import dash_bootstrap_components as dbc
from dash import Dash
from flask import make_response, send_file

from aura_studio import config
from aura_studio.app_state import registry
from aura_studio.utils import aura_session


def create_app() -> Dash:
    config.ensure_required_paths()
    app = Dash(
        __name__,
        external_stylesheets=[dbc.themes.CYBORG],
        suppress_callback_exceptions=True,
        assets_folder=str(config.AURA_ASSETS_DIR),
    )
    app.title = 'Aura Studio'

    from aura_studio.ui import pages
    from aura_studio.ui.aura_layout import build_layout

    app.layout = build_layout()
    pages.register_page_callbacks(app)
    app.registry = registry

    @app.server.route('/aura/session-file/<session_id>/<path:relative_path>')
    def aura_session_file(session_id: str, relative_path: str):
        session_dir = aura_session.find_session_dir(session_id)
        if not session_dir:
            return ('', 404)
        root = Path(session_dir).resolve()
        target = (root / relative_path).resolve()
        if not target.exists() or not target.is_file() or root not in target.parents:
            return ('', 404)
        mimetype = mimetypes.guess_type(str(target))[0] or 'application/octet-stream'
        response = make_response(send_file(target, mimetype=mimetype, max_age=0))
        response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
        response.headers['Pragma'] = 'no-cache'
        return response

    @app.server.route('/aura/library-file/<path:relative_path>')
    def aura_library_file(relative_path: str):
        root = config.AURA_SESSIONS_EXPORTS_DIR.resolve()
        target = (root / relative_path).resolve()
        if not target.exists() or not target.is_file() or root not in target.parents:
            return ('', 404)
        mimetype = mimetypes.guess_type(str(target))[0] or 'application/octet-stream'
        response = make_response(send_file(target, mimetype=mimetype, max_age=0))
        response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
        response.headers['Pragma'] = 'no-cache'
        return response

    return app
