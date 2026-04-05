# Resonance Studio — Master Canon

## 1) Overview & Current Capabilities
Resonance Studio is a cinematic analysis suite for directors to measure audience resonance during video playback using EEG. The core **Director Module** provides layered, scene-locked, second-by-second insights into:

- **X (Attention / Neural Drive)**: whether the audience is locked in or drifting.
- **Q (Emotional Resonance)**: how deeply viewers feel the scene.
- **HCE (Transcendent Harmony)**: rare, goosebumps-level moments that separate blockbuster emotional payoffs from forgettable beats.
- **Resonance Flow (Sustained Immersion)**: sustained audience lock-in over minutes (the hold between peaks).

It supports live playback analysis, deep post-session review, reels generation, and exports. All code and data remain isolated to `resonance_director/` and `resonance_sessions/` (no NEXUS/ALMA dependencies).

**Current capabilities**
- **Director Module**: live playback with stacked metrics, fullscreen mode, annotations, scene-locked timeline, and embedded subtitle toggle (when present).
- **Review Module**: summary stats, Flow analysis, peak cards, hover previews, audio toggle, and PDF export.
- **Insights Module**: TwelveLabs-assisted scene understanding (manual index link), Full Spectrum default (X/HCE/Flow), text-only prompts with timestamp-based peak focus, peak cards with scene summaries, and a live prompt-size counter.
- **Reels Module**: multi-strategy reels (Flow/HCE/X, blends), Auto length, Remaster Mode, burned-in labels.
- **Compare Module**: overlay two sessions with delta stats and side-by-side peaks.
- **Guide**: interactive metric badges and animated mini-graph demos.
- **Exports**: CSV/PNG/peaks/scene_locked + PDF report.

## 2) Architecture & Module Map

### 2.0 Suite Module Map
- **Home (Portal)**: launch Director/Review/Reels/Compare/Guide modules.
- **Director Module** (`/playback`): live EEG playback + annotations.
- **Review Module** (`/review`): deep analysis + Flow dwell + exports.
- **Insights Module** (`/insights`): TwelveLabs-assisted analysis + peak cards + chat.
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

### 2.8 Primary User Journey (Operator View)
1. **Home**: user selects a local video from `resonance_videos/`; the app validates it, prepares playback metadata,
   and extracts subtitles if an embedded subtitle track exists.
2. **Start Session**: Home creates a fresh session folder, records a new `session_id`, captures EEG/video alignment
   anchors (`eeg_t0`, `video_t0`), and redirects to Director.
3. **Director**: the browser video player is polled continuously; playback state is pushed into the EEG engine so each
   EEG snapshot can be scene-locked to the current video moment. User watches, annotates, toggles subtitles,
   monitors live metrics, and can export the live track.
4. **Review**: user selects any historical session; the app repairs old paths when possible, regenerates
   `scene_locked.json` if missing, and renders summary cards, peaks, hover previews, PDF pages, and exports.
5. **Insights**: user selects a reviewed session, pastes a TwelveLabs index ID, generates peak cards, and chats either
   at whole-film level or about a specific peak/timecode.
6. **Reels**: user picks a session and selection strategy; the app derives segments from `scene_locked.json`,
   renders a resonance reel, and plays it inline.
7. **Compare**: user selects two sessions and gets metric overlays, delta stats, and side-by-side peak cards.

### 2.9 Shared Dash State & Timing Model
- `rd-autostart-store`: one-time sentinel that prevents repeated engine/muse bootstrap attempts.
- `rd-session-store`: canonical active-session state (`session_id`, `started_at`, `eeg_t0`, `video_t0`).
- `rd-playback-store`: canonical selected-video state plus live browser playback state
  (`video_src`, `filename`, `subtitle_src`, `currentTime`, `duration`, `paused`, `readyState`).
- `rd-review-scrub-store`: canonical scrub target for the Review page video/timeline.
- `rd-annotation-store`: current annotation target in Director.
- `rd-export-celebrate`: export success timestamp used to trigger celebratory UI.
- `rd-live-interval` (1000ms): drives status refresh and most live metric UI updates.
- `rd-playback-interval` (250ms): samples Director playback state from the browser.
- `rd-review-interval` (500ms, page-local): samples Review playback state from the browser.
- Page-local state is heavily used in Playback and Insights; see the page wiring sections below for the exact stores.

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
- `insights_cache.json`: TwelveLabs cache (index/video IDs, peak contexts, chat history).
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

