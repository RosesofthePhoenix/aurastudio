# Aura Studio Master

This document is the full-context reference for Aura Studio as it currently exists on this machine. It is designed to be uploaded into another AI chat so the model can quickly understand the product, user experience, architecture, persistence model, AI behavior, and current implementation constraints.

## 1. What Aura Studio Is

Aura Studio is a neuro-adaptive creative application for Aura Atelier. It is not a generic design tool and not a conventional productivity app. It is a ritualized couture system where:

- live consciousness metrics help reveal timing, coherence, and creative alignment
- intention and emotional tone are translated into materials, concepts, and ceremonial outputs
- AI acts as a loyal creative companion, not a novelty generator
- the interface protects slowness, atmosphere, and coherence rather than pushing speed

The visual language is dark, sculptural, slow, and ceremonial. The tone is mystical but grounded.

## 2. Product Philosophy

Aura Studio is built around a simple core principle:

- Aura Atelier creates from state, not trend

The app supports that by:

- making inner-state signals visible through live metrics
- helping Val notice when she is in resonance or misalignment
- separating structured commission work from free-form exploration
- keeping the AI faithful to Aura Atelier's essence and original vision

## 3. Current Implementation Snapshot

As implemented now, Aura Studio includes:

- a Dash + Flask application shell
- `Portal`, `Live Field`, `Intention`, `Creative Veil`, `Vision Chamber`, `Production`, `Calibration`, `Delivery`, `Archive`, and `Settings`
- an OpenAI-only backend
- `gpt-5.4-mini` for text and multimodal assistant behavior
- `gpt-image-1.5` for native image generation through the Responses API tool flow
- explicit PDF lookbook generation
- multiple Vision Chamber conversations with isolated materials
- full-resolution image and PDF modal viewing
- persistent `Saved Concepts / Lookbook Ideas`
- tokenized client invitation and private revelation flows
- manual Muse reconnect and stop controls
- text-first interaction mode with voice deferred

## 4. Core Experience Split

Aura Studio has two distinct AI-assisted creative modes.

### 4.1 Creative Veil

`Creative Veil` is the structured commission workspace.

Purpose:

- progress an active client piece
- upload materials tied to that commission
- refine the direction through a controlled assistant flow
- generate and compare concept studies

Current interaction style:

- text-first `Creative Companion` orb
- explicit visual generation when requested
- inline generated media support
- concept highlighting, metric overlays, and selection

### 4.2 Vision Chamber

`Vision Chamber` is the free-form exploration sanctuary.

Purpose:

- cross-pollinate references
- clarify an existing direction
- hold multiple independent thought threads
- generate concept fragments and full PDF lookbooks only when explicitly requested

Current interaction style:

- three-pane layout
- text-first conversation
- multiple conversations with isolated exploration materials
- inline generated images and PDFs
- persistent saved gallery across sessions

## 5. Page And Route Map

Main routes:

- `/`
  - Portal
- `/live-field`
  - Live Consciousness Field
- `/intention`
  - Intention Invocation
- `/creative-veil`
  - structured design workflow
- `/vision-chamber`
  - conversational exploration sanctuary
- `/production`
  - Production Ritual
- `/calibration`
  - Resonance Calibration
- `/delivery`
  - Delivery Ceremony
- `/archive`
  - Revelations Archive
- `/settings`
  - OpenAI configuration and Muse controls
- `/revelation?token=...`
  - tokenized client-facing reveal

Media routes:

- `/aura/session-file/<session_id>/<relative_path>`
  - serves session-scoped uploads and generated assets
- `/aura/library-file/<relative_path>`
  - serves persistent Lookbook library assets

Bottom navigation currently exposes:

- Portal
- Live Field
- Creative Veil
- Vision Chamber
- Archive
- Settings

## 6. User Flows

### 6.1 Studio Commission Flow

Typical commission flow:

