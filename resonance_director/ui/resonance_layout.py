import json

import dash_bootstrap_components as dbc
from dash import Input, Output, State, callback, dcc, html

from resonance_director import config
from resonance_director.app_state import registry


def build_layout() -> html.Div:
    return html.Div(
        [
            dcc.Location(id="url"),
            dcc.Store(id="rd-autostart-store", data=False),
            dcc.Store(id="rd-session-store", storage_type="session"),
            dcc.Store(id="rd-playback-store", storage_type="session"),
            dcc.Store(id="rd-peaks-store", storage_type="session"),
            dcc.Store(id="rd-annotation-store", storage_type="session"),
            dcc.Store(id="rd-export-celebrate", storage_type="session"),
            dcc.Store(id="rd-review-scrub-store", storage_type="session"),
            dcc.Store(id="rd-emit-store", data=True),
            dcc.Interval(id="rd-live-interval", interval=1000, n_intervals=0),
            dcc.Interval(id="rd-playback-interval", interval=250, n_intervals=0),
            html.Div(id="rd-letterbox-top", className="letterbox letterbox-top"),
            html.Div(id="rd-letterbox-bottom", className="letterbox letterbox-bottom"),
            html.Div(
                [
                    html.Div("Resonance Track Exported", className="export-celebration-text"),
                    html.Div(className="export-burst"),
                ],
                id="rd-export-celebration",
                className="export-celebration",
            ),
            html.Div(
                [
                    html.Div(
                        [
                            html.Div("Resonance Studio", className="resonance-title"),
                            html.Div(
                                "Hollywood Resonance Track · Director Mode",
                                className="resonance-subtitle",
                            ),
                        ],
                        className="resonance-title-wrap",
                    ),
                    html.Div(
                        [
                            dbc.Button("Home", href="/", className="resonance-nav-btn"),
                            dbc.Button("Director", href="/playback", className="resonance-nav-btn"),
                            dbc.Button("Review", href="/review", className="resonance-nav-btn"),
                            dbc.Button("Insights", href="/insights", className="resonance-nav-btn"),
                            dbc.Button("Reels", href="/reels", className="resonance-nav-btn"),
                            dbc.Button("Compare", href="/compare", className="resonance-nav-btn"),
                            dbc.Button("Guide", href="/guide", className="resonance-nav-btn"),
                        ],
                        className="resonance-nav",
                    ),
                ],
                className="resonance-header glass-card",
            ),
            html.Div(id="page-content", className="resonance-page"),
        ],
        className="resonance-app",
    )


@callback(
    Output("rd-autostart-store", "data"),
    Input("rd-live-interval", "n_intervals"),
    State("rd-autostart-store", "data"),
)
def _autostart_engine(_n, done):
    if done:
        return done
    try:
        engine = registry.state_engine
        muse = registry.muse_stream_manager
        if not engine.get_status().get("running"):
            engine.start(start_session=False)
        if not muse.status().get("running"):
            try:
                profile_path = config.RESONANCE_PROFILE_DIR / f"{config.DEFAULT_PROFILE}.json"
                with profile_path.open("r", encoding="utf-8") as f:
                    profile = json.load(f)
                address = (profile.get("muse_address") or "").strip()
            except Exception:
                address = ""
            if address:
                muse.start(address)
    except Exception:
        pass
    return True