#### 5.1.1 Home callback & state wiring
- `refresh_video_options()` repopulates the local video dropdown on page load and on Refresh.
- `handle_video_select()` validates the file path, updates `registry.playback_state`, and writes
  `video_src`, `filename`, `uploaded_at`, and `subtitle_src` into `rd-playback-store`.
- `start_session()` creates the session directory, sets the active `session_dir`, calls
  `registry.state_engine.begin_session(...)`, stores `session_id` + alignment anchors in `rd-session-store`,
  and redirects to `/playback`.
- `update_status()` is driven by `rd-live-interval` and reports Muse connectivity + EEG reliability.
- Home currently uses a **local library selection flow**, not a browser upload flow.

### 5.2 Director Module (Playback)
- Fullscreen cinematic mode supported.
- Right panel: stacked X → HCE → Resonance Flow → Q graphs with live badges.
- Bottom: layered rolling timeline (X/Q/HCE/Flow) plus Resonance-Lock band when Flow is sustained.
- Annotations: click/hover to add notes at timestamps.
- Subtitle toggle: extracts embedded subtitles to VTT when available and renders a custom track (default off).

#### 5.2.1 Director callback & state wiring
- A clientside callback runs on `rd-playback-interval` and copies browser video state into `rd-playback-store`
  (`currentTime`, `duration`, `paused`, `readyState`).
- `sync_video_state()` forwards that playback state into `registry.state_engine.update_video_state(...)`.
  This is the key bridge that makes EEG samples scene-locked to the video.
- `update_live_view()` runs on `rd-live-interval`, reads the latest engine snapshot/history, aligns EEG history to
  video time using `rd-session-store`, updates the main timeline/orbs, and renders annotations.
- `rd-metric-focus-store` captures clicked timestamps from the right-side metric graphs and drives focused headers/figures.
- `rd-subtitle-store` tracks whether subtitles are enabled. The clientside subtitle callback disables all browser
  text tracks first, then enables only the app-controlled track to avoid double-subtitle issues.
- `capture_annotation_target()` writes the clicked/hovered timeline point into `rd-annotation-store`;
  `save_annotation()` persists the note + latest metrics to `annotations.json`.
- `export_track()` writes CSV/PNG/peaks/scene-locked artifacts and triggers `rd-export-celebrate`.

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

#### 5.3.1 Review callback & state wiring
- `refresh_session_options()` populates the session dropdown from SQLite.
- `update_review()` is the main Review loader. It repairs session paths, ensures `scene_locked.json` exists,
  computes summary cards, renders annotations, and prepares the PDF summary block.
- `rd-review-playback-store` is updated clientside from the review video element every 500ms.
- A second clientside callback keeps `rd-review-slider` in sync with review video duration/current time.
- `rd-review-scrub-store` is the canonical seek target. Graph clicks, slider changes, and metric clicks all write
  scrub targets into it; a clientside callback applies that time to the video element.
- `update_review_video_src()` resolves the session video and injects the server route URL.
- `update_review_timeline()` renders the review timeline/playhead from `rd-review-playback-store`.
- `update_scene_locked_panel()` renders the hover/scrub thumbnail shell and metric details for the chosen time.
- `update_review_peaks_panel()` rebuilds the right-side peak tab content based on metric + spacing.
- `update_review_pdf_pages()` pre-renders hidden PDF pages used by the clientside PDF exporter.
- `export_review_track()` performs the server-side track export; `rd-review-export-pdf-btn` triggers the clientside
  `resonance_pdf.exportReviewPdf(...)` flow from `resonance_review_pdf.js`.

#### 5.3.2 Review lower-level implementation details
- `scene_locked.json` is regenerated on demand if missing, using 0.25s buckets.
- Peak thumbnails and hover preview clips are queued to background workers and cached under `review_assets/`.
- Cache tags are used to prevent clip/thumb collisions across sessions and compare contexts.
- Peak spacing affects both the visible peak cards and the PDF export content.
- Summary cards compute:
  - Average X/Q/HCE/Flow
  - Valid window %
  - Flow dwell %
  - Longest Flow segment
  - Sustained Immersion score (Flow dwell scaled by average Flow)
- Peak cards use mini timeline graphs with a vertical marker line, not just static thumbnails.

