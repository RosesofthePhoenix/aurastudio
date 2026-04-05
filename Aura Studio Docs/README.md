# Aura Studio Docs

This folder contains the portable documentation set for Aura Studio's current implementation.

## What Aura Studio Is

Aura Studio is a dark, ceremonial Dash + Flask application for Aura Atelier. It combines:

- live neuroadaptive state tracking powered by Resonance Director
- ritualized couture workflows for commissions and exploration
- a structured `Creative Veil` workspace
- a multi-conversation `Vision Chamber` sanctuary
- OpenAI-backed text, multimodal, image, and PDF generation
- tokenized client invitation and revelation links
- session archives plus a persistent Lookbook Ideas library

The app is meant to protect slowness, coherence, and intuition rather than automate taste.

## Current AI Stack

- text and multimodal conversation: `gpt-5.4-mini`
- canonical conversation prompt source: `OPENAI_PROMPT_ID`
- native image generation: `gpt-image-1.5` through the Responses API `image_generation` tool
- PDF lookbooks: OpenAI planning plus `aura_studio/utils/lookbook_pdf_builder.py`
- current interaction mode: text-first
- browser voice bridge: disabled stub in `aura_studio/assets/aura_voice.js`

## Source Locations

Primary app package:

- `/Users/raycraigantelo/Documents/resonance_director/aura_studio`

Launcher:

- `/Users/raycraigantelo/Documents/resonance_director/aura_app.py`

Docs folder:

- `/Users/raycraigantelo/Documents/Aura Studio/Aura Studio Docs`

## Files In This Folder

- `README.md`
- `CHANGELOG.md`
- `Aura Studio Master.md`

## Current Snapshot

Aura Studio currently includes:

- `Portal`, `Live Field`, `Intention`, `Creative Veil`, `Vision Chamber`, `Production`, `Calibration`, `Delivery`, `Archive`, and `Settings`
- `Creative Veil` with material uploads, text-first Creative Companion chat, concept generation, metric overlays, delete with undo, and full-resolution media modal behavior
- `Vision Chamber` as a three-pane sanctuary with multiple conversations, isolated exploration materials, inline generated images and PDFs, and a persistent Saved Concepts / Lookbook Ideas gallery
- OpenAI-only backend with server-side API key storage
- explicit-only image generation and explicit-only PDF lookbook generation
- tokenized client invitation and revelation flows
- manual Muse reconnect and stop controls in `Settings`
- filesystem session persistence under `aura_sessions`

## How To Run Aura Studio

From:

- `/Users/raycraigantelo/Documents/resonance_director`

Typical command:

```bash
AURA_PORT=8063 ./.venv/bin/python aura_app.py
```

Default port if `AURA_PORT` is not set:

- `8062`

Important config values are loaded from:

- `/Users/raycraigantelo/Documents/resonance_director/.env`
- `/Users/raycraigantelo/Documents/resonance_director/aura_studio/config.py`

## Data And Media Locations

Runtime/session data lives under:

- `/Users/raycraigantelo/Documents/resonance_director/aura_sessions/sessions`
- `/Users/raycraigantelo/Documents/resonance_director/aura_sessions/exports`

Important asset routes:

- session-scoped assets: `/aura/session-file/<session_id>/<relative_path>`
- persistent library assets: `/aura/library-file/<relative_path>`

The persistent Lookbook library is stored inside the exports area and is reused across future sessions.

## Recommended Reading Order

1. Read `Aura Studio Master.md` for the full product and technical context.
2. Read `CHANGELOG.md` for the current implementation milestones.
3. Use this `README.md` as the quick orientation sheet.

## Notes

- These docs describe the app as it exists now, not only the original design vision.
- The current live AI architecture is OpenAI-only and text-first.
- If the backend models, prompt strategy, persistence model, or page flows change again, these docs should be updated at the same time.
