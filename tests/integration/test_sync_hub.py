import unittest
from datetime import UTC, datetime
from decimal import Decimal

from roketmonster.infrastructure.database import create_database_engine, create_session_factory
from roketmonster.modules.orders.domain.models import Customer, OrderItem, SalesOrder
from roketmonster.modules.orders.infrastructure.orm import Base
from roketmonster.modules.sales_channels.application.ports import ConnectionCheck
from roketmonster.modules.sales_channels.application.services import (
    ChannelConfirmationRequired,
    ChannelPreview,
)
from roketmonster.modules.sync_hub.application.services import SyncHubService
from roketmonster.modules.sync_hub.domain.models import SyncOperation, SyncRunStatus
from roketmonster.modules.sync_hub.infrastructure.sqlite_repository import (
    SqliteSyncRunRepository,
)


def sales_order(channel: str, identifier: str) -> SalesOrder:
    return SalesOrder(
        source=channel,
        source_order_id=identifier,
        store_id="store-1",
        placed_at=datetime(2026, 8, 6, 12, tzinfo=UTC),
        customer=Customer(name="Cliente"),
        items=[
            OrderItem(
                name="Producto",
                quantity=1,
                unit_price=Decimal("1000"),
                total=Decimal("1000"),
            )
        ],
        currency="CLP",
        subtotal=Decimal("1000"),
        grand_total=Decimal("1000"),
    )


class FakeChannelService:
    def __init__(
        self,
        name: str,
        preview: ChannelPreview | None = None,
        *,
        error: str | None = None,
        commit_error: bool = False,
    ):
        self.name = name
        self.preview_value = preview
        self.error = error
        self.commit_error = commit_error

    def test_connection(self) -> ConnectionCheck:
        if self.error:
            raise RuntimeError(self.error)
        return ConnectionCheck(connected=True, message="Conectado.")

    def preview(self) -> ChannelPreview:
        if self.error:
            raise RuntimeError(self.error)
        if self.preview_value is None:
            return ChannelPreview(channel_name=self.name)
        return self.preview_value

    def commit(self, preview: ChannelPreview, *, confirmed: bool = False) -> list[int]:
        if not confirmed:
            raise ChannelConfirmationRequired("Confirmación requerida.")
        if self.commit_error:
            raise RuntimeError("Fallo local controlado")
        return list(range(1, len(preview.orders) + 1))


class SyncHubTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_database_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.runs = SqliteSyncRunRepository(create_session_factory(self.engine))

    def tearDown(self):
        self.engine.dispose()

    def test_checks_channels_independently_and_persists_latest_result(self):
        service = SyncHubService(
            {
                "Canal A": FakeChannelService("a"),
                "Canal B": FakeChannelService("b", error="No configurado"),
            },
            self.runs,
        )
        results = service.check_all()
        self.assertTrue(results[0].connected)
        self.assertFalse(results[1].connected)
        latest = service.latest_runs()
        self.assertEqual(latest["Canal A"].status, SyncRunStatus.SUCCESS)
        self.assertEqual(latest["Canal B"].status, SyncRunStatus.FAILED)
        self.assertEqual(latest["Canal B"].operation, SyncOperation.CHECK)

    def test_preview_aggregates_new_existing_and_isolates_failures(self):
        preview = ChannelPreview(
            channel_name="a",
            orders=[sales_order("a", "1"), sales_order("a", "2")],
            existing_order_ids=["2"],
        )
        service = SyncHubService(
            {
                "Canal A": FakeChannelService("a", preview),
                "Canal B": FakeChannelService("b", error="API no disponible"),
            },
            self.runs,
        )
        result = service.preview_all()
        self.assertEqual(result.order_count, 2)
        self.assertEqual(result.new_count, 1)
        self.assertTrue(result.can_commit)
        self.assertIsNone(result.channels[1].preview)
        self.assertEqual(service.latest_runs()["Canal A"].new_count, 1)

    def test_commit_requires_confirmation_and_reports_partial_failure(self):
        preview_a = ChannelPreview(
            channel_name="a",
            orders=[sales_order("a", "1")],
        )
        preview_b = ChannelPreview(
            channel_name="b",
            orders=[sales_order("b", "2")],
        )
        service = SyncHubService(
            {
                "Canal A": FakeChannelService("a", preview_a),
                "Canal B": FakeChannelService("b", preview_b, commit_error=True),
            },
            self.runs,
        )
        preview = service.preview_all()
        with self.assertRaises(ChannelConfirmationRequired):
            service.commit(preview)
        result = service.commit(preview, confirmed=True)
        self.assertEqual(result.imported_count, 1)
        self.assertEqual(result.failed_channels, ["Canal B"])
        latest = service.latest_runs()
        self.assertEqual(latest["Canal A"].status, SyncRunStatus.SUCCESS)
        self.assertEqual(latest["Canal B"].status, SyncRunStatus.FAILED)


if __name__ == "__main__":
    unittest.main()
