from __future__ import annotations

import base64
import json
import mimetypes
import secrets
import shutil
import time
import uuid
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import quote

from resonance_director.engine.cortex_core import build_state_packet

from aura_studio import config

MANIFEST_FILENAME = 'aura_manifest.json'
STATE_STREAM_FILENAME = 'state_stream.ndjson'
SESSION_SUBDIRS = ('materials', 'concepts', 'delivery', 'progress')
LOOKBOOK_LIBRARY_FILENAME = 'lookbook_library.json'
_LEGACY_CHAT_KEY = ''.join(['g', 'rok_chat'])
_LEGACY_PROVIDER_KEY = ''.join(['provider', '_mode'])


def _now() -> float:
    return time.time()


def _manifest_path(session_dir: Path) -> Path:
    return Path(session_dir) / MANIFEST_FILENAME


def _lookbook_library_manifest_path() -> Path:
    return config.AURA_LOOKBOOK_LIBRARY_MANIFEST


def _safe_filename(name: str) -> str:
    stem = config.slugify(Path(name or 'asset').stem)
    suffix = Path(name or '').suffix.lower()
    if suffix and all(ch.isalnum() or ch == '.' for ch in suffix):
        return f'{stem}{suffix}'
    return stem


def _decode_data_uri(contents: str) -> tuple[str, bytes]:
    header, encoded = contents.split(',', 1)
    mime = 'application/octet-stream'
    if ';base64' in header and ':' in header:
        mime = header.split(':', 1)[1].split(';', 1)[0]
    guessed_ext = mimetypes.guess_extension(mime) or '.bin'
    return guessed_ext, base64.b64decode(encoded)


def _new_token() -> str:
    return secrets.token_urlsafe(18)


def _default_delivery() -> Dict[str, object]:
    return {
        'packaging_steps': [],
        'completed_steps': [],
        'note': '',
        'integration_prompts': [],
        'revelation_summary': '',
        'sealed': False,
    }


def _default_production() -> Dict[str, object]:
    return {'checklist': [], 'notes': '', 'quick_logs': [], 'photos': []}


def _default_metric_summary() -> Dict[str, object]:
    return {
        'current_x': 0.0,
        'current_q': 0.0,
        'current_hce': 0.0,
        'current_flow': 0.0,
        'peak_hce': 0.0,
        'peak_flow': 0.0,
        'reliability_pct': 0.0,
        'samples_captured': 0,
        'last_packet_ts_unix': None,
    }


def _default_vision_conversation(title: str = 'Conversation I') -> Dict[str, object]:
    return {
        'id': str(uuid.uuid4()),
        'title': title,
        'prompt': '',
        'notes': '',
        'materials': [],
        'concepts': [],
        'documents': [],
        'selected_concept_id': None,
        'ai_chat': [],
        'last_visual_prompt': '',
        'last_pdf_prompt': '',
        'saved_item_ids': [],
    }


def _default_vision_chamber() -> Dict[str, object]:
    conversation = _default_vision_conversation()
    return {
        'active_conversation_id': conversation['id'],
        'conversations': [conversation],
    }


def _normalize_conversation_entry(entry: Dict[str, object], index: int = 0) -> Dict[str, object]:
    conversation = dict(entry or {})
    defaults = _default_vision_conversation(title=f'Conversation {index + 1}')
    conversation.setdefault('id', defaults['id'])
    conversation.setdefault('title', defaults['title'])
    conversation.setdefault('prompt', '')
    conversation.setdefault('notes', '')
    conversation.setdefault('materials', [])
    conversation.setdefault('concepts', [])
    conversation.setdefault('documents', [])
    conversation.setdefault('selected_concept_id', None)
    chat_history = conversation.get('ai_chat')
    if chat_history is None:
        chat_history = conversation.get(_LEGACY_CHAT_KEY)
    conversation['ai_chat'] = list(chat_history or [])
    conversation.pop(_LEGACY_CHAT_KEY, None)
    conversation.setdefault('last_visual_prompt', conversation.pop('last_regen_prompt', ''))
    conversation.setdefault('last_pdf_prompt', '')
    conversation.setdefault('saved_item_ids', [])
    return conversation


