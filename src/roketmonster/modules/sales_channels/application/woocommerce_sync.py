"""Configuración del caso de uso WooCommerce."""

from __future__ import annotations

from roketmonster.modules.orders.application.repositories import OrderRepository
from roketmonster.modules.sales_channels.application.services import SalesChannelSyncService
from roketmonster.modules.sales_channels.infrastructure.woocommerce import WooCommerceAdapter


class WooCommerceSyncService(SalesChannelSyncService):
    def __init__(self, adapter: WooCommerceAdapter, repository: OrderRepository):
        super().__init__(adapter, repository)
        self._woocommerce = adapter

    def configure(self, site_url: str, consumer_key: str, consumer_secret: str) -> None:
        self._woocommerce.configure(site_url, consumer_key, consumer_secret)

    def disconnect(self) -> None:
        self._woocommerce.disconnect()

    def configured_site(self) -> str | None:
        return self._woocommerce.configured_site()