1. Enter through `Portal`.
2. Open `Intention`.
3. Capture piece name, client name, intention text, and client language.
4. Generate the Aura Map and tokenized client links.
5. Move into `Creative Veil`.
6. Upload materials and refine the direction with the companion.
7. Generate concept studies and select a strongest concept.
8. Continue through `Production`.
9. Review coherence in `Calibration`.
10. Finalize delivery state in `Delivery`.
11. Revisit the full record in `Archive`.

### 6.2 Exploration Flow

Typical Vision Chamber flow:

1. Open `Vision Chamber`.
2. Start or switch to a specific conversation.
3. Upload references, files, PDFs, and images into that conversation only.
4. Ask the companion to clarify or refine the direction.
5. Explicitly request a concept image when needed.
6. Explicitly request a full PDF lookbook when needed.
7. Save strong outputs into `Saved Concepts / Lookbook Ideas`.
8. Revisit those saved artifacts across future sessions.

### 6.3 Client-Facing Flow

Tokenized client flows remain part of the app:

- `Intention` can generate a private client invite link using `?token=...`
- the invited client can submit their intention into the same session path
- `Delivery` generates a private revelation link
- `revelation?token=...` renders the final ceremonial reveal

## 7. Current AI System

### 7.1 Backend Choice

Aura Studio now uses an OpenAI-only backend.

Primary models:

- text and multimodal conversation: `gpt-5.4-mini`
- image generation: `gpt-image-1.5`

Main implementation file:

- `aura_studio/utils/aura_ai_client.py`

### 7.2 Prompt Strategy

The current prompt strategy is important:

- `OPENAI_PROMPT_ID` is the canonical conversation prompt source
- the stored prompt is treated as the authoritative source for the loyalty guardrail and Aura source files
- local code no longer tries to resend the full masterplan on every text turn
- local prompt helpers still add:
  - session context
  - structured JSON output requirements
  - explicit-only image generation rules
  - explicit-only PDF generation rules

Supporting file:

- `aura_studio/utils/aura_masterplan.py`

Important nuance:

- text conversations treat the stored prompt as canonical
- image generation still uses local faithfulness and safety guidance because the render path is separate from the text JSON contract

### 7.3 Multimodal Inputs

Aura can send uploaded material context into the assistant flow, including:

- uploaded images
- supported file excerpts
- current prompt state
- session metadata
- live metric snapshot

This applies to both:

- `Creative Veil`
- `Vision Chamber`

### 7.4 Image Generation Rules

Image generation is explicit-only.

It is meant to happen only when the user clearly asks for things like:

- "visualize the field"
- "show me this as a concept"
- "generate image"
- "make lookbook version"

Implementation notes:

- image generation now uses the Responses API `image_generation` tool
- generated images are persisted into the same session/media model Aura already uses
- if a ceremonial prompt is blocked on the first image pass, Aura retries with safer wording while preserving intent as closely as possible

### 7.5 PDF Lookbook Rules

PDF generation is also explicit-only.

Typical triggering requests:

- "full PDF lookbook"
- "complete lookbook PDF"
- "build full PDF lookbook"

Implementation notes:

- the planning step still uses the prompt-ID-backed `gpt-5.4-mini` text path
- the final document is built through `aura_studio/utils/lookbook_pdf_builder.py`
- generated PDFs are stored as session assets and can also be saved to the persistent Lookbook library

### 7.6 Text-First Constraint

Voice is currently deferred.

Current state:

- `aura_studio/assets/aura_voice.js` is a stub
- it exposes `enabled: false` and `mode: "text-first"`
- there is no active realtime voice bootstrap route in the current build
- `Creative Veil` and `Vision Chamber` should both be understood as text-first experiences right now

## 8. Neuroadaptive Runtime And Muse

Aura Studio reuses the Resonance Director runtime rather than building a separate neuro stack.

Core reused systems:

- `StateEngine`
- `MuseStreamManager`
- resonance profile loading
- live metric history and snapshots

Metrics surfaced in Aura:

- `X`
  - focus / drive
