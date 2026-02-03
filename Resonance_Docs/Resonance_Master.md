# Resonance Studio — Master Canon

## 1) Overview & Current Capabilities
Resonance Studio is a cinematic analysis suite for directors to measure audience resonance during video playback using EEG. The core **Director Module** provides layered, scene-locked, second-by-second insights into:

- **X (Attention / Neural Drive)**: whether the audience is locked in or drifting.
- **Q (Emotional Resonance)**: how deeply viewers feel the scene.
- **HCE (Transcendent Harmony)**: rare, goosebumps-level moments that separate blockbuster emotional payoffs from forgettable beats.
- **Resonance Flow (Sustained Immersion)**: sustained audience lock-in over minutes (the hold between peaks).

It supports live playback analysis, deep post-session review, reels generation, and exports. All code and data remain isolated to `resonance_director/` and `resonance_sessions/` (no NEXUS/ALMA dependencies).

**Current capabilities**
- **Director Module**: live playback with stacked metrics, fullscreen mode, annotations, and scene-locked timeline.
- **Review Module**: summary stats, Flow analysis, peak cards, hover previews, audio toggle, and PDF export.
- **Reels Module**: multi-strategy reels (Flow/HCE/X, blends), Auto length, Remaster Mode, burned-in labels.
- **Compare Module**: overlay two sessions with delta stats and side-by-side peaks.
- **Guide**: interactive metric badges and animated mini-graph demos.
- **Exports**: CSV/PNG/peaks/scene_locked + PDF report.

## 2) Architecture & Module Map

### 2.0 Suite Module Map
- **Home (Portal)**: launch Director/Review/Reels/Compare/Guide modules.
- **Director Module** (`/playback`): live EEG playback + annotations.
- **Review Module** (`/review`): deep analysis + Flow dwell + exports.
- **Reels Module** (`/reels`): multi-strategy reel generation.
- **Compare Module** (`/compare`): A/B overlays and delta stats.
- **Guide** (`/guide`): metric education + interactive demos.
- **Code package**: remains `resonance_director/` for now (suite branding is UI-level).

### 2.1 Core Architecture (High Level)

### 2.2 Real-time EEG Ingestion
- **LSL (Lab Streaming Layer)** feeds Muse EEG data.
- `resonance_director/engine/state_engine.py` ingests samples and calls the metrics engine.
- `resonance_director/engine/cortex_core.py` computes X/Q/HCE/Flow per sample.

### 2.3 Video-Time Alignment (Scene-Locked)
- Playback page polls video state (`currentTime`, `paused`, `readyState`) at ~250ms.
- These values are pushed to the server and stored with each EEG snapshot:
  - `video_time` (float seconds, only when playing)
  - `video_active` (bool)

### 2.4 Data Logging (Per Session)
Each session writes to its own folder under `resonance_sessions/sessions/...`:

- `state_stream.ndjson`: raw stream of per-sample snapshots
- `scene_locked.json`: scene-locked aggregate (0.25s buckets)
- `peaks.json`: detected peaks
- `annotations.json`: free-text notes
- `resonance_track.csv` + `resonance_plot.png` (includes Resonance Flow)
- `thumbnails/`, `review_assets/`, `report_assets/`: generated images and clips

### 2.5 Scene-Locked Aggregation
`write_scene_locked_aggregate()` buckets EEG snapshots into 0.25s windows and stores:
- `video_time`, `x_mean`, `q_mean`, `hce_mean`, `flow_mean`, `valid_pct`, `n_samples`

### 2.6 Review & Analysis
Review uses `scene_locked.json` for:
- Overall averages + valid %
- Top spaced peaks (user-selected minimum spacing)
- Timeline scrubber + hover preview
- Peak cards (thumbnail + full timeline mini-graph + peak marker)
- Hover video previews on peak thumbnails (15–30s centered clips) with optional audio toggle
- Session preview panel (cover thumbnail + avg HCE + top HCE + date)
- Flow analysis (avg Flow, Flow peaks, dwell %, longest segment, Sustained Immersion score)

### 2.7 Processing Flow (End to End)
1. **Ingest** LSL EEG samples → rolling buffers (5s window, 1s step).
2. **Compute** metrics (X/Q/HCE/Flow) per step + reliability gating.
3. **Record** per-sample snapshot stream (`state_stream.ndjson`).
4. **Scene-lock** to video time (0.25s buckets) → `scene_locked.json`.
5. **Detect peaks** + spacing rules → `peaks.json` + peak cards.
6. **Review** with timeline scrub + hover previews + Flow analysis.
7. **Export** CSV/PNG/PDF or generate reels/compare overlays.

