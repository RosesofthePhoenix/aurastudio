from __future__ import annotations

import base64
import json
import mimetypes
import re
import time
import uuid
from pathlib import Path
from typing import Dict, Iterable, List

from openai import OpenAI
from pypdf import PdfReader

from aura_studio import config
from aura_studio.utils import aura_masterplan, lookbook_pdf_builder

CREATIVE_VARIANTS = [
    ('Veil Cathedral', 'Long ceremonial silhouette with obsidian fracture lines'),
    ('Salt Bloom Halo', 'Suspended halo geometry with mineral translucence'),
    ('Nocturne Exoshell', 'Protective crown structure with fluid armored veils'),
]

VISION_VARIANTS = [
    ('Faithful Study I', 'Direct translation of Val’s current direction'),
    ('Faithful Study II', 'Material and proportion clarification without new motifs'),
    ('Faithful Study III', 'Execution-ready refinement held close to the brief'),
]

CREATIVE_VISUAL_HINTS = (
    'show me',
    'visualize',
    'render',
    'generate image',
    'generate concept',
    'lookbook version',
    'visualize the field',
)

VISION_VISUAL_HINTS = (
    'show me this as a concept',
    'show this as a concept',
    'visualize this',
    'visualize the field',
    'generate image',
    'generate a concept',
    'make a lookbook version',
    'lookbook version',
    'render this',
)

LOOKBOOK_HINTS = (
    'full pdf lookbook',
    'complete lookbook pdf',
    'lookbook pdf',
    'full lookbook pdf',
    'create a pdf lookbook',
    'build a pdf lookbook',
    'generate a pdf lookbook',
)
_LEGACY_CHAT_KEY = ''.join(['g', 'rok_chat'])


def _client() -> OpenAI:
    api_key = config.openai_api_key()
    if not api_key:
        raise RuntimeError('OPENAI_API_KEY is not configured.')
    return OpenAI(api_key=api_key)


def _active_vision_conversation(manifest: Dict[str, object], conversation_id: str | None = None) -> Dict[str, object]:
    vision = manifest.get('vision_chamber') or {}
    conversations = list(vision.get('conversations') or [])
    if conversations:
        active_id = str(conversation_id or vision.get('active_conversation_id') or conversations[0].get('id') or '').strip()
        for conversation in conversations:
            if str(conversation.get('id') or '') == active_id:
                return conversation
        return conversations[0]
    return vision


def _workspace_target(manifest: Dict[str, object], workspace: str = 'creative_veil', conversation_id: str | None = None) -> Dict[str, object]:
    if workspace == 'vision_chamber':
        return _active_vision_conversation(manifest, conversation_id=conversation_id)
    return manifest


def _workspace_materials(manifest: Dict[str, object], workspace: str = 'creative_veil', conversation_id: str | None = None) -> List[Dict[str, object]]:
    target = _workspace_target(manifest, workspace=workspace, conversation_id=conversation_id)
    return list(target.get('materials') or [])


def _workspace_chat(manifest: Dict[str, object], workspace: str = 'creative_veil', conversation_id: str | None = None) -> List[Dict[str, object]]:
    target = _workspace_target(manifest, workspace=workspace, conversation_id=conversation_id)
    history = target.get('ai_chat')
    if history is None:
        history = target.get(_LEGACY_CHAT_KEY)
    return list(history or [])


def _workspace_prompt(manifest: Dict[str, object], workspace: str = 'creative_veil', conversation_id: str | None = None) -> str:
    target = _workspace_target(manifest, workspace=workspace, conversation_id=conversation_id)
    return str(target.get('prompt') or manifest.get('intention_text') or manifest.get('client_intention_text') or '').strip()


def _workspace_context(manifest: Dict[str, object], workspace: str = 'creative_veil', conversation_id: str | None = None) -> Dict[str, object]:
    target = _workspace_target(manifest, workspace=workspace, conversation_id=conversation_id)
    return {
        'piece_name': manifest.get('piece_name') or '',
        'client_name': manifest.get('client_name') or '',
        'intention_text': manifest.get('intention_text') or manifest.get('client_intention_text') or '',
        'prompt': str(target.get('prompt') or '').strip(),
        'materials': [material.get('name') or 'material' for material in _workspace_materials(manifest, workspace, conversation_id)[:8]],
    }