- `Q`
  - emotional richness / vibe focus
- `HCE`
  - coherence / transcendence signal
- `Flow`
  - overall resonance flow

Important safety behavior:

- Aura does not auto-connect Muse on normal page load
- Muse reconnect and stop remain manual actions in `Settings`
- live packets can still be appended into session history when a session is active

## 9. Persistence Model

Aura Studio uses a filesystem-first persistence model.

### 9.1 Browser State

Important Dash stores include:

- `as-session-store`
- `as-live-metrics-store`
- `as-settings-store-v3`
- `as-toast-store`

These are part of the shell layout in:

- `aura_studio/ui/aura_layout.py`

### 9.2 On-Disk Session Structure

Each session lives under:

- `aura_sessions/sessions/<timestamp>_<slug>/`

Typical contents:

- `aura_manifest.json`
- `materials/`
- `concepts/`
- `delivery/`
- `progress/`
- `state_stream.ndjson`

### 9.3 Manifest Model

The manifest includes:

- session metadata
- phase
- piece and client information
- intention text
- Aura Map
- Creative Veil materials and concepts
- `vision_chamber`
- `lookbook_ideas`
- `delivery`
- `production`
- `metric_summary`
- client invite and revelation tokens
- event timeline records

### 9.4 Vision Chamber Schema

Vision Chamber is no longer a singleton object. It is conversation-aware.

Current default conversation shape:

- `id`
- `title`
- `prompt`
- `notes`
- `materials`
- `concepts`
- `documents`
- `selected_concept_id`
- `ai_chat`
- `last_visual_prompt`
- `last_pdf_prompt`
- `saved_item_ids`

The parent `vision_chamber` object holds:

- `active_conversation_id`
- `conversations`

This is implemented in:

- `aura_studio/utils/aura_session.py`

### 9.5 Persistent Lookbook Library

Saved concept and lookbook items are persisted outside any one conversation.

Important behavior:

- saved items survive across future sessions
- each saved item tracks source session, source conversation, source prompt context, and media type
- persistent assets are copied into the exports area
- the library is surfaced back into Vision Chamber and archive-aware views

## 10. Technical Architecture

Aura Studio is a Dash single-page app with Flask routes attached to the Dash server.

### 10.1 Entry Points

Primary launcher:

- `aura_app.py`

Dash/Flask app factory:

- `aura_studio/app.py`

Package export:

- `aura_studio/__init__.py`

### 10.2 Core Layers

- `aura_app.py`
  - local launcher
- `aura_studio/app.py`
  - app factory
  - Dash setup
  - media-serving routes
- `aura_studio/app_state.py`
  - service registry and shared engine objects
- `aura_studio/engine/aura_engine.py`
  - orchestration between UI, OpenAI, session storage, and Resonance Director
- `aura_studio/utils/aura_ai_client.py`
  - OpenAI text, multimodal, image, and PDF planning logic
- `aura_studio/utils/aura_session.py`
  - filesystem session persistence and schema normalization
- `aura_studio/utils/lookbook_pdf_builder.py`
  - PDF rendering
- `aura_studio/utils/aura_masterplan.py`
  - local prompt helpers and policy text
- `aura_studio/ui/aura_layout.py`
  - shell layout and stores
- `aura_studio/ui/pages/*.py`
  - route-level layouts and callbacks
- `aura_studio/components/*.py`
  - cards, galleries, metric UI, media panels
- `aura_studio/assets/aura_theme.css`
  - visual system
- `aura_studio/assets/aura_voice.js`
  - text-first voice stub

### 10.3 Data Flow Summary

High-level flow:

1. Browser action triggers a Dash callback.
2. UI reads or updates `as-session-store`.
3. `AuraEngine` loads the manifest.
4. Engine reads live metrics from the Resonance runtime when available.
5. `aura_ai_client.py` is invoked for assistant, image, or PDF work.
6. Manifest and assets are updated on disk.
7. UI rehydrates from the saved manifest and media records.

