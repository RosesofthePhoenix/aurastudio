# Changelog

All notable changes to this project will be documented in this file.

## [2.1.0] - 2026-02-01

### Added
- Resonance Studio suite branding + Home portal layout.
- Reels strategies: X Peaks, Blend X + Flow, Blend X + HCE.
- Reels Auto target length and Remaster Mode.
- Optional burned‑in reel labels (ffmpeg drawtext).
- Reel strategy badge in UI.

### Changed
- Navigation labels to module-style naming (Director/Review/Reels/Compare).
- Review playback smoothing (reduced server‑side updates while playing).

## [2.0.0] - 2026-01-29

### Added
- Resonance Flow metric end‑to‑end (compute, store, display, export).
- Flow line + Resonance‑Lock band on timelines (Playback + Review).
- Review Flow analysis (Flow peaks, dwell %, longest segment, sustained immersion score).
- Flow tab in Review peaks panel.
- Resonance Reels page with “Generate Chills Reel” (Flow/HCE‑based selection).
- Compare Cuts page (session overlays + delta stats).
- Interactive Guide badges with animated demo graph.
- Session preview panel with cover thumbnail + key stats.
- Hover video preview clips on peak cards (15–30s) + preview audio toggle.

### Changed
- Q display range updated to 0–2.5+.
- HCE visual palette shifted to a whiter gold (#fff2d6) for clarity vs Flow.
- Exports include Resonance Flow in CSV/PNG/scene‑locked aggregates.
- Timeline graphs updated to include Resonance Flow across views.

### Fixed
- Legacy session path repair for preview clips and video sources.
- Preview clip caching uses per‑video slugs to avoid cross‑session mixups.

## [1.1.0] - 2026-01-23

### Added
- Hover video previews on Review peak thumbnails (15–30s clips).
- Preview audio toggle (click once to enable audio on hover).
- Session preview panel with cover thumbnail + key stats.

### Fixed
- Legacy session path recovery for review previews.
