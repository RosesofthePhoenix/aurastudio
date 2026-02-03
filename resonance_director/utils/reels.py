from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

from resonance_director.utils.video_thumbs import generate_clip


def _probe_duration(path: Path) -> Optional[float]:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe or not path.exists():
        return None
    cmd = [
        ffprobe,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=nw=1:nk=1",
        str(path),
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            return None
        return float(result.stdout.strip())
    except Exception:
        return None


def _ensure_segments(segments: Iterable[Tuple[float, float]]) -> List[Tuple[float, float]]:
    clean: List[Tuple[float, float]] = []
    for start, duration in segments:
        if duration <= 0:
            continue
        clean.append((max(0.0, float(start)), float(duration)))
    return clean


def build_reel(
    video_path: Path,
    segments: Iterable[Tuple[float, float]],
    out_path: Path,
    clip_dir: Path,
    width: int = 720,
    crossfade_sec: float = 0.6,
    text_overlay: Optional[str] = None,
) -> bool:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg or not video_path.exists():
        return False
    clip_dir.mkdir(parents=True, exist_ok=True)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    segments_clean = _ensure_segments(segments)
    if not segments_clean:
        return False

    clip_paths: List[Path] = []
    for idx, (start, duration) in enumerate(segments_clean):
        clip_path = clip_dir / f"reel_seg_{idx:02d}.mp4"
        if not clip_path.exists():
            generate_clip(video_path, clip_path, start, duration, width=width)
        if clip_path.exists():
            clip_paths.append(clip_path)

    if not clip_paths:
        return False
    if len(clip_paths) == 1:
        shutil.copy(clip_paths[0], out_path)
        return out_path.exists()

    if crossfade_sec > 0.0:
        durations = [(_probe_duration(p) or 0.0) for p in clip_paths]
        if any(d <= 0 for d in durations):
            crossfade_sec = 0.0

    input_args: List[str] = []
    for path in clip_paths:
        input_args.extend(["-i", str(path)])

    def _build_drawtext(text: str) -> str:
        safe_text = text.replace(":", "\\:").replace("'", "\\'")
        font_path = "/System/Library/Fonts/SFNS.ttf"
        return (
            "drawtext="
            f"fontfile={font_path}:"
            f"text='{safe_text}':"
            "x=24:y=24:"
            "fontsize=24:"
            "fontcolor=white:"
            "box=1:"
            "boxcolor=black@0.45:"
            "boxborderw=10"
        )

    drawtext = _build_drawtext(text_overlay) if text_overlay else None

    if crossfade_sec <= 0.0:
        filter_complex = f"concat=n={len(clip_paths)}:v=1:a=1[outv][outa]"
        if drawtext:
            filter_complex = f"{filter_complex};[outv]{drawtext}[outv_txt]"
        cmd = [
            ffmpeg,
            "-y",
            *input_args,
            "-filter_complex",
            filter_complex,
            "-map",
            "[outv_txt]" if drawtext else "[outv]",
            "-map",
            "[outa]",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "23",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-movflags",
            "+faststart",
            str(out_path),
        ]
        try:
            subprocess.run(cmd, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            return False
        return out_path.exists()

    # Crossfade chain
    fade = float(crossfade_sec)
    v_label = "0:v"
    a_label = "0:a"
    filter_parts: List[str] = []
    cumulative = 0.0
    for idx in range(1, len(clip_paths)):
        cumulative += durations[idx - 1]
        offset = max(0.0, cumulative - fade * idx)
        v_out = f"v{idx}"
        a_out = f"a{idx}"
        filter_parts.append(
            f"[{v_label}][{idx}:v]xfade=transition=fade:duration={fade:.2f}:offset={offset:.2f}[{v_out}]"
        )
        filter_parts.append(
            f"[{a_label}][{idx}:a]acrossfade=d={fade:.2f}[{a_out}]"
        )
        v_label = v_out
        a_label = a_out

    filter_complex = ";".join(filter_parts)
    if drawtext:
        filter_complex = f"{filter_complex};[{v_label}]{drawtext}[vtxt]"
        v_label = "vtxt"
    cmd = [
        ffmpeg,
        "-y",
        *input_args,
        "-filter_complex",
        filter_complex,
        "-map",
        f"[{v_label}]",
        "-map",
        f"[{a_label}]",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "23",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
        str(out_path),
    ]
    try:
        subprocess.run(cmd, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        return False
    return out_path.exists()


__all__ = ["build_reel"]
