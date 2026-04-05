from __future__ import annotations

import json
import time
from typing import Dict, List, Optional, Tuple

from resonance_director import config as resonance_config
from resonance_director.engine.muse_stream_manager import MuseStreamManager
from resonance_director.engine.state_engine import StateEngine

from aura_studio.utils import aura_ai_client, aura_session, ritual_templates


class AuraEngine:
    def __init__(self, live_engine: StateEngine, muse_stream_manager: MuseStreamManager | None = None) -> None:
        self.live_engine = live_engine
        self.muse_stream_manager = muse_stream_manager

    def _engine_running(self) -> bool:
        try:
            return bool(self.live_engine.get_status().get('running'))
        except Exception:
            return False

    def _load_resonance_profile(self) -> Dict[str, object]:
        try:
            profile_path = resonance_config.RESONANCE_PROFILE_DIR / f"{resonance_config.DEFAULT_PROFILE}.json"
            return json.loads(profile_path.read_text(encoding='utf-8'))
        except Exception:
            return {}

    def _muse_status(self) -> Dict[str, object]:
        if not self.muse_stream_manager:
            return {'running': False, 'pid': None, 'last_error': 'Muse manager unavailable', 'log_tail': []}
        try:
            return self.muse_stream_manager.status()
        except Exception as exc:
            return {'running': False, 'pid': None, 'last_error': str(exc), 'log_tail': []}

    def ensure_live_engine(self) -> None:
        if not self._engine_running():
            self.live_engine.start(start_session=False)

    def get_status(self) -> Dict[str, object]:
        try:
            return self.live_engine.get_status()
        except Exception:
            return {'running': False, 'stream_alive': False}

    def current_metrics(self) -> Dict[str, object]:
        if not self._engine_running():
            return {
                'x': 0.0,
                'q': 0.0,
                'hce': 0.0,
                'flow': 0.0,
                'valid': False,
                'quality_conf': 0.0,
                'reason_codes': '',
            }
        snapshot = self.live_engine.get_latest() or {}
        reliability = snapshot.get('reliability') or {}
        q_value = snapshot.get('Q_vibe_focus') or snapshot.get('Q_abs') or snapshot.get('Q_vibe') or 0.0
        return {
            'x': round(float(snapshot.get('X') or 0.0), 2),
            'q': round(float(q_value or 0.0), 3),
            'hce': round(float(snapshot.get('HCE') or 0.0), 2),
            'flow': round(float(snapshot.get('Flow') or 0.0), 2),
            'valid': bool(reliability.get('valid', False)),
            'quality_conf': round(float(reliability.get('quality_conf') or 0.0), 3),
            'reason_codes': str(reliability.get('reason_codes') or ''),
        }

    def current_history(self) -> Dict[str, List[object]]:
        if not self._engine_running():
            return {'t': [], 'Flow': [], 'HCE': [], 'Q_vibe_focus': []}
        return self.live_engine.get_history()

    def live_runtime_status(self) -> Dict[str, object]:
        profile = self._load_resonance_profile()
        return {
            'engine': self.get_status(),
            'muse': self._muse_status(),
            'profile_name': profile.get('profile_name') or resonance_config.DEFAULT_PROFILE,
            'muse_address': str(profile.get('muse_address') or '').strip(),
            'preferred_stream_name': str(profile.get('preferred_lsl_stream_name') or '').strip(),
        }

    def _workspace_phase(self, workspace: str = 'creative_veil') -> str:
        return 'vision_chamber' if workspace == 'vision_chamber' else 'creative_veil'

    def _workspace_seed(self, workspace: str = 'creative_veil') -> str:
        return 'Vision Chamber' if workspace == 'vision_chamber' else 'Creative Veil'

    def _active_conversation_id(self, manifest: Dict[str, object], conversation_id: str | None = None) -> str | None:
        if conversation_id:
            return conversation_id
        if self._workspace_phase('vision_chamber') != 'vision_chamber':
            return conversation_id
        active = aura_session.active_vision_conversation(manifest, conversation_id=None)
        return str(active.get('id') or '') or None

    def _apply_generated_concepts(
        self,
        manifest: Dict[str, object],
        result: Dict[str, object],
        workspace: str,
        refinement_text: str,
        conversation_id: str | None = None,
    ) -> List[str]:
        concepts = list(result.get('concepts') or [])
        replace = workspace != 'vision_chamber'
        aura_session.append_workspace_concepts(
            manifest,
            concepts,
            workspace=workspace,
            conversation_id=conversation_id,
            replace=replace,
        )
        if workspace == 'vision_chamber':
            aura_session.set_workspace_prompt(manifest, refinement_text or '', workspace=workspace, conversation_id=conversation_id)
            target = aura_session.ensure_workspace_state(manifest, workspace, conversation_id=conversation_id)
            target['last_visual_prompt'] = refinement_text or ''
        return [str(concept.get('id') or '') for concept in concepts if concept.get('id')]

    def _apply_generated_document(
        self,
        manifest: Dict[str, object],
        result: Dict[str, object],
        workspace: str = 'vision_chamber',
        prompt: str = '',
        conversation_id: str | None = None,
    ) -> List[str]:
        document = dict(result.get('document') or {})
        if not document:
            return []
        aura_session.append_workspace_documents(manifest, [document], workspace=workspace, conversation_id=conversation_id)
        target = aura_session.ensure_workspace_state(manifest, workspace, conversation_id=conversation_id)
        target['last_pdf_prompt'] = prompt or ''
        return [str(document.get('id') or '')] if document.get('id') else []

    def reconnect_live_services(self) -> Tuple[Dict[str, object], str]:
        profile = self._load_resonance_profile()
        address = str(profile.get('muse_address') or '').strip()
        if not address:
            return self.live_runtime_status(), 'No Muse address is configured in the Resonance profile.'
        try:
            if self.muse_stream_manager:
                self.muse_stream_manager.stop()
        except Exception:
            pass
        try:
            if self._engine_running():
                self.live_engine.stop()
        except Exception:
            pass
        time.sleep(0.25)
        self.live_engine.start(start_session=False)
        try:
            self.live_engine.set_emit_ndjson(False)
        except Exception:
            pass
        if self.muse_stream_manager:
            self.muse_stream_manager.start(address)
        masked = f'...{address[-6:]}' if len(address) > 6 else address
        return self.live_runtime_status(), f'Attempting Muse reconnect using {masked}.'

    def stop_live_services(self) -> Tuple[Dict[str, object], str]:
        try:
            if self.muse_stream_manager:
                self.muse_stream_manager.stop()
        except Exception:
            pass
        try:
            if self._engine_running():
                self.live_engine.stop()
        except Exception:
            pass
        return self.live_runtime_status(), 'Muse stream and live field stopped.'

    def ensure_design_session(self, session_store: Optional[Dict[str, object]], phase: str = 'portal', seed: str = '') -> Dict[str, object]:
        if session_store and session_store.get('session_dir'):
            manifest = aura_session.load_manifest(session_store.get('session_dir'))
            if manifest:
                if phase and manifest.get('phase') != phase:
                    manifest['phase'] = phase
                    aura_session.save_manifest(manifest)
                return aura_session.session_store_payload(manifest)
        manifest = aura_session.create_session(piece_name=seed or 'Untitled Aura Piece', phase=phase)
        return aura_session.session_store_payload(manifest)

    def load_manifest(self, session_store: Optional[Dict[str, object]]) -> Dict[str, object]:
        if not session_store:
            return {}
        return aura_session.load_manifest(session_store.get('session_dir'))

    def load_saved_lookbook(self) -> List[Dict[str, object]]:
        return aura_session.load_lookbook_library()

    def capture_live_state(self, session_store: Optional[Dict[str, object]]) -> Optional[Dict[str, object]]:
        if not session_store or not session_store.get('session_dir') or not self._engine_running():
            return None
        snapshot = self.live_engine.get_latest() or {}
        if not snapshot:
            return None
        return aura_session.append_state_packet(
            session_store['session_dir'],
            snapshot,
            session_id=str(session_store.get('session_id') or ''),
            phase=str(session_store.get('phase') or ''),
        )

    def save_intention(
        self,
        session_store: Optional[Dict[str, object]],
        piece_name: str,
        client_name: str,
        intention_text: str,
        client_words: str,
        voice_note: str,
    ) -> Tuple[Dict[str, object], Dict[str, object]]:
        store = self.ensure_design_session(session_store, phase='intention', seed=piece_name or client_name or 'Aura Session')
        manifest = aura_session.load_manifest(store.get('session_dir'))
        metrics = self.current_metrics()
        aura_map = ritual_templates.build_aura_map(client_words or intention_text, metrics, client_name)
        client_proxy = ritual_templates.build_client_proxy(metrics, aura_map)
        manifest.update(
            {
                'phase': 'intention',
                'piece_name': piece_name or manifest.get('piece_name') or 'Untitled Aura Piece',
                'client_name': client_name,
                'intention_text': intention_text,
                'client_intention_text': client_words,
                'client_voice_note': voice_note,
                'client_mode': 'studio',
                'aura_map': aura_map,
                'consultation': {
                    'enabled': bool(client_name or client_words),
                    'client_proxy': client_proxy,
                    'match_score': client_proxy.get('match_score'),
                },
            }
        )
        aura_session.record_event(manifest, 'intention_saved', 'Intention invocation captured.', phase='intention')
        aura_session.save_manifest(manifest)
        return aura_session.session_store_payload(manifest), manifest

    def save_client_intention(self, token: str, client_name: str, client_words: str, voice_note: str) -> Dict[str, object]:
        manifest = aura_session.find_manifest_by_token(token, 'client_invite_token')
        if not manifest:
            return {}
        metrics = self.current_metrics()
        aura_map = ritual_templates.build_aura_map(client_words, metrics, client_name or str(manifest.get('client_name') or ''))
        client_proxy = ritual_templates.build_client_proxy(metrics, aura_map)
        manifest['client_name'] = client_name or manifest.get('client_name') or ''
        manifest['client_intention_text'] = client_words
        manifest['client_voice_note'] = voice_note
        manifest['aura_map'] = aura_map
        manifest['client_mode'] = 'invited-client'
        manifest['consultation'] = {
            'enabled': True,
            'client_proxy': client_proxy,
            'match_score': client_proxy.get('match_score'),
        }
        aura_session.record_event(manifest, 'client_intention_saved', 'Client intention added through private invitation.', phase='intention')
        aura_session.save_manifest(manifest)
        return manifest

    def create_vision_conversation(self, session_store: Optional[Dict[str, object]], title: str | None = None) -> Tuple[Dict[str, object], Dict[str, object], Dict[str, object]]:
        store = self.ensure_design_session(session_store, phase='vision_chamber', seed='Vision Chamber')
        manifest = aura_session.load_manifest(store.get('session_dir'))
        conversation = aura_session.create_vision_conversation(manifest, title=title)
        aura_session.record_event(
            manifest,
            'vision_conversation_created',
            f"{conversation.get('title') or 'Conversation'} opened inside the Vision Chamber.",
            phase='vision_chamber',
            payload={'conversation_id': conversation.get('id')},
        )
        aura_session.save_manifest(manifest)
        return aura_session.session_store_payload(manifest), manifest, conversation

    def switch_vision_conversation(self, session_store: Optional[Dict[str, object]], conversation_id: str) -> Tuple[Dict[str, object], Dict[str, object], Dict[str, object]]:
        store = self.ensure_design_session(session_store, phase='vision_chamber', seed='Vision Chamber')
        manifest = aura_session.load_manifest(store.get('session_dir'))
        conversation = aura_session.set_active_vision_conversation(manifest, conversation_id)
        aura_session.record_event(
            manifest,
            'vision_conversation_selected',
            f"{conversation.get('title') or 'Conversation'} is now active in the chamber.",
            phase='vision_chamber',
            payload={'conversation_id': conversation.get('id')},
        )
        aura_session.save_manifest(manifest)
        return aura_session.session_store_payload(manifest), manifest, conversation

    def save_materials(
        self,
        session_store: Optional[Dict[str, object]],
        filenames: List[str],
        contents: List[str],
        workspace: str = 'creative_veil',
        conversation_id: str | None = None,
    ) -> Tuple[Dict[str, object], Dict[str, object]]:
        phase = self._workspace_phase(workspace)
        store = self.ensure_design_session(session_store, phase=phase, seed=self._workspace_seed(workspace))
        manifest = aura_session.load_manifest(store.get('session_dir'))
        active_conversation_id = self._active_conversation_id(manifest, conversation_id) if workspace == 'vision_chamber' else None
        stored = []
        kind = 'materials'
        if workspace == 'vision_chamber' and active_conversation_id:
            kind = f'materials/vision_chamber/{active_conversation_id}'
        for name, content in zip(filenames, contents):
            asset = aura_session.save_upload(store['session_dir'], name, content, kind)
            stored.append(asset)
        manifest['phase'] = phase
        target = aura_session.ensure_workspace_state(manifest, workspace, conversation_id=active_conversation_id)
        target.setdefault('materials', []).extend(stored)
        label = 'vision chamber' if workspace == 'vision_chamber' else 'veil'
        aura_session.record_event(
            manifest,
            'materials_uploaded',
            f'{len(stored)} materials entered the {label}.',
            phase=phase,
            payload={'workspace': workspace, 'conversation_id': active_conversation_id or ''},
        )
        aura_session.save_manifest(manifest)
        return aura_session.session_store_payload(manifest), manifest

    def generate_concepts(
        self,
        session_store: Optional[Dict[str, object]],
        refinement_text: str,
        workspace: str = 'creative_veil',
        conversation_id: str | None = None,
    ) -> Tuple[Dict[str, object], Dict[str, object], str]:
        phase = self._workspace_phase(workspace)
        store = self.ensure_design_session(session_store, phase=phase, seed=self._workspace_seed(workspace))
        manifest = aura_session.load_manifest(store.get('session_dir'))
        active_conversation_id = self._active_conversation_id(manifest, conversation_id) if workspace == 'vision_chamber' else None
        metrics = self.current_metrics()
        result = aura_ai_client.generate_concepts(
            store['session_dir'],
            manifest,
            metrics,
            refinement_text,
            workspace=workspace,
            conversation_id=active_conversation_id,
        )
        manifest['phase'] = phase
        fresh_ids = self._apply_generated_concepts(
            manifest,
            result,
            workspace,
            refinement_text,
            conversation_id=active_conversation_id,
        )
        aura_session.record_event(
            manifest,
            'concepts_generated',
            result['status_message'],
            phase=phase,
            payload={'workspace': workspace, 'conversation_id': active_conversation_id or '', 'concept_ids': fresh_ids},
        )
        aura_session.save_manifest(manifest)
        return aura_session.session_store_payload(manifest), manifest, result['status_message']

    def chat_with_assistant(
        self,
        session_store: Optional[Dict[str, object]],
        prompt: str,
        workspace: str = 'creative_veil',
        origin: str = 'text',
        conversation_id: str | None = None,
    ) -> Tuple[Dict[str, object], Dict[str, object], Dict[str, object]]:
        phase = self._workspace_phase(workspace)
        store = self.ensure_design_session(session_store, phase=phase, seed=self._workspace_seed(workspace))
        manifest = aura_session.load_manifest(store.get('session_dir'))
        active_conversation_id = self._active_conversation_id(manifest, conversation_id) if workspace == 'vision_chamber' else None
        metrics = self.current_metrics()
        prompt = (prompt or '').strip()
        chat_history = aura_session.workspace_chat_history(manifest, workspace, conversation_id=active_conversation_id)
        result = aura_ai_client.chat_with_assistant(
            store['session_dir'],
            manifest,
            metrics,
            prompt,
            chat_history=chat_history,
            workspace=workspace,
            conversation_id=active_conversation_id,
        )

        if prompt:
            aura_session.append_workspace_chat(
                manifest,
                'user',
                prompt,
                workspace=workspace,
                conversation_id=active_conversation_id,
                meta={'origin': origin},
            )
            if workspace == 'vision_chamber':
                aura_session.set_workspace_prompt(manifest, prompt, workspace=workspace, conversation_id=active_conversation_id)

        fresh_concept_ids: List[str] = []
        fresh_document_ids: List[str] = []
        fresh_item_ids: List[str] = []
        status_parts = [str(result.get('status') or 'OpenAI responded.').strip()]

        if result.get('should_generate_image'):
            generation = aura_ai_client.generate_concepts(
                store['session_dir'],
                manifest,
                metrics,
                str(result.get('image_prompt') or prompt).strip(),
                workspace=workspace,
                conversation_id=active_conversation_id,
            )
            fresh_concept_ids = self._apply_generated_concepts(
                manifest,
                generation,
                workspace,
                str(result.get('image_prompt') or prompt).strip(),
                conversation_id=active_conversation_id,
            )
            fresh_item_ids.extend(fresh_concept_ids)
            status_parts.append(str(generation.get('status_message') or '').strip())
            aura_session.record_event(
                manifest,
                'assistant_visual_requested',
                generation.get('status_message') or 'A new visual study was requested.',
                phase=phase,
                payload={
                    'workspace': workspace,
                    'conversation_id': active_conversation_id or '',
                    'image_prompt': str(result.get('image_prompt') or prompt)[:280],
                },
            )

        if result.get('should_generate_pdf'):
            pdf_result = aura_ai_client.generate_lookbook_pdf(
                store['session_dir'],
                manifest,
                metrics,
                str(result.get('pdf_brief') or prompt).strip(),
                workspace=workspace,
                conversation_id=active_conversation_id,
            )
            fresh_document_ids = self._apply_generated_document(
                manifest,
                pdf_result,
                workspace=workspace,
                prompt=str(result.get('pdf_brief') or prompt).strip(),
                conversation_id=active_conversation_id,
            )
            fresh_item_ids.extend(fresh_document_ids)
            status_parts.append(str(pdf_result.get('status_message') or '').strip())
            aura_session.record_event(
                manifest,
                'assistant_pdf_requested',
                pdf_result.get('status_message') or 'A full PDF lookbook was requested.',
                phase=phase,
                payload={
                    'workspace': workspace,
                    'conversation_id': active_conversation_id or '',
                    'pdf_title': str(result.get('pdf_title') or '')[:180],
                },
            )

        assistant_text = str(result.get('assistant_text') or '').strip()
        if assistant_text:
            aura_session.append_workspace_chat(
                manifest,
                'assistant',
                assistant_text,
                workspace=workspace,
                conversation_id=active_conversation_id,
                meta={
                    'assistant_backend': result.get('assistant_backend') or 'OpenAI',
                    'generated_item_ids': fresh_item_ids,
                    'generated_media_types': (
                        ['image'] if fresh_concept_ids else []
                    )
                    + (['pdf'] if fresh_document_ids else []),
                    'origin': origin,
                },
            )

        aura_session.record_event(
            manifest,
            'assistant_guidance_requested',
            result.get('status') or 'OpenAI guidance requested.',
            phase=phase,
            payload={
                'prompt': prompt[:280],
                'workspace': workspace,
                'conversation_id': active_conversation_id or '',
                'origin': origin,
                'generated_images': bool(fresh_concept_ids),
                'generated_pdfs': bool(fresh_document_ids),
            },
        )
        manifest['phase'] = phase
        result['fresh_concept_ids'] = fresh_concept_ids
        result['fresh_document_ids'] = fresh_document_ids
        result['fresh_item_ids'] = fresh_item_ids
        result['status'] = ' '.join(part for part in status_parts if part)
        aura_session.save_manifest(manifest)
        return aura_session.session_store_payload(manifest), manifest, result

    def select_concept(
        self,
        session_store: Optional[Dict[str, object]],
        concept_id: str,
        workspace: str = 'creative_veil',
        conversation_id: str | None = None,
    ) -> Tuple[Dict[str, object], Dict[str, object]]:
        phase = self._workspace_phase(workspace)
        store = self.ensure_design_session(session_store, phase=phase, seed=self._workspace_seed(workspace))
        manifest = aura_session.load_manifest(store.get('session_dir'))
        active_conversation_id = self._active_conversation_id(manifest, conversation_id) if workspace == 'vision_chamber' else None
        aura_session.set_workspace_selected_concept(manifest, concept_id, workspace=workspace, conversation_id=active_conversation_id)
        aura_session.record_event(
            manifest,
            'concept_selected',
            'A concept was marked as the strongest field.',
            phase=phase,
            payload={'concept_id': concept_id, 'workspace': workspace, 'conversation_id': active_conversation_id or ''},
        )
        aura_session.save_manifest(manifest)
        return aura_session.session_store_payload(manifest), manifest

    def delete_material(
        self,
        session_store: Optional[Dict[str, object]],
        material_id: str,
        workspace: str = 'creative_veil',
        conversation_id: str | None = None,
    ) -> Tuple[Dict[str, object], Dict[str, object], Dict[str, object], str]:
        phase = self._workspace_phase(workspace)
        store = self.ensure_design_session(session_store, phase=phase, seed=self._workspace_seed(workspace))
        manifest = aura_session.load_manifest(store.get('session_dir'))
        active_conversation_id = self._active_conversation_id(manifest, conversation_id) if workspace == 'vision_chamber' else None
        removed = aura_session.remove_workspace_material(manifest, material_id, workspace=workspace, conversation_id=active_conversation_id)
        if not removed:
            return aura_session.session_store_payload(manifest), manifest, {}, 'Material not found.'
        aura_session.record_event(
            manifest,
            'material_deleted',
            f"{removed.get('name') or 'Material'} left the {aura_session.workspace_label(workspace).lower()}.",
            phase=phase,
            payload={'material_id': material_id, 'workspace': workspace, 'conversation_id': active_conversation_id or ''},
        )
        aura_session.save_manifest(manifest)
        return aura_session.session_store_payload(manifest), manifest, removed, f"{removed.get('name') or 'Material'} removed."

    def restore_material(
        self,
        session_store: Optional[Dict[str, object]],
        material: Dict[str, object],
        workspace: str = 'creative_veil',
        conversation_id: str | None = None,
    ) -> Tuple[Dict[str, object], Dict[str, object], str]:
        phase = self._workspace_phase(workspace)
        store = self.ensure_design_session(session_store, phase=phase, seed=self._workspace_seed(workspace))
        manifest = aura_session.load_manifest(store.get('session_dir'))
        active_conversation_id = self._active_conversation_id(manifest, conversation_id) if workspace == 'vision_chamber' else None
        restored = aura_session.restore_workspace_material(
            manifest,
            material,
            workspace=workspace,
            conversation_id=active_conversation_id,
        )
        if not restored:
            return aura_session.session_store_payload(manifest), manifest, 'Nothing to restore.'
        aura_session.record_event(
            manifest,
            'material_restored',
            f"{restored.get('name') or 'Material'} returned to the {aura_session.workspace_label(workspace).lower()}.",
            phase=phase,
            payload={'material_id': restored.get('id'), 'workspace': workspace, 'conversation_id': active_conversation_id or ''},
        )
        aura_session.save_manifest(manifest)
        return aura_session.session_store_payload(manifest), manifest, f"{restored.get('name') or 'Material'} restored."

    def save_lookbook_item(
        self,
        session_store: Optional[Dict[str, object]],
        item_id: str,
        note: str = '',
        workspace: str = 'vision_chamber',
        conversation_id: str | None = None,
    ) -> Tuple[Dict[str, object], Dict[str, object], str]:
        phase = self._workspace_phase(workspace)
        store = self.ensure_design_session(session_store, phase=phase, seed=self._workspace_seed(workspace))
        manifest = aura_session.load_manifest(store.get('session_dir'))
        active_conversation_id = self._active_conversation_id(manifest, conversation_id) if workspace == 'vision_chamber' else None
        item = aura_session.find_workspace_item(manifest, item_id, workspace=workspace, conversation_id=active_conversation_id)
        if not item:
            return aura_session.session_store_payload(manifest), manifest, 'Choose a generated image or PDF before saving it to Lookbook Ideas.'
        idea = aura_session.save_lookbook_item(
            manifest,
            item,
            workspace=workspace,
            conversation_id=active_conversation_id,
            note=note,
        )
        aura_session.record_event(
            manifest,
            'lookbook_item_saved',
            f"{idea.get('title') or 'Item'} saved to Lookbook Ideas.",
            phase=phase,
            payload={'item_id': item_id, 'workspace': workspace, 'conversation_id': active_conversation_id or ''},
        )
        aura_session.save_manifest(manifest)
        return aura_session.session_store_payload(manifest), manifest, f"{idea.get('title') or 'Item'} saved to Lookbook Ideas."

    def save_production_state(
        self,
        session_store: Optional[Dict[str, object]],
        checklist: Optional[List[str]],
        note: str,
        felt_resonance: bool = False,
    ) -> Tuple[Dict[str, object], Dict[str, object]]:
        store = self.ensure_design_session(session_store, phase='production', seed='Production Ritual')
        manifest = aura_session.load_manifest(store.get('session_dir'))
        production = manifest.setdefault('production', {'checklist': [], 'notes': '', 'quick_logs': [], 'photos': []})
        production['checklist'] = checklist or []
        production['notes'] = note or ''
        if felt_resonance:
            production.setdefault('quick_logs', []).append({'ts': aura_session._now(), 'note': 'I feel resonance.'})
        manifest['phase'] = 'production'
        aura_session.record_event(manifest, 'production_updated', 'Production ritual updated.', phase='production')
        aura_session.save_manifest(manifest)
        return aura_session.session_store_payload(manifest), manifest

    def save_progress_photos(
        self,
        session_store: Optional[Dict[str, object]],
        filenames: List[str],
        contents: List[str],
    ) -> Tuple[Dict[str, object], Dict[str, object]]:
        store = self.ensure_design_session(session_store, phase='production', seed='Production Ritual')
        manifest = aura_session.load_manifest(store.get('session_dir'))
        photos = []
        for name, content in zip(filenames, contents):
            photos.append(aura_session.save_upload(store['session_dir'], name, content, 'progress'))
        production = manifest.setdefault('production', {'checklist': [], 'notes': '', 'quick_logs': [], 'photos': []})
        production.setdefault('photos', []).extend(photos)
        aura_session.record_event(manifest, 'production_photos_added', f'{len(photos)} production images captured.', phase='production')
        aura_session.save_manifest(manifest)
        return aura_session.session_store_payload(manifest), manifest

    def build_calibration(self, session_store: Optional[Dict[str, object]]) -> Dict[str, object]:
        manifest = self.load_manifest(session_store)
        if not manifest:
            return {}
        return {
            'score': ritual_templates.coherence_score(manifest.get('metric_summary')),
            'summary': ritual_templates.build_calibration_summary(manifest),
            'timeline': aura_session.timeline_preview(manifest, limit=10),
            'metric_summary': manifest.get('metric_summary') or {},
            'selected_concept': aura_session.selected_concept(manifest),
            'aura_map': manifest.get('aura_map') or {},
        }

    def build_delivery(self, session_store: Optional[Dict[str, object]]) -> Tuple[Dict[str, object], Dict[str, object]]:
        store = self.ensure_design_session(session_store, phase='delivery', seed='Delivery Ceremony')
        manifest = aura_session.load_manifest(store.get('session_dir'))
        existing = manifest.get('delivery') or {}
        delivery = {
            'note': ritual_templates.build_delivery_note(manifest),
            'revelation_summary': ritual_templates.build_revelation_summary(manifest),
            'integration_prompts': ritual_templates.integration_prompt_lines(),
            'packaging_steps': ritual_templates.delivery_packaging_steps(),
            'completed_steps': existing.get('completed_steps') or [],
            'sealed': bool(existing.get('sealed')),
        }
        manifest['phase'] = 'delivery'
        manifest['delivery'] = delivery
        aura_session.record_event(manifest, 'delivery_prepared', 'Delivery ceremony prepared.', phase='delivery')
        aura_session.save_manifest(manifest)
        return aura_session.session_store_payload(manifest), manifest

    def save_delivery_state(
        self,
        session_store: Optional[Dict[str, object]],
        completed_steps: Optional[List[str]],
        seal_now: bool = False,
    ) -> Tuple[Dict[str, object], Dict[str, object]]:
        store = self.ensure_design_session(session_store, phase='delivery', seed='Delivery Ceremony')
        manifest = aura_session.load_manifest(store.get('session_dir'))
        manifest_delivery = manifest.setdefault('delivery', {})
        manifest_delivery['packaging_steps'] = manifest_delivery.get('packaging_steps') or ritual_templates.delivery_packaging_steps()
        manifest_delivery['completed_steps'] = completed_steps or []
        if seal_now:
            manifest_delivery['sealed'] = True
            aura_session.record_event(manifest, 'delivery_sealed', 'Delivery ceremony sealed with wax-pop confirmation.', phase='delivery')
        else:
            aura_session.record_event(manifest, 'delivery_updated', 'Delivery checklist updated.', phase='delivery')
        aura_session.save_manifest(manifest)
        return aura_session.session_store_payload(manifest), manifest

    def list_archive(self, filters: Optional[Dict[str, object]] = None) -> List[Dict[str, object]]:
        return aura_session.list_sessions(filters)
