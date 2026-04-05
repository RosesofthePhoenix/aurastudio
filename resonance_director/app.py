from __future__ import annotations

import base64
import mimetypes
from pathlib import Path

from dash import Dash
import dash_bootstrap_components as dbc
from flask import make_response, request, send_file, jsonify

from resonance_director import config
from resonance_director.app_state import registry
from resonance_director.engine import storage


def create_app() -> Dash:
    """Instantiate the Resonance Studio Dash app."""
    storage.init_db()
    config.ensure_required_paths()
    app = Dash(
        __name__,
        external_stylesheets=[dbc.themes.CYBORG],
        suppress_callback_exceptions=True,
        assets_folder=str(config.ROOT_DIR / "resonance_director" / "assets"),
    )
    app.title = "Resonance Studio"

    # Import layout/pages AFTER app is created so @callback decorators bind to this app.
    from resonance_director.ui import pages
    from resonance_director.ui.resonance_layout import build_layout

    app.layout = build_layout()
    pages.register_page_callbacks(app)
    app.registry = registry

    @app.server.route("/resonance/video")
    def resonance_video():
        session_id = request.args.get("session_id")
        path = None
        mimetype = None
        if session_id:
            session = storage.get_session(session_id)
            video_path = session.get("video_path") if session else None
            if video_path:
                candidate = Path(video_path)
                if candidate.exists():
                    path = candidate
                    mimetype = mimetypes.guess_type(str(candidate))[0] or "video/mp4"
        if not path:
            path = registry.playback_state.video_path
            mimetype = registry.playback_state.video_mimetype or "video/mp4"
        if not path or not path.exists():
            return ("", 404)
        response = make_response(send_file(path, mimetype=mimetype or "video/mp4"))
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        return response

    @app.server.route("/resonance/thumb/<path:filename>")
    def resonance_thumbnail(filename: str):
        thumb_dir = config.RESONANCE_THUMB_DIR.resolve()
        target = (thumb_dir / filename).resolve()
        if not target.exists() or not target.is_file() or thumb_dir not in target.parents:
            return ("", 404)
        response = make_response(send_file(target, mimetype="image/png", max_age=0))
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        return response

    @app.server.route("/resonance/export/<path:filename>")
    def resonance_export(filename: str):
        session_id = request.args.get("session_id")
        export_dir = _resolve_session_dir(session_id)
        target = (export_dir / filename).resolve()
        if not target.exists() or not target.is_file() or export_dir not in target.parents:
            return ("", 404)
        response = make_response(send_file(target, max_age=0))
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        return response

    @app.server.route("/resonance/subtitles/<path:filename>")
    def resonance_subtitles(filename: str):
        sub_dir = config.RESONANCE_SUBTITLE_DIR.resolve()
        target = (sub_dir / filename).resolve()
        if not target.exists() or not target.is_file() or sub_dir not in target.parents:
            return ("", 404)
        response = make_response(send_file(target, mimetype="text/vtt", max_age=0))
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        return response

    @app.server.route("/resonance/export-review", methods=["POST"])
    def resonance_export_review():
        payload = request.get_json(silent=True) or {}
        data_uri = payload.get("data") or ""
        session_id = payload.get("session_id") or "session"
        filename = payload.get("filename")
        if data_uri.startswith("data:application/pdf;base64,"):
            data_uri = data_uri.split(",", 1)[1]
        try:
            pdf_bytes = base64.b64decode(data_uri)
        except Exception:
            return jsonify({"ok": False, "error": "invalid_pdf"}), 400
        if len(pdf_bytes) < 1024 or not pdf_bytes.startswith(b"%PDF"):
            return jsonify({"ok": False, "error": "invalid_pdf"}), 400
        safe_session = "".join(ch for ch in str(session_id) if ch.isalnum() or ch in ("-", "_"))[:64]
        if not safe_session:
            safe_session = "session"
        out_name = filename or f"review_snapshot_{safe_session}.pdf"
        if not out_name.endswith(".pdf"):
            out_name = f"{out_name}.pdf"
        export_dir = _resolve_session_dir(session_id)
        out_path = (export_dir / out_name).resolve()
        if export_dir not in out_path.parents:
            return jsonify({"ok": False, "error": "bad_path"}), 400
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(pdf_bytes)
        return jsonify({"ok": True, "filename": out_name, "path": str(out_path), "session_id": session_id})

    def _resolve_session_dir(session_id=None) -> Path:
        if session_id:
            session = storage.get_session(session_id)
            session_dir = session.get("session_dir") if session else None
            if session_dir:
                return Path(session_dir).resolve()
        return config.RESONANCE_SESSIONS_CURRENT_DIR.resolve()

    return app
