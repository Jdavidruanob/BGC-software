"""Selector del año contable (barra superior) y aviso cuando no es el actual.

El selector es solo para CONSULTAR: cambia qué año muestran Auxiliar, Socios y
Datos, pero no cambia la fecha con la que se registra nada.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal, QPointF
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QWidget

from config import anios_contables, get_anio_vista, fiscal_year_actual


class _ComboConFlecha(QComboBox):
    """Combo que dibuja su propia flecha «⌄».

    Con el estilo QSS de la app (esquinas redondeadas, sin borde) Qt deja de
    pintar la flecha del desplegable y parece una caja de texto. Se dibuja a
    mano en vez de depender de un ícono que haya que empaquetar.
    """

    def paintEvent(self, evento):
        super().paintEvent(evento)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pen = QPen(QColor("#1a365d"), 2.4)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        cx, cy = self.width() - 18, self.height() / 2
        p.drawPolyline([QPointF(cx - 5, cy - 2.5), QPointF(cx, cy + 2.5), QPointF(cx + 5, cy - 2.5)])
        p.end()


class SelectorAnioContable(QWidget):
    """«Año contable: [2026 ▾]» para la barra superior."""

    anio_cambiado = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        etiqueta = QLabel("Año contable:")
        etiqueta.setStyleSheet(
            "color:#cbd5e1;font-size:14px;font-weight:600;background:transparent;")
        layout.addWidget(etiqueta)

        self.combo = _ComboConFlecha()
        self.combo.setMinimumHeight(34)
        self.combo.setMinimumWidth(120)
        self.combo.setCursor(Qt.PointingHandCursor)
        self.combo.setStyleSheet(
            "QComboBox{background:white;color:#1a365d;font-size:15px;font-weight:bold;"
            "border:1px solid #2a4a80;border-radius:8px;padding:2px 30px 2px 12px;}"
            "QComboBox:hover{border-color:#dbeafe;}"
            "QComboBox::drop-down{border:none;width:30px;}"
            "QComboBox::down-arrow{image:none;}"
            "QComboBox QAbstractItemView{background:white;color:#1a365d;font-size:16px;"
            "selection-background-color:#dbeafe;selection-color:#1a365d;}"
        )
        self.combo.setToolTip(
            "Elige el año contable (1 dic – 30 nov) que quieres consultar.\n"
            "Es solo para ver: lo que registres se guarda con la fecha de hoy.")
        for anio in anios_contables():
            self.combo.addItem(str(anio), str(anio))
        layout.addWidget(self.combo)

        self.refrescar()
        self.combo.activated.connect(self._al_elegir)

    def refrescar(self):
        """Pone el selector en el año que se está consultando."""
        self.combo.blockSignals(True)
        self.combo.setCurrentIndex(max(0, self.combo.findData(get_anio_vista())))
        self.combo.blockSignals(False)

    def _al_elegir(self, _indice):
        self.anio_cambiado.emit(self.combo.currentData())


class AvisoAnioPasado(QWidget):
    """Franja ámbar visible mientras se consulta un año que no es el actual."""

    volver = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("AvisoAnioPasado")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(
            "#AvisoAnioPasado{background:#fef3c7;border-bottom:1px solid #b45309;}"
            "#AvisoAnioPasado QLabel{color:#78350f;font-size:15px;background:transparent;}"
            "#AvisoAnioPasado QPushButton{background:#78350f;color:white;font-size:14px;"
            "font-weight:bold;border-radius:6px;padding:6px 14px;}"
            "#AvisoAnioPasado QPushButton:hover{background:#451a03;}"
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(24, 8, 24, 8)

        self.texto = QLabel()
        self.texto.setWordWrap(True)
        layout.addWidget(self.texto, 1)

        self.boton = QPushButton()
        self.boton.setCursor(Qt.PointingHandCursor)
        self.boton.clicked.connect(self.volver.emit)
        layout.addWidget(self.boton)
        self.hide()

    def actualizar(self):
        """Muestra u oculta el aviso según el año que se esté consultando."""
        anio = get_anio_vista()
        actual = fiscal_year_actual()
        if anio == actual:
            self.hide()
            return
        self.texto.setText(
            f"📅  Estás <b>consultando el año contable {anio}</b> (solo para ver). "
            f"Aplica a Auxiliar, Socios y Datos; <b>Inicio muestra la situación de hoy</b> "
            f"y todo lo que registres se guarda con la fecha de hoy."
        )
        self.boton.setText(f"Volver a {actual}")
        self.show()


class AvisoCierrePendiente(QWidget):
    """Franja roja mientras un año contable terminó y su cierre no se ha aplicado."""

    ir_al_cierre = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("AvisoCierrePendiente")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(
            "#AvisoCierrePendiente{background:#fee2e2;border-bottom:1px solid #b91c1c;}"
            "#AvisoCierrePendiente QLabel{color:#b91c1c;font-size:15px;background:transparent;}"
            "#AvisoCierrePendiente QPushButton{background:#b91c1c;color:white;font-size:14px;"
            "font-weight:bold;border-radius:6px;padding:6px 14px;}"
            "#AvisoCierrePendiente QPushButton:hover{background:#7f1d1d;}"
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(24, 8, 24, 8)
        self.texto = QLabel()
        self.texto.setWordWrap(True)
        layout.addWidget(self.texto, 1)
        self.boton = QPushButton("Ir a Cierre de año")
        self.boton.setCursor(Qt.PointingHandCursor)
        self.boton.clicked.connect(self.ir_al_cierre.emit)
        layout.addWidget(self.boton)
        self.hide()

    def mostrar(self, anio) -> None:
        """Muestra el aviso para `anio`, o lo oculta si no hay cierre pendiente (None)."""
        if not anio:
            self.hide()
            return
        self.texto.setText(
            f"🔒  <b>Cierre de {anio} pendiente.</b> El sistema sigue en {anio}: todo lo que "
            f"registres queda con fecha 30 de noviembre de {anio}. Si el recibo es del año "
            f"nuevo, haz primero el cierre."
        )
        self.show()
