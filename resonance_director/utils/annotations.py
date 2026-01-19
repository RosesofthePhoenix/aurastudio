from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Dict, List, Optional

from resonance_director import config


def load_annotations() -> List[Dict[str, object]]:
    path = config.RESONANCE_ANNOTATIONS_PATH
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return list(data.get("annotations", []))
    except Exception:
        return []


def append_annotation(entry: Dict[str, object]) -> List[Dict[str, object]]:
    annotations = load_annotations()
    annotations.append(entry)
    payload = {"annotations": annotations}
    path = config.RESONANCE_ANNOTATIONS_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return annotations


def build_annotation(
    note: str,
    t_session: Optional[float],
    video_time: Optional[float],
    metrics: Dict[str, object],
) -> Dict[str, object]:
    return {
        "ts_unix": time.time(),
        "t_session": t_session,
        "video_time": video_time,
        "note": note,
        "x": metrics.get("X"),
        "q": metrics.get("Q_vibe_focus") or metrics.get("Q_abs"),
        "hce": metrics.get("HCE"),
    }


__all__ = ["load_annotations", "append_annotation", "build_annotation"]
