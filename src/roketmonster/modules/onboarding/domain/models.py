"""Estado seguro y presentable de cada vía de ingreso."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field


class ReadinessState(StrEnum):
    READY = "Lista"
    ACTION_REQUIRED = "Requiere atención"
    UNVERIFIED = "Sin verificar"


class OnboardingRoute(BaseModel):
    key: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=80)
    route_type: str = Field(min_length=1, max_length=40)
    state: ReadinessState
    guidance: str = Field(min_length=1, max_length=300)
    action_label: str = Field(min_length=1, max_length=60)


class OnboardingSnapshot(BaseModel):
    routes: list[OnboardingRoute]

    @property
    def ready_count(self) -> int:
        return sum(route.state is ReadinessState.READY for route in self.routes)

    @property
    def has_operational_route(self) -> bool:
        return self.ready_count > 0
