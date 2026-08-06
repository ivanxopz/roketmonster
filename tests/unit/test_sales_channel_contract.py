import unittest

from roketmonster.modules.sales_channels.application.ports import (
    ConnectionCheck,
    OrderPage,
    SalesChannelAdapter,
)
from tests.unit.test_orders import create_order


class FakeSalesChannel(SalesChannelAdapter):
    @property
    def channel_name(self) -> str:
        return "fake"

    async def test_connection(self) -> ConnectionCheck:
        return ConnectionCheck(connected=True, message="ok")

    async def fetch_orders(self, *, updated_since=None, cursor=None) -> OrderPage:
        return OrderPage(orders=[create_order()])

    async def fetch_order(self, source_order_id: str):
        return create_order() if source_order_id == "ORDER-1" else None


class SalesChannelContractTests(unittest.IsolatedAsyncioTestCase):
    async def test_adapter_returns_normalized_order(self):
        page = await FakeSalesChannel().fetch_orders()

        self.assertEqual(len(page.orders), 1)
        self.assertEqual(page.orders[0].items[0].quantity, 2)

    async def test_documents_are_optional(self):
        documents = await FakeSalesChannel().fetch_documents("ORDER-1")

        self.assertEqual(documents, [])


if __name__ == "__main__":
    unittest.main()