### 5.4 Insights Module (TwelveLabs)
- Manual TwelveLabs index linking (paste index ID; no auto-upload).
- Peak basis dropdown includes **Full Spectrum** (default) plus HCE / Resonance Flow / X.
- Full Spectrum shows top 5 peaks per metric (15 total) with metric labels on cards.
- Peak cards include thumbnails + scene summaries + quotes (cached per session).
- Timeline with stable playhead + click-to-jump (uses uirevision + patch updates to avoid y-axis "breathing").
- Chat prompts are **text-only**: session summary + top peaks, with **peak focus only when a timestamp is mentioned**.
- Live prompt-size counter (tokens/chars) shown under chat for the current session.
- Cache stored in `insights_cache.json` under the session folder.
- Clear Cache button deletes cached `insights_cache.json` for the selected session.

#### 5.4.1 Full Spectrum peak rules
- Full Spectrum uses **top 5 peaks per metric** (X, HCE, Flow), each with a minimum spacing of 10s.
- Single-metric basis (HCE/Flow/X) uses **top 8 peaks** by default.
- Peak IDs:
  - Full Spectrum: `x_peak_000123`, `hce_peak_000123`, `flow_peak_000123` (bucket = rounded second).
  - Single metric: `peak_000123`.
- Peaks are sorted by `video_time`; `rank` is per-metric in Full Spectrum.
- Card headers and overlay labels include the metric name (X/HCE/Flow).

#### 5.4.2 Shared prompt preamble (text-only)
Used for both peak cards and chat:
```
You are Resonance Insights - analyzing viewer brain response + scene details.
Metrics:
- X (~1.0-2.5): Attention hook - viewer locked in or drifting. Reliable scaffold for engagement.
- HCE (0.01-500+ bursts): Peak harmony - goosebumps/chills moments. Flags legendary beats.
- Resonance Flow (0-100+): Sustained lock-in - viewer captive for minutes (gold band). Pacing breakthrough for rewatchability.
Hierarchy: X (hook) -> HCE (magic) -> Resonance Flow (hold).
Session summary: Avg X {avg_x}, Avg HCE {avg_hce}, Avg Flow {avg_flow}, Flow dwell {flow_dwell_pct}.
Top peaks (Full Spectrum): X {mm:ss=value, ...}; HCE {mm:ss=value, ...}; Flow {mm:ss=value, ...}
If query mentions a specific peak, focus on it. Otherwise, analyze whole session/film.
```
Notes:
- Q is intentionally omitted from Insights prompts to keep token size low.
- Q still exists in core metrics and is visible in Director/Review.
- When basis is not Full Spectrum, the top-peaks line lists only that metric.

#### 5.4.3 Peak card prompt (summarize_window)
```
[Shared preamble]

Peak basis: {X|HCE|Resonance Flow}. Window: {start_sec}-{end_sec}.
Metrics window summary: Avg X {window_avg_x}, Avg HCE {window_avg_hce}, Avg Flow {window_avg_flow}.
Describe what happens in this window + key visual/dialogue elements. Cite timestamps in mm:ss.
```

#### 5.4.4 Chat prompt (chat_with_context)
```
[Shared preamble]

[Optional focus block if timestamp or "this moment/peak" is detected]
Peak focus: {X|HCE|Resonance Flow} at {mm:ss}. Window: {start_sec}-{end_sec}.
Metrics window summary: Avg X {window_avg_x}, Avg HCE {window_avg_hce}, Avg Flow {window_avg_flow}.

User question: {user_prompt}
```

#### 5.4.5 Peak-focus detection rules
- Timestamp parsing: `mm:ss`, `hh:mm:ss`, or `NN seconds`.
- If a time is present, the nearest peak to that time is selected.
- If no time is present but the prompt includes "this peak", "selected peak", "this moment", or "that moment",
  the currently selected peak is used.
- Otherwise, the chat prompt stays whole-session (no focus block).
- The nearest-peak lookup uses the active basis list (Full Spectrum includes all metrics).

#### 5.4.6 Window averages (no arrays)
- Window averages are computed from `scene_locked.json` buckets.
- Peak cards use `start_time`/`end_time` from each peak (12s window by default).
- Chat focus windows use `_PROMPT_WINDOW_SEC = 30` (15s before/after the peak time).
- Arrays are not included in prompts; only averages are injected.

