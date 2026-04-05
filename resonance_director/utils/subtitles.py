from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Optional

from resonance_director import config

CUE_LINE_PERCENT = "88%"


def _slugify(value: str) -> str:
    safe = re.sub(r"[^a-z0-9]+", "-", value.lower())
    return safe.strip("-") or "subtitle"


def _probe_subtitles(video_path: Path) -> bool:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe or not video_path.exists():
        return False
    cmd = [
        ffprobe,
        "-v",
        "error",
        "-select_streams",
        "s",
        "-show_entries",
        "stream=index,codec_name:stream_tags=language",
        "-of",
        "json",
        str(video_path),
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            return False
        payload = json.loads(result.stdout or "{}")
        streams = payload.get("streams") or []
        return bool(streams)
    except Exception:
        return False


def _normalize_vtt(path: Path) -> None:
    try:
        raw_text = path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return
    lines = raw_text.splitlines()
    if not lines:
        return
    updated: list[str] = []
    changed = False
    for line in lines:
        if "-->" not in line:
            updated.append(line)
            continue
        start, end_block = line.split("-->", 1)
        start = start.strip()
        end_block = end_block.strip()
        if not start or not end_block:
            updated.append(line)
            continue
        tokens = end_block.split()
        if not tokens:
            updated.append(line)
            continue
        end_ts = tokens[0]
        settings = [
            token
            for token in tokens[1:]
            if not token.startswith(("line:", "position:", "align:"))
        ]
        settings.extend(
            [
                f"line:{CUE_LINE_PERCENT}",
                "position:50%",
                "align:middle",
            ]
        )
        rebuilt = f"{start} --> {end_ts}"
        if settings:
            rebuilt = f"{rebuilt} {' '.join(settings)}"
        updated.append(rebuilt)
        if rebuilt != line:
            changed = True
    if not changed:
        return
    path.write_text("\n".join(updated).rstrip() + "\n", encoding="utf-8")


def ensure_subtitle_vtt(video_path: Path) -> Optional[Path]:
    if not video_path or not video_path.exists():
        return None
    if not _probe_subtitles(video_path):
        return None
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return None
    slug = _slugify(video_path.stem)
    out_path = config.RESONANCE_SUBTITLE_DIR / f"{slug}.vtt"
    if out_path.exists():
        _normalize_vtt(out_path)
        return out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg,
        "-y",
        "-i",
        str(video_path),
        "-map",
        "0:s:0",
        "-c:s",
        "webvtt",
        str(out_path),
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            return None
    except Exception:
        return None
    if out_path.exists():
        _normalize_vtt(out_path)
        return out_path
    return None


__all__ = ["ensure_subtitle_vtt"]