## 3) Storage & Database Schema

**SQLite database:** `data/resonance.db`

### 3.1 sessions
- `session_id` (PK)
- `start_ts`, `end_ts`, `created_at`
- `profile_path`, `muse_address`, `lsl_stream_name`
- `ndjson_path`
- `video_path`, `video_name`
- `session_dir`, `session_number`
- `notes`

### 3.2 state_summaries
- `id` (PK)
- `session_id`
- `ts`, `rel_sec`
- `x`, `q`, `hce`, `flow`
- `valid` (0/1)

### 3.3 annotations
- `id` (PK)
- `session_id`
- `ts`, `rel_sec`, `video_time`
- `note`

### 3.4 peaks
- `id` (PK)
- `session_id`
- `ts`, `rel_sec`, `video_time`
- `hce`, `x`, `q`
- `thumbnail_path`

### 3.5 Indexes
- `idx_state_session` on `state_summaries(session_id)`
- `idx_peak_session` on `peaks(session_id)`

> Time-series detail lives primarily in `state_stream.ndjson` and `scene_locked.json`. SQLite is used for session metadata, summaries, and quick lookups.

## 4) Session Management

### 4.1 Folder Structure
Each run is stored separately:

```
resonance_sessions/sessions/<timestamp>_<video_slug>_session_<n>/
```

### 4.2 SQLite Metadata
SQLite (`data/resonance.db`) stores session metadata:
- `session_id`, `video_name`, `video_path`, `session_dir`
- `created_at`, `session_number`
State summaries table also stores per-sample metrics including `flow`.

Review loads all historical sessions via dropdown. A unique session folder is created per run.

### 4.3 Session Artifacts (Per Session Folder)
- `state_stream.ndjson`: raw per-sample snapshots (metrics + reliability).
- `scene_locked.json`: 0.25s buckets with `x_mean`, `q_mean`, `hce_mean`, `flow_mean`.
- `peaks.json`: detected peaks with spacing rules applied.
- `annotations.json`: user notes with timecodes.
- `resonance_track.csv` + `resonance_plot.png`: export artifacts (includes Flow).
- `thumbnails/`: hover and report thumbnails.
- `review_assets/`:
  - `thumbs/` (peak thumbnails)
  - `graphs/` (mini-graphs)
  - `clips/` (hover preview clips)
  - `reels/` (generated reels + per-strategy segments)
- `report_assets/`: PDF capture assets.

## 5) UI Pages & Behavior (Suite)

### 5.1 Home (Suite Portal)
- Portal cards to launch modules: Director, Review, Reels, Compare, Guide.
- Quick start panel for sessions: select video from `resonance_videos/`, start session → creates a new session folder and DB record.

### 5.2 Director Module (Playback)
- Fullscreen cinematic mode supported.
- Right panel: stacked X → HCE → Resonance Flow → Q graphs with live badges.
- Bottom: layered rolling timeline (X/Q/HCE/Flow) plus Resonance-Lock band when Flow is sustained.
- Annotations: click/hover to add notes at timestamps.

### 5.3 Review Module
- Session selector dropdown (history).
- Session preview panel (thumbnail + avg HCE + top HCE + date).
- Summary panel: Average X/Q/HCE/Resonance Flow + valid %.
- Flow analysis panel: Average Flow, Flow Peaks, Flow Dwell %, Longest Segment, Sustained Immersion score.
- Top peaks cards with thumbnails + full timeline mini-graphs + vlines (HCE → Flow → X → Q order).
- Scene-locked timeline scrubber + hover preview.
- Hover video preview clips on peak thumbnails (muted by default).
- Preview audio toggle (click once to enable audio on hover; browser autoplay policy).
- Right panel:
  - Stacked X → HCE → Resonance Flow → Q graphs
  - Peaks tab with metric tabs (HCE default, Flow/Q/X available)
  - Annotations tab
- Peak spacing control (5/10/15/30/60s) affects top peaks + PDF.

### 5.4 Reels Module
- Generate reels from multiple strategies:
  - Resonance Flow Peaks
  - HCE Peaks
  - X Peaks
  - Longest Resonance Flow Segments
  - Blend Flow + HCE / Blend X + Flow / Blend X + HCE
- Configurable target length (including **Auto**), clip window, and crossfade.
- Optional **Remaster Mode** (longer clips, full-film pacing).
- Optional **burned-in reel label** (ffmpeg drawtext) + on-screen reel type badge.
- Outputs an MP4 in-session and plays it inline.