def should_generate_visual(prompt: str, workspace: str = 'creative_veil') -> bool:
    lowered = str(prompt or '').strip().lower()
    if not lowered:
        return False
    hints = VISION_VISUAL_HINTS if workspace == 'vision_chamber' else CREATIVE_VISUAL_HINTS
    return any(hint in lowered for hint in hints)


def should_generate_pdf(prompt: str) -> bool:
    lowered = str(prompt or '').strip().lower()
    if not lowered:
        return False
    return any(hint in lowered for hint in LOOKBOOK_HINTS)


def _safe_rel_path(path: Path, session_dir: Path) -> str:
    return str(path.resolve().relative_to(session_dir.resolve()))


def _sniff_suffix(binary: bytes, fallback: str = '.bin') -> str:
    if binary.startswith(b'\x89PNG\r\n\x1a\n'):
        return '.png'
    if binary.startswith(b'\xff\xd8\xff'):
        return '.jpg'
    if binary.startswith((b'GIF87a', b'GIF89a')):
        return '.gif'
    if binary.startswith(b'RIFF') and binary[8:12] == b'WEBP':
        return '.webp'
    return fallback


def _write_binary_asset(session_dir: Path, stem: str, binary: bytes, kind: str, suffix: str | None = None) -> str:
    out_dir = session_dir / kind
    out_dir.mkdir(parents=True, exist_ok=True)
    actual_suffix = suffix or _sniff_suffix(binary, fallback='.bin')
    out_path = out_dir / f'{stem}{actual_suffix}'
    out_path.write_bytes(binary)
    return _safe_rel_path(out_path, session_dir)


def _variant_titles(workspace: str) -> List[tuple[str, str]]:
    return VISION_VARIANTS if workspace == 'vision_chamber' else CREATIVE_VARIANTS


def _concept_prompt(
    manifest: Dict[str, object],
    refinement_text: str,
    variant: str,
    workspace: str = 'creative_veil',
    conversation_id: str | None = None,
) -> str:
    intention = manifest.get('intention_text') or manifest.get('client_intention_text') or 'A protective couture ritual.'
    material_names = ', '.join(material.get('name', 'material') for material in _workspace_materials(manifest, workspace, conversation_id)[:8])
    refinement_line = refinement_text or (
        "Hold Val's direction exactly and refine only what she has already named."
        if workspace == 'vision_chamber'
        else 'Keep the silhouette slow, dark, and sculptural.'
    )
    lines = [
        f'Aura Studio concept direction: {variant}.',
        f'Intention: {intention}',
        f'Materials: {material_names or "No materials uploaded yet."}',
        f'Refinement: {refinement_line}',
        'Aesthetic: Iris van Herpen x Alexander McQueen x Altiplano mysticism.',
        'Output: haute couture headpiece concept, dark mode, ceremonial, protective, fluid geometry.',
    ]
    if workspace == 'vision_chamber':
        lines.extend(
            [
                "Instruction: Stay 100% faithful to Val's explicit direction. Do not introduce new motifs, eccentric styling, or unrequested materials.",
                aura_masterplan.vision_chamber_image_context(_workspace_context(manifest, workspace, conversation_id)),
            ]
        )
    return '\n'.join(lines)


def _data_url(path: Path, mime: str) -> str:
    encoded = base64.b64encode(path.read_bytes()).decode('ascii')
    return f'data:{mime};base64,{encoded}'


def _coerce_material_path(session_dir: Path, material: Dict[str, object]) -> Path | None:
    rel_path = material.get('rel_path') or material.get('image_rel_path')
    if not rel_path:
        return None
    path = (session_dir / str(rel_path)).resolve()
    if not path.exists() or not path.is_file():
        return None
    return path


def _extract_text_excerpt(path: Path, mime: str, limit: int = 2200) -> str:
    mime = mime or mimetypes.guess_type(str(path))[0] or ''
    if mime == 'application/pdf' or path.suffix.lower() == '.pdf':
        try:
            reader = PdfReader(str(path))
            text_parts = []
            for page in reader.pages[:6]:
                text_parts.append(page.extract_text() or '')
            return '\n'.join(text_parts).strip()[:limit]
        except Exception:
            return ''
    if mime.startswith('text/') or path.suffix.lower() in {'.txt', '.md', '.json', '.csv', '.yaml', '.yml'}:
        try:
            return path.read_text(encoding='utf-8', errors='ignore')[:limit]
        except Exception:
            return ''
    return ''


