"""Ventana principal y navegación del monolito modular."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent, QDragEnterEvent, QDropEvent, QIcon
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from roketmonster.bootstrap import ApplicationServices
from roketmonster.config.paths import RESOURCE_ROOT
from roketmonster.presentation.desktop.file_drop import (
    InvalidTabularDrop,
    tabular_drop_candidate,
)
from roketmonster.presentation.desktop.pages.email_page import EmailPage
from roketmonster.presentation.desktop.pages.gmail_page import GmailPage
from roketmonster.presentation.desktop.pages.import_page import ImportPage
from roketmonster.presentation.desktop.pages.jumpseller_page import JumpsellerPage
from roketmonster.presentation.desktop.pages.manual_page import ManualPage
from roketmonster.presentation.desktop.pages.mercadolibre_page import MercadoLibrePage
from roketmonster.presentation.desktop.pages.orders_page import OrdersPage
from roketmonster.presentation.desktop.pages.printing_page import PrintingPage
from roketmonster.presentation.desktop.pages.shopify_page import ShopifyPage
from roketmonster.presentation.desktop.pages.sync_hub_page import SyncHubPage
from roketmonster.presentation.desktop.pages.tiendanube_page import TiendanubePage
from roketmonster.presentation.desktop.pages.woocommerce_page import WooCommercePage


class MainWindow(QMainWindow):
    def __init__(self, services: ApplicationServices):
        super().__init__()
        self.setWindowTitle("ROKETMONSTER · Seguimiento de pedidos")
        self.setWindowIcon(
            QIcon(str(RESOURCE_ROOT / "assets" / "branding" / "roketmonster-icon.png"))
        )
        self.setAcceptDrops(True)
        self.resize(1180, 760)
        self.setMinimumSize(980, 650)
        self._build_ui(services)
        for child in self.findChildren(QWidget):
            child.setAcceptDrops(False)
        self.setAcceptDrops(True)

    def _build_ui(self, services: ApplicationServices) -> None:
        self._services = services
        root = QWidget()
        root.setObjectName("appRoot")
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        self.setCentralWidget(root)

        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(220)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(18, 24, 18, 20)
        sidebar_layout.setSpacing(8)
        brand = QLabel("ROKETMONSTER")
        brand.setObjectName("brand")
        caption = QLabel("CONTROL DE PEDIDOS")
        caption.setObjectName("brandCaption")
        sidebar_layout.addWidget(brand)
        sidebar_layout.addWidget(caption)
        sidebar_layout.addSpacing(24)

        self.stack = QStackedWidget()
        self.orders_page = OrdersPage(services.order_management)
        self.import_page = ImportPage(services.imports)
        self.manual_page = ManualPage(services.manual_orders)
        self.printing_page = PrintingPage(services.printing, services.order_management)
        self.email_page = EmailPage(services.email_ingestion, services.order_management)
        self.gmail_page = GmailPage(services.gmail_sync, services.order_management)
        self.outlook_page = GmailPage(
            services.outlook_sync,
            services.order_management,
            provider="Outlook",
        )
        self.woocommerce_page = WooCommercePage(services.woocommerce_sync)
        self.mercadolibre_page = MercadoLibrePage(services.mercadolibre_sync)
        self.shopify_page = ShopifyPage(services.shopify_sync)
        self.tiendanube_page = TiendanubePage(services.tiendanube_sync)
        self.jumpseller_page = JumpsellerPage(services.jumpseller_sync)
        self.sync_hub_page = SyncHubPage(services.sync_hub, services.onboarding)
        self.stack.addWidget(self.orders_page)
        self.stack.addWidget(self.sync_hub_page)
        self.stack.addWidget(self.import_page)
        self.stack.addWidget(self.manual_page)
        self.stack.addWidget(self.printing_page)
        self.stack.addWidget(self.email_page)
        self.stack.addWidget(self.gmail_page)
        self.stack.addWidget(self.outlook_page)
        self.stack.addWidget(self.woocommerce_page)
        self.stack.addWidget(self.mercadolibre_page)
        self.stack.addWidget(self.shopify_page)
        self.stack.addWidget(self.tiendanube_page)
        self.stack.addWidget(self.jumpseller_page)

        self.navigation = QButtonGroup(self)
        self.navigation.setExclusive(True)
        labels = (
            "Pedidos",
            "Inicio y configuración",
            "Importar archivo",
            "Registro manual",
            "Impresión",
            "Correo EML",
            "Gmail",
            "Outlook",
            "WooCommerce",
            "Mercado Libre",
            "Shopify",
            "Tiendanube",
            "Jumpseller",
        )
        for index, label_text in enumerate(labels):
            button = QPushButton(label_text)
            button.setObjectName("navButton")
            button.setCheckable(True)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            button.clicked.connect(lambda _checked=False, page=index: self.show_page(page))
            self.navigation.addButton(button, index)
            sidebar_layout.addWidget(button)
            if index == 0:
                button.setChecked(True)

        sidebar_layout.addStretch()
        storage = QLabel("● DATOS LOCALES\nSin conexiones externas")
        storage.setObjectName("brandCaption")
        storage.setAlignment(Qt.AlignmentFlag.AlignLeft)
        sidebar_layout.addWidget(storage)
        root_layout.addWidget(sidebar)
        root_layout.addWidget(self.stack, 1)

        self.import_page.imported.connect(self._order_saved)
        self.manual_page.saved.connect(self._order_saved)
        self.email_page.imported.connect(self._order_saved)
        self.gmail_page.imported.connect(self._order_saved)
        self.outlook_page.imported.connect(self._order_saved)
        self.woocommerce_page.imported.connect(self._order_saved)
        self.mercadolibre_page.imported.connect(self._order_saved)
        self.shopify_page.imported.connect(self._order_saved)
        self.tiendanube_page.imported.connect(self._order_saved)
        self.jumpseller_page.imported.connect(self._order_saved)
        self.sync_hub_page.imported.connect(self._order_saved)
        self.sync_hub_page.route_requested.connect(self._open_onboarding_route)
        self._route_pages = {
            "excel": self.import_page,
            "manual": self.manual_page,
            "eml": self.email_page,
            "gmail": self.gmail_page,
            "outlook": self.outlook_page,
            "woocommerce": self.woocommerce_page,
            "mercadolibre": self.mercadolibre_page,
            "shopify": self.shopify_page,
            "tiendanube": self.tiendanube_page,
            "jumpseller": self.jumpseller_page,
        }
        self.show_page(1)

    def show_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        button = self.navigation.button(index)
        if button is not None:
            button.setChecked(True)
        if index == 0:
            self.orders_page.refresh()
        elif index == 1:
            self.sync_hub_page.refresh_history()
            self.sync_hub_page.refresh_onboarding()
        elif index == 4:
            self.printing_page.refresh()
        elif index == 5:
            self.email_page.refresh()
        elif index == 6:
            self.gmail_page.refresh_orders()
        elif index == 7:
            self.outlook_page.refresh_orders()

    def _order_saved(self) -> None:
        self.orders_page.refresh()
        self.show_page(0)

    def _open_onboarding_route(self, key: str) -> None:
        page = self._route_pages.get(key)
        if page is not None:
            self.show_page(self.stack.indexOf(page))

    @staticmethod
    def _local_drop_paths(event: QDragEnterEvent | QDropEvent) -> list[Path]:
        return [
            Path(url.toLocalFile())
            for url in event.mimeData().urls()
            if url.isLocalFile()
        ]

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802
        try:
            tabular_drop_candidate(self._local_drop_paths(event))
        except InvalidTabularDrop:
            event.ignore()
            return
        event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802
        try:
            path = tabular_drop_candidate(self._local_drop_paths(event))
        except InvalidTabularDrop as error:
            QMessageBox.warning(self, "Archivo no admitido", str(error))
            event.ignore()
            return
        self.load_tabular_file(path)
        event.acceptProposedAction()

    def load_tabular_file(self, path: Path) -> None:
        self.show_page(self.stack.indexOf(self.import_page))
        self.import_page.load_file(path)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        if (
            self.gmail_page.has_active_operations
            or self.outlook_page.has_active_operations
            or self.woocommerce_page.has_active_operations
            or self.mercadolibre_page.has_active_operations
            or self.shopify_page.has_active_operations
            or self.tiendanube_page.has_active_operations
            or self.jumpseller_page.has_active_operations
            or self.sync_hub_page.has_active_operations
        ):
            QMessageBox.warning(
                self,
                "Operación en curso",
                "Espere a que termine la operación antes de cerrar.",
            )
            event.ignore()
            return
        self._services.shutdown()
        super().closeEvent(event)
