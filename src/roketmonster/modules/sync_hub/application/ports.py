"""Contrato de persistencia para ejecuciones multicanal."""

from __future__ import annotations

from abc import ABC, abstractmethod

from roketmonster.modules.sync_hub.domain.models import ChannelSyncRun


class SyncRunRepository(ABC):
    @abstractmethod
    def add(self, run: ChannelSyncRun) -> int:
        """Registra una ejecución y devuelve su identidad."""

    @abstractmethod
    def latest_by_channel(self) -> dict[str, ChannelSyncRun]:
        """Devuelve la ejecución más reciente de cada canal."""