def _normalize_lookbook_item(item: Dict[str, object]) -> Dict[str, object]:
    entry = dict(item or {})
    entry.setdefault('idea_id', str(uuid.uuid4()))
    entry.setdefault('source_item_id', entry.get('source_concept_id') or entry.get('id'))
    entry.setdefault('source_workspace', 'vision_chamber')
    entry.setdefault('source_conversation_id', '')
    entry.setdefault('saved_at', _now())
    entry.setdefault('note', '')
    entry.setdefault('media_type', 'image' if str(entry.get('mime') or '').startswith('image/') else 'pdf')
    return entry


def _normalize_vision_chamber(manifest: Dict[str, object]) -> Dict[str, object]:
    vision = dict(manifest.get('vision_chamber') or {})
    conversations = list(vision.get('conversations') or [])
    if not conversations:
        legacy = {
            'id': str(vision.get('active_conversation_id') or 'conversation_1'),
            'title': str(vision.get('title') or 'Conversation I'),
            'prompt': vision.get('prompt') or '',
            'notes': vision.get('notes') or '',
            'materials': list(vision.get('materials') or []),
            'concepts': list(vision.get('concepts') or []),
            'documents': list(vision.get('documents') or []),
            'selected_concept_id': vision.get('selected_concept_id'),
            'ai_chat': list(vision.get('ai_chat') or vision.get(_LEGACY_CHAT_KEY) or []),
            'last_visual_prompt': vision.get('last_visual_prompt') or vision.get('last_regen_prompt') or '',
            'last_pdf_prompt': vision.get('last_pdf_prompt') or '',
            'saved_item_ids': list(vision.get('saved_item_ids') or vision.get('lookbook_ids') or []),
        }
        conversations = [legacy]
    normalized = [_normalize_conversation_entry(conversation, index=index) for index, conversation in enumerate(conversations)]
    active_id = str(vision.get('active_conversation_id') or normalized[0].get('id') or '').strip()
    if not any(str(conversation.get('id') or '') == active_id for conversation in normalized):
        active_id = str(normalized[0].get('id') or '')
    return {'active_conversation_id': active_id, 'conversations': normalized}


def normalize_manifest(manifest: Dict[str, object]) -> Dict[str, object]:
    if not manifest:
        return {}
    manifest.setdefault('client_mode', 'studio')
    manifest.setdefault('intention_text', '')
    manifest.setdefault('client_intention_text', '')
    manifest.setdefault('client_voice_note', '')
    manifest.setdefault('aura_map', {})
    manifest.setdefault('materials', [])
    manifest.setdefault('concepts', [])
    manifest.setdefault('selected_concept_id', None)
    root_chat = manifest.get('ai_chat')
    if root_chat is None:
        root_chat = manifest.get(_LEGACY_CHAT_KEY)
    manifest['ai_chat'] = list(root_chat or [])
    manifest.pop(_LEGACY_CHAT_KEY, None)
    manifest['lookbook_ideas'] = [_normalize_lookbook_item(item) for item in list(manifest.get('lookbook_ideas') or [])]
    manifest.setdefault('assistant_backend', 'OpenAI')
    manifest.setdefault('timeline', [])
    manifest.setdefault('consultation', {'enabled': False, 'client_proxy': {}, 'match_score': None})

    delivery = manifest.setdefault('delivery', {})
    for key, value in _default_delivery().items():
        delivery.setdefault(key, value)

    production = manifest.setdefault('production', {})
    for key, value in _default_production().items():
        production.setdefault(key, value)

    metric_summary = manifest.setdefault('metric_summary', {})
    for key, value in _default_metric_summary().items():
        metric_summary.setdefault(key, value)

    manifest['vision_chamber'] = _normalize_vision_chamber(manifest)
    manifest.pop(_LEGACY_PROVIDER_KEY, None)
    return manifest


def create_session(piece_name: str = 'Untitled Aura Piece', client_name: str = '', phase: str = 'portal') -> Dict[str, object]:
    config.ensure_required_paths()
    session_id = str(uuid.uuid4())
    session_dir = config.create_session_dir(client_name or piece_name or session_id)
    for subdir in SESSION_SUBDIRS:
        (session_dir / subdir).mkdir(parents=True, exist_ok=True)
    manifest = {
        'session_id': session_id,
        'session_dir': str(session_dir),
        'created_at': _now(),
        'updated_at': _now(),
        'phase': phase,
        'piece_name': piece_name,
        'client_name': client_name,
        'client_mode': 'studio',
        'intention_text': '',
        'client_intention_text': '',
        'client_voice_note': '',
        'aura_map': {},
        'materials': [],
        'concepts': [],
        'selected_concept_id': None,
        'ai_chat': [],
        'lookbook_ideas': [],
        'vision_chamber': _default_vision_chamber(),
        'delivery': _default_delivery(),
        'production': _default_production(),
        'consultation': {'enabled': False, 'client_proxy': {}, 'match_score': None},
        'metric_summary': _default_metric_summary(),
        'assistant_backend': 'OpenAI',
        'client_invite_token': _new_token(),
        'revelation_token': _new_token(),
        'timeline': [],
    }
    record_event(manifest, 'session_created', f'Session opened in {phase}.', phase=phase)
    save_manifest(manifest)
    return manifest


