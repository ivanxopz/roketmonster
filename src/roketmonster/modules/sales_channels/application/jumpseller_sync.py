"""Configuración del caso de uso Jumpseller."""

from __future__ import annotations

from roketmonster.modules.orders.application.repositories import OrderRepository
from roketmonster.modules.sales_channels.application.services import SalesChannelSyncService
from roketmonster.modules.sales_channels.infrastructure.jumpseller import JumpsellerAdapter


class JumpsellerSyncService(SalesChannelSyncService):
    def __init__(self, adapter: JumpsellerAdapter, repository: OrderRepository):
        super().__init__(adapter, repository)
        self._jumpseller = adapter

    def configure(self, client_id: str, client_secret: str, redirect_uri: str) -> None:
        self._jumpseller.configure(client_id, client_secret, redirect_uri)

    def begin_authorization(self) -> str:
        return self._jumpseller.begin_authorization()

    def complete_authorization(self, callback_url: str) -> str:
        return self._jumpseller.complete_authorization(callback_url)

    def disconnect(self) -> None:
        self._jumpseller.disconnect()

    def clear_configuration(self) -> None:
        self._jumpseller.clear_configuration()
