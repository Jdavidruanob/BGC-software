import os

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame,
    QMessageBox, QProgressDialog,
)

from utils.message_boxes import show_error, show_info, show_success


class CierreAnioDialog(QDialog):
    """Lista de verificación del cierre de un año contable.

    `revisar()` devuelve `DBManager.revision_cierre`; `abrir_caja_menor()` abre la
    pantalla de gastos; `confirmar_gastos()` deja constancia de que ya están todos;
    `generar(progreso)` crea los documentos y devuelve la carpeta donde quedaron;
    `carpeta` es esa carpeta (fija por año), para poder abrirla si ya existe.
    """

    def __init__(self, anio, revisar, abrir_caja_menor, confirmar_gastos, generar, carpeta,
                 vista_previa=None, parent=None):
        super().__init__(parent)
        self._anio = anio
        self._revisar, self._abrir, self._confirmar = revisar, abrir_caja_menor, confirmar_gastos
        self._generar, self._carpeta, self._vista_previa = generar, carpeta, vista_previa
        self.aplicado = False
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

        docs = QHBoxLayout()
        self.btn_generar = QPushButton("Generar documentos del cierre")
        self.btn_generar.setStyleSheet(
            "QPushButton{background:#D97706;color:white;font-weight:bold;padding:10px 20px;"
            "border-radius:8px;border:none;}QPushButton:hover{background:#C77C02;}"
            "QPushButton:disabled{background:#D1D5DB;color:#6B7280;}")
        self.btn_generar.clicked.connect(self._on_generar)
        self.btn_carpeta = QPushButton("Abrir carpeta de documentos")
        self.btn_carpeta.clicked.connect(self._abrir_carpeta)
        docs.addWidget(self.btn_generar)
        docs.addWidget(self.btn_carpeta)
        self.btn_aplicar = QPushButton("Vista previa y aplicar cierre…")
        self.btn_aplicar.setStyleSheet(
            "QPushButton{background:#1a365d;color:white;font-weight:bold;padding:10px 20px;"
            "border-radius:8px;border:none;}QPushButton:disabled{background:#D1D5DB;color:#6B7280;}")
        self.btn_aplicar.clicked.connect(self._on_aplicar)
        docs.addWidget(self.btn_aplicar)
        docs.addStretch()
        lay.insertLayout(lay.count() - 1, docs)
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
        self.btn_generar.setEnabled(r["listo"] and not r["aplicado"])
        self.btn_carpeta.setVisible(os.path.isdir(self._carpeta))
        # El cierre se aplica solo después de generar y revisar los documentos.
        self.btn_aplicar.setEnabled(r["listo"] and not r["aplicado"] and os.path.isdir(self._carpeta)
                                    and self._vista_previa is not None)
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

    def _on_generar(self):
        if show_info(self, "Documentos del cierre",
                     f"Se van a generar el estado de cuentas, la hoja de administración y los "
                     f"balances de cada familia en:\n{self._carpeta}\n\n"
                     f"Si ya existen, se reemplazan. ¿Continuar?", ask_confirmation=True) != QMessageBox.Yes:
            return
        carga = QProgressDialog("Preparando…", None, 0, 100, self)
        carga.setWindowTitle("Generando documentos del cierre")
        carga.setWindowModality(Qt.WindowModal)
        carga.setMinimumDuration(0)
        carga.setMinimumWidth(420)
        carga.setValue(0)

        def progreso(texto, fraccion):
            carga.setLabelText(texto)
            carga.setValue(int(fraccion * 100))
            QApplication.processEvents()

        try:
            carpeta = self._generar(progreso)
        except Exception as e:
            carga.close()
            show_error(self, "Error", f"No se pudieron generar los documentos: {e}")
            return
        carga.close()
        show_success(self, "Cierre", f"Listo. Los documentos quedaron en:\n{carpeta}")
        self._refrescar()

    def _abrir_carpeta(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(self._carpeta))

    def _on_aplicar(self):
        if self._vista_previa():
            self.aplicado = True
            self.accept()