def save_manifest(manifest: Dict[str, object]) -> Dict[str, object]:
    normalize_manifest(manifest)
    session_dir = Path(str(manifest['session_dir']))
    session_dir.mkdir(parents=True, exist_ok=True)
    manifest['updated_at'] = _now()
    _manifest_path(session_dir).write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    return manifest


def load_manifest(session_dir_or_id: str | Path | None) -> Dict[str, object]:
    if not session_dir_or_id:
        return {}
    candidate = Path(str(session_dir_or_id))
    if candidate.exists():
        path = candidate if candidate.name == MANIFEST_FILENAME else _manifest_path(candidate)
        if path.exists():
            return normalize_manifest(json.loads(path.read_text(encoding='utf-8')))
    session_dir = find_session_dir(str(session_dir_or_id))
    if not session_dir:
        return {}
    path = _manifest_path(session_dir)
    if not path.exists():
        return {}
    return normalize_manifest(json.loads(path.read_text(encoding='utf-8')))


def find_session_dir(session_id: str) -> Optional[Path]:
    runs_dir = config.AURA_SESSIONS_RUNS_DIR
    if not runs_dir.exists():
        return None
    for entry in sorted(runs_dir.iterdir(), key=lambda item: item.name, reverse=True):
        if not entry.is_dir():
            continue
        manifest_path = _manifest_path(entry)
        if not manifest_path.exists():
            continue
        try:
            manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        except Exception:
            continue
        if manifest.get('session_id') == session_id:
            return entry
    return None


def find_manifest_by_token(token: str, field: str) -> Dict[str, object]:
    if not token:
        return {}
    runs_dir = config.AURA_SESSIONS_RUNS_DIR
    if not runs_dir.exists():
        return {}
    for entry in sorted(runs_dir.iterdir(), key=lambda item: item.name, reverse=True):
        if not entry.is_dir():
            continue
        manifest_path = _manifest_path(entry)
        if not manifest_path.exists():
            continue
        try:
            manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        except Exception:
            continue
        if manifest.get(field) == token:
            return normalize_manifest(manifest)
    return {}


def session_store_payload(manifest: Dict[str, object]) -> Dict[str, object]:
    manifest = normalize_manifest(manifest)
    invite_path = f"/intention?token={manifest.get('client_invite_token', '')}"
    revelation_path = f"/revelation?token={manifest.get('revelation_token', '')}"
    vision = manifest.get('vision_chamber') or {}
    return {
        'session_id': manifest.get('session_id'),
        'session_dir': manifest.get('session_dir'),
        'phase': manifest.get('phase'),
        'piece_name': manifest.get('piece_name'),
        'client_name': manifest.get('client_name'),
        'client_mode': manifest.get('client_mode'),
        'intention_text': manifest.get('intention_text'),
        'selected_concept_id': manifest.get('selected_concept_id'),
        'assistant_backend': manifest.get('assistant_backend') or 'OpenAI',
        'lookbook_idea_count': len(manifest.get('lookbook_ideas') or []),
        'client_invite_path': invite_path,
        'revelation_path': revelation_path,
        'client_invite_url': f"{config.PUBLIC_BASE_URL}{invite_path}",
        'revelation_url': f"{config.PUBLIC_BASE_URL}{revelation_path}",
        'active_vision_conversation_id': vision.get('active_conversation_id'),
        'vision_conversation_count': len(vision.get('conversations') or []),
        'updated_at': manifest.get('updated_at'),
    }


def record_event(manifest: Dict[str, object], event_type: str, note: str, phase: str = '', payload: Optional[Dict[str, object]] = None) -> None:
    manifest.setdefault('timeline', []).append(
        {
            'id': str(uuid.uuid4()),
            'type': event_type,
            'phase': phase or manifest.get('phase'),
            'note': note,
            'payload': payload or {},
            'ts': _now(),
        }
    )