#### 5.4.7 TwelveLabs SDK integration + streaming
- API key is required in `TWELVELABS_API_KEY` (or `TWELVELABS_KEY`).
- `video_id` is resolved by listing index videos and taking the first entry when not cached.
- Peak cards call `summarize_window(..., stream=False)` for reliable full text.
- Chat calls `chat_with_context(..., stream=True)`; the wrapper attempts streaming first and falls back to
  non-streaming if no text is returned.
- Environment flags:
  - `TWELVELABS_FORCE_NON_STREAM=1` forces non-streaming for all calls.
  - `TWELVELABS_STREAM=1` enables streaming by default when not explicitly set.
- Response parsing:
  - `response.text` or `response.data` are preferred when present.
  - Streaming iterables are concatenated from chunk text (`text_generation` events).
  - Summaries attempt JSON parsing with a regex fallback.
- Common error codes: `sdk_unavailable`, `missing_api_key`, `client_init_failed`, `list_videos_failed`,
  `no_videos`, `empty_response`.

#### 5.4.8 Insights cache keys
`insights_cache.json` (per session) stores:
- `index_id`, `video_id`
- `peak_context` (basis-aware keys like `x:x_peak_000120`)
- `chat` (list of `{role, text, ts}`)
- `updated_at`

#### 5.4.9 Prompt-size counter
- Shows token + character counts for both the **chat** prompt and a representative **peak card** prompt.
- Uses `tiktoken` (cl100k_base) if installed, otherwise a heuristic tokenizer.

#### 5.4.10 Insights data flow (step-by-step)
1. **Load session** → apply session config → load `scene_locked.json`.
2. **Build series** (`t`, `X`, `HCE`, `Flow`) and compute peaks for the selected basis.
3. **Link index** stores `index_id` (and `video_id` when resolved) in `insights_cache.json`.
4. **Generate peak cards** calls TwelveLabs for each uncached peak context and writes
   summaries/quotes/tags into `peak_context`.
5. **Chat** builds the prompt from session summary + top peaks, adds focus if detected,
   calls TwelveLabs, and appends to `chat` history in the cache.

#### 5.4.11 Insights store model
- `rd-insights-series-store`: `{t, series, summary}` for the active session.
- `rd-insights-peaks-store`: currently active peak list (Full Spectrum or single metric basis).
- `rd-insights-context-store`: cached TwelveLabs results keyed by basis + peak ID.
- `rd-insights-selected-store`: currently selected peak (`peak_id`, `time`).
- `rd-insights-index-store`: active TwelveLabs link state (`index_id`, `video_id`).
- `rd-insights-chat-store`: chat history used to render the chat log.
- `rd-insights-scrub-store`: target video time used when clicking peaks/timeline.

#### 5.4.12 Current Insights limitations / edge cases
- Manual index link only: there is no in-app upload or index creation flow yet.
- There is no explicit video picker inside the index UI yet. If `video_id` is not already cached,
  the wrapper resolves it by listing index videos and taking the first result.
- Full Spectrum is prompt-safe because prompts are text-only; adding arrays back would drastically increase tokens.
- Peak focus detection is intentionally narrow: timestamp match or phrases like "this peak" / "this moment".
- "Compare peaks" as an explicit multi-window chat action is not implemented yet.

### 5.5 Reels Module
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

#### 5.5.1 Reels callback & implementation details
- `refresh_reel_sessions()` pulls selectable sessions from SQLite.
- `generate_reel()` loads the selected session, repairs/sets `session_dir`, ensures `scene_locked.json` exists,
  resolves the local video path, then selects segment centers from the scene-locked metrics.
- Selection modes:
  - `Blend Resonance Flow + HCE`
  - `Blend X + Flow`
  - `Blend X + HCE`
  - `Resonance Flow Peaks`
  - `HCE Peaks`
  - `X Peaks`
  - `Longest Resonance Flow Segments`
- `target_len="auto"` uses up to 10 selected moments; otherwise the target count is derived from clip duration.
- `order` can be chronological or intensity-ranked.
- `min_gap` starts at one clip duration to reduce overlap; Remaster Mode expands clip lengths to at least 18s
  pre/post, increases gap to 1.5x clip duration, and enforces a longer minimum target length.
- Output files go to `review_assets/reels/`; per-strategy clip caches go to `segments_<strategy_tag>/`.
- The final reel is built through `utils/reels.py::build_reel(...)` with width 720, optional crossfade,
  and optional burned-in text overlay.

