from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Dict, Optional

CACHE_FILENAME = "insights_cache.json"


def _default_cache() -> Dict[str, object]:
    return {
        "index_id": None,
        "video_id": None,
        "peak_context": {},
        "chat": [],
        "updated_at": time.time(),
    }


def cache_path(session_dir: Optional[Path]) -> Optional[Path]:
    if not session_dir:
        return None
    return Path(session_dir) / CACHE_FILENAME


def load_cache(session_dir: Optional[Path]) -> Dict[str, object]:
    path = cache_path(session_dir)
    if not path or not path.exists():
        return _default_cache()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return _default_cache()
    if not isinstance(payload, dict):
        return _default_cache()
    payload.setdefault("index_id", None)
    payload.setdefault("video_id", None)
    payload.setdefault("peak_context", {})
    payload.setdefault("chat", [])
    payload.setdefault("updated_at", time.time())
    return payload


def save_cache(session_dir: Optional[Path], payload: Dict[str, object]) -> None:
    path = cache_path(session_dir)
    if not path:
        return
    payload = dict(payload or {})
    payload["updated_at"] = time.time()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


__all__ = ["cache_path", "load_cache", "save_cache"]