def append_state_packet(session_dir: str | Path, snapshot: Dict[str, object], session_id: str = '', phase: str = '') -> Optional[Dict[str, object]]:
    if not snapshot:
        return None
    session_dir = Path(session_dir)
    manifest = load_manifest(session_dir)
    if not manifest:
        return None
    packet = build_state_packet(snapshot, participant_id='val', asset_id=session_id, cut_id=phase)
    packet_ts = packet.get('ts_unix')
    summary = manifest.setdefault('metric_summary', {})
    if packet_ts and packet_ts == summary.get('last_packet_ts_unix'):
        return packet
    ndjson_path = session_dir / STATE_STREAM_FILENAME
    ndjson_path.parent.mkdir(parents=True, exist_ok=True)
    with ndjson_path.open('a', encoding='utf-8') as handle:
        handle.write(json.dumps(packet) + chr(10))

    q_value = packet.get('Q_vibe_focus') or packet.get('Q_abs') or packet.get('Q_vibe') or 0.0
    reliability = packet.get('reliability') or {}
    summary['current_x'] = float(packet.get('X') or 0.0)
    summary['current_q'] = float(q_value or 0.0)
    summary['current_hce'] = float(packet.get('HCE') or 0.0)
    summary['current_flow'] = float(packet.get('Flow') or 0.0)
    summary['peak_hce'] = max(float(summary.get('peak_hce') or 0.0), summary['current_hce'])
    summary['peak_flow'] = max(float(summary.get('peak_flow') or 0.0), summary['current_flow'])
    summary['reliability_pct'] = round(float(reliability.get('quality_conf') or 0.0) * 100.0, 1)
    summary['samples_captured'] = int(summary.get('samples_captured') or 0) + 1
    summary['last_packet_ts_unix'] = packet_ts
    save_manifest(manifest)
    return packet


def save_upload(session_dir: str | Path, filename: str, contents: str, kind: str) -> Dict[str, object]:
    session_dir = Path(session_dir)
    guessed_ext, binary = _decode_data_uri(contents)
    original_name = filename or f'asset{guessed_ext}'
    safe_name = _safe_filename(original_name)
    stem = Path(safe_name).stem
    suffix = Path(safe_name).suffix or guessed_ext
    stamped_name = f"{int(_now())}_{stem}{suffix}"
    out_dir = session_dir / kind
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / stamped_name
    path.write_bytes(binary)
    return {
        'id': str(uuid.uuid4()),
        'name': original_name,
        'filename': stamped_name,
        'rel_path': f'{kind}/{stamped_name}',
        'mime': mimetypes.guess_type(str(path))[0] or 'application/octet-stream',
        'created_at': _now(),
    }


def session_file_url(session_id: str, rel_path: str) -> str:
    return f"/aura/session-file/{quote(session_id)}/{quote(rel_path, safe='/')}"


def library_file_url(rel_path: str) -> str:
    return f"/aura/library-file/{quote(rel_path, safe='/')}"


def resolve_asset_src(session_id: str, item: Dict[str, object]) -> str:
    rel_path = item.get('library_rel_path') or item.get('image_rel_path') or item.get('rel_path')
    external_url = item.get('external_url')
    if item.get('library_rel_path'):
        return library_file_url(str(item['library_rel_path']))
    if rel_path:
        return session_file_url(session_id, str(rel_path))
    return str(external_url or '')


def workspace_label(workspace: str = 'creative_veil') -> str:
    return 'Vision Chamber' if workspace == 'vision_chamber' else 'Creative Veil'


def vision_conversations(manifest: Dict[str, object]) -> List[Dict[str, object]]:
    normalize_manifest(manifest)
    return list((manifest.get('vision_chamber') or {}).get('conversations') or [])


def active_vision_conversation(manifest: Dict[str, object], conversation_id: str | None = None) -> Dict[str, object]:
    normalize_manifest(manifest)
    vision = manifest.get('vision_chamber') or {}
    conversations = list(vision.get('conversations') or [])
    if not conversations:
        replacement = _default_vision_conversation()
        vision['conversations'] = [replacement]
        vision['active_conversation_id'] = replacement['id']
        return replacement
    active_id = str(conversation_id or vision.get('active_conversation_id') or conversations[0].get('id') or '').strip()
    for conversation in conversations:
        if str(conversation.get('id') or '') == active_id:
            return conversation
    vision['active_conversation_id'] = conversations[0].get('id')
    return conversations[0]