### 5.5 Compare Module
- Load two sessions and overlay X/Q/HCE/Flow timelines.
- Delta stats panel + side-by-side peak cards for quick A/B comparison.

### 5.6 Guide
Hollywood-centric metrics guide with:
- Hero title ("Resonance Metrics: The Secret to Audience Magic") + suite kicker.
- Core table (Metric / What It Tracks / Typical Range / Everyday Interpretation / Why It Changes Everything)
- Hierarchy (Hook → Feel → Magic → Hold)
- Why perfect for Hollywood section
- Example badges (six clickable badges + animated demo graph in its own card)

## 6) Exports

### 6.1 Export Resonance Track
- Generates: CSV, PNG, peaks, scene_locked, thumbnails (includes Resonance Flow)
- Confetti celebration
- **Does NOT trigger PDF**

### 6.2 Export Review as PDF
- Uses `html2canvas` + `jsPDF`
- Saves to session folder and auto-downloads on success
- Print fallback disabled (fails gracefully with message)

## 7) Thresholds & Badge Labels

### 7.1 X (Attention)
- **< 1.3** → Drifting Risk — “Attention low — viewer zoning.”
- **1.3–1.7** → Steady Engagement — “Attention holding — engaged.”
- **> 1.7** → Locked In — “Attention high — viewer hooked.”

### 7.2 Q (Resonance)
Typical display range: **0 - 2.5+**
- **< 0.001** → Flat Feel — “Emotional richness low — scene distant.”
- **0.001–0.009** → Flat Feel — “Emotional richness low — scene distant.”
- **0.009–0.07** → Building Depth — “Immersion rising — feels alive.”
- **0.07–0.3** → Resonant Lift — “Immersion deepening — emotion blooming.”
- **> 0.3** → Vivid Payoff — “Deep resonance — emotionally charged.”

### 7.3 HCE (Transcendence)
- **< 2** → Quiet Build — “No lift yet — setup phase.”
- **2–5** → Subtle Elevation — “Harmony emerging.”
- **5–10** → Magic Rising — “Resonance climbing — chills approaching.”
- **10–20** → Goosebumps Zone — “Magical moment — audience elevated.”
- **> 20** → Peak Portal — “Transcendent — signature chills resonance.”

### 7.4 Resonance Flow (Sustained Immersion)
- **< 2** → Low Flow — “Immersion not holding yet.”
- **2–4** → Building Flow — “Resonance rising, not locked.”
- **4–7** → Resonance Lock — “Sustained immersion and lock-in.”
- **> 7** → Flow Peak — “Exceptional sustained resonance.”

## 8) Code Structure (Key Files)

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
      home.py                # Suite portal + session start
      playback.py            # Director module (live playback)
      review.py              # Review analysis + exports + PDF
      reels.py               # Reels module (multi-strategy reels + remaster)
      compare.py             # Compare module (A/B session overlay)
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

## 9) Runtime & Paths
- App runs on **port 8061**.
- Video folder: `resonance_videos/`
- Data outputs: `resonance_sessions/`

## 10) Notes & Known Behaviors
- Scene-locked alignment requires video to be playing (video_time freezes on pause).
- Thumbnails and preview clips are generated on demand via ffmpeg and cached per session (`review_assets/clips/`).
- Summary cards use full timeline mini-graphs with vlines for peaks.
- Timeline includes Resonance Flow line + Resonance-Lock band (Flow >= 4 for >= 10s).
- Fullscreen uses the browser Fullscreen API (Safari-compatible).
- Right panel peaks show HCE by default with tabs for Flow/Q/X.
- Review playback line is updated client-side to keep video playback smooth.
- Preview clip caching includes per-video slugs to avoid cross-session mixups.
- Preview audio requires a user click to enable (browser autoplay policy).
- Legacy sessions auto-repair `session_dir` and `video_path` to local project paths when possible.
- Reels are cached per strategy to avoid cross-mode clip reuse.
- Burned-in reel labels use ffmpeg drawtext (macOS system font by default).

## 11) Future Potential / Roadmap
- **Resonance Remaster Module**: catalog remaster reels, classic trailer upgrades.
- **AI Insights (TwelveLabs)**: scene understanding + resonance tracks for narrative analysis.
- **Multi-viewer aggregation**: combine multiple sessions into consensus tracks.
- **Studio workflows**: shareable reports, client dashboards, and API export surfaces.

---

If you want updates to this canon, edit this file:
`Resonance_Docs/Resonance_Master.md`
