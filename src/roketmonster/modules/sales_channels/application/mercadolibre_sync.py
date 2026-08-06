"""Configuración del caso de uso Mercado Libre."""

from __future__ import annotations

from roketmonster.modules.orders.application.repositories import OrderRepository
from roketmonster.modules.sales_channels.application.services import SalesChannelSyncService
from roketmonster.modules.sales_channels.infrastructure.mercadolibre import MercadoLibreAdapter


class MercadoLibreSyncService(SalesChannelSyncService):
    def __init__(self, adapter: MercadoLibreAdapter, repository: OrderRepository):
        super().__init__(adapter, repository)
        self._mercadolibre = adapter

    def configure(self, client_id: str, client_secret: str, redirect_uri: str) -> None:
        self._mercadolibre.configure(client_id, client_secret, redirect_uri)

    def begin_authorization(self) -> str:
        return self._mercadolibre.begin_authorization()

    def complete_authorization(self, callback_url: str) -> str:
        return self._mercadolibre.complete_authorization(callback_url)

    def disconnect(self) -> None:
        self._mercadolibre.disconnect()

    def clear_configuration(self) -> None:
        self._mercadolibre.clear_configuration()