def create_vision_conversation(manifest: Dict[str, object], title: str | None = None) -> Dict[str, object]:
    normalize_manifest(manifest)
    conversations = vision_conversations(manifest)
    next_title = title or f'Conversation {len(conversations) + 1}'
    conversation = _default_vision_conversation(next_title)
    (manifest.get('vision_chamber') or {}).setdefault('conversations', []).insert(0, conversation)
    (manifest.get('vision_chamber') or {})['active_conversation_id'] = conversation['id']
    return conversation


def set_active_vision_conversation(manifest: Dict[str, object], conversation_id: str) -> Dict[str, object]:
    normalize_manifest(manifest)
    vision = manifest.get('vision_chamber') or {}
    conversation = active_vision_conversation(manifest, conversation_id)
    vision['active_conversation_id'] = conversation.get('id')
    return conversation


def ensure_workspace_state(manifest: Dict[str, object], workspace: str = 'creative_veil', conversation_id: str | None = None) -> Dict[str, object]:
    normalize_manifest(manifest)
    if workspace == 'vision_chamber':
        return active_vision_conversation(manifest, conversation_id=conversation_id)
    return manifest


def workspace_materials(manifest: Dict[str, object], workspace: str = 'creative_veil', conversation_id: str | None = None) -> List[Dict[str, object]]:
    target = ensure_workspace_state(manifest, workspace, conversation_id=conversation_id)
    return list(target.get('materials') or [])


def workspace_concepts(manifest: Dict[str, object], workspace: str = 'creative_veil', conversation_id: str | None = None) -> List[Dict[str, object]]:
    target = ensure_workspace_state(manifest, workspace, conversation_id=conversation_id)
    return list(target.get('concepts') or [])


def workspace_documents(manifest: Dict[str, object], workspace: str = 'creative_veil', conversation_id: str | None = None) -> List[Dict[str, object]]:
    target = ensure_workspace_state(manifest, workspace, conversation_id=conversation_id)
    return list(target.get('documents') or [])


def workspace_chat_history(manifest: Dict[str, object], workspace: str = 'creative_veil', conversation_id: str | None = None) -> List[Dict[str, object]]:
    target = ensure_workspace_state(manifest, workspace, conversation_id=conversation_id)
    return list(target.get('ai_chat') or [])


def workspace_selected_concept(manifest: Dict[str, object], workspace: str = 'creative_veil', conversation_id: str | None = None) -> Dict[str, object]:
    target = ensure_workspace_state(manifest, workspace, conversation_id=conversation_id)
    selected_id = target.get('selected_concept_id')
    concepts = list(target.get('concepts') or [])
    for concept in concepts:
        if concept.get('id') == selected_id:
            return concept
    return concepts[0] if concepts else {}


def set_workspace_selected_concept(manifest: Dict[str, object], concept_id: str, workspace: str = 'creative_veil', conversation_id: str | None = None) -> None:
    target = ensure_workspace_state(manifest, workspace, conversation_id=conversation_id)
    target['selected_concept_id'] = concept_id


def set_workspace_prompt(manifest: Dict[str, object], prompt: str, workspace: str = 'creative_veil', conversation_id: str | None = None) -> None:
    target = ensure_workspace_state(manifest, workspace, conversation_id=conversation_id)
    target['prompt'] = str(prompt or '').strip()


def append_workspace_chat(
    manifest: Dict[str, object],
    role: str,
    text: str,
    workspace: str = 'creative_veil',
    meta: Optional[Dict[str, object]] = None,
    conversation_id: str | None = None,
) -> Dict[str, object]:
    target = ensure_workspace_state(manifest, workspace, conversation_id=conversation_id)
    entry = {
        'id': str(uuid.uuid4()),
        'role': role,
        'text': str(text or '').strip(),
        'ts': _now(),
        'meta': meta or {},
    }
    history = list(target.get('ai_chat') or [])
    history.append(entry)
    target['ai_chat'] = history[-18:]
    return entry


def remove_workspace_material(
    manifest: Dict[str, object],
    material_id: str,
    workspace: str = 'creative_veil',
    conversation_id: str | None = None,
) -> Dict[str, object]:
    target = ensure_workspace_state(manifest, workspace, conversation_id=conversation_id)
    materials = list(target.get('materials') or [])
    for index, material in enumerate(materials):
        if material.get('id') == material_id:
            removed = materials.pop(index)
            target['materials'] = materials
            return removed
    return {}


