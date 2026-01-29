# Resonance Director — Master Canon

## 1) What the App Is
Resonance Director is a cinematic analysis app for directors to measure audience resonance during video playback using EEG. It provides layered, scene-locked, second-by-second insights into:

- **X (Attention / Neural Drive)**: whether the audience is locked in or drifting.
- **Q (Emotional Resonance)**: how deeply viewers feel the scene.
- **HCE (Transcendent Harmony)**: rare, goosebumps-level moments that separate blockbuster emotional payoffs from forgettable beats.
- **Resonance Flow (Sustained Immersion)**: sustained audience lock-in over minutes (the hold between peaks).

It supports live playback analysis and deep post-session review, with scene-locked timelines, peak detection, annotations, and exports. All code and data remain isolated to `resonance_director/` and `resonance_sessions/` (no NEXUS/ALMA dependencies).

## 2) Core Architecture (High Level)

### 2.1 Real-time EEG Ingestion
- **LSL (Lab Streaming Layer)** feeds Muse EEG data.
- `resonance_director/engine/state_engine.py` ingests samples and calls the metrics engine.
- `resonance_director/engine/cortex_core.py` computes X/Q/HCE/Flow per sample.

### 2.2 Video-Time Alignment (Scene-Locked)
- Playback page polls video state (`currentTime`, `paused`, `readyState`) at ~250ms.
- These values are pushed to the server and stored with each EEG snapshot:
  - `video_time` (float seconds, only when playing)
  - `video_active` (bool)

### 2.3 Data Logging (Per Session)
Each session writes to its own folder under `resonance_sessions/sessions/...`:

- `state_stream.ndjson`: raw stream of per-sample snapshots
- `scene_locked.json`: scene-locked aggregate (0.25s buckets)
- `peaks.json`: detected peaks
- `annotations.json`: free-text notes
- `resonance_track.csv` + `resonance_plot.png` (includes Resonance Flow)
- `thumbnails/`, `review_assets/`, `report_assets/`: generated images and clips

### 2.4 Scene-Locked Aggregation
`write_scene_locked_aggregate()` buckets EEG snapshots into 0.25s windows and stores:
- `video_time`, `x_mean`, `q_mean`, `hce_mean`, `flow_mean`, `valid_pct`, `n_samples`

### 2.5 Review & Analysis
Review uses `scene_locked.json` for:
- Overall averages + valid %
- Top spaced peaks (user-selected minimum spacing)
- Timeline scrubber + hover preview
- Peak cards (thumbnail + full timeline mini-graph + peak marker)
- Hover video previews on peak thumbnails (15–30s centered clips) with optional audio toggle
- Session preview panel (cover thumbnail + avg HCE + top HCE + date)
- Flow analysis (avg Flow, Flow peaks, dwell %, longest segment, Sustained Immersion score)

## 3) Session Management

### 3.1 Folder Structure
Each run is stored separately:

```
resonance_sessions/sessions/<timestamp>_<video_slug>_session_<n>/
```

### 3.2 SQLite Metadata
SQLite (`data/resonance.db`) stores session metadata:
- `session_id`, `video_name`, `video_path`, `session_dir`
- `created_at`, `session_number`
State summaries table also stores per-sample metrics including `flow`.

Review loads all historical sessions via dropdown. A unique session folder is created per run.

## 4) UI Pages & Behavior

### 4.1 Home
- Select video from local folder (`resonance_videos/`).
- Start session → auto creates a new session folder and DB record.

### 4.2 Playback
- Fullscreen cinematic mode supported.
- Right panel: stacked X/Q/HCE/Resonance Flow graphs with live badges.
- Bottom: layered rolling timeline (X/Q/HCE/Flow) plus Resonance-Lock band when Flow is sustained.
- Annotations: click/hover to add notes at timestamps.

### 4.3 Review
- Session selector dropdown (history).
- Session preview panel (thumbnail + avg HCE + top HCE + date).
- Summary panel: Average X/Q/HCE/Resonance Flow + valid %.
- Flow analysis panel: Average Flow, Flow Peaks, Flow Dwell %, Longest Segment, Sustained Immersion score.
- Top peaks cards with thumbnails + full timeline mini-graphs + vlines.
- Scene-locked timeline scrubber + hover preview.
- Hover video preview clips on peak thumbnails (muted by default).
- Preview audio toggle (click once to enable audio on hover; browser autoplay policy).
- Right panel:
  - Stacked X/Q/HCE/Resonance Flow graphs
  - Peaks tab with metric tabs (HCE default, Flow/Q/X available)
  - Annotations tab
