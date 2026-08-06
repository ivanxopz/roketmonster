"""Coordinador tolerante a fallos para todos los canales directos."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from typing import cast

from roketmonster.modules.sales_channels.application.ports import ConnectionCheck
from roketmonster.modules.sales_channels.application.services import (
    ChannelConfirmationRequired,
    ChannelPreview,
    SalesChannelSyncService,
)
from roketmonster.modules.sync_hub.application.ports import SyncRunRepository
from roketmonster.modules.sync_hub.domain.models import (
    ChannelSyncRun,
    HubChannelResult,
    HubCommitResult,
    HubPreview,
    SyncOperation,
    SyncRunStatus,
)


class SyncHubService:
    def __init__(
        self,
        channels: dict[str, SalesChannelSyncService],
        runs: SyncRunRepository,
    ):
        if not channels:
            raise ValueError("La central requiere al menos un canal.")
        self._channels = channels
        self._runs = runs

    @property
    def channel_names(self) -> list[str]:
        return list(self._channels)

    def latest_runs(self) -> dict[str, ChannelSyncRun]:
        return self._runs.latest_by_channel()

    def check_all(self) -> list[HubChannelResult]:
        raw_results = self._parallel(lambda service: service.test_connection())
        results: list[HubChannelResult] = []
        for channel_name in self.channel_names:
            value = raw_results[channel_name]
            if isinstance(value, Exception):
                result = HubChannelResult(
                    channel_name=channel_name,
                    connected=False,
                    message=self._safe_error(value),
                )
            else:
                check = cast(ConnectionCheck, value)
                result = HubChannelResult(
                    channel_name=channel_name,
                    connected=check.connected,
                    message=check.message,
                )
            self._record(
                channel_name,
                SyncOperation.CHECK,
                SyncRunStatus.SUCCESS if result.connected else SyncRunStatus.FAILED,
                message=result.message,
            )
            results.append(result)
        return results

    def preview_all(self) -> HubPreview:
        raw_results = self._parallel(lambda service: service.preview())
        results: list[HubChannelResult] = []
        for channel_name in self.channel_names:
            value = raw_results[channel_name]
            if isinstance(value, Exception):
                result = HubChannelResult(
                    channel_name=channel_name,
                    connected=False,
                    message=self._safe_error(value),
                )
                self._record(
                    channel_name,
                    SyncOperation.PREVIEW,
                    SyncRunStatus.FAILED,
                    message=result.message,
                )
            else:
                preview = cast(ChannelPreview, value)
                result = HubChannelResult(
                    channel_name=channel_name,
                    connected=True,
                    message="Vista previa preparada.",
                    preview=preview,
                )
                self._record(
                    channel_name,
                    SyncOperation.PREVIEW,
                    SyncRunStatus.SUCCESS,
                    orders_found=len(preview.orders),
                    new_count=len(preview.orders) - len(preview.existing_order_ids),
                    existing_count=len(preview.existing_order_ids),
                    issue_count=len(preview.issues),
                    message=result.message,
                )
            results.append(result)
        return HubPreview(channels=results)

    def commit(self, preview: HubPreview, *, confirmed: bool = False) -> HubCommitResult:
        if not confirmed:
            raise ChannelConfirmationRequired("Confirme la vista multicanal antes de importar.")
        if not preview.can_commit:
            raise ValueError("No existen pedidos válidos para importar.")
        imported_count = 0
        failed_channels: list[str] = []
        for channel in preview.channels:
            channel_preview = channel.preview
            if channel_preview is None or not channel_preview.orders:
                continue
            service = self._channels[channel.channel_name]
            try:
                identifiers = service.commit(channel_preview, confirmed=True)
                imported_count += len(identifiers)
                self._record(
                    channel.channel_name,
                    SyncOperation.COMMIT,
                    SyncRunStatus.SUCCESS,
                    orders_found=len(channel_preview.orders),
                    new_count=channel.new_count,
                    existing_count=len(channel_preview.existing_order_ids),
                    issue_count=len(channel_preview.issues),
                    message="Pedidos confirmados e importados.",
                )
            except Exception as error:
                failed_channels.append(channel.channel_name)
                self._record(
                    channel.channel_name,
                    SyncOperation.COMMIT,
                    SyncRunStatus.FAILED,
                    orders_found=len(channel_preview.orders),
                    message=self._safe_error(error),
                )
        return HubCommitResult(
            imported_count=imported_count,
            failed_channels=failed_channels,
        )

    def _parallel(
        self,
        operation: Callable[[SalesChannelSyncService], object],
    ) -> dict[str, object | Exception]:
        results: dict[str, object | Exception] = {}
        with ThreadPoolExecutor(max_workers=min(5, len(self._channels))) as executor:
            futures = {
                executor.submit(operation, service): name
                for name, service in self._channels.items()
            }
            for future in as_completed(futures):
                name = futures[future]
                try:
                    results[name] = future.result()
                except Exception as error:
                    results[name] = error
        return results

    def _record(
        self,
        channel_name: str,
        operation: SyncOperation,
        status: SyncRunStatus,
        *,
        orders_found: int = 0,
        new_count: int = 0,
        existing_count: int = 0,
        issue_count: int = 0,
        message: str = "",
    ) -> None:
        self._runs.add(
            ChannelSyncRun(
                channel_name=channel_name,
                operation=operation,
                status=status,
                orders_found=orders_found,
                new_count=new_count,
                existing_count=existing_count,
                issue_count=issue_count,
                message=message[:1000],
                occurred_at=datetime.now(UTC),
            )
        )

    @staticmethod
    def _safe_error(error: Exception) -> str:
        message = str(error).strip() or "Error de sincronización no identificado."
        return message[:1000]
