"""Configuración del caso de uso Shopify."""

from __future__ import annotations

from roketmonster.modules.orders.application.repositories import OrderRepository
from roketmonster.modules.sales_channels.application.services import SalesChannelSyncService
from roketmonster.modules.sales_channels.infrastructure.shopify import ShopifyAdapter


class ShopifySyncService(SalesChannelSyncService):
    def __init__(self, adapter: ShopifyAdapter, repository: OrderRepository):
        super().__init__(adapter, repository)
        self._shopify = adapter

    def configure(self, shop_domain: str, access_token: str) -> None:
        self._shopify.configure(shop_domain, access_token)

    def disconnect(self) -> None:
        self._shopify.disconnect()

    def configured_shop(self) -> str | None:
        return self._shopify.configured_shop()
