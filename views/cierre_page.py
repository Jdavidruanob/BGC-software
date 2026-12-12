"""Sección «Cierre»: todo el cierre de año en un solo lugar, paso a paso.

Pasos (menú de la izquierda, cada uno con su estado):
1. Resumen: lista de verificación y qué falta.
2. Caja menor y gastos: saldo inicial, papelería + mora y los gastos del año.
3. Estado de cuentas: vista previa (solo lectura) de cómo termina el año.
4. Documentos: se generan solos en la carpeta del año.
5. Nuevo año: vista previa de cómo empieza el siguiente y aplicar el cierre.

Nada se escribe en la base hasta que el usuario guarda un saldo o un gasto, confirma
los gastos o aplica el cierre (que pide escribir CERRAR).
"""

import os

from PySide6.QtCore import QEventLoop, QDate, QThread, QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QDateEdit, QFrame, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QProgressDialog, QPushButton,
    QScrollArea, QStackedWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from config import (
    DATA_ROOT_FOLDER, fiscal_year_actual, format_miles_colombian_int, hoy_efectivo,
    parse_miles_colombian,
)
from utils.cierre_documentos import carpeta_cierre, generar_documentos_cierre
from utils.message_boxes import show_error, show_info, show_success, show_warning

AZUL, AMBAR, ROJO, VERDE = "#1a365d", "#b45309", "#b91c1c", "#15803d"
_BTN = ("QPushButton{{background:{c};color:white;font-size:14px;font-weight:bold;padding:9px 18px;"
        "border-radius:8px;border:none;}}QPushButton:hover{{background:{h};}}"
        "QPushButton:disabled{{background:#d1d5db;color:#6b7280;}}")


def _d(x):
    return f"{'-' if x < 0 else ''}${format_miles_colombian_int(abs(int(x)))}"


def _boton(texto, color=AZUL, hover="#2a4a80"):
    b = QPushButton(texto)
    b.setCursor(Qt.PointingHandCursor)
    b.setStyleSheet(_BTN.format(c=color, h=hover))
    return b


_BTN_SEC = ("QPushButton{background:#ffffff;color:#1a365d;font-size:14px;font-weight:bold;"
            "padding:8px 16px;border-radius:8px;border:2px solid #8b95a1;}"
            "QPushButton:hover{background:#f3f4f6;border-color:#1a365d;}"
            "QPushButton:disabled{color:#8b95a1;border-color:#d1d5db;}")


def _boton_sec(texto):
    """Botón secundario (contorno): acciones que no confirman nada."""
    b = QPushButton(texto)
    b.setCursor(Qt.PointingHandCursor)
    b.setStyleSheet(_BTN_SEC)
    return b


def _titulo(texto, sub=None):
    box = QVBoxLayout()
    t = QLabel(texto)
    t.setStyleSheet("font-size:22px;font-weight:bold;color:#111827;")
    box.addWidget(t)
    if sub:
        s = QLabel(sub)
        s.setWordWrap(True)
        s.setStyleSheet("color:#6b7280;font-size:14px;")
        box.addWidget(s)
    return box


_ESTILO_TABLA = (
    "QTableWidget{background:white;alternate-background-color:#f3f4f6;border:1px solid #e5e7eb;"
    "border-radius:8px;font-size:14px;color:#111827;}"
    "QTableWidget::item{padding:4px 12px;}"
    "QTableWidget::item:selected{background:#dbeafe;color:#111827;}"
    "QHeaderView::section{background:#f3f4f6;color:#1f2937;font-weight:bold;font-size:14px;"
    "padding:8px 12px;border:none;border-bottom:2px solid #1a365d;}")


def _tabla(columnas, estirar=0, derecha=()):
    """Tabla de solo lectura legible: filas altas y a rayas, la columna `estirar` ocupa el
    espacio sobrante y el resto se ajusta a su contenido (los montos no se cortan)."""
    t = QTableWidget(0, len(columnas))
    t.setHorizontalHeaderLabels(columnas)
    cab = t.horizontalHeader()
    cab.setFixedHeight(40)
    cab.setMinimumSectionSize(120)
    cab.setHighlightSections(False)
    for i in range(len(columnas)):
        cab.setSectionResizeMode(i, QHeaderView.Stretch if i == estirar else QHeaderView.ResizeToContents)
        t.horizontalHeaderItem(i).setTextAlignment(
            (Qt.AlignRight if i in derecha else Qt.AlignLeft) | Qt.AlignVCenter)
    t.verticalHeader().setVisible(False)
    t.verticalHeader().setDefaultSectionSize(36)
    t.setAlternatingRowColors(True)
    t.setShowGrid(False)
    t.setFocusPolicy(Qt.NoFocus)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setStyleSheet(_ESTILO_TABLA)
    return t


