"""Diagnóstico de preparación sin leer ni exponer credenciales."""

from __future__ import annotations

from roketmonster.modules.onboarding.application.ports import ChannelReadinessSource
from roketmonster.modules.onboarding.domain.models import (
    OnboardingRoute,
    OnboardingSnapshot,
    ReadinessState,
)
from roketmonster.modules.sync_hub.domain.models import SyncRunStatus

LOCAL_ROUTES = (
    ("excel", "Excel o CSV", "Archivo", "Seleccione una planilla y revise la vista previa."),
    ("manual", "Registro manual", "Local", "Ingrese un pedido desde un formulario simple."),
    ("eml", "Correo EML", "Archivo", "Exporte un correo de venta como .eml y cárguelo."),
)

ACCOUNT_ROUTES = (
    ("gmail", "Gmail", "Correo", "Autorice una cuenta Google con permiso de solo lectura."),
    ("outlook", "Outlook", "Correo", "Autorice Outlook o Microsoft 365 con solo lectura."),
)

CHANNEL_KEYS = {
    "WooCommerce": "woocommerce",
    "Mercado Libre": "mercadolibre",
    "Shopify": "shopify",
    "Tiendanube": "tiendanube",
    "Jumpseller": "jumpseller",
}


class OnboardingService:
    def __init__(self, sync_hub: ChannelReadinessSource):
        self._sync_hub = sync_hub

    def snapshot(self) -> OnboardingSnapshot:
        routes = [
            OnboardingRoute(
                key=key,
                name=name,
                route_type=route_type,
                state=ReadinessState.READY,
                guidance=guidance,
                action_label="Usar aquí",
            )
            for key, name, route_type, guidance in LOCAL_ROUTES
        ]
        routes.extend(
            OnboardingRoute(
                key=key,
                name=name,
                route_type=route_type,
                state=ReadinessState.UNVERIFIED,
                guidance=guidance,
                action_label="Configurar aquí",
            )
            for key, name, route_type, guidance in ACCOUNT_ROUTES
        )
        latest = self._sync_hub.latest_runs()
        for channel_name in self._sync_hub.channel_names:
            run = latest.get(channel_name)
            if run is None:
                state = ReadinessState.UNVERIFIED
                guidance = "Configure el canal y ejecute una verificación segura."
            elif run.status is SyncRunStatus.SUCCESS:
                state = ReadinessState.READY
                guidance = f"Último diagnóstico correcto: {run.message}"
            else:
                state = ReadinessState.ACTION_REQUIRED
                guidance = run.message or "Revise la configuración del canal."
            routes.append(
                OnboardingRoute(
                    key=CHANNEL_KEYS[channel_name],
                    name=channel_name,
                    route_type="Tienda",
                    state=state,
                    guidance=guidance,
                    action_label="Configurar aquí",
                )
            )
        return OnboardingSnapshot(routes=routes)
