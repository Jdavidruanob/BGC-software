"""Franja que avisa cuando la app NO está trabajando contra la base real.

En producción no se muestra nada: la app se ve exactamente igual que siempre.
En pruebas aparece una banda ámbar permanente —sin botón de cerrar, a
propósito— indicando el entorno y contra qué base se está trabajando.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QWidget

import entorno


class EnvBanner(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("EnvBanner")
        self.setAttribute(Qt.WA_StyledBackground, True)

        layout = QHBoxLayout()
        layout.setContentsMargins(24, 8, 24, 8)

        self.label = QLabel(
            f"🧪  MODO PRUEBAS — los cambios NO afectan la base real  ·  "
            f"{entorno.descripcion_conexion()}"
        )
        self.label.setObjectName("EnvBannerLabel")
        # El texto es largo y no debe obligar a la ventana a ensancharse: en
        # pantallas pequeñas se recorta por la derecha, donde va el host. Lo
        # importante ("MODO PRUEBAS") queda siempre visible, y el detalle
        # completo se ve en el tooltip.
        self.label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.label.setToolTip(
            f"Entorno: {entorno.etiqueta()}\nBase: {entorno.descripcion_conexion()}"
        )

        layout.addWidget(self.label, 1)
        self.setLayout(layout)

        self.setStyleSheet(
            "#EnvBanner { background-color: #b45309; border-bottom: 2px solid #b45309; }"
            "#EnvBannerLabel { color: #ffffff; font-weight: 700; background: transparent; }"
        )

        # En producción el widget existe pero nunca se ve, así que el layout de
        # la ventana no cambia según el entorno.
        if entorno.es_produccion():
            self.hide()
