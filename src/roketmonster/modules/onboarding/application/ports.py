"""Contratos mínimos requeridos por el asistente inicial."""

from __future__ import annotations

from typing import Protocol

from roketmonster.modules.sync_hub.domain.models import ChannelSyncRun


class ChannelReadinessSource(Protocol):
    @property
    def channel_names(self) -> list[str]: ...

    def latest_runs(self) -> dict[str, ChannelSyncRun]: ...