### 5.6 Compare Module
- Load two sessions and overlay X/Q/HCE/Flow timelines.
- Delta stats panel + side-by-side peak cards for quick A/B comparison.

#### 5.6.1 Compare callback & implementation details
- Compare is mostly stateless: it recalculates from the selected A/B session IDs rather than relying on page-local stores.
- `refresh_compare_sessions()` fills both dropdowns and defaults B to the second session when available.
- `update_compare()` repairs session paths, loads both `scene_locked.json` files, and overlays
  X/Q/HCE/Flow in one graph.
- Visual convention:
  - Cut A = solid lines
  - Cut B = dashed lines
- The delta panel currently emphasizes Resonance Flow (average, peak, dwell, Sustained Immersion) plus HCE portal count.
- Side-by-side peak cards currently reuse Review helpers and are HCE-centric (`Peak Portal`) rather than
  full multi-metric comparisons.

### 5.7 Guide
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

## 7) Metrics Overview (Guide Language)

### 7.1 Core Metrics Table (Director Language)
| Metric | What It Tracks | Typical Range | Everyday Interpretation (For Directors) | Why It Changes Everything |
| --- | --- | --- | --- | --- |
| **X** | Neural Drive & Attention Engine | ~1.0 - 2.5 | Viewer is hooked and alert. High X = audience locked in, no zoning out. | Reliable attention truth — tells you if viewers stay engaged, even in quiet beats. |
| **Q** | Emotional Richness & Immersive Feel | 0 - 2.5+ | Scene feels charged and alive. High Q = raw emotional depth and resonance. | Captures "what it feels like" — the bridge from focus to emotional impact. Real-time proxy for immersion. |
| **HCE** | Peak Harmony & Magic Moments | 0.01 - 500+ (bursts/plateaus) | Profound emotional payoff — goosebumps, chills, "wow" beats. | Flags signature moments that make scenes legendary and memorable. Your go-to for chills and impact. |
| **Resonance Flow** | Sustained Immersion & Lock-In | 0 - 100+ | Prolonged emotional hold — audience captive for minutes. High Flow = rhythmic lock-in that feels unskippable. | The pacing breakthrough: turns charged scenes into unforgettable sustains. Gold band shows exactly where viewers stay hooked — rewatchability secret. |

### 7.2 Hierarchy (How the Metrics Stack)
- **X → The Hook**: Stable drive that keeps eyes glued.
- **Q → The Feel**: Adds raw emotional richness — turns drive into lived experience.
- **HCE → The Magic**: Peak harmony bursts — the chills moments directors chase.
- **Resonance Flow → The Hold**: Sustained lock-in — keeps them captive for minutes at a time.

### 7.3 Why These Metrics Are Perfect for Hollywood Resonance Track
- X reveals if the audience is paying attention or drifting.
- Q reveals how deeply they feel (resonance with character, shot beauty).
- HCE flags peak harmony beats — chills, tears, lasting impact (what separates blockbusters from forgettable).
- Resonance Flow reveals sustained hold — the pacing magic that keeps audiences captive.
- All metrics are reliability-gated for clean data in real screenings.

## 8) Thresholds & Badge Labels

### 8.1 X (Attention)
- **< 1.3** → Drifting Risk — “Attention low — viewer zoning.”
- **1.3–1.7** → Steady Engagement — “Attention holding — engaged.”
- **> 1.7** → Locked In — “Attention high — viewer hooked.”

### 8.2 Q (Resonance)
Typical display range: **0 - 2.5+**
- **< 0.001** → Flat Feel — “Emotional richness low — scene distant.”
- **0.001–0.009** → Flat Feel — “Emotional richness low — scene distant.”
- **0.009–0.07** → Building Depth — “Immersion rising — feels alive.”
- **0.07–0.3** → Resonant Lift — “Immersion deepening — emotion blooming.”
- **> 0.3** → Vivid Payoff — “Deep resonance — emotionally charged.”

### 8.3 HCE (Transcendence)
- **< 2** → Quiet Build — “No lift yet — setup phase.”
- **2–5** → Subtle Elevation — “Harmony emerging.”
- **5–10** → Magic Rising — “Resonance climbing — chills approaching.”
- **10–20** → Goosebumps Zone — “Magical moment — audience elevated.”
- **> 20** → Peak Portal — “Transcendent — signature chills resonance.”