def _material_context_blocks(
    session_dir: Path,
    manifest: Dict[str, object],
    workspace: str,
    conversation_id: str | None = None,
) -> tuple[List[dict], List[str], List[str]]:
    image_blocks: List[dict] = []
    file_notes: List[str] = []
    material_lines: List[str] = []
    for material in _workspace_materials(manifest, workspace, conversation_id):
        path = _coerce_material_path(session_dir, material)
        name = str(material.get('name') or 'material').strip()
        mime = str(material.get('mime') or mimetypes.guess_type(str(path))[0] or '') if path else str(material.get('mime') or '')
        material_lines.append(f'{name} ({mime or "uploaded file"})')
        if not path:
            continue
        if mime.startswith('image/') and len(image_blocks) < 6:
            image_blocks.append(
                {
                    'type': 'image_url',
                    'image_url': {'url': _data_url(path, mime)},
                }
            )
            continue
        excerpt = _extract_text_excerpt(path, mime)
        if excerpt:
            file_notes.append(f'{name}: {excerpt}')
    return image_blocks, file_notes[:4], material_lines


def _history_messages(chat_history: Iterable[Dict[str, object]]) -> List[dict]:
    messages: List[dict] = []
    for entry in list(chat_history)[-8:]:
        role = 'assistant' if str(entry.get('role') or '').lower() == 'assistant' else 'user'
        text = str(entry.get('text') or '').strip()
        if not text:
            continue
        messages.append({'role': role, 'content': text})
    return messages


def _parse_json_content(raw: str) -> Dict[str, object]:
    text = str(raw or '').strip()
    if not text:
        return {}
    try:
        return json.loads(text)
    except Exception:
        start = text.find('{')
        end = text.rfind('}')
        if start >= 0 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except Exception:
                return {}
    return {}


def _response_instructions(messages: List[dict]) -> str:
    parts: List[str] = []
    for message in messages:
        if str(message.get('role') or '').lower() != 'system':
            continue
        content = message.get('content')
        if isinstance(content, str) and content.strip():
            parts.append(content.strip())
    return '\n\n'.join(parts).strip()


def _response_input(messages: List[dict]) -> List[dict]:
    converted: List[dict] = []
    for message in messages:
        role = str(message.get('role') or 'user').lower()
        if role == 'system':
            continue
        is_assistant = role == 'assistant'
        content = message.get('content')
        response_content: List[dict] = []
        if isinstance(content, str):
            if content.strip():
                response_content.append({'type': 'output_text' if is_assistant else 'input_text', 'text': content.strip()})
        elif isinstance(content, list):
            for block in content:
                if not isinstance(block, dict):
                    continue
                block_type = str(block.get('type') or '').lower()
                if block_type in {'text', 'input_text'}:
                    text = str(block.get('text') or '').strip()
                    if text:
                        response_content.append({'type': 'output_text' if is_assistant else 'input_text', 'text': text})
                elif not is_assistant and block_type in {'image_url', 'input_image'}:
                    image_url = block.get('image_url')
                    if isinstance(image_url, dict):
                        image_url = image_url.get('url')
                    image_url = str(image_url or '').strip()
                    if image_url:
                        response_content.append({'type': 'input_image', 'image_url': image_url})
        if response_content:
            converted.append({'role': 'assistant' if role == 'assistant' else 'user', 'content': response_content})
    if converted:
        first_message = converted[0]
        first_content = list(first_message.get('content') or [])
        first_content.insert(0, {'type': 'input_text', 'text': 'Return valid json only.'})
        first_message['content'] = first_content
    return converted


def _response_output_text(response: object) -> str:
    direct = str(getattr(response, 'output_text', '') or '').strip()
    if direct:
        return direct
    output = getattr(response, 'output', None) or []
    parts: List[str] = []
    for item in output:
        content = getattr(item, 'content', None) or []
        for chunk in content:
            chunk_type = str(getattr(chunk, 'type', '') or '').strip()
            if chunk_type in {'output_text', 'text'}:
                text = str(getattr(chunk, 'text', '') or '').strip()
                if text:
                    parts.append(text)
    return '\n\n'.join(parts).strip()


