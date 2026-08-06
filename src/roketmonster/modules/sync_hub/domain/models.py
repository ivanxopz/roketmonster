"""Modelos de auditoría y resultados multicanal."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from roketmonster.modules.sales_channels.application.services import ChannelPreview


class SyncOperation(StrEnum):
    CHECK = "check"
    PREVIEW = "preview"
    COMMIT = "commit"


class SyncRunStatus(StrEnum):
    SUCCESS = "success"
    FAILED = "failed"


class ChannelSyncRun(BaseModel):
    id: int | None = None
    channel_name: str = Field(min_length=1, max_length=80)
    operation: SyncOperation
    status: SyncRunStatus
    orders_found: int = Field(default=0, ge=0)
    new_count: int = Field(default=0, ge=0)
    existing_count: int = Field(default=0, ge=0)
    issue_count: int = Field(default=0, ge=0)
    message: str = Field(default="", max_length=1000)
    occurred_at: datetime


class HubChannelResult(BaseModel):
    channel_name: str
    connected: bool | None = None
    message: str
    preview: ChannelPreview | None = None

    @property
    def new_count(self) -> int:
        if self.preview is None:
            return 0
        return len(self.preview.orders) - len(self.preview.existing_order_ids)


class HubPreview(BaseModel):
    channels: list[HubChannelResult] = Field(default_factory=list)

    @property
    def order_count(self) -> int:
        return sum(len(item.preview.orders) for item in self.channels if item.preview)

    @property
    def new_count(self) -> int:
        return sum(item.new_count for item in self.channels)

    @property
    def can_commit(self) -> bool:
        return self.order_count > 0


class HubCommitResult(BaseModel):
    imported_count: int = Field(default=0, ge=0)
    failed_channels: list[str] = Field(default_factory=list)
