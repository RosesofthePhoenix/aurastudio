from __future__ import annotations

from dash import Input, Output, State, callback, ctx, dcc, html, no_update
import dash_bootstrap_components as dbc

from aura_studio import config
from aura_studio.app_state import registry


layout = dbc.Container(
    [
        html.Div(
            [
                html.Div('Settings', className='page-title'),
                html.Div('OpenAI configuration, live engine status, and Portal atmosphere settings.', className='page-subtitle'),
            ],
            className='page-headline glass-card',
        ),
        html.Div(
            [
                html.Div('OpenAI Configuration', className='section-eyebrow'),
                html.Div('Aura now uses a single OpenAI backend for text, multimodal understanding, image generation, and lookbook PDF creation.', className='summary-copy'),
                dbc.Input(id='as-openai-api-key', type='password', placeholder='Enter or replace the server-side OpenAI API key', className='aura-input mt-3'),
                html.Div(
                    [
                        dbc.Button('Save OpenAI Key', id='as-save-openai-key', className='glow-btn', n_clicks=0),
                        html.Div(id='as-openai-save-status', className='page-status'),
                    ],
                    className='button-row mt-3',
                ),
                dcc.Markdown(
                    f'`OPENAI_MODEL`: `{config.openai_model()}`  \n`OPENAI_PROMPT_ID`: `{config.openai_prompt_id()}`  \n`OPENAI_IMAGE_MODEL`: `{config.openai_image_model()}`',
                    className='summary-copy mt-3',
                ),
            ],
            className='glass-card aura-form-card',
        ),
        html.Div(
            [
                html.Div('Live Muse Runtime', className='section-eyebrow'),
                html.Div('Manual controls only. Aura will not auto-connect on page load.', className='summary-copy'),
                html.Div(
                    [
                        dbc.Button('Reconnect Muse', id='as-reconnect-muse', className='glow-btn', n_clicks=0),
                        dbc.Button('Stop Live Field', id='as-stop-muse', className='ghost-btn', n_clicks=0),
                    ],
                    className='button-row mt-3',
                ),
                html.Div(id='as-settings-action-status', className='page-status'),
            ],
            className='glass-card aura-form-card',
        ),
        html.Div(id='as-settings-status', className='glass-card aura-summary-card'),
    ],
    fluid=True,
    className='page-container aura-page',
)


@callback(
    Output('as-settings-status', 'children'),
    Input('as-settings-store-v3', 'data'),
    Input('as-live-metrics-store', 'data'),
)
def hydrate_settings(settings_store, live_metrics):
    _settings_store = settings_store or {}
    runtime = registry.aura_engine.live_runtime_status()
    engine_status = runtime.get('engine') or {}
    muse_status = runtime.get('muse') or {}
    signal = live_metrics or {}
    video_status = config.UYUNI_VIDEO_URL or f'Awaiting {config.AURA_UYUNI_VIDEO_FILENAME}'
    openai_status = config.openai_status()
    log_tail = muse_status.get('log_tail') or []
    last_log = log_tail[-1] if log_tail else 'No Muse log yet.'
    muse_address = runtime.get('muse_address') or 'Not configured'
    preferred_stream = runtime.get('preferred_stream_name') or 'Auto-resolve'
    summary = html.Div(
        [
            html.Div('OpenAI backend active', className='summary-title'),
            html.Div(
                f"Configured: {openai_status.get('configured')} | Model: {openai_status.get('model')} | Image model: {openai_status.get('image_model')}",
                className='summary-copy',
            ),
            html.Div(f"Prompt ID: {openai_status.get('prompt_preview')}", className='summary-copy'),
            html.Div(f"Key preview: {openai_status.get('key_preview')}", className='summary-copy'),
            html.Div(
                f"Muse running: {muse_status.get('running')} | Engine running: {engine_status.get('running')} | Stream alive: {engine_status.get('stream_alive')}",
                className='summary-copy',
            ),
            html.Div(f"Muse address: {muse_address} | Preferred stream: {preferred_stream}", className='summary-copy'),
            html.Div(f"Muse last error: {muse_status.get('last_error') or 'None'}", className='summary-copy'),
            html.Div(f"Latest Muse log: {last_log}", className='summary-copy'),
            html.Div(f"Current Flow {float(signal.get('flow') or 0.0):.1f} | HCE {float(signal.get('hce') or 0.0):.1f}", className='summary-copy'),
            html.Div(f"Portal media: {video_status}", className='summary-copy'),
        ]
    )
    return summary


@callback(
    Output('as-settings-store-v3', 'data', allow_duplicate=True),
    Output('as-openai-save-status', 'children'),
    Output('as-openai-api-key', 'value'),
    Input('as-save-openai-key', 'n_clicks'),
    State('as-openai-api-key', 'value'),
    State('as-settings-store-v3', 'data'),
    prevent_initial_call=True,
)
def save_openai_key(n_clicks, api_key, settings_store):
    if not (n_clicks or 0):
        return no_update, no_update, no_update
    cleaned = str(api_key or '').strip()
    if not cleaned:
        return no_update, 'Enter an OpenAI API key before saving.', no_update
    config.set_openai_api_key(cleaned)
    next_store = dict(settings_store or {})
    next_store['nonce'] = next_store.get('nonce', 0) + 1
    return next_store, 'OpenAI API key saved server-side and applied to the current Aura process.', ''


@callback(
    Output('as-settings-action-status', 'children'),
    Input('as-reconnect-muse', 'n_clicks'),
    Input('as-stop-muse', 'n_clicks'),
    prevent_initial_call=True,
)
def control_live_runtime(reconnect_clicks, stop_clicks):
    triggered = ctx.triggered_id
    if triggered == 'as-reconnect-muse':
        if not (reconnect_clicks or 0):
            return no_update
        _status, message = registry.aura_engine.reconnect_live_services()
        return message
    if triggered == 'as-stop-muse':
        if not (stop_clicks or 0):
            return no_update
        _status, message = registry.aura_engine.stop_live_services()
        return message
    return no_update