### 10.4 Current Image Flow

Current image flow:

1. User explicitly asks to visualize or generate a concept.
2. Assistant text path returns structured JSON indicating an image should be generated.
3. Aura calls the native Responses API image tool with `gpt-image-1.5`.
4. The returned image bytes are saved into the session.
5. The concept is attached to the conversation state.
6. The UI renders it inline and makes it available to the modal and save-to-lookbook flows.

### 10.5 Current PDF Flow

Current PDF flow:

1. User explicitly asks for a full PDF lookbook.
2. The text model produces the structured outline fields.
3. Aura assembles session context, generated media, and narrative content.
4. `lookbook_pdf_builder.py` renders the document.
5. The PDF is persisted to the session and optionally saved into the persistent library.

## 11. Important Files

Most important implementation files right now:

- `aura_app.py`
- `aura_studio/app.py`
- `aura_studio/config.py`
- `aura_studio/app_state.py`
- `aura_studio/engine/aura_engine.py`
- `aura_studio/utils/aura_ai_client.py`
- `aura_studio/utils/aura_session.py`
- `aura_studio/utils/aura_masterplan.py`
- `aura_studio/utils/lookbook_pdf_builder.py`
- `aura_studio/ui/aura_layout.py`
- `aura_studio/ui/pages/creative_veil.py`
- `aura_studio/ui/pages/vision_chamber.py`
- `aura_studio/ui/pages/intention.py`
- `aura_studio/ui/pages/delivery.py`
- `aura_studio/ui/pages/archive.py`
- `aura_studio/ui/pages/settings.py`
- `aura_studio/components/concept_media_panel.py`
- `aura_studio/components/material_card.py`
- `aura_studio/assets/aura_theme.css`
- `aura_studio/assets/aura_voice.js`

## 12. Environment And Run Notes

Important environment variables:

- `OPENAI_API_KEY`
- `OPENAI_MODEL`
- `OPENAI_PROMPT_ID`
- `OPENAI_IMAGE_MODEL`
- `AURA_PORT`
- `AURA_PUBLIC_BASE_URL`

Typical startup:

```bash
cd /Users/raycraigantelo/Documents/resonance_director
AURA_PORT=8063 ./.venv/bin/python aura_app.py
```

Defaults in the current build:

- text model: `gpt-5.4-mini`
- image model: `gpt-image-1.5`
- prompt strategy: stored prompt ID is canonical for conversations

## 13. Non-Negotiable Product Distinctions

Any future AI or developer helping on Aura Studio should preserve these distinctions:

- `Creative Veil` is structured and commission-oriented.
- `Vision Chamber` is fluid but still loyal and disciplined.
- the assistant must stay faithful to Val's stated direction.
- image generation must remain explicit-only.
- PDF lookbook generation must remain explicit-only.
- client tokenized flows in `Intention` and `Delivery` must remain intact.
- Muse controls should stay manually safe.
- the Aura visual language should remain dark, ceremonial, slow, and sculptural.

## 14. Current Caveats

- Aura is currently run as a development server, not a production deployment.
- the current interaction model is text-first; realtime voice is not active in this build
- session history is filesystem-based, not database-based
- the stored prompt ID is canonical for conversation behavior, so prompt changes may come from configuration even when the local code is unchanged
- this document should be updated whenever page flows, prompt strategy, backend models, or persistence architecture change

## 15. Short AI Hand-Off Summary

Aura Studio is a Dash + Flask couture ritual app built on top of Resonance Director. It tracks live neuroadaptive state, supports structured commission work in `Creative Veil`, supports free-form multi-conversation exploration in `Vision Chamber`, persists everything to filesystem session manifests, uses OpenAI for text, multimodal understanding, native image generation, and PDF lookbooks, keeps a persistent Lookbook library across sessions, includes client tokenized invite and revelation flows, and uses a stored OpenAI prompt ID as the canonical conversation prompt source while preserving Aura Atelier's loyalty and faithfulness constraints.
