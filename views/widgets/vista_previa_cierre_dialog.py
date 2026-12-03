from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton, QLineEdit,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
)

from config import format_miles_colombian_int
from utils.message_boxes import show_error, show_success


def _d(x):
    return f"{'-' if x < 0 else ''}${format_miles_colombian_int(abs(int(x)))}"


class VistaPreviaCierreDialog(QDialog):
    """Cómo termina el año y con qué arranca el siguiente, antes de aplicar el cierre.

    `datos` es `DBManager.vista_previa_apertura`; `aplicar()` ejecuta el cierre
    (`DBManager.aplicar_cierre`). Aplicar exige escribir CERRAR.
    """

    def __init__(self, datos, aplicar, parent=None):
        super().__init__(parent)
        self._datos, self._aplicar = datos, aplicar
        self.aplicado = False
        a, sig = datos["anio"], datos["siguiente"]
        self.setWindowTitle(f"Vista previa: cierre {a} y arranque {sig}")
        self.setModal(True)
        self.setMinimumSize(720, 700)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(10)
        t = QLabel(f"Así termina {a} y así empieza {sig}")
        t.setStyleSheet("font-size:20px;font-weight:bold;color:#111827;")
        lay.addWidget(t)
        aviso = QLabel("Esto es solo una vista previa: no se ha cambiado nada. Al aplicar el cierre "
                       "se pagan las utilidades en efectivo (salen de caja), mora y papelería "
                       "vuelven a 0 y el sistema deja de estar congelado en 30 de noviembre.")
        aviso.setWordWrap(True)
        aviso.setStyleSheet("color:#6B7280;font-size:13px;")
        lay.addWidget(aviso)

        g = QGridLayout()
        g.setHorizontalSpacing(16)
        filas = [
            (f"Saldo en caja al 30-nov-{a} (antes de pagar utilidades)", _d(datos["caja_antes"]), False),
            (f"Utilidades a pagar en efectivo ({len(datos['pagos'])} socios, factor "
             f"{datos['factor']:.5f})", "- " + _d(datos["total_pagos"]), False),
            (f"Saldo en caja con el que arranca {sig}", _d(datos["caja_despues"]), True),
            ("Total aportes de los socios (no cambia)", _d(datos["total_aportes"]), False),
            ("Saldo de créditos (no cambia)", _d(datos["saldo_creditos"]), False),
            (f"Papelería {a} (vuelve a 0)", _d(datos["total_admin_actual"]) + "  →  $0", False),
            (f"Mora {a} (vuelve a 0)", _d(datos["total_mora_actual"]) + "  →  $0", False),
            (f"Administración (caja menor) con la que arranca {sig}",
             _d(datos["caja_menor_inicial_siguiente"]), True),
        ]
        for i, (texto, valor, negrita) in enumerate(filas):
            l, v = QLabel(texto), QLabel(valor)
            v.setAlignment(Qt.AlignRight)
            if negrita:
                l.setStyleSheet("font-weight:bold;")
                v.setStyleSheet("font-weight:bold;")
            g.addWidget(l, i, 0)
            g.addWidget(v, i, 1)
        lay.addLayout(g)

        sub = QLabel("Pago de utilidades por socio")
        sub.setStyleSheet("font-size:15px;font-weight:bold;margin-top:6px;")
        lay.addWidget(sub)
        tabla = QTableWidget(len(datos["pagos"]), 3)
        tabla.setHorizontalHeaderLabels(["Socio", "Aportes", "Utilidad a pagar"])
        tabla.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        for i, p in enumerate(datos["pagos"]):
            for c, texto in enumerate((p["socio"], _d(p["aportes"]), _d(p["utilidad"]))):
                item = QTableWidgetItem(texto)
                if c:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                tabla.setItem(i, c, item)
        lay.addWidget(tabla, 1)

        conf = QHBoxLayout()
        conf.addWidget(QLabel("Para aplicar el cierre escribe CERRAR:"))
        self.edit = QLineEdit()
        self.edit.setMaximumWidth(140)
        self.edit.textChanged.connect(self._validar)
        conf.addWidget(self.edit)
        conf.addStretch()
        self.btn = QPushButton(f"Aplicar cierre {a} y empezar {sig}")
        self.btn.setEnabled(False)
        self.btn.setStyleSheet(
            "QPushButton{background:#B91C1C;color:white;font-weight:bold;padding:10px 20px;"
            "border-radius:8px;border:none;}QPushButton:disabled{background:#D1D5DB;color:#6B7280;}")
        self.btn.clicked.connect(self._on_aplicar)
        cerrar = QPushButton("Cancelar")
        cerrar.clicked.connect(self.reject)
        conf.addWidget(self.btn)
        conf.addWidget(cerrar)
        lay.addLayout(conf)

    def _validar(self, texto):
        self.btn.setEnabled(texto.strip().upper() == "CERRAR")

    def _on_aplicar(self):
        self.btn.setEnabled(False)
        try:
            self._aplicar()
        except Exception as e:
            show_error(self, "No se aplicó el cierre", f"No se hizo ningún cambio. Motivo: {e}")
            self.btn.setEnabled(True)
            return
        self.aplicado = True
        show_success(self, "Cierre aplicado",
                     f"El cierre de {self._datos['anio']} quedó aplicado. El sistema ya trabaja "
                     f"en {self._datos['siguiente']}.")
        self.accept()