def _celda(tabla, fila, col, texto, derecha=False, negrita=False):
    item = QTableWidgetItem(texto)
    if derecha:
        item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
    if negrita:
        f = item.font()
        f.setBold(True)
        item.setFont(f)
    tabla.setItem(fila, col, item)


class _Trabajo(QThread):
    """Corre una función larga fuera del hilo de la ventana para que no se congele.

    `fn(progreso)` solo debe tocar la base de datos (nunca widgets); `progreso(texto,
    fracción)` avisa el avance a la pantalla de carga mediante una señal.
    """
    progreso = Signal(str, float)

    def __init__(self, fn):
        super().__init__()
        self._fn, self.resultado, self.error = fn, None, None

    def run(self):
        try:
            self.resultado = self._fn(lambda t, f: self.progreso.emit(t, f))
        except Exception as e:  # se relanza en el hilo de la ventana
            self.error = e


class CierrePage(QWidget):
    PASOS = ["Resumen", "Caja menor y gastos", "Estado de cuentas", "Documentos", "Nuevo año"]

    def __init__(self, db_manager, parent=None):
        super().__init__(parent)
        self.db_manager = db_manager
        self.anio = None
        self._rev = None
        self.aplicado = False
        self.on_cierre_aplicado = None  # callback(ventana) tras aplicar

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(32, 24, 32, 24)
        raiz.setSpacing(14)
        enc = QHBoxLayout()
        self.titulo = QLabel("Cierre de año")
        self.titulo.setStyleSheet("font-size:26px;font-weight:bold;color:#111827;")
        enc.addWidget(self.titulo)
        self.pastilla = QLabel()
        enc.addWidget(self.pastilla)
        enc.addStretch()
        raiz.addLayout(enc)

        cuerpo = QHBoxLayout()
        cuerpo.setSpacing(20)
        self.menu = QListWidget()
        self.menu.setFixedWidth(230)
        self.menu.setStyleSheet(
            "QListWidget{border:1px solid #d1d5db;border-radius:10px;background:white;font-size:15px;"
            "color:#374151;outline:none;}"
            "QListWidget::item{padding:14px 12px;border-bottom:1px solid #f3f4f6;}"
            "QListWidget::item:hover{background:#f3f4f6;}"
            "QListWidget::item:selected{background:#dbeafe;color:#1a365d;font-weight:bold;"
            "border-left:4px solid #1a365d;}")
        for p in self.PASOS:
            self.menu.addItem(QListWidgetItem(p))
        self.menu.currentRowChanged.connect(self._ir_a)
        cuerpo.addWidget(self.menu)
        self.stack = QStackedWidget()
        cuerpo.addWidget(self.stack, 1)
        raiz.addLayout(cuerpo, 1)

        self._armar_resumen()
        self._armar_caja_menor()
        self._armar_estado()
        self._armar_documentos()
        self._armar_nuevo_anio()

    # --- utilidades ----------------------------------------------------
    def _seguro(self, fn, *a, **k):
        """Llama a la base; si falla limpia la sesión (queda «abortada») y relanza."""
        try:
            return fn(*a, **k)
        except Exception:
            self.db_manager.conn.rollback()
            raise

    def _ejecutar(self, titulo, fn):
        """Ejecuta `fn(progreso)` en segundo plano con pantalla de carga; devuelve su resultado."""
        carga = QProgressDialog("Preparando…", None, 0, 100, self)
        carga.setWindowTitle(titulo)
        carga.setWindowModality(Qt.WindowModal)
        carga.setMinimumDuration(0)
        carga.setMinimumWidth(420)
        carga.setValue(0)
        trabajo = _Trabajo(fn)
        bucle = QEventLoop()

        def avance(texto, fraccion):
            carga.setLabelText(texto)
            carga.setValue(int(fraccion * 100))

        trabajo.progreso.connect(avance)
        trabajo.finished.connect(bucle.quit)
        trabajo.start()
        bucle.exec()
        trabajo.wait()
        carga.close()
        if trabajo.error:
            self.db_manager.conn.rollback()
            raise trabajo.error
        return trabajo.resultado

    @staticmethod
    def _quitar(widget):
        """Saca un widget de la pantalla ya (deleteLater solo no lo oculta hasta más tarde)."""
        widget.hide()
        widget.setParent(None)
        widget.deleteLater()

    def _pagina(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 0, 4, 0)
        lay.setSpacing(10)
        self.stack.addWidget(w)
        return lay

    def _ir_a(self, fila):
        if fila >= 0:
            self.stack.setCurrentIndex(fila)

    @property
    def carpeta(self):
        return carpeta_cierre(DATA_ROOT_FOLDER, self.anio)

    # --- 1. Resumen ----------------------------------------------------
    def _armar_resumen(self):
        lay = self._pagina()
        lay.addLayout(_titulo(
            "Resumen del cierre",
            "Antes de generar los documentos y empezar el año nuevo, todo lo siguiente tiene que "
            "estar en verde."))
        self.lista = QVBoxLayout()
        self.lista.setSpacing(8)
        lay.addLayout(self.lista)
        self.lbl_estado = QLabel()
        self.lbl_estado.setWordWrap(True)
        self.lbl_estado.setStyleSheet("font-size:15px;font-weight:bold;margin-top:8px;")
        lay.addWidget(self.lbl_estado)
        lay.addStretch()

    def _pintar_resumen(self):
        while self.lista.count():
            it = self.lista.takeAt(0)
            if it.widget():
                self._quitar(it.widget())
        destino = {"saldo_caja_menor": 1, "gastos": 1, "salarios": 2, "cuadre": 2}
        for c in self._rev["checks"]:
            marco = QFrame()
            ok = c["ok"]
            marco.setStyleSheet(
                f"QFrame{{background:{'#dcfce7' if ok else '#fef3c7'};border:1px solid "
                f"{VERDE if ok else AMBAR};border-radius:8px;}}QLabel{{border:none;background:transparent;}}")
            fila = QHBoxLayout(marco)
            ic = QLabel("✅" if ok else "⬜")
            ic.setStyleSheet("font-size:20px;")
            fila.addWidget(ic)
            tx = QVBoxLayout()
            t = QLabel(c["titulo"])
            t.setStyleSheet("font-size:15px;font-weight:bold;color:#111827;")
            dt = QLabel(c["detalle"])
            dt.setWordWrap(True)
            dt.setStyleSheet("font-size:13px;color:#374151;")
            tx.addWidget(t)
            tx.addWidget(dt)
            fila.addLayout(tx, 1)
            b = QPushButton("Ir al paso")
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(
                "QPushButton{background:#ffffff;color:#1a365d;border:1.5px solid #1a365d;"
                "border-radius:8px;padding:7px 16px;font-weight:bold;font-size:14px;}"
                "QPushButton:hover{background:#dbeafe;}")
            b.clicked.connect(lambda _=False, p=destino[c["clave"]]: self.menu.setCurrentRow(p))
            fila.addWidget(b)
            self.lista.addWidget(marco)
        if self._rev["aplicado"]:
            self.lbl_estado.setText("Este cierre ya fue aplicado.")
        elif self._rev["listo"]:
            self.lbl_estado.setText("✅ Todo en verde. Sigue con «Documentos» y luego «Nuevo año».")
        else:
            self.lbl_estado.setText("Faltan puntos por completar antes de generar los documentos.")

    # --- 2. Caja menor y gastos ----------------------------------------
    def _armar_caja_menor(self):
        lay = self._pagina()
        lay.addLayout(_titulo(
            "Caja menor y gastos",
            "La caja menor sale de la papelería y la mora cobradas en el año, y se lleva aparte de "
            "la caja de los socios."))
        fila = QHBoxLayout()
        self.lbl_saldo_t = QLabel()
        self.edit_saldo = QLineEdit()
        self.edit_saldo.setPlaceholderText("Sin dato: escríbelo")
        self.edit_saldo.setAlignment(Qt.AlignRight)
        self.edit_saldo.setMaximumWidth(180)
        self.edit_saldo.textEdited.connect(lambda t: self._miles(self.edit_saldo, t))
        self.btn_saldo = _boton("Guardar saldo")
        self.btn_saldo.clicked.connect(self._guardar_saldo)
        fila.addWidget(self.lbl_saldo_t)
        fila.addStretch()
        fila.addWidget(self.edit_saldo)
        fila.addWidget(self.btn_saldo)
        lay.addLayout(fila)
        self.cm_lbls = {}
        for clave, texto in (("pap", "Más papelería cobrada en el año"),
                             ("mora", "Más intereses por mora cobrados en el año"),
                             ("total", "Total caja menor"), ("gastos", "Menos gastos del año"),
                             ("final", "Saldo caja menor al cierre")):
            f = QHBoxLayout()
            a, v = QLabel(texto), QLabel()
            v.setAlignment(Qt.AlignRight)
            if clave in ("total", "final"):
                a.setStyleSheet("font-weight:bold;")
                v.setStyleSheet("font-weight:bold;")
            f.addWidget(a)
            f.addStretch()
            f.addWidget(v)
            lay.addLayout(f)
            self.cm_lbls[clave] = v
        sub = QLabel("Gastos del año")
        sub.setStyleSheet("font-size:16px;font-weight:bold;margin-top:6px;")
        lay.addWidget(sub)
        self.tabla_gastos = _tabla(["Fecha", "Motivo", "Valor"], estirar=1, derecha=(2,))
        lay.addWidget(self.tabla_gastos, 1)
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
        self.f_valor.textEdited.connect(lambda t: self._miles(self.f_valor, t))
        b_add = _boton("Agregar gasto")
        b_add.clicked.connect(self._agregar_gasto)
        b_del = _boton_sec("Eliminar seleccionado")
        b_del.clicked.connect(self._eliminar_gasto)
        for w in (self.f_fecha, self.f_motivo, self.f_valor, b_add, b_del):
            form.addWidget(w, 1 if w is self.f_motivo else 0)
        lay.addLayout(form)
        pie = QHBoxLayout()
        self.lbl_conf = QLabel()
        self.lbl_conf.setStyleSheet("font-size:13px;color:#374151;")
        self.btn_conf = _boton("Confirmar: no hay más gastos", VERDE, "#166534")
        self.btn_conf.clicked.connect(self._confirmar_gastos)
        pie.addWidget(self.lbl_conf, 1)
        pie.addWidget(self.btn_conf)
        lay.addLayout(pie)

    @staticmethod
    def _miles(edit, texto):
        n = parse_miles_colombian(texto)
        edit.setText(format_miles_colombian_int(n) if n else "")

    def _pintar_caja_menor(self):
        d = self._cm
        self.lbl_saldo_t.setText(f"Saldo caja menor al cierre de {self.anio - 1}")
        self.edit_saldo.setText("" if d["saldo_anterior"] is None
                                else format_miles_colombian_int(d["saldo_anterior"]))
        self.cm_lbls["pap"].setText(_d(d["ingresos_papeleria"]))
        self.cm_lbls["mora"].setText(_d(d["ingresos_mora"]))
        self.cm_lbls["total"].setText(_d((d["saldo_anterior"] or 0) + d["ingresos"]))
        self.cm_lbls["gastos"].setText(_d(d["total_gastos"]))
        self.cm_lbls["final"].setText(_d(d["saldo"]))
        self.tabla_gastos.setRowCount(0)
        for g in d["gastos"]:
            r = self.tabla_gastos.rowCount()
            self.tabla_gastos.insertRow(r)
            y, m, dia = g["fecha"].split("-")
            _celda(self.tabla_gastos, r, 0, f"{dia}/{m}/{y}")
            _celda(self.tabla_gastos, r, 1, g["motivo"])
            _celda(self.tabla_gastos, r, 2, _d(g["valor"]), derecha=True)
        conf = next(c["ok"] for c in self._rev["checks"] if c["clave"] == "gastos")
        self.btn_conf.setEnabled(not conf and not self._rev["aplicado"])
        self.lbl_conf.setText("✅ Gastos confirmados." if conf else
                              "Cuando estén todos anotados, confírmalo para poder cerrar.")

    def _guardar(self, saldo=None, gastos=None):
        try:
            self._seguro(self.db_manager.guardar_caja_menor, self.anio, saldo, gastos)
        except Exception as e:
            show_error(self, "Error", f"No se pudo guardar: {e}")
            return False
        self.refresh_view(solo_caja_menor=True)
        return True

    def _guardar_saldo(self):
        texto = self.edit_saldo.text().strip()
        if not texto:
            return
        v = parse_miles_colombian(texto)
        if show_info(self, "Saldo inicial", f"¿Guardar {_d(v)} como saldo de la caja menor al cierre "
                     f"de {self.anio - 1}?", ask_confirmation=True) == QMessageBox.Yes:
            self._guardar(saldo=v)

    def _agregar_gasto(self):
        motivo, valor = self.f_motivo.text().strip(), parse_miles_colombian(self.f_valor.text())
        if not motivo or valor <= 0:
            show_warning(self, "Gasto", "Escribe el motivo y un valor mayor que cero.")
            return
        if show_info(self, "Agregar gasto", f"¿Agregar el gasto «{motivo}» por {_d(valor)} "
                     f"({self.f_fecha.text()})?", ask_confirmation=True) != QMessageBox.Yes:
            return
        gastos = list(self._cm["gastos"]) + [{"fecha": self.f_fecha.date().toString("yyyy-MM-dd"),
                                             "motivo": motivo, "valor": valor}]
        if self._guardar(gastos=gastos):
            self.f_motivo.clear()
            self.f_valor.clear()

    def _eliminar_gasto(self):
        fila = self.tabla_gastos.currentRow()
        if fila < 0:
            show_warning(self, "Gasto", "Selecciona primero el gasto que quieres eliminar.")
            return
        g = self._cm["gastos"][fila]
        if show_warning(self, "Eliminar gasto", f"¿Eliminar el gasto «{g['motivo']}» por "
                        f"{_d(g['valor'])}?", ask_confirmation=True) == QMessageBox.Yes:
            self._guardar(gastos=[x for i, x in enumerate(self._cm["gastos"]) if i != fila])

    def _confirmar_gastos(self):
        if show_info(self, "Gastos", f"¿Confirmas que ya están anotados todos los gastos de la caja "
                     f"menor de {self.anio}?", ask_confirmation=True) != QMessageBox.Yes:
            return
        try:
            self._seguro(self.db_manager.confirmar_gastos_caja_menor, self.anio)
        except Exception as e:
            show_error(self, "Error", f"No se pudo confirmar: {e}")
            return
        self.refresh_view(solo_caja_menor=True)

    # --- 3. Estado de cuentas (vista previa) ---------------------------
    def _armar_estado(self):
        lay = self._pagina()
        lay.addLayout(_titulo(
            "Estado de cuentas",
            "Vista previa de cómo termina el año. Solo se mira: aquí no se cambia nada."))
        self.lbl_factor = QLabel()
        self.lbl_factor.setStyleSheet("font-size:15px;font-weight:bold;color:#1a365d;")
        lay.addWidget(self.lbl_factor)
        tarjetas = QHBoxLayout()
        tarjetas.setSpacing(10)
        self.tarj = {}
        for clave, texto in (("aportes", "Total aportes"), ("intereses", "Intereses pagados"),
                             ("credito", "Saldo de créditos"), ("utilidad", "Suma de utilidades por socio")):
            marco = QFrame()
            marco.setStyleSheet("QFrame{background:white;border:1px solid #e5e7eb;border-radius:10px;}"
                                "QLabel{border:none;background:transparent;}")
            v = QVBoxLayout(marco)
            v.setContentsMargins(14, 8, 14, 8)
            v.setSpacing(0)
            et = QLabel(texto)
            et.setStyleSheet("font-size:12px;color:#6b7280;")
            val = QLabel()
            val.setStyleSheet(f"font-size:18px;font-weight:bold;color:{VERDE if clave == 'utilidad' else '#111827'};")
            v.addWidget(et)
            v.addWidget(val)
            tarjetas.addWidget(marco, 1)
            self.tarj[clave] = val
        lay.addLayout(tarjetas)
        self.tabla_estado = _tabla(["Socio", "Aportes", "Int. pagados", "Saldo crédito", "Utilidad"],
                                   derecha=(1, 2, 3, 4))
        lay.addWidget(self.tabla_estado, 1)
        self.lbl_pie = QLabel()
        self.lbl_pie.setWordWrap(True)
        self.lbl_pie.setStyleSheet("font-size:14px;color:#374151;")
        self.lbl_pie.setTextFormat(Qt.RichText)
        lay.addWidget(self.lbl_pie)

    def _pintar_estado(self):
        e, u = self._estado, self._util
        factor = u["factor"]
        self.lbl_factor.setText(f"Factor de utilidades: {factor:.5f}   ·   A repartir: "
                                f"{_d(u['intereses'] - u['salarios'] + u['ajuste'])}")
        t = self.tabla_estado
        t.setRowCount(0)
        tot = [0, 0, 0, 0]
        for s in e["socios"]:
            util = round(s["aportes"] * factor)
            vals = (s["aportes"], s["intereses"], s["saldo_credito"], util)
            for i, v in enumerate(vals):
                tot[i] += v
            r = t.rowCount()
            t.insertRow(r)
            _celda(t, r, 0, s["nombre"].title())
            for i, v in enumerate(vals):
                _celda(t, r, i + 1, _d(v) if v else "–", derecha=True, negrita=(i == 3 and v > 0))
        for clave, v in zip(("aportes", "intereses", "credito", "utilidad"), tot):
            self.tarj[clave].setText(_d(v))
        a_repartir = u["intereses"] - u["salarios"] + u["ajuste"]
        self.lbl_pie.setText(
            f"Salario 12 meses: <b>{_d(u['salarios'])}</b><br>"
            f"Total libro auxiliar al corte: <b>{_d(e['caja'])}</b><br>"
            f"Saldo libro auxiliar después de repartir: <b>{_d(e['caja'] - a_repartir)}</b>"
            + "".join(f"<br>⚠ {a}" for a in e.get("advertencias") or []))

    # --- 4. Documentos -------------------------------------------------
    def _armar_documentos(self):
        lay = self._pagina()
        lay.addLayout(_titulo(
            "Documentos del cierre",
            "Se generan solos en la carpeta del año, junto a los recibos. Si ya existen, se reemplazan."))
        self.lbl_carpeta = QLabel()
        self.lbl_carpeta.setWordWrap(True)
        self.lbl_carpeta.setStyleSheet("font-size:13px;color:#374151;")
        lay.addWidget(self.lbl_carpeta)
        lay.addWidget(QLabel("Se crean:\n• Estado de cuentas (Excel)\n• Gastos de administración (Excel)\n"
                             "• Balance anual de cada familia y de cada socio sin familia (Excel y PDF)"))
        self.lbl_docs = QLabel()
        self.lbl_docs.setStyleSheet("font-size:14px;font-weight:bold;")
        lay.addWidget(self.lbl_docs)
        fila = QHBoxLayout()
        self.btn_generar = _boton("Generar documentos del cierre")
        self.btn_generar.clicked.connect(self._generar_docs)
        self.btn_carpeta = _boton_sec("Abrir carpeta de documentos")
        self.btn_carpeta.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.carpeta)))
        fila.addWidget(self.btn_generar)
        fila.addWidget(self.btn_carpeta)
        fila.addStretch()
        lay.addLayout(fila)
        lay.addStretch()

    def _pintar_documentos(self):
        self.lbl_carpeta.setText(f"Carpeta: {self.carpeta}")
        existe = os.path.isdir(self.carpeta)
        self.btn_generar.setEnabled(self._rev["listo"] and not self._rev["aplicado"])
        self.btn_carpeta.setVisible(existe)
        if self._rev["aplicado"]:
            self.lbl_docs.setText("Cierre aplicado.")
        elif not self._rev["listo"]:
            self.lbl_docs.setText("Completa primero el resumen (todo en verde) para generar los documentos.")
        else:
            self.lbl_docs.setText("✅ Documentos generados." if existe else "Aún no se han generado.")

    def _generar_docs(self):
        if show_info(self, "Documentos del cierre", f"Se generarán los documentos en:\n{self.carpeta}\n\n"
                     "¿Continuar?", ask_confirmation=True) != QMessageBox.Yes:
            return
        try:
            self._ejecutar("Generando documentos del cierre",
                           lambda progreso: generar_documentos_cierre(
                               self.db_manager, self.anio, self.carpeta, progreso))
        except Exception as e:
            show_error(self, "Error", f"No se pudieron generar los documentos: {e}")
            return
        show_success(self, "Cierre", f"Listo. Los documentos quedaron en:\n{self.carpeta}")
        self._pintar_documentos()
        self._pintar_menu()
        self._pintar_nuevo_anio()

    # --- 5. Nuevo año --------------------------------------------------
    def _armar_nuevo_anio(self):
        lay = self._pagina()
        self.tit_nuevo = _titulo("Nuevo año",
                                 "Así termina el año y así empieza el siguiente. Es solo una vista "
                                 "previa hasta que apliques el cierre.")
        lay.addLayout(self.tit_nuevo)
        self.box_nuevo = QVBoxLayout()
        lay.addLayout(self.box_nuevo)
        self.tabla_pagos = _tabla(["Socio", "Aportes", "Utilidad a pagar"], derecha=(1, 2))
        lay.addWidget(self.tabla_pagos, 1)
        fila = QHBoxLayout()
        self.lbl_cerrar = QLabel("Para aplicar el cierre escribe CERRAR:")
        self.edit_cerrar = QLineEdit()
        self.edit_cerrar.setMaximumWidth(140)
        self.edit_cerrar.textChanged.connect(lambda _: self._validar_cerrar())
        self.btn_aplicar = _boton("Aplicar cierre y empezar el año nuevo", ROJO, "#991b1b")
        self.btn_aplicar.clicked.connect(self._aplicar)
        fila.addWidget(self.lbl_cerrar)
        fila.addWidget(self.edit_cerrar)
        fila.addStretch()
        fila.addWidget(self.btn_aplicar)
        lay.addLayout(fila)
        self.lbl_bloqueo = QLabel()
        self.lbl_bloqueo.setWordWrap(True)
        self.lbl_bloqueo.setStyleSheet("font-size:13px;color:#78350f;")
        lay.addWidget(self.lbl_bloqueo)

    def _pintar_nuevo_anio(self):
        while self.box_nuevo.count():
            it = self.box_nuevo.takeAt(0)
            if it.layout():
                while it.layout().count():
                    w = it.layout().takeAt(0).widget()
                    if w:
                        self._quitar(w)
            elif it.widget():
                self._quitar(it.widget())
        p, a, sig = self._prev, self.anio, self.anio + 1
        filas = [
            (f"Saldo en caja al 30-nov-{a} (antes de pagar utilidades)", _d(p["caja_antes"]), False),
            (f"Utilidades a pagar en efectivo ({len(p['pagos'])} socios)", "- " + _d(p["total_pagos"]), False),
            (f"Saldo en caja con el que arranca {sig}", _d(p["caja_despues"]), True),
            ("Total aportes de los socios (no cambia)", _d(p["total_aportes"]), False),
            ("Saldo de créditos (no cambia)", _d(p["saldo_creditos"]), False),
            (f"Papelería {a} (vuelve a 0)", _d(p["total_admin_actual"]) + "  →  $0", False),
            (f"Mora {a} (vuelve a 0)", _d(p["total_mora_actual"]) + "  →  $0", False),
            (f"Administración (caja menor) con la que arranca {sig}", _d(p["caja_menor_inicial_siguiente"]), True),
        ]
        for texto, valor, neg in filas:
            f = QHBoxLayout()
            l, v = QLabel(texto), QLabel(valor)
            if neg:
                l.setStyleSheet("font-weight:bold;")
                v.setStyleSheet("font-weight:bold;")
            f.addWidget(l)
            f.addStretch()
            f.addWidget(v)
            self.box_nuevo.addLayout(f)
        t = self.tabla_pagos
        t.setRowCount(0)
        for x in p["pagos"]:
            r = t.rowCount()
            t.insertRow(r)
            _celda(t, r, 0, x["socio"])
            _celda(t, r, 1, _d(x["aportes"]), derecha=True)
            _celda(t, r, 2, _d(x["utilidad"]), derecha=True)
        self._validar_cerrar()

    def _validar_cerrar(self):
        existe = os.path.isdir(self.carpeta) if self.anio else False
        habil = self._rev["listo"] and not self._rev["aplicado"] and existe
        self.edit_cerrar.setEnabled(habil)
        self.btn_aplicar.setEnabled(habil and self.edit_cerrar.text().strip().upper() == "CERRAR")
        if self._rev["aplicado"]:
            self.lbl_bloqueo.setText("Este cierre ya fue aplicado.")
        elif not self._rev["listo"]:
            self.lbl_bloqueo.setText("Completa el resumen (todo en verde) antes de aplicar el cierre.")
        elif not existe:
            self.lbl_bloqueo.setText("Genera primero los documentos del cierre.")
        else:
            self.lbl_bloqueo.setText("")

    def _aplicar(self):
        self.btn_aplicar.setEnabled(False)
        try:
            self._ejecutar("Aplicando el cierre", lambda _progreso: self.db_manager.aplicar_cierre(self.anio))
        except Exception as e:
            show_error(self, "No se aplicó el cierre", f"No se hizo ningún cambio. Motivo: {e}")
            self.btn_aplicar.setEnabled(True)
            return
        show_success(self, "Cierre aplicado", f"El cierre de {self.anio} quedó aplicado. El sistema ya "
                     f"trabaja en {self.anio + 1}.")
        self.edit_cerrar.clear()
        self.aplicado = True
        if self.on_cierre_aplicado:
            self.on_cierre_aplicado()
        self.refresh_view()

    # --- carga ---------------------------------------------------------
    def _pintar_menu(self):
        ok = {c["clave"]: c["ok"] for c in self._rev["checks"]}
        existe = os.path.isdir(self.carpeta)
        estados = [self._rev["listo"], ok["saldo_caja_menor"] and ok["gastos"],
                   ok["salarios"] and ok["cuadre"], existe, self._rev["aplicado"]]
        for i, p in enumerate(self.PASOS):
            self.menu.item(i).setText(f"{'✅' if estados[i] else '⬜'}  {i + 1}. {p}")

    def refresh_view(self, solo_caja_menor=False):
        """Recarga el cierre desde la base (solo lectura).

        Carga completa: cada bloque se consulta UNA vez y se reparte entre los pasos (antes
        se repetían y la ventana tardaba ~10 s sin responder). Con `solo_caja_menor` (después
        de guardar un saldo o un gasto) solo se vuelve a leer la caja menor.
        """
        db = self.db_manager
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            if not solo_caja_menor or self.anio is None:
                pendiente = self._seguro(db.cierre_pendiente)
                anio = pendiente or int(fiscal_year_actual())
                if not pendiente and hoy_efectivo().month == 12:
                    anio -= 1
                self.anio = anio
                QApplication.processEvents()
                self._estado = self._seguro(db.estado_de_cuentas, anio)
                QApplication.processEvents()
                self._util = self._seguro(db.calcular_utilidades, anio)
                QApplication.processEvents()
            self._cm = self._seguro(db.caja_menor, self.anio)
            QApplication.processEvents()
            self._rev = self._seguro(db.revision_cierre, self.anio, self._cm, self._util, self._estado)
            self._prev = self._seguro(db.vista_previa_apertura, self.anio, self._cm, self._util,
                                      self._estado)
        except Exception as e:
            print(f"❌ Error cargando el cierre: {e}")
            show_error(self, "Cierre", "No se pudo cargar la información del cierre.")
            return
        finally:
            QApplication.restoreOverrideCursor()
        self.titulo.setText(f"Cierre de año {self.anio}")
        if self._rev["aplicado"]:
            txt, col = "APLICADO", VERDE
        else:
            txt, col = "PENDIENTE", AMBAR
        self.pastilla.setText(txt)
        self.pastilla.setStyleSheet(f"background:{col};color:white;font-weight:bold;font-size:13px;"
                                    "padding:4px 12px;border-radius:10px;")
        fila = self.menu.currentRow()
        self._pintar_resumen()
        self._pintar_caja_menor()
        if not solo_caja_menor:
            self._pintar_estado()
        self._pintar_documentos()
        self._pintar_nuevo_anio()
        self._pintar_menu()
        self.menu.setCurrentRow(0 if fila < 0 else fila)