def restore_workspace_material(
    manifest: Dict[str, object],
    material: Dict[str, object],
    workspace: str = 'creative_veil',
    conversation_id: str | None = None,
) -> Dict[str, object]:
    if not material:
        return {}
    target = ensure_workspace_state(manifest, workspace, conversation_id=conversation_id)
    materials = list(target.get('materials') or [])
    material_id = material.get('id')
    if any(item.get('id') == material_id for item in materials):
        return material
    materials.insert(0, material)
    target['materials'] = materials
    return material


def append_workspace_documents(
    manifest: Dict[str, object],
    documents: List[Dict[str, object]],
    workspace: str = 'vision_chamber',
    conversation_id: str | None = None,
) -> List[Dict[str, object]]:
    target = ensure_workspace_state(manifest, workspace, conversation_id=conversation_id)
    existing = list(target.get('documents') or [])
    existing.extend(documents)
    target['documents'] = existing[-12:]
    return target['documents']


def append_workspace_concepts(
    manifest: Dict[str, object],
    concepts: List[Dict[str, object]],
    workspace: str = 'creative_veil',
    conversation_id: str | None = None,
    replace: bool = True,
) -> List[Dict[str, object]]:
    target = ensure_workspace_state(manifest, workspace, conversation_id=conversation_id)
    if replace:
        target['concepts'] = list(concepts or [])
    else:
        target['concepts'] = list(target.get('concepts') or []) + list(concepts or [])
    if target.get('concepts'):
        target['selected_concept_id'] = target['concepts'][-1].get('id')
    return list(target.get('concepts') or [])


def find_workspace_item(manifest: Dict[str, object], item_id: str, workspace: str = 'vision_chamber', conversation_id: str | None = None) -> Dict[str, object]:
    if not item_id:
        return {}
    for item in workspace_concepts(manifest, workspace, conversation_id):
        if item.get('id') == item_id:
            return item
    for item in workspace_documents(manifest, workspace, conversation_id):
        if item.get('id') == item_id:
            return item
    for item in list(manifest.get('lookbook_ideas') or []):
        if item.get('idea_id') == item_id or item.get('source_item_id') == item_id:
            return item
    return {}


def load_lookbook_library() -> List[Dict[str, object]]:
    config.ensure_required_paths()
    path = _lookbook_library_manifest_path()
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding='utf-8'))
    except Exception:
        return []
    return [_normalize_lookbook_item(item) for item in list(payload or [])]


def _save_lookbook_library(items: List[Dict[str, object]]) -> None:
    config.ensure_required_paths()
    _lookbook_library_manifest_path().write_text(json.dumps(items, indent=2), encoding='utf-8')


def save_lookbook_item(
    manifest: Dict[str, object],
    item: Dict[str, object],
    workspace: str = 'vision_chamber',
    conversation_id: str | None = None,
    note: str = '',
) -> Dict[str, object]:
    normalize_manifest(manifest)
    if not item:
        return {}
    session_dir = Path(str(manifest.get('session_dir') or ''))
    source_rel_path = item.get('rel_path') or item.get('image_rel_path')
    source_path = (session_dir / str(source_rel_path)).resolve() if source_rel_path else None
    library_items = load_lookbook_library()
    existing = next(
        (
            entry
            for entry in library_items
            if entry.get('source_item_id') == item.get('id')
            and entry.get('source_session_id') == manifest.get('session_id')
        ),
        None,
    )
    if existing:
        session_items = list(manifest.get('lookbook_ideas') or [])
        if not any(entry.get('idea_id') == existing.get('idea_id') for entry in session_items):
            session_items.append(existing)
            manifest['lookbook_ideas'] = session_items
        target = ensure_workspace_state(manifest, workspace, conversation_id=conversation_id)
        saved_ids = list(target.get('saved_item_ids') or [])
        if existing.get('idea_id') not in saved_ids:
            saved_ids.append(existing.get('idea_id'))
        target['saved_item_ids'] = saved_ids[-48:]
        return existing

    idea_id = str(uuid.uuid4())
    mime = str(item.get('mime') or 'application/octet-stream')
    suffix = Path(str(source_rel_path or item.get('filename') or 'asset')).suffix or mimetypes.guess_extension(mime) or '.bin'
    library_name = f"{idea_id}_{config.slugify(item.get('title') or item.get('name') or 'lookbook_item')}{suffix}"
    library_path = config.AURA_LOOKBOOK_LIBRARY_DIR / library_name
    config.AURA_LOOKBOOK_LIBRARY_DIR.mkdir(parents=True, exist_ok=True)
    if source_path and source_path.exists():
        shutil.copy2(source_path, library_path)
    else:
        library_path.write_bytes(b'')
    library_rel_path = str(library_path.relative_to(config.AURA_SESSIONS_EXPORTS_DIR))
    idea = _normalize_lookbook_item(
        {
            **dict(item),
            'idea_id': idea_id,
            'source_item_id': item.get('id'),
            'source_session_id': manifest.get('session_id'),
            'source_workspace': workspace,
            'source_conversation_id': conversation_id or '',
            'saved_at': _now(),
            'note': note or '',
            'library_rel_path': library_rel_path,
            'media_type': item.get('media_type') or ('image' if mime.startswith('image/') else 'pdf'),
        }
    )
    library_items.append(idea)
    _save_lookbook_library(library_items)
    session_items = list(manifest.get('lookbook_ideas') or [])
    session_items.append(idea)
    manifest['lookbook_ideas'] = session_items
    target = ensure_workspace_state(manifest, workspace, conversation_id=conversation_id)
    saved_ids = list(target.get('saved_item_ids') or [])
    saved_ids.append(idea['idea_id'])
    target['saved_item_ids'] = saved_ids[-48:]
    return idea


