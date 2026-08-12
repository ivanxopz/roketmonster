"""Panel operativo con indicadores, búsqueda y acceso a la ficha."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from roketmonster.modules.orders.application.services import (
    OrderArchivingService,
    OrderManagementService,
    OrderReference,
)
from roketmonster.modules.orders.domain.models import OrderStatus, SalesOrder
from roketmonster.presentation.desktop.labels import STATUS_NAMES
from roketmonster.presentation.desktop.order_detail import OrderDetailDialog

METRICS = (
    ("Total", None),
    ("Pendientes", OrderStatus.PENDING_REVIEW),
    ("Preparando", OrderStatus.PREPARING),
    ("Listos", OrderStatus.READY),
    ("Enviados", OrderStatus.SHIPPED),
)


class OrdersPage(QWidget):
    def __init__(
        self,
        service: OrderManagementService,
        archive_service: OrderArchivingService,
    ):
        super().__init__()
        self._service = service
        self._archive_service = archive_service
        self._visible_orders: list[SalesOrder] = []
        self._last_archive_path: Path | None = None
        self._metric_labels: dict[OrderStatus | None, QLabel] = {}
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(14)

        header = QHBoxLayout()
        titles = QVBoxLayout()
        title = QLabel("Panel de pedidos")
        title.setObjectName("pageTitle")
        subtitle = QLabel(
            "Todos los pedidos de tiendas, correo y archivos reunidos en una sola vista."
        )
        subtitle.setObjectName("pageSubtitle")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        header.addLayout(titles)
        header.addStretch()
        self.open_archives_button = QPushButton("Abrir carpeta de respaldos")
        self.open_archives_button.setObjectName("secondaryButton")
        self.open_archives_button.setToolTip(
            "Abre la carpeta donde ROKETMONSTER guarda los Excel retirados del panel."
        )
        self.open_archives_button.clicked.connect(self.open_archive_folder)
        header.addWidget(self.open_archives_button)
        refresh_button = QPushButton("Actualizar panel")
        refresh_button.setObjectName("secondaryButton")
        refresh_button.clicked.connect(self.refresh)
        header.addWidget(refresh_button)
        self.detail_button = QPushButton("Ver detalle")
        self.detail_button.setObjectName("primaryButton")
        self.detail_button.setEnabled(False)
        self.detail_button.clicked.connect(self.open_selected)
        header.addWidget(self.detail_button)
        layout.addLayout(header)

        metrics_layout = QHBoxLayout()
        metrics_layout.setSpacing(10)
        for caption, status in METRICS:
            card = QFrame()
            card.setObjectName("card")
            card.setMaximumHeight(82)
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(14, 10, 14, 10)
            caption_label = QLabel(caption.upper())
            caption_label.setObjectName("pageSubtitle")
            value_label = QLabel("0")
            value_label.setObjectName("metric")
            card_layout.addWidget(caption_label)
            card_layout.addWidget(value_label)
            metrics_layout.addWidget(card, 1)
            self._metric_labels[status] = value_label
        layout.addLayout(metrics_layout)

        filters = QFrame()
        filters.setObjectName("card")
        filters.setMaximumHeight(64)
        filter_layout = QHBoxLayout(filters)
        filter_layout.setContentsMargins(14, 12, 14, 12)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(
            "Buscar por pedido, cliente, correo, teléfono, producto o SKU"
        )
        self.search_input.setClearButtonEnabled(True)
        self.search_input.returnPressed.connect(self.refresh)
        self.status_filter = QComboBox()
        self.status_filter.addItem("Todos los estados", None)
        for status, display_name in STATUS_NAMES.items():
            self.status_filter.addItem(display_name, status)
        self.status_filter.currentIndexChanged.connect(self.refresh)
        search_button = QPushButton("Buscar")
        search_button.setObjectName("secondaryButton")
        search_button.clicked.connect(self.refresh)
        clear_button = QPushButton("Limpiar")
        clear_button.setObjectName("secondaryButton")
        clear_button.clicked.connect(self.clear_filters)
        self.archive_button = QPushButton("Sacar de la vista")
        self.archive_button.setObjectName("dangerButton")
        self.archive_button.setToolTip(
            "Primero elija un estado; se creará un Excel antes de retirar los pedidos."
        )
        self.archive_button.setEnabled(False)
        self.archive_button.clicked.connect(self.archive_visible_orders)
        filter_layout.addWidget(self.search_input, 1)
        filter_layout.addWidget(self.status_filter)
        filter_layout.addWidget(search_button)
        filter_layout.addWidget(clear_button)
        filter_layout.addWidget(self.archive_button)
        layout.addWidget(filters)

        self.archive_result_card = QFrame()
        self.archive_result_card.setObjectName("card")
        archive_result_layout = QHBoxLayout(self.archive_result_card)
        archive_result_layout.setContentsMargins(14, 8, 14, 8)
        self.archive_result_label = QLabel()
        self.archive_result_label.setObjectName("success")
        self.archive_result_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self.archive_result_label.setWordWrap(True)
        self.open_archive_folder_button = QPushButton("Abrir carpeta")
        self.open_archive_folder_button.setObjectName("secondaryButton")
        self.open_archive_folder_button.clicked.connect(self.open_last_archive_folder)
        archive_result_layout.addWidget(self.archive_result_label, 1)
        archive_result_layout.addWidget(self.open_archive_folder_button)
        self.archive_result_card.setVisible(False)
        layout.addWidget(self.archive_result_card)

        list_header = QHBoxLayout()
        list_title = QLabel("PEDIDOS DE TODAS LAS FUENTES")
        list_title.setObjectName("sectionTitle")
        self.result_count = QLabel("0 pedidos visibles")
        self.result_count.setObjectName("pageSubtitle")
        list_header.addWidget(list_title)
        list_header.addStretch()
        list_header.addWidget(self.result_count)
        layout.addLayout(list_header)

        self.empty_label = QLabel(
            "Aún no hay pedidos. Cuando importe Excel, correo o una tienda, "
            "aparecerán automáticamente aquí sin separar por plataforma."
        )
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_label.setWordWrap(True)
        self.empty_label.setObjectName("warning")
        self.empty_label.setMaximumHeight(54)
        layout.addWidget(self.empty_label)

        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            [
                "Pedido",
                "Fecha",
                "Cliente",
                "Productos",
                "Estado",
                "Unidades",
                "Total",
                "Canal",
            ]
        )
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        vertical_header = self.table.verticalHeader()
        vertical_header.setVisible(False)
        vertical_header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        vertical_header.setDefaultSectionSize(32)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        self.table.cellDoubleClicked.connect(lambda _row, _column: self.open_selected())
        header_view = self.table.horizontalHeader()
        header_view.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header_view.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header_view.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        for column, width in {0: 125, 1: 135, 4: 115, 5: 75, 6: 115, 7: 105}.items():
            self.table.setColumnWidth(column, width)
        self.table.setMinimumHeight(300)
        layout.addWidget(self.table, 1)

    def refresh(self) -> None:
        raw_status = self.status_filter.currentData()
        status = OrderStatus(raw_status) if raw_status else None
        orders = self._service.search(
            query=self.search_input.text(),
            status=status,
            limit=1000,
        )
        self._visible_orders = orders
        metrics = self._service.metrics()
        self._metric_labels[None].setText(str(metrics.total))
        for metric_status, label in self._metric_labels.items():
            if metric_status is not None:
                label.setText(str(metrics.by_status.get(metric_status, 0)))

        self.empty_label.setVisible(not orders)
        self.result_count.setText(f"{len(orders)} pedidos visibles")
        self.detail_button.setEnabled(False)
        can_archive = status is not None and bool(orders)
        self.archive_button.setEnabled(can_archive)
        self.archive_button.setText(
            f"Sacar {len(orders)} de la vista" if can_archive else "Sacar de la vista"
        )
        previous_signal_state = self.table.blockSignals(True)
        previous_update_state = self.table.updatesEnabled()
        self.table.setUpdatesEnabled(False)
        try:
            self.table.clearContents()
            self.table.setRowCount(len(orders))
            for row_index, order in enumerate(orders):
                products = " · ".join(f"{item.name} ×{item.quantity}" for item in order.items[:3])
                if len(order.items) > 3:
                    products = f"{products} · +{len(order.items) - 3}"
                values = (
                    order.source_order_id,
                    order.placed_at.strftime("%d/%m/%Y %H:%M"),
                    order.customer.name,
                    products,
                    "",
                    str(sum(item.quantity for item in order.items)),
                    f"{order.currency} {order.grand_total:,.0f}".replace(",", "."),
                    order.source,
                )
                reference = [order.source, order.source_order_id, order.store_id]
                for column_index, value in enumerate(values):
                    item = QTableWidgetItem(value)
                    if column_index == 0:
                        item.setData(Qt.ItemDataRole.UserRole, reference)
                    self.table.setItem(row_index, column_index, item)
                self.table.setCellWidget(
                    row_index,
                    4,
                    self._status_selector(
                        OrderReference(order.source, order.source_order_id, order.store_id),
                        order.status,
                    ),
                )
        finally:
            self.table.blockSignals(previous_signal_state)
            self.table.setUpdatesEnabled(previous_update_state)
        self.table.viewport().update()

    def archive_visible_orders(self) -> None:
        raw_status = self.status_filter.currentData()
        if not raw_status or not self._visible_orders:
            QMessageBox.information(
                self,
                "Seleccione un estado",
                "Elija un estado específico y revise los pedidos antes de retirarlos.",
            )
            return
        status = OrderStatus(raw_status)
        count = len(self._visible_orders)
        answer = QMessageBox.question(
            self,
            "Respaldar y sacar pedidos de la vista",
            (
                f"Se crearán un Excel y una carpeta de respaldo para {count} pedido(s) "
                f"en estado {STATUS_NAMES[status]}. Después se retirarán del panel, "
                "pero permanecerán archivados en la base local.\n\n¿Desea continuar?"
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.archive_button.setEnabled(False)
        try:
            result = self._archive_service.archive(
                list(self._visible_orders),
                confirmed=True,
            )
        except Exception as error:
            QMessageBox.critical(self, "No fue posible archivar los pedidos", str(error))
            self.refresh()
            return
        self.refresh()
        self._last_archive_path = result.path
        self.archive_result_label.setText(
            f"Excel creado: {result.path}"
        )
        self.archive_result_card.setVisible(True)
        opened = QDesktopServices.openUrl(QUrl.fromLocalFile(str(result.path)))
        if not opened:
            self.open_last_archive_folder()
        QMessageBox.information(
            self,
            "Pedidos respaldados",
            (
                f"Se retiraron {result.order_count} pedido(s) del panel.\n\n"
                f"Excel creado en:\n{result.path}"
            ),
        )

    def open_last_archive_folder(self) -> None:
        if self._last_archive_path is None:
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._last_archive_path.parent)))

    def open_archive_folder(self) -> None:
        try:
            directory = self._archive_service.ensure_archive_directory()
        except OSError as error:
            QMessageBox.critical(
                self,
                "No fue posible abrir la carpeta",
                f"No se pudo preparar la carpeta de respaldos:\n{error}",
            )
            return
        opened = QDesktopServices.openUrl(QUrl.fromLocalFile(str(directory)))
        if not opened:
            QMessageBox.warning(
                self,
                "No fue posible abrir la carpeta",
                f"Abra manualmente esta ruta:\n{directory}",
            )

    def _status_selector(
        self,
        reference: OrderReference,
        current_status: OrderStatus,
    ) -> QComboBox:
        selector = QComboBox(self.table)
        selector.setObjectName("quickStatusSelector")
        selector.setToolTip("Cambiar rápidamente el estado de este pedido")
        for status, display_name in STATUS_NAMES.items():
            selector.addItem(display_name, status)
        selector.setCurrentIndex(selector.findData(current_status))
        selector.currentIndexChanged.connect(
            lambda _index: self._change_status_from_table(
                selector,
                reference,
                current_status,
            )
        )
        return selector

    def _change_status_from_table(
        self,
        selector: QComboBox,
        reference: OrderReference,
        previous_status: OrderStatus,
    ) -> None:
        raw_status = selector.currentData()
        new_status = OrderStatus(raw_status)
        if new_status == previous_status:
            return
        answer = QMessageBox.question(
            self,
            "Confirmar cambio de estado",
            (
                f"¿Cambiar el pedido {reference.source_order_id} de "
                f"{STATUS_NAMES[previous_status]} a {STATUS_NAMES[new_status]}?"
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            selector.blockSignals(True)
            selector.setCurrentIndex(selector.findData(previous_status))
            selector.blockSignals(False)
            return
        try:
            self._service.change_status(
                reference,
                new_status,
                confirmed=True,
                message="Estado actualizado desde el panel de pedidos.",
            )
        except Exception as error:
            QMessageBox.critical(self, "No fue posible cambiar el estado", str(error))
        self.refresh()

    def clear_filters(self) -> None:
        self.search_input.clear()
        self.status_filter.blockSignals(True)
        self.status_filter.setCurrentIndex(0)
        self.status_filter.blockSignals(False)
        self.refresh()

    def selected_reference(self) -> OrderReference | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        if item is None:
            return None
        source, source_order_id, store_id = item.data(Qt.ItemDataRole.UserRole)
        return OrderReference(source, source_order_id, store_id)

    def _selection_changed(self) -> None:
        self.detail_button.setEnabled(self.selected_reference() is not None)

    def open_selected(self) -> None:
        reference = self.selected_reference()
        if reference is None:
            return
        dialog = OrderDetailDialog(self._service, reference, self)
        dialog.changed.connect(self.refresh)
        dialog.exec()
