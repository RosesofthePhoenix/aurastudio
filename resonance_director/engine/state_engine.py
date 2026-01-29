"""Live LSL pipeline for Resonance Director (X/Q/HCE)."""

from __future__ import annotations

import json
import threading
import time
from collections import deque
from pathlib import Path
from typing import Deque, Dict, List, Optional

from pylsl import StreamInlet

from resonance_director import config
from resonance_director.engine import cortex_core, lsl_client, storage
from resonance_director.engine.cortex_core import (
    build_state_packet,
    compute_step_if_ready,
    init_cortex_state,
    process_lsl_samples,
)


class StateEngine:
    """Attach to LSL, maintain rolling state, and optionally emit NDJSON."""

    def __init__(self, history_len: int = 900) -> None:
        config.ensure_required_paths()
        self._history: Deque[Dict[str, object]] = deque(maxlen=history_len)
        self._latest: Optional[Dict[str, object]] = None
        self._inlet: Optional[StreamInlet] = None
        self._inlet_info: Optional[object] = None
        self._stream_name: Optional[str] = None
        self._stream_type: Optional[str] = None
        self._channel_count: Optional[int] = None
        self._nominal_srate: Optional[float] = None
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._running = False
        self._stream_alive = False
        self._last_sample_ts_unix: Optional[float] = None
        self._emit_ndjson = True
        self._ndjson_path: Path = config.RESONANCE_STATE_STREAM_PATH
        self._lock = threading.Lock()
        self._samples_received_total: int = 0
        self._samples_received_since_tick: int = 0
        self._samples_received_last_interval: int = 0
        self._history_ring = {
            "t": deque(maxlen=history_len),
            "ts_unix": deque(maxlen=history_len),
            "X": deque(maxlen=history_len),
            "Flow": deque(maxlen=history_len),
            "HCE": deque(maxlen=history_len),
            "Q_abs": deque(maxlen=history_len),
            "Q_vibe": deque(maxlen=history_len),
            "Q_vibe_focus": deque(maxlen=history_len),
            "Q_abs_raw": deque(maxlen=history_len),
            "Q_vibe_raw": deque(maxlen=history_len),
            "Q_vibe_focus_raw": deque(maxlen=history_len),
            "HCE_raw": deque(maxlen=history_len),
            "valid": deque(maxlen=history_len),
            "quality_conf": deque(maxlen=history_len),
            "reason_codes": deque(maxlen=history_len),
            "video_time": deque(maxlen=history_len),
            "video_active": deque(maxlen=history_len),
        }
        self._reliability_pct: Optional[float] = None
        self._baseline_status: Dict[str, object] = {}
        profile = self._load_profile()
        baseline_path = profile.get("baseline_path", str(config.BASELINE_DEFAULT_PATH))
        self._init_cortex_with_baseline(baseline_path)
        self._ch_labels: List[str] = []
        self._session_id: Optional[str] = None
        self._profile_path = str(config.RESONANCE_PROFILE_DIR / f"{config.DEFAULT_PROFILE}.json")
        self._video_time: Optional[float] = None
        self._video_active: bool = False
        self._video_ready_state: Optional[int] = None
        self._video_log_remaining: int = 6
        self._video_log_last_state: Optional[bool] = None
        self._video_log_last_ts: float = 0.0

    # Public API
    def start(self, start_session: bool = True) -> None:
        if self._running:
            return
        with self._lock:
            profile = self._load_profile()
            baseline_path = profile.get("baseline_path", str(config.BASELINE_DEFAULT_PATH))
            self._init_cortex_with_baseline(baseline_path)
        if start_session:
            self._ensure_session_started()
            self._emit_ndjson = True
        else:
            self._emit_ndjson = False
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        self._running = True

    def stop(self) -> None:
        if not self._running:
            return
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=2.0)
        with self._lock:
            self._running = False
            self._stream_alive = False
            self._inlet = None
            self._inlet_info = None
            self._end_session_if_any()

    def set_emit_ndjson(self, enabled: bool) -> None:
        self._emit_ndjson = bool(enabled)

    def update_video_state(self, current_time: Optional[object], paused: Optional[object], ready_state: Optional[object]) -> None:
        """Update current playback timing from the video player."""
        with self._lock:
            if ready_state is not None:
                try:
                    self._video_ready_state = int(ready_state)
                except Exception:
                    self._video_ready_state = None
            is_paused = bool(paused) if paused is not None else True
            if not is_paused and current_time is not None:
                try:
                    self._video_time = float(current_time)
                except Exception:
                    pass
                self._video_active = True
            else:
                self._video_active = False

    def begin_session(
        self,
        session_dir: Path,
        video_name: str,
        session_number: int,
        video_path: Optional[Path] = None,
    ) -> Optional[str]:
        """Start a new tracked session and point NDJSON outputs to the session directory."""
        with self._lock:
            self._end_session_if_any()
            config.set_session_dir(session_dir)
            self._ndjson_path = config.RESONANCE_STATE_STREAM_PATH
            self._emit_ndjson = True
            self._reset_history()
            profile = self._load_profile()
            muse_address = profile.get("muse_address", "")
            lsl_name = self._stream_name or None
            try:
                self._session_id = storage.start_session(
                    profile_path=self._profile_path,
                    muse_address=muse_address,
                    lsl_stream_name=lsl_name,
                    ndjson_path=str(config.RESONANCE_STATE_STREAM_PATH),
                    video_path=str(video_path) if video_path else None,
                    video_name=video_name,
                    session_dir=str(session_dir),
                    session_number=session_number,
                )
            except Exception:
                self._session_id = None
            return self._session_id

    def get_latest(self) -> Optional[Dict[str, object]]:
        with self._lock:
            return dict(self._latest) if self._latest else None

    def get_session_id(self) -> Optional[str]:
        with self._lock:
            return self._session_id

    def get_status(self) -> Dict[str, object]:
        with self._lock:
            now = time.time()
            age = (now - self._last_sample_ts_unix) if self._last_sample_ts_unix else None
            return {
                "running": self._running,
                "stream_alive": self._stream_alive,
                "last_sample_age_s": age,
                "last_sample_ts_unix": self._last_sample_ts_unix,
                "samples_received_total": self._samples_received_total,
                "samples_received_last_interval": self._samples_received_last_interval,
                "inlet_info": self._summarize_inlet(self._inlet_info),
                "reliability_pct": self._reliability_pct,
                "latest_snapshot": dict(self._latest) if self._latest else None,
                "history_len": len(self._history_ring["valid"]),
                "emit_ndjson": self._emit_ndjson,
                "baseline_loaded": self._baseline_status.get("baseline_loaded") if self._baseline_status else None,
                "baseline_path_used": self._baseline_status.get("baseline_path_used") if self._baseline_status else None,
                "baseline_warning": self._baseline_status.get("baseline_warning") if self._baseline_status else None,
                "baseline_version": self._baseline_status.get("baseline_version") if self._baseline_status else None,
            }

    def get_history(self) -> Dict[str, List[object]]:
        """Return a copy of rolling history arrays for plotting."""
        with self._lock:
            return {k: list(v) for k, v in self._history_ring.items()}

    # Internal
    def _run(self) -> None:
        next_emit = time.time()
        while not self._stop_event.is_set():
            inlet = self._ensure_inlet()
            if inlet is not None:
                try:
                    samples, ts = inlet.pull_chunk(timeout=0.0)
                except Exception:
                    samples, ts = [], []
                if samples:
                    now_sample = time.time()
                    with self._lock:
                        self._last_sample_ts_unix = now_sample
                        self._stream_alive = True
                        self._samples_received_total += len(samples)
                        self._samples_received_since_tick += len(samples)
                    process_lsl_samples(
                        self._cortex_state,
                        samples=samples,
                        lsl_timestamps=ts,
                        fs=self._nominal_srate or 0,
                        ch_names=self._ch_labels or None,
                    )
                self._update_alive_flag()
            else:
                self._update_alive_flag()

            now = time.time()
            if now >= next_emit:
                next_emit = now + 1.0
                with self._lock:
                    self._samples_received_last_interval = self._samples_received_since_tick
                    self._samples_received_since_tick = 0
                snapshot = compute_step_if_ready(self._cortex_state, now_s=now)
                if snapshot:
                    self._attach_video_state(snapshot)
                    with self._lock:
                        self._latest = snapshot
                        self._baseline_status = self._capture_baseline_status(snapshot.get("meta"))
                        self._append_history(snapshot)
                        self._reliability_pct = self._compute_reliability_pct()
                    if self._emit_ndjson:
                        self._append_ndjson(snapshot)
                    try:
                        self._append_state_summary(snapshot, now)
                    except Exception:
                        pass
            time.sleep(0.005)

        # Cleanup
        try:
            if self._inlet:
                self._inlet.close_stream()
        except Exception:
            pass

    def _ensure_inlet(self) -> Optional[StreamInlet]:
        if self._inlet:
            return self._inlet
        preferred_name = self._get_preferred_stream_name()
        inlet, info = lsl_client.resolve_preferred_stream(preferred_name=preferred_name, timeout=2.0)
        if inlet:
            with self._lock:
                self._inlet = inlet
                self._inlet_info = info
                self._stream_name = info.name() if hasattr(info, "name") else None
                self._stream_type = info.type() if hasattr(info, "type") else None
                self._channel_count = info.channel_count() if hasattr(info, "channel_count") else None
                self._nominal_srate = info.nominal_srate() if hasattr(info, "nominal_srate") else None
                self._ch_labels = self._get_channel_labels(info)
        return inlet

    def _update_alive_flag(self) -> None:
        with self._lock:
            if self._last_sample_ts_unix is None:
                self._stream_alive = False
                return
            age = time.time() - self._last_sample_ts_unix
            self._stream_alive = age <= 2.5

    @staticmethod
    def _get_preferred_stream_name() -> Optional[str]:
        try:
            profile_path = config.RESONANCE_PROFILE_DIR / f"{config.DEFAULT_PROFILE}.json"
            with profile_path.open("r", encoding="utf-8") as f:
                data = json.load(f)
            preferred = data.get("preferred_lsl_stream_name")
            if preferred:
                return str(preferred)
        except Exception:
            return None
        return None

    def _append_ndjson(self, snapshot: Dict[str, object]) -> None:
        try:
            packet = build_state_packet(snapshot)
            self._ndjson_path.parent.mkdir(parents=True, exist_ok=True)
            with self._ndjson_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(packet) + "\n")
            self._debug_log_video(packet)
        except Exception:
            pass

    def _append_state_summary(self, snapshot: Dict[str, object], now_s: float) -> None:
        session_id = self.get_session_id()
        if not session_id:
            return
        rel_sec = snapshot.get("t_session")
        x = snapshot.get("X")
        q = snapshot.get("Q_abs_raw") or snapshot.get("Q_vibe_focus_raw") or snapshot.get("Q_vibe_raw")
        raw_block = snapshot.get("raw") or {}
        hce = raw_block.get("HCE_raw") if isinstance(raw_block, dict) else snapshot.get("HCE_raw")
        if hce is None:
            hce = snapshot.get("HCE")
        flow = snapshot.get("Flow")
        valid = bool((snapshot.get("reliability") or {}).get("valid", False))
        storage.insert_state_summary(
            session_id=session_id,
            ts=now_s,
            rel_sec=rel_sec if rel_sec is not None else 0.0,
            x=x,
            q=q,
            hce=hce,
            flow=flow,
            valid=valid,
        )

    def _append_history(self, snapshot: Dict[str, object]) -> None:
        """Append snapshot fields to rolling history for UI."""
        self._history_ring["t"].append(snapshot.get("t_session"))
        self._history_ring["ts_unix"].append(snapshot.get("ts_unix"))
        self._history_ring["X"].append(snapshot.get("X"))
        self._history_ring["Flow"].append(snapshot.get("Flow"))
        self._history_ring["HCE"].append(snapshot.get("HCE"))
        self._history_ring["Q_abs"].append(snapshot.get("Q_abs"))
        self._history_ring["Q_vibe"].append(snapshot.get("Q_vibe"))
        self._history_ring["Q_vibe_focus"].append(snapshot.get("Q_vibe_focus"))
        self._history_ring["Q_abs_raw"].append(snapshot.get("Q_abs_raw"))
        self._history_ring["Q_vibe_raw"].append(snapshot.get("Q_vibe_raw"))
        self._history_ring["Q_vibe_focus_raw"].append(snapshot.get("Q_vibe_focus_raw"))
        raw = snapshot.get("raw") or {}
        self._history_ring["HCE_raw"].append(raw.get("HCE_raw") if raw else snapshot.get("HCE_raw"))
        reliability = snapshot.get("reliability") or {}
        self._history_ring["valid"].append(reliability.get("valid"))
        self._history_ring["quality_conf"].append(reliability.get("quality_conf"))
        self._history_ring["reason_codes"].append(reliability.get("reason_codes"))
        self._history_ring["video_time"].append(snapshot.get("video_time"))
        self._history_ring["video_active"].append(snapshot.get("video_active"))

    def _reset_history(self) -> None:
        self._history.clear()
        for key in self._history_ring:
            try:
                self._history_ring[key].clear()
            except Exception:
                pass
        self._latest = None

    def _compute_reliability_pct(self) -> Optional[float]:
        vals = [bool(v) for v in self._history_ring["valid"] if v is not None]
        if not vals:
            return None
        return 100.0 * sum(vals) / float(len(vals))

    def _attach_video_state(self, snapshot: Dict[str, object]) -> None:
        """Attach latest video playback timing to an EEG snapshot."""
        with self._lock:
            snapshot["video_time"] = self._video_time
            snapshot["video_active"] = bool(self._video_active)

    def _debug_log_video(self, packet: Dict[str, object]) -> None:
        if self._video_log_remaining <= 0:
            return
        now = time.time()
        active = bool(packet.get("video_active"))
        should_log = False
        if self._video_log_last_state is None or active != self._video_log_last_state:
            should_log = True
        elif now - self._video_log_last_ts >= 2.5:
            should_log = True
        if not should_log:
            return
        self._video_log_last_state = active
        self._video_log_last_ts = now
        self._video_log_remaining -= 1
        sample = {
            "t_session": packet.get("t_session"),
            "video_time": packet.get("video_time"),
            "video_active": packet.get("video_active"),
            "ready_state": self._video_ready_state,
        }
        print(f"[resonance] scene-lock sample: {json.dumps(sample)}")

    @staticmethod
    def _summarize_inlet(info: Optional[object]) -> Optional[Dict[str, object]]:
        if info is None:
            return None
        try:
            return {
                "name": info.name() if hasattr(info, "name") else None,
                "type": info.type() if hasattr(info, "type") else None,
                "source_id": info.source_id() if hasattr(info, "source_id") else None,
                "uid": info.uid() if hasattr(info, "uid") else None,
                "channel_count": info.channel_count() if hasattr(info, "channel_count") else None,
                "nominal_srate": info.nominal_srate() if hasattr(info, "nominal_srate") else None,
            }
        except Exception:
            return None

    @staticmethod
    def _get_channel_labels(info) -> List[str]:
        labels: List[str] = []
        try:
            ch = info.desc().child("channels").child("channel")
            while ch.name() == "channel":
                lab = ch.child_value("label")
                labels.append(lab)
                ch = ch.next_sibling()
        except Exception:
            pass
        return labels

    def _ensure_session_started(self) -> None:
        if self._session_id:
            return
        profile = self._load_profile()
        muse_address = profile.get("muse_address", "")
        ndjson_path = profile.get("ndjson_state_path", str(config.RESONANCE_STATE_STREAM_PATH))
        lsl_name = self._stream_name or None
        try:
            self._session_id = storage.start_session(
                profile_path=self._profile_path,
                muse_address=muse_address,
                lsl_stream_name=lsl_name,
                ndjson_path=ndjson_path,
                video_path=None,
                video_name="",
                session_dir=str(config.RESONANCE_SESSIONS_CURRENT_DIR),
                session_number=None,
            )
        except Exception:
            self._session_id = None

    def _end_session_if_any(self) -> None:
        if not self._session_id:
            return
        try:
            storage.end_session(self._session_id)
        except Exception:
            pass
        self._session_id = None

    @staticmethod
    def _load_profile() -> dict:
        try:
            with (config.RESONANCE_PROFILE_DIR / f"{config.DEFAULT_PROFILE}.json").open(
                "r", encoding="utf-8"
            ) as f:
                return json.load(f)
        except Exception:
            return {}

    def _init_cortex_with_baseline(self, baseline_path: Optional[str]) -> None:
        """(Re)initialize cortex with the requested baseline path."""
        self._cortex_state = init_cortex_state(baseline_path=baseline_path)
        self._baseline_status = self._capture_baseline_status()
        self._latest = {"meta": dict(self._baseline_status)} if self._baseline_status else None

    @staticmethod
    def _capture_baseline_status(meta: Optional[Dict[str, object]] = None) -> Dict[str, object]:
        """Capture baseline status from snapshot meta or current cortex_core globals."""
        if meta:
            return {
                "baseline_loaded": meta.get("baseline_loaded"),
                "baseline_path_used": meta.get("baseline_path_used"),
                "baseline_warning": meta.get("baseline_warning"),
                "baseline_version": meta.get("baseline_version"),
            }
        return dict(cortex_core.baseline_status())


__all__ = ["StateEngine"]
