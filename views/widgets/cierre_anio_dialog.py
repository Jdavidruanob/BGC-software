from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame, QMessageBox,
)

from utils.message_boxes import show_error, show_info


class CierreAnioDialog(QDialog):
    """Lista de verificación del cierre de un año contable.

    `revisar()` devuelve `DBManager.revision_cierre`; `abrir_caja_menor()` abre la
    pantalla de gastos; `confirmar_gastos()` deja constancia de que ya están todos.
    """

    def __init__(self, anio, revisar, abrir_caja_menor, confirmar_gastos, parent=None):
        super().__init__(parent)
        self._anio = anio
        self._revisar, self._abrir, self._confirmar = revisar, abrir_caja_menor, confirmar_gastos
        self.setWindowTitle(f"Cierre de año {anio}")
        self.setModal(True)
        self.setMinimumSize(680, 480)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)
        titulo = QLabel(f"Cierre de año {anio}")
        titulo.setStyleSheet("font-size:22px;font-weight:bold;color:#111827;")
        lay.addWidget(titulo)
        sub = QLabel("Antes de generar los documentos y empezar el año nuevo, todo lo "
                     "siguiente tiene que estar en verde.")
        sub.setWordWrap(True)
        sub.setStyleSheet("color:#6B7280;font-size:14px;")
        lay.addWidget(sub)

        self._lista = QVBoxLayout()
        self._lista.setSpacing(8)
        lay.addLayout(self._lista)
        self._estado = QLabel()
        self._estado.setWordWrap(True)
        self._estado.setStyleSheet("font-size:15px;font-weight:bold;margin-top:8px;")
        lay.addWidget(self._estado)
        lay.addStretch()

        pie = QHBoxLayout()
        self.btn_caja = QPushButton("Abrir caja menor y gastos")
        self.btn_caja.clicked.connect(self._on_abrir)
        self.btn_confirmar = QPushButton("Confirmar: no hay más gastos")
        self.btn_confirmar.clicked.connect(self._on_confirmar)
        btn_cerrar = QPushButton("Cerrar")
        btn_cerrar.clicked.connect(self.accept)
        pie.addWidget(self.btn_caja)
        pie.addWidget(self.btn_confirmar)
        pie.addStretch()
        pie.addWidget(btn_cerrar)
        lay.addLayout(pie)
        self._refrescar()

    def _refrescar(self):
        try:
            r = self._revisar()
        except Exception as e:
            show_error(self, "Error", f"No se pudo revisar el cierre: {e}")
            return
        while self._lista.count():
            item = self._lista.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for c in r["checks"]:
            marco = QFrame()
            color = "#DCFCE7" if c["ok"] else "#FEF3C7"
            borde = "#16A34A" if c["ok"] else "#D97706"
            marco.setStyleSheet(f"QFrame{{background:{color};border:1px solid {borde};border-radius:8px;}}"
                                "QLabel{border:none;background:transparent;}")
            fila = QHBoxLayout(marco)
            icono = QLabel("✅" if c["ok"] else "⬜")
            icono.setStyleSheet("font-size:20px;")
            fila.addWidget(icono)
            textos = QVBoxLayout()
            t = QLabel(c["titulo"])
            t.setStyleSheet("font-size:15px;font-weight:bold;color:#111827;")
            dt = QLabel(c["detalle"])
            dt.setWordWrap(True)
            dt.setStyleSheet("font-size:13px;color:#374151;")
            textos.addWidget(t)
            textos.addWidget(dt)
            fila.addLayout(textos, 1)
            self._lista.addWidget(marco)
        gastos_ok = next(c["ok"] for c in r["checks"] if c["clave"] == "gastos")
        self.btn_confirmar.setEnabled(not gastos_ok)
        if r["aplicado"]:
            self._estado.setText("Este cierre ya fue aplicado.")
        elif r["listo"]:
            self._estado.setText("✅ Todo en verde: el cierre está listo para generar los documentos.")
        else:
            self._estado.setText("Faltan puntos por completar antes de generar los documentos.")

    def _on_abrir(self):
        self._abrir()
        self._refrescar()

    def _on_confirmar(self):
        if show_info(self, "Gastos",
                     f"¿Confirmas que ya están anotados todos los gastos de la caja menor de "
                     f"{self._anio}?", ask_confirmation=True) != QMessageBox.Yes:
            return
        try:
            self._confirmar()
        except Exception as e:
            show_error(self, "Error", f"No se pudo confirmar: {e}")
            return
        self._refrescar()