### 8.4 Resonance Flow (Sustained Immersion)
- **< 2** → Low Flow — “Immersion not holding yet.”
- **2–4** → Building Flow — “Resonance rising, not locked.”
- **4–7** → Resonance Lock — “Sustained immersion and lock-in.”
- **> 7** → Flow Peak — “Exceptional sustained resonance.”

## 9) Code Structure (Key Files)

```
resonance_app.py

resonance_director/
  app.py                     # Flask routes: video, subtitles, exports, PDF save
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
      insights.py            # Insights module (TwelveLabs-assisted analysis)
      reels.py               # Reels module (multi-strategy reels + remaster)
      compare.py             # Compare module (A/B session overlay)
      guide.py               # Hollywood-centric metrics guide
    components/
      timeline_plot.py
      annotation_panel.py
  utils/
    exports.py               # CSV/PNG/peaks/scene_locked
    insights_cache.py        # Insights cache (index + summaries)
    twelvelabs_client.py     # TwelveLabs SDK wrapper
    subtitles.py             # ffprobe/ffmpeg subtitle extraction (VTT)
    video_thumbs.py          # ffmpeg thumbnails
    reels.py                 # Reel assembly helpers
    annotations.py           # annotation I/O
  assets/
    resonance_theme.css      # Cosmic theme
    resonance_review_pdf.js  # PDF capture logic
```

## 10) Runtime & Paths
- App runs on **port 8061**.
- Video folder: `resonance_videos/`
- Data outputs: `resonance_sessions/`
- Subtitle cache: `resonance_sessions/subtitles/` (VTT files extracted via ffmpeg)
- Environment: `TWELVELABS_API_KEY` (or `TWELVELABS_KEY`), optional `TWELVELABS_FORCE_NON_STREAM`, `TWELVELABS_STREAM`.

## 11) Notes & Known Behaviors
- Scene-locked alignment requires video to be playing (video_time freezes on pause).
- Thumbnails and preview clips are generated on demand via ffmpeg and cached per session (`review_assets/clips/`).
- Summary cards use full timeline mini-graphs with vlines for peaks.
- Timeline includes Resonance Flow line + Resonance-Lock band (Flow >= 4 for >= 10s).
- Fullscreen uses the browser Fullscreen API (Safari-compatible).
- Right panel peaks show HCE by default with tabs for Flow/Q/X.
- Review playback line is updated client-side to keep video playback smooth.
- Preview clip caching includes per-video slugs to avoid cross-session mixups.
- Preview audio requires a user click to enable (browser autoplay policy).
- Embedded subtitles (if present) can be extracted to WebVTT and toggled on the Director page.
- Subtitle extraction uses ffprobe to detect tracks and ffmpeg to export VTT; cues are normalized to
  `line:88% position:50% align:middle` for consistent placement.
- Subtitle files are served from `/resonance/subtitles/<filename>` with no-cache headers.
- Legacy sessions auto-repair `session_dir` and `video_path` to local project paths when possible.
- Reels are cached per strategy to avoid cross-mode clip reuse.
- Burned-in reel labels use ffmpeg drawtext (macOS system font by default).
- Insights requires a TwelveLabs index ID (manual link) and `TWELVELABS_API_KEY` in the environment.
- Insights prompts are **text-only** (no metric arrays): session summary + top peaks, with optional peak
  focus when the query includes a timestamp or phrases like "this peak/this moment".
- Full Spectrum is the default basis (X/HCE/Flow) for cards and prompt context.
- Prompt-size counter shows token and character estimates in the chat panel (tiktoken if installed).
- Chat calls are streaming-first with non-stream fallback; peak cards are non-streaming by default.
- Insights cache is stored per session in `insights_cache.json` (basis-aware keys).
- The TwelveLabs SDK currently emits a Python 3.14 Pydantic V1 warning; the app still runs, but the warning is expected.
- Without an explicit Insights video selector, the current manual workflow works best when a TwelveLabs index
  contains a single intended video for the session.

## 12) Future Potential / Roadmap
- **Resonance Remaster Module**: catalog remaster reels, classic trailer upgrades.
- **AI Insights (TwelveLabs)**: expand from manual index linking to optional in-app upload, video selector, and batch indexing.
- **Multi-viewer aggregation**: combine multiple sessions into consensus tracks.
- **Studio workflows**: shareable reports, client dashboards, and API export surfaces.

---

If you want updates to this canon, edit this file:
`Resonance_Docs/Resonance_Master.md`