- Peak spacing control (5/10/15/30/60s) affects top peaks + PDF.

### 4.4 Resonance Reels
- Generate a "Chills Reel" built from Flow/HCE peaks or longest Flow segments.
- Configurable target length, clip window, and crossfade.
- Outputs an MP4 in-session and plays it inline.

### 4.5 Compare Cuts
- Load two sessions and overlay X/Q/HCE/Flow timelines.
- Delta stats panel + side-by-side peak cards for quick A/B comparison.

### 4.6 Guide
Hollywood-centric metrics guide with:
- Hero title ("Resonance Metrics: The Secret to Audience Magic")
- Core table (Metric / What It Tracks / Typical Range / Everyday Interpretation / Why It Changes Everything)
- Hierarchy (Hook → Feel → Magic → Hold)
- Why perfect for Hollywood section
- Example badges (six clickable badges + animated demo graph in its own card)

## 5) Exports

### 5.1 Export Resonance Track
- Generates: CSV, PNG, peaks, scene_locked, thumbnails (includes Resonance Flow)
- Confetti celebration
- **Does NOT trigger PDF**

### 5.2 Export Review as PDF
- Uses `html2canvas` + `jsPDF`
- Saves to session folder and auto-downloads on success
- Print fallback disabled (fails gracefully with message)

## 6) Thresholds & Badge Labels

### 6.1 X (Attention)
- **< 1.3** → Drifting Risk — “Attention low — viewer zoning.”
- **1.3–1.7** → Steady Engagement — “Attention holding — engaged.”
- **> 1.7** → Locked In — “Attention high — viewer hooked.”

### 6.2 Q (Resonance)
Typical display range: **0 - 2.5+**
- **< 0.001** → Flat Feel — “Emotional richness low — scene distant.”
- **0.001–0.009** → Flat Feel — “Emotional richness low — scene distant.”
- **0.009–0.07** → Building Depth — “Immersion rising — feels alive.”
- **0.07–0.3** → Resonant Lift — “Immersion deepening — emotion blooming.”
- **> 0.3** → Vivid Payoff — “Deep resonance — emotionally charged.”

### 6.3 HCE (Transcendence)
- **< 2** → Quiet Build — “No lift yet — setup phase.”
- **2–5** → Subtle Elevation — “Harmony emerging.”
- **5–10** → Magic Rising — “Resonance climbing — chills approaching.”
- **10–20** → Goosebumps Zone — “Magical moment — audience elevated.”
- **> 20** → Peak Portal — “Transcendent — signature chills resonance.”

### 6.4 Resonance Flow (Sustained Immersion)
- **< 2** → Low Flow — “Immersion not holding yet.”
- **2–4** → Building Flow — “Resonance rising, not locked.”
- **4–7** → Resonance Lock — “Sustained immersion and lock-in.”
- **> 7** → Flow Peak — “Exceptional sustained resonance.”

## 7) Code Structure (Key Files)

```
resonance_app.py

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
      home.py                # Session start + video selector
      playback.py            # Live playback UI
      review.py              # Review analysis + exports + PDF
      reels.py               # Resonance Reels (Chills Reel generator)
      compare.py             # Compare Cuts (A/B session overlay)
      guide.py               # Hollywood-centric metrics guide
    components/
      timeline_plot.py
      annotation_panel.py
  utils/
    exports.py               # CSV/PNG/peaks/scene_locked
    video_thumbs.py          # ffmpeg thumbnails
    reels.py                 # Reel assembly helpers
    annotations.py           # annotation I/O
  assets/
    resonance_theme.css      # Cosmic theme
    resonance_review_pdf.js  # PDF capture logic
```

## 8) Runtime & Paths
- App runs on **port 8061**.
- Video folder: `resonance_videos/`
- Data outputs: `resonance_sessions/`

## 9) Notes & Known Behaviors
- Scene-locked alignment requires video to be playing (video_time freezes on pause).
- Thumbnails and preview clips are generated on demand via ffmpeg and cached per session (`review_assets/clips/`).
- Summary cards use full timeline mini-graphs with vlines for peaks.
- Timeline includes Resonance Flow line + Resonance-Lock band (Flow >= 4 for >= 10s).
- Right panel peaks show HCE by default with tabs for Flow/Q/X.
- Preview clip caching includes per-video slugs to avoid cross-session mixups.
- Preview audio requires a user click to enable (browser autoplay policy).
- Legacy sessions auto-repair `session_dir` and `video_path` to local project paths when possible.

---

If you want updates to this canon, edit this file:
`Resonance_Docs/Resonance_Master.md`
