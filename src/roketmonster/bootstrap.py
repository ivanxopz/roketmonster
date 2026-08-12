"""Raíz de composición: ensambla adaptadores sin contaminar el dominio."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine

from roketmonster.config.paths import APPLICATION_DATA_ROOT, RESOURCE_ROOT
from roketmonster.config.settings import AppSettings, get_settings
from roketmonster.infrastructure.database import create_database_engine, create_session_factory
from roketmonster.modules.email_ingestion.application.gmail_sync import GmailSyncService
from roketmonster.modules.email_ingestion.application.outlook_sync import OutlookSyncService
from roketmonster.modules.email_ingestion.application.services import EmailIngestionService
from roketmonster.modules.email_ingestion.infrastructure.credential_store import (
    KeyringCredentialStore,
)
from roketmonster.modules.email_ingestion.infrastructure.document_storage import (
    LocalDocumentStorage,
)
from roketmonster.modules.email_ingestion.infrastructure.eml_reader import EmlReader
from roketmonster.modules.email_ingestion.infrastructure.gmail_connector import GmailConnector
from roketmonster.modules.email_ingestion.infrastructure.outlook_connector import OutlookConnector
from roketmonster.modules.email_ingestion.infrastructure.sqlite_repository import (
    SqliteEmailIngestionRepository,
)
from roketmonster.modules.imports.application.services import (
    ManualOrderService,
    OrderImportService,
)
from roketmonster.modules.imports.infrastructure.tabular_reader import SecureTabularReader
from roketmonster.modules.imports.infrastructure.xlsx_template_writer import (
    XlsxOrderTemplateWriter,
)
from roketmonster.modules.onboarding.application.services import OnboardingService
from roketmonster.modules.orders.application.services import (
    OrderArchivingService,
    OrderManagementService,
)
from roketmonster.modules.orders.infrastructure.sqlite_repository import SqliteOrderRepository
from roketmonster.modules.orders.infrastructure.xlsx_archive_writer import XlsxOrderArchiveWriter
from roketmonster.modules.printing.application.services import PrintingService
from roketmonster.modules.printing.infrastructure.pdf_renderer import ReportLabOrderRenderer
from roketmonster.modules.printing.infrastructure.qt_printer import QtPrinterGateway
from roketmonster.modules.printing.infrastructure.sqlite_repository import (
    SqlitePrintJobRepository,
)
from roketmonster.modules.sales_channels.application.jumpseller_sync import JumpsellerSyncService
from roketmonster.modules.sales_channels.application.mercadolibre_sync import (
    MercadoLibreSyncService,
)
from roketmonster.modules.sales_channels.application.shopify_sync import ShopifySyncService
from roketmonster.modules.sales_channels.application.tiendanube_sync import TiendanubeSyncService
from roketmonster.modules.sales_channels.application.woocommerce_sync import (
    WooCommerceSyncService,
)
from roketmonster.modules.sales_channels.infrastructure.jumpseller import JumpsellerAdapter
from roketmonster.modules.sales_channels.infrastructure.mercadolibre import (
    MercadoLibreAdapter,
)
from roketmonster.modules.sales_channels.infrastructure.shopify import ShopifyAdapter
from roketmonster.modules.sales_channels.infrastructure.tiendanube import TiendanubeAdapter
from roketmonster.modules.sales_channels.infrastructure.woocommerce import WooCommerceAdapter
from roketmonster.modules.sync_hub.application.services import SyncHubService
from roketmonster.modules.sync_hub.infrastructure.sqlite_repository import (
    SqliteSyncRunRepository,
)


@dataclass(frozen=True)
class ApplicationServices:
    engine: Engine
    orders: SqliteOrderRepository
    imports: OrderImportService
    manual_orders: ManualOrderService
    order_management: OrderManagementService
    order_archiving: OrderArchivingService
    printing: PrintingService
    email_ingestion: EmailIngestionService
    gmail_sync: GmailSyncService
    outlook_sync: OutlookSyncService
    woocommerce_sync: WooCommerceSyncService
    mercadolibre_sync: MercadoLibreSyncService
    shopify_sync: ShopifySyncService
    tiendanube_sync: TiendanubeSyncService
    jumpseller_sync: JumpsellerSyncService
    sync_hub: SyncHubService
    onboarding: OnboardingService

    def shutdown(self) -> None:
        self.engine.dispose()


def normalize_database_url(database_url: str) -> str:
    """Convierte una ruta SQLite relativa en una ubicación estable del proyecto."""
    prefix = "sqlite:///"
    if not database_url.startswith(prefix) or database_url in {"sqlite://", "sqlite:///:memory:"}:
        return database_url
    raw_path = database_url.removeprefix(prefix)
    database_path = Path(raw_path)
    if not database_path.is_absolute():
        database_path = APPLICATION_DATA_ROOT / database_path
    database_path.parent.mkdir(parents=True, exist_ok=True)
    return f"{prefix}{database_path.resolve().as_posix()}"


def apply_migrations(database_url: str) -> None:
    config = Config(str(RESOURCE_ROOT / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config, "head")


def build_services(settings: AppSettings | None = None) -> ApplicationServices:
    active_settings = settings or get_settings()
    database_url = normalize_database_url(active_settings.database_url)
    apply_migrations(database_url)
    engine = create_database_engine(database_url)
    session_factory = create_session_factory(engine)
    repository = SqliteOrderRepository(session_factory)
    order_management = OrderManagementService(repository)
    email_ingestion = EmailIngestionService(
        reader=EmlReader(),
        ingestions=SqliteEmailIngestionRepository(session_factory),
        documents=LocalDocumentStorage(APPLICATION_DATA_ROOT / "data" / "documents"),
        orders=order_management,
        order_repository=repository,
    )
    woocommerce_sync = WooCommerceSyncService(
        WooCommerceAdapter(KeyringCredentialStore()), repository
    )
    mercadolibre_sync = MercadoLibreSyncService(
        MercadoLibreAdapter(KeyringCredentialStore()), repository
    )
    shopify_sync = ShopifySyncService(ShopifyAdapter(KeyringCredentialStore()), repository)
    tiendanube_sync = TiendanubeSyncService(TiendanubeAdapter(KeyringCredentialStore()), repository)
    jumpseller_sync = JumpsellerSyncService(JumpsellerAdapter(KeyringCredentialStore()), repository)
    sync_hub = SyncHubService(
        {
            "WooCommerce": woocommerce_sync,
            "Mercado Libre": mercadolibre_sync,
            "Shopify": shopify_sync,
            "Tiendanube": tiendanube_sync,
            "Jumpseller": jumpseller_sync,
        },
        SqliteSyncRunRepository(session_factory),
    )
    return ApplicationServices(
        engine=engine,
        orders=repository,
        imports=OrderImportService(SecureTabularReader(), repository, XlsxOrderTemplateWriter()),
        manual_orders=ManualOrderService(repository),
        order_management=order_management,
        order_archiving=OrderArchivingService(
            repository,
            XlsxOrderArchiveWriter(),
            APPLICATION_DATA_ROOT / "data" / "order_archives",
        ),
        printing=PrintingService(
            orders=order_management,
            renderer=ReportLabOrderRenderer(),
            jobs=SqlitePrintJobRepository(session_factory),
            printers=QtPrinterGateway(),
            preview_directory=APPLICATION_DATA_ROOT / "data" / "previews",
        ),
        email_ingestion=email_ingestion,
        gmail_sync=GmailSyncService(
            GmailConnector(KeyringCredentialStore()),
            email_ingestion,
        ),
        outlook_sync=OutlookSyncService(
            OutlookConnector(KeyringCredentialStore()),
            email_ingestion,
        ),
        woocommerce_sync=woocommerce_sync,
        mercadolibre_sync=mercadolibre_sync,
        shopify_sync=shopify_sync,
        tiendanube_sync=tiendanube_sync,
        jumpseller_sync=jumpseller_sync,
        sync_hub=sync_hub,
        onboarding=OnboardingService(sync_hub),
    )