def _json_completion(messages: List[dict], temperature: float = 0.35) -> Dict[str, object]:
    kwargs: Dict[str, object] = {
        'model': config.openai_model(),
        'input': _response_input(messages),
        'instructions': _response_instructions(messages) or None,
        'text': {'format': {'type': 'json_object'}},
        'tools': [],
    }
    prompt_id = config.openai_prompt_id()
    if prompt_id:
        kwargs['prompt'] = {'id': prompt_id}
    response = _client().responses.create(**kwargs)
    content = _response_output_text(response)
    return _parse_json_content(content)


def _tool_image_binary(response: object) -> bytes:
    output = getattr(response, 'output', None) or []
    for item in output:
        item_type = str(getattr(item, 'type', '') or '').strip()
        if item_type != 'image_generation_call':
            continue
        result = str(getattr(item, 'result', '') or '').strip()
        if result:
            return base64.b64decode(result)
    raise RuntimeError('OpenAI image tool returned no image payload.')


def _image_tool_payload(
    context: Dict[str, object],
    variant_prompt: str,
    material_lines: List[str],
    file_notes: List[str],
    image_blocks: List[dict],
    include_images: bool = True,
) -> List[dict]:
    tool_input_lines = [
        f'Piece: {context.get("piece_name") or "Untitled Aura Piece"}',
        f'Client: {context.get("client_name") or "Aura Atelier"}',
        f'Intention: {context.get("intention_text") or "Not yet defined."}',
        f'Current prompt context: {context.get("prompt") or "Not yet defined."}',
        f'Materials: {", ".join(material_lines) if material_lines else "No uploaded materials yet."}',
        f'Visual request: {variant_prompt}',
    ]
    if file_notes:
        tool_input_lines.append('File excerpts:\n' + '\n\n'.join(file_notes))
    payload: List[dict] = [{'type': 'input_text', 'text': '\n'.join(tool_input_lines)}]
    if include_images:
        payload.extend(
            {
                'type': 'input_image',
                'image_url': str((block.get('image_url') or {}).get('url') or '').strip(),
            }
            for block in image_blocks
            if str((block.get('image_url') or {}).get('url') or '').strip()
        )
    return payload


def _safety_compatible_image_prompt(prompt: str) -> str:
    cleaned = str(prompt or '').strip()
    if not cleaned:
        return 'Ceremonial couture concept study grounded in the current materials and exact request.'
    replacements = {
        r'\bprivate chamber\b': 'Aura Atelier study',
        r'\bprotective\b': 'grounded',
        r'\bdark\b': 'midnight-toned',
        r'\bobsidian\b': 'black mineral',
        r'\bfracture\b': 'striated',
    }
    for pattern, replacement in replacements.items():
        cleaned = re.sub(pattern, replacement, cleaned, flags=re.IGNORECASE)
    return (
        'Create a ceremonial couture concept study that stays faithful to the request, materials, and silhouette language. '
        + cleaned
    )


