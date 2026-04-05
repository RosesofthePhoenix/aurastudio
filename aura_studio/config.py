from __future__ import annotations

import os
import re
from datetime import datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
AURA_PACKAGE_DIR = ROOT_DIR / 'aura_studio'
AURA_ASSETS_DIR = AURA_PACKAGE_DIR / 'assets'
AURA_UYUNI_VIDEO_FILENAME = 'AURA_UYUNI_VIDEO.mp4'
LOCAL_ENV_PATH = ROOT_DIR / '.env'

AURA_SESSIONS_DIR = ROOT_DIR / 'aura_sessions'
AURA_SESSIONS_RUNS_DIR = AURA_SESSIONS_DIR / 'sessions'
AURA_SESSIONS_EXPORTS_DIR = AURA_SESSIONS_DIR / 'exports'
AURA_LOOKBOOK_LIBRARY_DIR = AURA_SESSIONS_EXPORTS_DIR / 'lookbook_library'
AURA_LOOKBOOK_LIBRARY_MANIFEST = AURA_SESSIONS_EXPORTS_DIR / 'lookbook_library.json'


def _load_local_env() -> None:
    if not LOCAL_ENV_PATH.exists():
        return
    for raw_line in LOCAL_ENV_PATH.read_text(encoding='utf-8').splitlines():
        line = raw_line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        key = key.strip()
        value = value.strip()
        if not key:
            continue
        if value[:1] in {"'", '"'} and value[-1:] == value[:1]:
            value = value[1:-1]
        os.environ.setdefault(key, value)


_load_local_env()


OPENAI_API_KEY = (
    os.environ.get('OPENAI_API_KEY')
    or 'your-key-here'
).strip()
OPENAI_MODEL = (os.environ.get('OPENAI_MODEL') or 'gpt-5.4-mini').strip()
OPENAI_PROMPT_ID = (os.environ.get('OPENAI_PROMPT_ID') or 'pmpt_69d25b03f4788196852c1e768f419f430d2d4d6ebebb94c7').strip()
OPENAI_IMAGE_MODEL = (os.environ.get('OPENAI_IMAGE_MODEL') or 'gpt-image-1.5').strip()

APP_PORT = int(os.environ.get('AURA_PORT', '8062'))
PUBLIC_BASE_URL = (os.environ.get('AURA_PUBLIC_BASE_URL', f'http://localhost:{APP_PORT}') or '').rstrip('/')


def openai_api_key() -> str:
    return (os.environ.get('OPENAI_API_KEY') or OPENAI_API_KEY).strip()


def openai_model() -> str:
    return (os.environ.get('OPENAI_MODEL') or OPENAI_MODEL).strip()


def openai_image_model() -> str:
    return (os.environ.get('OPENAI_IMAGE_MODEL') or OPENAI_IMAGE_MODEL).strip()


def openai_prompt_id() -> str:
    return (os.environ.get('OPENAI_PROMPT_ID') or OPENAI_PROMPT_ID).strip()


def _has_real_openai_key(value: str | None = None) -> bool:
    key = str(value if value is not None else openai_api_key()).strip()
    if not key:
        return False
    return key != 'your-key-here'


def openai_configured() -> bool:
    return _has_real_openai_key()


def _write_local_env_value(key: str, value: str) -> None:
    ensure_required_paths()
    lines = []
    if LOCAL_ENV_PATH.exists():
        lines = LOCAL_ENV_PATH.read_text(encoding='utf-8').splitlines()
    value = str(value or '').strip()
    updated = False
    output_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith(f'{key}='):
            output_lines.append(f'{key}={value}')
            updated = True
            continue
        output_lines.append(line)
    if not updated:
        if output_lines and output_lines[-1].strip():
            output_lines.append('')
        output_lines.append(f'{key}={value}')
    LOCAL_ENV_PATH.write_text('\n'.join(output_lines).rstrip() + '\n', encoding='utf-8')


def set_openai_api_key(value: str) -> str:
    cleaned = str(value or '').strip()
    _write_local_env_value('OPENAI_API_KEY', cleaned)
    os.environ['OPENAI_API_KEY'] = cleaned
    globals()['OPENAI_API_KEY'] = cleaned
    return cleaned


def openai_status() -> dict[str, object]:
    key = openai_api_key()
    preview = ''
    if _has_real_openai_key(key):
        preview = f'{key[:10]}...{key[-6:]}' if len(key) > 18 else key
    prompt_id = openai_prompt_id()
    prompt_preview = ''
    if prompt_id:
        prompt_preview = f'{prompt_id[:12]}...{prompt_id[-8:]}' if len(prompt_id) > 24 else prompt_id
    return {
        'configured': _has_real_openai_key(key),
        'model': openai_model(),
        'prompt_id': openai_prompt_id(),
        'prompt_preview': prompt_preview or 'Not configured',
        'image_model': openai_image_model(),
        'key_preview': preview or 'Not configured',
    }


def ensure_required_paths() -> None:
    for path in {
        AURA_PACKAGE_DIR,
        AURA_ASSETS_DIR,
        AURA_SESSIONS_DIR,
        AURA_SESSIONS_RUNS_DIR,
        AURA_SESSIONS_EXPORTS_DIR,
        AURA_LOOKBOOK_LIBRARY_DIR,
    }:
        path.mkdir(parents=True, exist_ok=True)


def slugify(value: str) -> str:
    base = (value or 'aura_session').strip().lower()
    slug = re.sub(r'[^a-z0-9]+', '_', base).strip('_')
    return slug or 'aura_session'


def resolve_uyuni_video_url() -> str:
    configured = (os.environ.get('AURA_UYUNI_VIDEO_URL') or '').strip()
    if configured:
        return configured
    asset_path = AURA_ASSETS_DIR / AURA_UYUNI_VIDEO_FILENAME
    if asset_path.exists():
        return f'/assets/{AURA_UYUNI_VIDEO_FILENAME}'
    return ''


def create_session_dir(seed: str) -> Path:
    ensure_required_paths()
    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    session_dir = AURA_SESSIONS_RUNS_DIR / f'{ts}_{slugify(seed)}'
    session_dir.mkdir(parents=True, exist_ok=True)
    return session_dir


UYUNI_VIDEO_URL = resolve_uyuni_video_url()
