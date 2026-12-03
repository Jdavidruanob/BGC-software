from PySide6.QtCore import Qt, QDate
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton, QComboBox,
    QLineEdit, QDateEdit, QTableWidget, QTableWidgetItem, QHeaderView,
    QAbstractItemView, QMessageBox,
)

from config import format_miles_colombian_int, parse_miles_colombian
from utils.message_boxes import show_error, show_info, show_success, show_warning


def _dinero(x):
    return f"${format_miles_colombian_int(int(x))}"


class CajaMenorDialog(QDialog):
    """Caja menor del año: papelería + mora menos los gastos que se anoten aquí.

    Los gastos se agregan con motivo y valor, y salen en el Balance Anual de cada
    familia. Desde aquí también se generan todos los balances de una vez.

    `cargar(anio)` devuelve `DBManager.caja_menor`; `guardar(anio, saldo_anterior,
    gastos)` persiste; `generar(anio, carpeta)` crea los balances y devuelve la
    carpeta de salida.
    """

    def __init__(self, cargar, guardar, generar, anios, anio_inicial, parent=None):
        super().__init__(parent)
        self._cargar, self._guardar, self._generar = cargar, guardar, generar
        self._datos = None
        self.setWindowTitle("Caja menor y balances anuales")
        self.setModal(True)
        self.setMinimumSize(760, 700)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        enc = QHBoxLayout()
        titulo = QLabel("Caja menor — Año fiscal")
        titulo.setStyleSheet("font-size:20px;font-weight:bold;color:#111827;")
        enc.addWidget(titulo)
        self.selector = QComboBox()
        self.selector.setStyleSheet("font-size:18px;font-weight:bold;")
        self.selector.setMinimumHeight(36)
        for a in anios:
            self.selector.addItem(str(a), int(a))
        self.selector.setCurrentIndex(max(0, self.selector.findData(int(anio_inicial))))
        enc.addWidget(self.selector)
        enc.addStretch()
        lay.addLayout(enc)

        nota = QLabel("La caja menor sale de la papelería y la mora cobradas en el año, y se lleva "
                      "aparte de la caja de los socios.")
        nota.setWordWrap(True)
        nota.setStyleSheet("color:#6B7280;font-size:13px;")
        lay.addWidget(nota)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        self.lbl_saldo_ant_t = QLabel("Saldo caja menor al cierre del año anterior")
        self.edit_saldo = QLineEdit()
        self.edit_saldo.setPlaceholderText("Sin dato: escríbelo")
        self.edit_saldo.setAlignment(Qt.AlignRight)
        self.btn_saldo = QPushButton("Guardar saldo")
        self.btn_saldo.clicked.connect(self._guardar_saldo)
        grid.addWidget(self.lbl_saldo_ant_t, 0, 0)
        grid.addWidget(self.edit_saldo, 0, 1)
        grid.addWidget(self.btn_saldo, 0, 2)
        self.lbl_pap, self.lbl_mora = QLabel(), QLabel()
        self.lbl_total, self.lbl_gastos, self.lbl_final = QLabel(), QLabel(), QLabel()
        for fila, (texto, lbl) in enumerate((
                ("Más papelería cobrada en el año", self.lbl_pap),
                ("Más intereses por mora cobrados en el año", self.lbl_mora),
                ("Total caja menor", self.lbl_total),
                ("Menos gastos del año", self.lbl_gastos),
                ("Saldo caja menor al cierre", self.lbl_final)), start=1):
            t = QLabel(texto)
            if fila in (3, 5):
                t.setStyleSheet("font-weight:bold;")
                lbl.setStyleSheet("font-weight:bold;")
            lbl.setAlignment(Qt.AlignRight)
            grid.addWidget(t, fila, 0)
            grid.addWidget(lbl, fila, 1)
        lay.addLayout(grid)

        sub = QLabel("Gastos del año")
        sub.setStyleSheet("font-size:16px;font-weight:bold;margin-top:6px;")
        lay.addWidget(sub)
        self.tabla = QTableWidget(0, 3)
        self.tabla.setHorizontalHeaderLabels(["Fecha", "Motivo", "Valor"])
        self.tabla.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        lay.addWidget(self.tabla, 1)

        form = QHBoxLayout()
        self.f_fecha = QDateEdit(QDate.currentDate())
        self.f_fecha.setCalendarPopup(True)
        self.f_fecha.setDisplayFormat("dd/MM/yyyy")
        self.f_motivo = QLineEdit()
        self.f_motivo.setPlaceholderText("Motivo del gasto")
        self.f_valor = QLineEdit()
        self.f_valor.setPlaceholderText("Valor")
        self.f_valor.setAlignment(Qt.AlignRight)
        self.f_valor.setMaximumWidth(140)
        self.f_valor.textEdited.connect(self._formatear_valor)
        btn_add = QPushButton("Agregar gasto")
        btn_add.clicked.connect(self._agregar)
        btn_del = QPushButton("Eliminar seleccionado")
        btn_del.clicked.connect(self._eliminar)
        for w in (self.f_fecha, self.f_motivo, self.f_valor, btn_add, btn_del):
            form.addWidget(w, 1 if w is self.f_motivo else 0)
        lay.addLayout(form)

        pie = QHBoxLayout()
        pie.addStretch()
        self.btn_balances = QPushButton("Generar balances anuales")
        self.btn_balances.setStyleSheet(
            "QPushButton{background:#D97706;color:white;font-weight:bold;padding:10px 20px;"
            "border-radius:8px;border:none;}QPushButton:hover{background:#C77C02;}")
        self.btn_balances.clicked.connect(self._generar_balances)
        btn_cerrar = QPushButton("Cerrar")
        btn_cerrar.clicked.connect(self.accept)
        pie.addWidget(self.btn_balances)
        pie.addWidget(btn_cerrar)
        lay.addLayout(pie)

        self.selector.currentIndexChanged.connect(self._refrescar)
        self._refrescar()

    # --- helpers -------------------------------------------------------
    @property
    def anio(self):
        return int(self.selector.currentData())

    def _formatear_valor(self, texto):
        n = parse_miles_colombian(texto)
        self.f_valor.setText(format_miles_colombian_int(n) if n else "")

    def _refrescar(self):
        try:
            d = self._cargar(self.anio)
        except Exception as e:
            show_error(self, "Error", f"No se pudo cargar la caja menor: {e}")
            return
        self._datos = d
        self.lbl_saldo_ant_t.setText(f"Saldo caja menor al cierre de {self.anio - 1}")
        self.edit_saldo.setText("" if d["saldo_anterior"] is None
                                else format_miles_colombian_int(d["saldo_anterior"]))
        self.lbl_pap.setText(_dinero(d["ingresos_papeleria"]))
        self.lbl_mora.setText(_dinero(d["ingresos_mora"]))
        self.lbl_total.setText(_dinero((d["saldo_anterior"] or 0) + d["ingresos"]))
        self.lbl_gastos.setText(_dinero(d["total_gastos"]))
        self.lbl_final.setText(_dinero(d["saldo"]))
        self.tabla.setRowCount(0)
        for g in d["gastos"]:
            fila = self.tabla.rowCount()
            self.tabla.insertRow(fila)
            y, m, dia = g["fecha"].split("-")
            for col, texto in enumerate((f"{dia}/{m}/{y}", g["motivo"], _dinero(g["valor"]))):
                item = QTableWidgetItem(texto)
                if col == 2:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.tabla.setItem(fila, col, item)

    def _persistir(self, saldo=None, gastos=None):
        try:
            self._guardar(self.anio, saldo, gastos)
        except Exception as e:
            show_error(self, "Error", f"No se pudo guardar: {e}")
            return False
        self._refrescar()
        return True

    # --- acciones ------------------------------------------------------
    def _guardar_saldo(self):
        texto = self.edit_saldo.text().strip()
        if not texto:
            return
        valor = parse_miles_colombian(texto)
        if show_info(self, "Saldo inicial",
                     f"¿Guardar {_dinero(valor)} como saldo de la caja menor al cierre de "
                     f"{self.anio - 1}?", ask_confirmation=True) != QMessageBox.Yes:
            return
        self._persistir(saldo=valor)

    def _agregar(self):
        motivo = self.f_motivo.text().strip()
        valor = parse_miles_colombian(self.f_valor.text())
        if not motivo or valor <= 0:
            show_warning(self, "Gasto", "Escribe el motivo y un valor mayor que cero.")
            return
        fecha = self.f_fecha.date().toString("yyyy-MM-dd")
        if show_info(self, "Agregar gasto",
                     f"¿Agregar el gasto «{motivo}» por {_dinero(valor)} ({self.f_fecha.text()})?",
                     ask_confirmation=True) != QMessageBox.Yes:
            return
        gastos = list(self._datos["gastos"]) + [{"fecha": fecha, "motivo": motivo, "valor": valor}]
        if self._persistir(gastos=gastos):
            self.f_motivo.clear()
            self.f_valor.clear()

    def _eliminar(self):
        fila = self.tabla.currentRow()
        if fila < 0:
            show_warning(self, "Gasto", "Selecciona primero el gasto que quieres eliminar.")
            return
        g = self._datos["gastos"][fila]
        if show_warning(self, "Eliminar gasto",
                        f"¿Eliminar el gasto «{g['motivo']}» por {_dinero(g['valor'])}?",
                        ask_confirmation=True) != QMessageBox.Yes:
            return
        gastos = [x for i, x in enumerate(self._datos["gastos"]) if i != fila]
        self._persistir(gastos=gastos)

    def _generar_balances(self):
        if self._datos["saldo_anterior"] is None:
            show_warning(self, "Balances",
                         f"Falta el saldo de la caja menor al cierre de {self.anio - 1}. "
                         "Escríbelo y guárdalo antes de generar los balances.")
            return
        from PySide6.QtWidgets import QFileDialog
        carpeta = QFileDialog.getExistingDirectory(self, "¿Dónde guardar los balances?")
        if not carpeta:
            return
        self.btn_balances.setEnabled(False)
        self.btn_balances.setText("Generando…")
        self.repaint()
        try:
            salida = self._generar(self.anio, carpeta)
        except Exception as e:
            show_error(self, "Error", f"No se pudieron generar los balances: {e}")
            return
        finally:
            self.btn_balances.setEnabled(True)
            self.btn_balances.setText("Generar balances anuales")
        show_success(self, "Balances", f"Listo. Los balances quedaron en:\n{salida}")
