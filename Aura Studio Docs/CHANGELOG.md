# Aura Studio Changelog

This changelog is a backfilled product and engineering summary of the Aura Studio build that exists on this machine. It is not a git commit log.

## 2026-04-05 - GPT-5.4-mini Native Image Completion

### Changed

- standardized Aura Studio on an OpenAI-only backend
- set the default conversation model to `gpt-5.4-mini`
- set the default image model to `gpt-image-1.5`
- made `OPENAI_PROMPT_ID` the canonical conversation prompt source for Aura conversations
- reduced local prompt duplication so the stored prompt remains authoritative during text conversations
- kept the browser interaction model text-first instead of recreating the previous realtime voice path

### Added

- native Responses API `image_generation` tool flow for explicit in-chat image generation
- safer image-generation fallback for ceremonial prompts that are blocked on the first pass
- persistent library asset serving through `/aura/library-file/<relative_path>`
- docs refresh for the current OpenAI architecture, prompt strategy, and persistence model

### Preserved

- Vision Chamber multiple independent conversations
- isolated Exploration Materials per conversation
- in-chat generated image and PDF rendering
- full-resolution modal viewing with zoom
- `Save to Lookbook Ideas` actions and persistent saved-media gallery
- Aura visual system, metrics overlays, and ceremonial UX language

### Verified

- `python -m compileall`
- `ReadLints`
- full app startup
- direct OpenAI-backed text call using `gpt-5.4-mini` plus the stored prompt ID
- in-chat native image generation using `gpt-image-1.5`
- full PDF lookbook generation
- multiple Vision Chamber conversations with isolated materials
- save-to-lookbook persistence across sessions
- route sanity for `/`, `/vision-chamber`, `/settings`, and related media endpoints

## 2026-04-05 - OpenAI Migration Baseline

### Added

- `aura_studio/utils/aura_ai_client.py` as the neutral OpenAI service layer
- `aura_studio/utils/lookbook_pdf_builder.py` for downloadable multi-page lookbooks
- OpenAI status and API key management in `Settings`
- server-side OpenAI API key storage through the local Aura environment source
- multimodal file and image context handling for assistant conversations
- Vision Chamber conversation creation and switching
- persistent Lookbook Ideas library outside any single conversation
- full-resolution modal viewing for generated images and PDFs

### Removed

- Grok / xAI provider modes
- xAI endpoints and client-secret bootstrap routes
- `grok_imagine_client.py`
- realtime xAI voice flow
- Grok-branded AI control surface in favor of the neutral `Companion` language

### Migration Notes

- `aura_voice.js` is now a text-first stub
- historical session manifests are normalized on load for backward compatibility
- session and library media continue to use Aura's filesystem-based asset model

## 2026-04-05 - Product Foundation And UX System

### Added

- Aura Studio as a dedicated Dash + Flask application layered on top of Resonance Director
- page system for `Portal`, `Live Field`, `Intention`, `Creative Veil`, `Vision Chamber`, `Production`, `Calibration`, `Delivery`, `Archive`, and `Settings`
- global Aura shell with bottom navigation, top-bar live field signal, toast notifications, and ceremonial styling
- tokenized client invitation flow through `Intention`
- tokenized private revelation flow through `Delivery`
- archive replay of past sessions, concepts, delivery state, and Vision Chamber artifacts
- manual Muse reconnect and stop controls
- delete-with-undo behavior for materials
- bloom, glow, and modal polish around generated concept media

## Notes

- Aura Studio is typically run from `/Users/raycraigantelo/Documents/resonance_director`.
- Common development startup:

```bash
AURA_PORT=8063 ./.venv/bin/python aura_app.py
```

- The most complete current project reference is `Aura Studio Master.md`.
