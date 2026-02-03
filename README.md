# Resonance Studio

Resonance Studio is a cinematic analysis suite for directors to measure **audience resonance** during video playback using EEG. The **Director Module** provides **scene‑locked, second‑by‑second** insights into:

- **X (Attention / Neural Drive)** — are viewers locked in or drifting?
- **Q (Emotional Resonance)** — how deeply they feel the scene
- **HCE (Transcendence)** — rare, goosebump‑level “magic moments”
- **Resonance Flow (Sustained Immersion)** — sustained lock‑in over minutes

The suite supports **live playback analysis**, **deep post‑session review**, **reels generation**, and exports.

## Version

**V2.1** — Resonance Studio suite branding + Home portal, Reels upgrades (X/Blend strategies, Auto length, Remaster mode, burned‑in labels), and Review playback smoothness improvements.

**V2.0** — Resonance Flow metric end‑to‑end, new Resonance Reels + Compare Cuts pages, expanded Review analysis (Flow summaries + Sustained Immersion), and a redesigned Guide with interactive badges.

**V1.1** — Hover video previews on peak thumbnails, optional preview audio toggle, and improved session/video path recovery for legacy sessions.

## Quick Start

```bash
cd /path/to/resonance_director
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt

RESONANCE_PORT=8061 PYTHONUNBUFFERED=1 ./.venv/bin/python -u resonance_app.py
```

Open: `http://localhost:8061`

## Core Features

- Director Module live playback with stacked **X/HCE/Resonance Flow/Q** graphs + cinematic badges
- Scene‑locked timeline (video‑time aligned) with **Resonance‑Lock banding** when Flow is sustained
- Review Module with summary stats + peak cards + hover video previews (15–30s)
- **Flow analysis**: Average Flow, Flow Peaks, Flow Dwell %, Longest Segment, Sustained Immersion Score
- Minimum peak spacing control (5/10/15/30/60s)
- Annotations anchored to video time
- Preview audio toggle (click once to enable due to browser autoplay rules)
- **Reels Module** — multi‑strategy reels (Flow/HCE/X blends), Auto length, Remaster mode, optional burned‑in labels
- **Compare Module** — overlay two sessions with delta stats
- Export track (CSV/PNG/peaks/scene_locked) + PDF export of Review snapshots
- Guide page with interactive example badges + animated demos

## Project Structure

```
resonance_app.py
requirements.txt
Resonance_Docs/Resonance_Master.md

resonance_director/
  app.py                     # Flask routes: video, exports, PDF save
  config.py                  # Paths + session_dir switching
  app_state.py               # Playback state
  engine/
    state_engine.py          # LSL ingestion + video_time tagging
    cortex_core.py           # Metrics computation (X/Q/HCE/Flow)
    storage.py               # SQLite session tracking + state summaries
  ui/
    resonance_layout.py      # Global layout
    pages/
      home.py                # Suite portal + session start
      playback.py            # Director module (live playback)
      review.py              # Review module + exports
      reels.py               # Reels module (multi‑strategy reels)
      compare.py             # Compare module (A/B overlay)
      guide.py               # Hollywood-centric metrics guide
    components/
      timeline_plot.py
      annotation_panel.py
  utils/
    exports.py               # CSV/PNG/peaks/scene_locked
    video_thumbs.py          # ffmpeg thumbnails
    reels.py                 # ffmpeg reel assembly helpers
    annotations.py           # annotation I/O
  assets/
    resonance_theme.css      # Cosmic theme
    resonance_review_pdf.js  # PDF capture logic
```

## Data & Sessions

All data is stored locally under:

- `resonance_sessions/`  
  - `sessions/<timestamp>_<video_slug>_session_<n>/`
- `data/resonance.db` (SQLite session metadata)
- `resonance_videos/` (drop MP4s here)

Each session folder contains:
- `state_stream.ndjson`
- `scene_locked.json` (includes `flow_mean`)
- `peaks.json`
- `annotations.json`
- `resonance_track.csv` (includes Resonance Flow)
- `resonance_plot.png` (includes Flow line)
- `thumbnails/`, `review_assets/`, `report_assets/`

## Thresholds & Labels (Current)

### X (Attention)
- **< 1.3** → *Drifting Risk* — “Attention low — viewer zoning.”
- **1.3–1.7** → *Steady Engagement* — “Attention holding — engaged.”
- **> 1.7** → *Locked In* — “Attention high — viewer hooked.”

### Q (Resonance)
Typical display range: **0 – 2.5+**
- **< 0.001** → *Flat Feel* — “Emotional richness low — scene distant.”
- **0.001–0.009** → *Flat Feel* — “Emotional richness low — scene distant.”
- **0.009–0.07** → *Building Depth* — “Immersion rising — feels alive.”
- **0.07–0.3** → *Resonant Lift* — “Immersion deepening — emotion blooming.”
- **> 0.3** → *Vivid Payoff* — “Deep resonance — emotionally charged.”

### HCE (Transcendence)
- **< 2** → *Quiet Build* — “No lift yet — setup phase.”
- **2–5** → *Subtle Elevation* — “Harmony emerging.”
- **5–10** → *Magic Rising* — “Resonance climbing — chills approaching.”
- **10–20** → *Goosebumps Zone* — “Magical moment — audience elevated.”
- **> 20** → *Peak Portal* — “Transcendent — signature chills resonance.”

### Resonance Flow (Sustained Immersion)
- **< 2** → *Low Flow* — “Immersion not holding yet.”
- **2–4** → *Building Flow* — “Resonance rising, not locked.”
- **4–7** → *Resonance Lock* — “Sustained immersion and lock‑in.”
- **> 7** → *Flow Peak* — “Exceptional sustained resonance.”

## Dependencies

- Python 3.x
- `ffmpeg` (required for thumbnails, preview clips, reels, and burned‑in labels)
- LSL + Muse headset (optional, for live data)

## Troubleshooting

- **No video listed:** place MP4s in `resonance_videos/`
- **Thumbnails blank:** ensure `ffmpeg` is installed and on PATH
- **Preview clips silent:** click “Enable Preview Audio” once (browser autoplay policy)
- **Preview clips missing/wrong:** first hover may take a moment; delete `review_assets/clips/` to regenerate
- **Reels generation fails:** verify `ffmpeg`/`ffprobe` are on PATH
- **PDF export fails:** confirm html2canvas/jspdf CDN access
- **Live data missing:** check LSL stream is active

## Full Canon Doc

See: `Resonance_Docs/Resonance_Master.md`
