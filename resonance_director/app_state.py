"""Centralized service registry for Resonance Director."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from resonance_director.engine.muse_stream_manager import MuseStreamManager
from resonance_director.engine.state_engine import StateEngine


@dataclass
class PlaybackState:
    video_path: Optional[Path] = None
    video_mimetype: Optional[str] = None


@dataclass
class ServiceRegistry:
    state_engine: StateEngine = field(default_factory=StateEngine)
    muse_stream_manager: MuseStreamManager = field(default_factory=MuseStreamManager)
    playback_state: PlaybackState = field(default_factory=PlaybackState)


registry = ServiceRegistry()


def get_registry() -> ServiceRegistry:
    """Return the shared registry instance."""
    return registry


__all__ = ["PlaybackState", "ServiceRegistry", "registry", "get_registry"]
