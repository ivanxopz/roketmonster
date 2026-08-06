"""Configuración del caso de uso Tiendanube."""

from __future__ import annotations

from roketmonster.modules.orders.application.repositories import OrderRepository
from roketmonster.modules.sales_channels.application.services import SalesChannelSyncService
from roketmonster.modules.sales_channels.infrastructure.tiendanube import TiendanubeAdapter


class TiendanubeSyncService(SalesChannelSyncService):
    def __init__(self, adapter: TiendanubeAdapter, repository: OrderRepository):
        super().__init__(adapter, repository)
        self._tiendanube = adapter

    def configure(self, client_id: str, client_secret: str, redirect_uri: str) -> None:
        self._tiendanube.configure(client_id, client_secret, redirect_uri)

    def begin_authorization(self) -> str:
        return self._tiendanube.begin_authorization()

    def complete_authorization(self, callback_url: str) -> str:
        return self._tiendanube.complete_authorization(callback_url)

    def disconnect(self) -> None:
        self._tiendanube.disconnect()

    def clear_configuration(self) -> None:
        self._tiendanube.clear_configuration()