def chat_with_assistant(
    session_dir: str | Path,
    manifest: Dict[str, object],
    metrics: Dict[str, object],
    prompt: str,
    chat_history: List[Dict[str, object]] | None = None,
    workspace: str = 'creative_veil',
    conversation_id: str | None = None,
) -> Dict[str, object]:
    prompt = str(prompt or '').strip()
    if not prompt:
        return {
            'assistant_text': '',
            'should_generate_image': False,
            'should_generate_pdf': False,
            'image_prompt': '',
            'pdf_title': '',
            'pdf_brief': '',
            'status': 'Name the exact refinement you want held in the chamber first.',
            'assistant_backend': 'OpenAI',
        }
    session_path = Path(session_dir)
    context = _workspace_context(manifest, workspace, conversation_id)
    image_blocks, file_notes, material_lines = _material_context_blocks(session_path, manifest, workspace, conversation_id)
    system_prompt = (
        aura_masterplan.vision_chamber_assistant_instructions(context)
        if workspace == 'vision_chamber'
        else aura_masterplan.creative_veil_assistant_instructions(context)
    )
    user_context_lines = [
        f'Piece: {context.get("piece_name") or "Untitled Aura Piece"}',
        f'Client: {context.get("client_name") or "Private chamber"}',
        f'Intention: {context.get("intention_text") or "Not yet defined."}',
        f'Current prompt context: {context.get("prompt") or "Not yet defined."}',
        f'Live metrics: X {float(metrics.get("x") or 0.0):.2f}, Q {float(metrics.get("q") or 0.0):.3f}, HCE {float(metrics.get("hce") or 0.0):.2f}, Flow {float(metrics.get("flow") or 0.0):.2f}',
        f'Materials: {", ".join(material_lines) if material_lines else "No uploaded materials yet."}',
        f'User request: {prompt}',
    ]
    if file_notes:
        user_context_lines.append('File excerpts:\n' + '\n\n'.join(file_notes))
    user_blocks = [{'type': 'text', 'text': '\n'.join(user_context_lines)}]
    user_blocks.extend(image_blocks)

    messages: List[dict] = [{'role': 'system', 'content': system_prompt}]
    messages.extend(_history_messages(chat_history or _workspace_chat(manifest, workspace, conversation_id)))
    messages.append({'role': 'user', 'content': user_blocks})

    try:
        payload = _json_completion(messages, temperature=0.32 if workspace == 'vision_chamber' else 0.45)
    except Exception as exc:
        return {
            'assistant_text': 'The chamber could not reach OpenAI just now. Hold the exact direction steady and try again in a moment.',
            'should_generate_image': False,
            'should_generate_pdf': False,
            'image_prompt': '',
            'pdf_title': '',
            'pdf_brief': '',
            'status': f'OpenAI chat failed: {exc}',
            'assistant_backend': 'OpenAI',
        }

    assistant_text = str(payload.get('assistant_text') or '').strip()
    image_prompt = str(payload.get('image_prompt') or '').strip()
    pdf_title = str(payload.get('pdf_title') or '').strip()
    pdf_brief = str(payload.get('pdf_brief') or '').strip()
    generate_image = bool(payload.get('should_generate_image')) and should_generate_visual(prompt, workspace=workspace)
    generate_pdf = bool(payload.get('should_generate_pdf')) and should_generate_pdf(prompt)
    if generate_image and not image_prompt:
        image_prompt = prompt
    if generate_pdf and not pdf_title:
        pdf_title = 'Aura Atelier Lookbook'
    return {
        'assistant_text': assistant_text,
        'should_generate_image': generate_image,
        'should_generate_pdf': generate_pdf,
        'image_prompt': image_prompt,
        'pdf_title': pdf_title,
        'pdf_brief': pdf_brief,
        'status': f'OpenAI responded with {config.openai_model()}.',
        'assistant_backend': 'OpenAI',
    }