def list_sessions(filters: Optional[Dict[str, object]] = None) -> List[Dict[str, object]]:
    filters = filters or {}
    query = str(filters.get('query') or '').strip().lower()
    client = str(filters.get('client') or '').strip().lower()
    material = str(filters.get('material') or '').strip().lower()
    min_flow = float(filters.get('min_flow') or 0.0)
    min_hce = float(filters.get('min_hce') or 0.0)

    manifests: List[Dict[str, object]] = []
    runs_dir = config.AURA_SESSIONS_RUNS_DIR
    if not runs_dir.exists():
        return manifests

    for entry in sorted(runs_dir.iterdir(), key=lambda item: item.name, reverse=True):
        if not entry.is_dir():
            continue
        manifest_path = _manifest_path(entry)
        if not manifest_path.exists():
            continue
        try:
            manifest = normalize_manifest(json.loads(manifest_path.read_text(encoding='utf-8')))
        except Exception:
            continue
        summary = manifest.get('metric_summary') or {}
        root_materials = [item.get('name') or '' for item in manifest.get('materials') or []]
        vision_materials = []
        for conversation in vision_conversations(manifest):
            vision_materials.extend(item.get('name') or '' for item in conversation.get('materials') or [])
        material_names = ' '.join(root_materials + vision_materials).lower()
        haystack = ' '.join(
            [
                str(manifest.get('piece_name') or ''),
                str(manifest.get('client_name') or ''),
                str(manifest.get('intention_text') or ''),
                material_names,
            ]
        ).lower()
        if query and query not in haystack:
            continue
        if client and client not in str(manifest.get('client_name') or '').lower():
            continue
        if material and material not in material_names:
            continue
        if float(summary.get('peak_flow') or 0.0) < min_flow:
            continue
        if float(summary.get('peak_hce') or 0.0) < min_hce:
            continue
        manifests.append(manifest)
    return manifests


def selected_concept(manifest: Dict[str, object]) -> Dict[str, object]:
    return workspace_selected_concept(manifest, 'creative_veil')


def archive_preview_concept(manifest: Dict[str, object]) -> Dict[str, object]:
    manifest = normalize_manifest(manifest)
    if manifest.get('phase') == 'vision_chamber':
        vision_concept = workspace_selected_concept(manifest, 'vision_chamber')
        if vision_concept:
            return vision_concept
        ideas = list(manifest.get('lookbook_ideas') or [])
        if ideas:
            return ideas[-1]
    concept = selected_concept(manifest)
    if concept:
        return concept
    vision_concept = workspace_selected_concept(manifest, 'vision_chamber')
    if vision_concept:
        return vision_concept
    ideas = list(manifest.get('lookbook_ideas') or [])
    return ideas[-1] if ideas else {}


def timeline_preview(manifest: Dict[str, object], limit: int = 8) -> List[Dict[str, object]]:
    timeline = list(manifest.get('timeline') or [])
    return timeline[-limit:]
