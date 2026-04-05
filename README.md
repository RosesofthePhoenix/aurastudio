# Aura Studio

Aura Studio is a dark, ceremonial Dash + Flask application for Aura Atelier. It is a neuro-adaptive couture workspace built on top of the Resonance Director engine, designed to help Val create from state rather than trend.

The current build combines:

- live neuroadaptive metrics from the Resonance runtime
- structured commission work in `Creative Veil`
- multi-conversation free-form exploration in `Vision Chamber`
- OpenAI-backed text and multimodal assistance with `gpt-5.4-mini`
- native image generation with `gpt-image-1.5`
- explicit PDF lookbook generation
- tokenized client invitation and revelation links
- persistent `Saved Concepts / Lookbook Ideas`

## Current Release

**V1.0** — first Aura Studio release build with the OpenAI-only backend, prompt-ID-backed conversation flow, native image generation, multi-conversation Vision Chamber, persistent lookbook library, and full ceremonial UX shell.

## Quick Start

```bash
cd /Users/raycraigantelo/Documents/resonance_director
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt

AURA_PORT=8063 ./.venv/bin/python aura_app.py
```

Default Aura port if `AURA_PORT` is not set:

- `8062`

## Main App Routes

- `/`
  - Portal
- `/live-field`
  - Live Consciousness Field
- `/intention`
  - Intention Invocation
- `/creative-veil`
  - structured commission workflow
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

## AI Architecture

Current AI stack:

- text and multimodal assistant: `gpt-5.4-mini`
- canonical conversation prompt source: `OPENAI_PROMPT_ID`
- native image generation: `gpt-image-1.5` via the Responses API `image_generation` tool
- PDF planning: OpenAI text path
- PDF rendering: `aura_studio/utils/lookbook_pdf_builder.py`
- current interaction mode: text-first

Important behavioral rules:

- image generation is explicit-only
- PDF lookbook generation is explicit-only
- the assistant must stay faithful to Val's existing direction
- voice is currently deferred rather than active in realtime

## Repository Structure

```text
aura_app.py
requirements.txt
README.md
Aura Studio Docs/

aura_studio/
  app.py
  config.py
  app_state.py
  engine/
    aura_engine.py
  ui/
    aura_layout.py
    pages/
  components/
  utils/
    aura_ai_client.py
    aura_masterplan.py
    aura_session.py
    lookbook_pdf_builder.py
  assets/
    aura_theme.css
    aura_voice.js

resonance_director/
  ...
```

`resonance_director/` remains in the repository because Aura Studio reuses the underlying live metrics and Muse runtime from that codebase.

## Docs

The repo includes a portable Aura documentation set in:

- `Aura Studio Docs/README.md`
- `Aura Studio Docs/CHANGELOG.md`
- `Aura Studio Docs/Aura Studio Master.md`

For the most complete reference, read `Aura Studio Docs/Aura Studio Master.md`.

## Runtime Data

Aura session data is stored locally under:

- `aura_sessions/sessions/`
- `aura_sessions/exports/`

These are local runtime artifacts and are intentionally excluded from git.

## Notes

- OpenAI API keys are stored server-side through the local environment source and are intentionally not committed.
- Aura retains a filesystem-first persistence model rather than adding a separate database for the couture workflow.
- The repository still contains the underlying Resonance Director code because Aura is built on top of that engine rather than replacing it.