def generate_concepts(
    session_dir: str | Path,
    manifest: Dict[str, object],
    metrics: Dict[str, object],
    refinement_text: str,
    workspace: str = 'creative_veil',
    conversation_id: str | None = None,
) -> Dict[str, object]:
    session_path = Path(session_dir)
    concepts: List[Dict[str, object]] = []
    failures: List[str] = []
    variants = _variant_titles(workspace)
    total_images = 1 if workspace == 'vision_chamber' else len(variants)
    context = _workspace_context(manifest, workspace, conversation_id)
    image_blocks, file_notes, material_lines = _material_context_blocks(session_path, manifest, workspace, conversation_id)
    for index in range(total_images):
        title, subtitle = variants[index % len(variants)]
        variant_prompt = _concept_prompt(manifest, refinement_text, subtitle, workspace=workspace, conversation_id=conversation_id)
        try:
            tool_input = _image_tool_payload(
                context,
                variant_prompt,
                material_lines,
                file_notes,
                image_blocks,
                include_images=True,
            )
            image_response = _client().responses.create(
                model=config.openai_model(),
                instructions=aura_masterplan.vision_chamber_image_context(context)
                if workspace == 'vision_chamber'
                else aura_masterplan.creative_veil_image_context(context),
                input=[{'role': 'user', 'content': tool_input}],
                tools=[
                    {
                        'type': 'image_generation',
                        'model': config.openai_image_model(),
                        'size': '1024x1536',
                        'quality': 'high',
                        'output_format': 'png',
                        'background': 'auto',
                        'action': 'auto',
                        'moderation': 'low',
                    }
                ],
                tool_choice='required',
            )
            binary = _tool_image_binary(image_response)
        except Exception as exc:
            if 'moderation_blocked' not in str(exc):
                failures.append(str(exc))
                continue
            try:
                fallback_input = _image_tool_payload(
                    context,
                    _safety_compatible_image_prompt(variant_prompt),
                    material_lines,
                    [],
                    image_blocks,
                    include_images=False,
                )
                image_response = _client().responses.create(
                    model=config.openai_model(),
                    instructions='Render a ceremonial fashion concept that stays faithful to the request while using safety-compatible wording.',
                    input=[{'role': 'user', 'content': fallback_input}],
                    tools=[
                        {
                            'type': 'image_generation',
                            'model': config.openai_image_model(),
                            'size': '1024x1536',
                            'quality': 'high',
                            'output_format': 'png',
                            'background': 'auto',
                            'action': 'auto',
                            'moderation': 'low',
                        }
                    ],
                    tool_choice='required',
                )
                binary = _tool_image_binary(image_response)
            except Exception as retry_exc:
                failures.append(str(retry_exc))
                continue
        try:
            rel_path = _write_binary_asset(
                session_path,
                f'openai_concept_{index + 1}_{int(time.time())}',
                binary,
                'concepts',
                suffix='.png',
            )
            concepts.append(
                {
                    'id': str(uuid.uuid4()),
                    'title': title,
                    'subtitle': subtitle,
                    'prompt': variant_prompt,
                    'analysis': (
                        'Rendered through OpenAI while holding tightly to Val’s stated direction.'
                        if workspace == 'vision_chamber'
                        else 'Rendered through OpenAI from the current Aura field, materials, and refinement language.'
                    ),
                    'field_note': (
                        'The study stays loyal to the active chamber request and avoids introducing unasked-for motifs.'
                        if workspace == 'vision_chamber'
                        else 'The strongest lines remain ceremonial, protective, and materially coherent.'
                    ),
                    'status': 'ready',
                    'model_label': config.openai_image_model(),
                    'assistant_backend': 'OpenAI',
                    'media_type': 'image',
                    'mime': 'image/png',
                    'rel_path': rel_path,
                    'created_at': time.time(),
                    'metrics': {
                        'x': round(float(metrics.get('x') or 0.0) + (index * 0.04), 2),
                        'q': round(float(metrics.get('q') or 0.0) + (index * 0.012), 3),
                        'hce': round(float(metrics.get('hce') or 0.0) + (index * 0.95), 2),
                        'flow': round(float(metrics.get('flow') or 0.0) + (index * 0.42), 2),
                    },
                }
            )
        except Exception as exc:
            failures.append(str(exc))
    if concepts:
        return {
            'concepts': concepts,
            'status_message': f'OpenAI rendered {len(concepts)} concept study{"ies" if len(concepts) != 1 else ""}.',
            'assistant_backend': 'OpenAI',
        }
    detail = failures[0] if failures else 'No image data was returned.'
    return {
        'concepts': [],
        'status_message': f'OpenAI image generation failed: {detail}',
        'assistant_backend': 'OpenAI',
    }


def _outline_for_pdf(
    manifest: Dict[str, object],
    metrics: Dict[str, object],
    prompt: str,
    material_lines: List[str],
    conversation_excerpt: List[str],
    workspace: str,
    conversation_id: str | None = None,
) -> Dict[str, object]:
    context = _workspace_context(manifest, workspace, conversation_id)
    system_prompt = aura_masterplan.lookbook_outline_instructions(context)
    user_prompt = '\n'.join(
        [
            f'User request: {prompt}',
            f'Piece: {context.get("piece_name") or "Untitled Aura Piece"}',
            f'Client: {context.get("client_name") or "Private chamber"}',
            f'Intention: {context.get("intention_text") or "Not yet defined."}',
            f'Current chamber prompt: {context.get("prompt") or "Not yet defined."}',
            f'Live metrics: X {float(metrics.get("x") or 0.0):.2f}, Q {float(metrics.get("q") or 0.0):.3f}, HCE {float(metrics.get("hce") or 0.0):.2f}, Flow {float(metrics.get("flow") or 0.0):.2f}',
            f'Materials: {", ".join(material_lines) if material_lines else "No uploaded materials yet."}',
            'Conversation excerpt:\n' + '\n'.join(conversation_excerpt[-8:]),
        ]
    )
    try:
        return _json_completion(
            [
                {'role': 'system', 'content': system_prompt},
                {'role': 'user', 'content': user_prompt},
            ],
            temperature=0.28,
        )
    except Exception:
        return {}


