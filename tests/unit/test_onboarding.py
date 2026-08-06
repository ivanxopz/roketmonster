import unittest
from datetime import UTC, datetime

from roketmonster.modules.onboarding.application.services import OnboardingService
from roketmonster.modules.onboarding.domain.models import ReadinessState
from roketmonster.modules.sync_hub.domain.models import (
    ChannelSyncRun,
    SyncOperation,
    SyncRunStatus,
)


class FakeSyncHub:
    channel_names = [
        "WooCommerce",
        "Mercado Libre",
        "Shopify",
        "Tiendanube",
        "Jumpseller",
    ]

    def __init__(self, latest=None):
        self._latest = latest or {}

    def latest_runs(self):
        return self._latest


def run(channel: str, status: SyncRunStatus, message: str) -> ChannelSyncRun:
    return ChannelSyncRun(
        channel_name=channel,
        operation=SyncOperation.CHECK,
        status=status,
        message=message,
        occurred_at=datetime(2026, 8, 6, tzinfo=UTC),
    )


class OnboardingServiceTests(unittest.TestCase):
    def test_exposes_ten_routes_without_credentials(self):
        snapshot = OnboardingService(FakeSyncHub()).snapshot()

        self.assertEqual(len(snapshot.routes), 10)
        self.assertEqual(snapshot.ready_count, 3)
        self.assertTrue(snapshot.has_operational_route)
        self.assertEqual(snapshot.routes[0].key, "excel")
        self.assertNotIn("token", snapshot.model_dump_json().lower())

    def test_maps_audit_results_to_actionable_readiness(self):
        hub = FakeSyncHub(
            {
                "WooCommerce": run("WooCommerce", SyncRunStatus.SUCCESS, "Conectado."),
                "Shopify": run("Shopify", SyncRunStatus.FAILED, "Revise la tienda."),
            }
        )
        routes = {
            route.key: route
            for route in OnboardingService(hub).snapshot().routes
        }

        self.assertEqual(routes["woocommerce"].state, ReadinessState.READY)
        self.assertEqual(routes["shopify"].state, ReadinessState.ACTION_REQUIRED)
        self.assertEqual(routes["jumpseller"].state, ReadinessState.UNVERIFIED)


if __name__ == "__main__":
    unittest.main()
