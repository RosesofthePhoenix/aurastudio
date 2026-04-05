from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, Optional, Tuple

try:
    from twelvelabs import TwelveLabs
except Exception:  # pragma: no cover - runtime dependency check
    TwelveLabs = None


DEFAULT_SUMMARY_PROMPT = (
    "You are analyzing a video segment between {start_sec:.2f}s and {end_sec:.2f}s. "
    "Return a JSON object with keys: summary, quote, quote_time, tags.\n"
    "- summary: 1 concise sentence describing what happens in this segment.\n"
    "- quote: 1 short transcript quote from this segment (empty string if unavailable).\n"
    "- quote_time: timestamp in mm:ss format for the quote (empty string if unavailable).\n"
    "- tags: array of 2-4 short thematic tags.\n"
    "Return ONLY JSON."
)


def _get_client() -> Tuple[Optional[Any], Optional[str]]:
    if TwelveLabs is None:
        return None, "sdk_unavailable"
    api_key = os.getenv("TWELVELABS_API_KEY") or os.getenv("TWELVELABS_KEY")
    if not api_key:
        return None, "missing_api_key"
    try:
        return TwelveLabs(api_key=api_key), None
    except Exception:
        return None, "client_init_failed"


def _env_flag(name: str) -> bool:
    value = (os.getenv(name) or "").strip().lower()
    return value in {"1", "true", "yes", "on"}


def _allow_stream(requested_stream: Optional[bool]) -> bool:
    if _env_flag("TWELVELABS_FORCE_NON_STREAM"):
        return False
    if requested_stream is None:
        return _env_flag("TWELVELABS_STREAM")
    return bool(requested_stream)


def _extract_text(response: Any) -> str:
    if response is None:
        return ""
    if isinstance(response, str):
        return response
    data = getattr(response, "data", None)
    if isinstance(data, str):
        return data
    if data is not None:
        try:
            return json.dumps(data)
        except Exception:
            return str(data)
    text = getattr(response, "text", None)
    if isinstance(text, str):
        return text
    if hasattr(response, "__iter__") and not isinstance(response, (dict, list, tuple, str, bytes)):
        parts = []
        try:
            for chunk in response:
                if isinstance(chunk, str):
                    parts.append(chunk)
                    continue
                event_type = getattr(chunk, "event_type", None)
                chunk_text = getattr(chunk, "text", None)
                if isinstance(event_type, str) and event_type == "text_generation" and isinstance(chunk_text, str):
                    parts.append(chunk_text)
                    continue
                if isinstance(chunk_text, str):
                    parts.append(chunk_text)
                    continue
                if isinstance(chunk, dict):
                    if chunk.get("event_type") == "text_generation" and isinstance(chunk.get("text"), str):
                        parts.append(chunk.get("text"))
                        continue
                    if isinstance(chunk.get("text"), str):
                        parts.append(chunk.get("text"))
                        continue
                    if isinstance(chunk.get("data"), str):
                        parts.append(chunk.get("data"))
                        continue
        except Exception:
            pass
        if parts:
            return "".join(parts)
    return str(response)


def _parse_json_payload(text: str) -> Optional[Dict[str, Any]]:
    if not text:
        return None
    try:
        payload = json.loads(text)
        return payload if isinstance(payload, dict) else None
    except Exception:
        pass
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return None
    try:
        payload = json.loads(match.group(0))
        return payload if isinstance(payload, dict) else None
    except Exception:
        return None


def _resolve_video_id(client: Any, index_id: str) -> Tuple[Optional[str], Optional[str]]:
    if not index_id:
        return None, "missing_index_id"
    try:
        response = client.indexes.videos.list(index_id=index_id)
    except Exception:
        return None, "list_videos_failed"
    data = getattr(response, "data", response)
    if isinstance(data, dict):
        data = data.get("data") or []
    if not data:
        return None, "no_videos"
    if isinstance(data, (list, tuple)):
        video = data[0] if data else None
    else:
        try:
            video = next(iter(data), None)
        except Exception:
            video = None
    if not video:
        return None, "no_videos"
    if isinstance(video, dict):
        return (
            video.get("id")
            or video.get("_id")
            or video.get("video_id")
            or video.get("videoId"),
            None,
        )
    return (
        getattr(video, "id", None)
        or getattr(video, "_id", None)
        or getattr(video, "video_id", None),
        None,
    )


def _run_analyze(
    client: Any,
    index_id: str,
    video_id: Optional[str],
    prompt: str,
    stream: Optional[bool] = None,
) -> Any:
    stream_enabled = _allow_stream(stream)
    if stream_enabled:
        if hasattr(client, "analyze_stream") and video_id:
            try:
                return client.analyze_stream(video_id=video_id, prompt=prompt)
            except Exception:
                pass
        if hasattr(client, "generate_stream"):
            try:
                return client.generate_stream(index_id=index_id, prompt=prompt)
            except Exception:
                pass
    if hasattr(client, "analyze") and video_id:
        try:
            return client.analyze(video_id=video_id, prompt=prompt)
        except Exception:
            pass
    if hasattr(client, "generate"):
        try:
            return client.generate(index_id=index_id, prompt=prompt)
        except TypeError:
            if video_id:
                try:
                    return client.generate(video_id=video_id, prompt=prompt)
                except Exception:
                    return None
        except Exception:
            return None
    return None


def summarize_window(
    index_id: str,
    start_sec: float,
    end_sec: float,
    video_id: Optional[str] = None,
    prompt: Optional[str] = None,
    stream: Optional[bool] = None,
) -> Dict[str, object]:
    client, error = _get_client()
    if error:
        return {"ok": False, "error": error}
    if not video_id:
        video_id, vid_err = _resolve_video_id(client, index_id)
        if vid_err:
            return {"ok": False, "error": vid_err}
    final_prompt = prompt or DEFAULT_SUMMARY_PROMPT.format(start_sec=start_sec, end_sec=end_sec)
    response = _run_analyze(client, index_id, video_id, final_prompt, stream=stream)
    text = _extract_text(response)
    if stream and not text:
        response = _run_analyze(client, index_id, video_id, final_prompt, stream=False)
        text = _extract_text(response)
    payload = _parse_json_payload(text) or {}
    summary = payload.get("summary") if isinstance(payload, dict) else None
    quote = payload.get("quote") if isinstance(payload, dict) else None
    quote_time = payload.get("quote_time") if isinstance(payload, dict) else None
    tags = payload.get("tags") if isinstance(payload, dict) else None
    if not isinstance(tags, list):
        tags = []
    if not summary and text:
        summary = text.strip()
    return {
        "ok": True,
        "video_id": video_id,
        "summary": summary or "",
        "quote": quote or "",
        "quote_time": quote_time or "",
        "tags": tags,
        "raw": text,
    }


def chat_with_context(
    index_id: str,
    prompt: str,
    video_id: Optional[str] = None,
    stream: Optional[bool] = None,
) -> Dict[str, object]:
    client, error = _get_client()
    if error:
        return {"ok": False, "error": error}
    if not video_id:
        video_id, vid_err = _resolve_video_id(client, index_id)
        if vid_err:
            return {"ok": False, "error": vid_err}
    response = _run_analyze(client, index_id, video_id, prompt, stream=stream)
    text = _extract_text(response)
    if stream and not text:
        response = _run_analyze(client, index_id, video_id, prompt, stream=False)
        text = _extract_text(response)
    if not text:
        return {"ok": False, "error": "empty_response", "video_id": video_id}
    return {"ok": True, "video_id": video_id, "text": text}


__all__ = ["summarize_window", "chat_with_context"]
