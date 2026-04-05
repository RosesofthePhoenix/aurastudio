from __future__ import annotations

from dataclasses import dataclass, field

from resonance_director.app_state import registry as resonance_registry
from resonance_director.engine.muse_stream_manager import MuseStreamManager
from resonance_director.engine.state_engine import StateEngine

from aura_studio.engine import AuraEngine


@dataclass
class AuraServiceRegistry:
    live_engine: StateEngine = field(default_factory=lambda: resonance_registry.state_engine)
    muse_stream_manager: MuseStreamManager = field(default_factory=lambda: resonance_registry.muse_stream_manager)
    aura_engine: AuraEngine = field(init=False)

    def __post_init__(self) -> None:
        self.aura_engine = AuraEngine(self.live_engine, self.muse_stream_manager)


registry = AuraServiceRegistry()