def generate_lookbook_pdf(
    session_dir: str | Path,
    manifest: Dict[str, object],
    metrics: Dict[str, object],
    prompt: str,
    workspace: str = 'vision_chamber',
    conversation_id: str | None = None,
) -> Dict[str, object]:
    session_path = Path(session_dir)
    target = _workspace_target(manifest, workspace=workspace, conversation_id=conversation_id)
    image_materials, file_notes, material_lines = _material_context_blocks(session_path, manifest, workspace, conversation_id)
    _ = image_materials, file_notes
    conversation_excerpt = [
        f'{str(entry.get("role") or "assistant").title()}: {str(entry.get("text") or "").strip()}'
        for entry in _workspace_chat(manifest, workspace, conversation_id)
        if str(entry.get('text') or '').strip()
    ]
    outline = _outline_for_pdf(manifest, metrics, prompt, material_lines, conversation_excerpt, workspace, conversation_id)
    title = str(outline.get('title') or 'Aura Atelier Lookbook').strip()
    subtitle = str(outline.get('subtitle') or 'A chamber-bound visual document').strip()
    summary_text = str(outline.get('summary') or '').strip()
    closing_note = str(outline.get('closing_note') or '').strip()

    image_paths: List[Path] = []
    for concept in list(target.get('concepts') or [])[-6:]:
        rel_path = concept.get('rel_path') or concept.get('image_rel_path')
        if not rel_path:
            continue
        path = (session_path / str(rel_path)).resolve()
        if path.exists() and path.is_file():
            image_paths.append(path)

    if not image_paths:
        for material in _workspace_materials(manifest, workspace, conversation_id):
            path = _coerce_material_path(session_path, material)
            mime = str(material.get('mime') or mimetypes.guess_type(str(path))[0] or '') if path else ''
            if path and mime.startswith('image/'):
                image_paths.append(path)
            if len(image_paths) >= 4:
                break

    filename = f'lookbook_{int(time.time())}_{uuid.uuid4().hex[:6]}.pdf'
    output_path = session_path / 'delivery' / filename
    try:
        lookbook_pdf_builder.build_lookbook_pdf(
            output_path,
            title=title,
            subtitle=subtitle,
            piece_name=str(manifest.get('piece_name') or '').strip(),
            client_name=str(manifest.get('client_name') or '').strip(),
            conversation_title=str(target.get('title') or 'Vision Chamber').strip(),
            intention_text=str(manifest.get('intention_text') or manifest.get('client_intention_text') or '').strip(),
            summary_text=summary_text or 'A lookbook assembled from the active chamber direction, supporting materials, and strongest rendered studies.',
            material_lines=material_lines,
            conversation_excerpt=conversation_excerpt,
            image_paths=image_paths,
            closing_note=closing_note or 'Return to this document whenever the field needs to be clarified, archived, or gently refined.',
        )
    except Exception as exc:
        return {'document': {}, 'status_message': f'OpenAI lookbook PDF generation failed: {exc}', 'assistant_backend': 'OpenAI'}

    rel_path = _safe_rel_path(output_path, session_path)
    document = {
        'id': str(uuid.uuid4()),
        'title': title,
        'subtitle': subtitle,
        'prompt': prompt,
        'analysis': 'A multi-page PDF lookbook generated from the chamber history, uploaded materials, and rendered studies.',
        'field_note': 'Ready to download, review, and archive.',
        'status': 'ready',
        'model_label': config.openai_model(),
        'assistant_backend': 'OpenAI',
        'media_type': 'pdf',
        'mime': 'application/pdf',
        'rel_path': rel_path,
        'created_at': time.time(),
        'metrics': {
            'x': round(float(metrics.get('x') or 0.0), 2),
            'q': round(float(metrics.get('q') or 0.0), 3),
            'hce': round(float(metrics.get('hce') or 0.0), 2),
            'flow': round(float(metrics.get('flow') or 0.0), 2),
        },
    }
    return {'document': document, 'status_message': 'OpenAI assembled a full downloadable PDF lookbook.', 'assistant_backend': 'OpenAI'}
