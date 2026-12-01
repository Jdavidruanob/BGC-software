from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QFrame, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
)
from PySide6.QtCore import Qt

from config import format_miles_colombian_int


class _NumericItem(QTableWidgetItem):
    """Ítem de tabla que ordena por un valor numérico (no por texto)."""

    def __init__(self, text, value):
        super().__init__(text)
        self._value = value
        self.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)

    def __lt__(self, other):
        try:
            return self._value < other._value
        except AttributeError:
            return super().__lt__(other)


def _dinero(x):
    signo = "-" if x < 0 else ""
    return f"{signo}${format_miles_colombian_int(abs(x))}"


def _decimal(x, decimales):
    """Número con coma decimal, como se escribe en Colombia."""
    return f"{x:.{decimales}f}".replace(".", ",")


class UtilidadesDialog(QDialog):
    """Muestra la utilidad calculada por socio para el año fiscal en curso.

    Explica el cálculo paso a paso (para que cualquiera pueda comprobarlo) y
    lista a cada socio con su saldo de aportes y su utilidad. No exporta a
    Excel todavía, eso queda para una plantilla futura.
    """

    def __init__(self, data, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Utilidades de socios — Año {data['anio']}")
        self.setModal(True)
        self.setMinimumSize(760, 720)

        intereses = data["intereses"]
        salarios = data["salarios"]
        total_aportes = data["total_aportes"]
        factor = data["factor"]
        a_repartir = intereses - salarios
        repartido = sum(d["utilidad"] for d in data["detalle"])
        diferencia = a_repartir - repartido

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        titulo = QLabel(f"Utilidades de socios — Año {data['anio']}")
        titulo.setStyleSheet("font-size:20px;font-weight:bold;color:#111827;")
        layout.addWidget(titulo)

        layout.addWidget(self._cuadro_calculo(
            data["anio"], intereses, salarios, a_repartir, total_aportes, factor))

        regla = QLabel(
            "<b>Utilidad de cada socio</b> = su saldo de aportes × el factor"
        )
        regla.setStyleSheet("font-size:15px;color:#111827;")
        layout.addWidget(regla)

        layout.addWidget(self._tabla(data["detalle"]), 1)

        layout.addWidget(self._pie(a_repartir, repartido, diferencia,
                                   len(data["detalle"]), total_aportes))

        botones = QHBoxLayout()
        botones.addStretch()
        btn_cerrar = QPushButton("Cerrar")
        btn_cerrar.setCursor(Qt.PointingHandCursor)
        btn_cerrar.setMinimumHeight(36)
        btn_cerrar.clicked.connect(self.accept)
        botones.addWidget(btn_cerrar)
        layout.addLayout(botones)

    # ------------------------------------------------------------------ partes
    def _cuadro_calculo(self, anio, intereses, salarios, a_repartir, total_aportes, factor):
        """Cálculo del factor, un paso por renglón."""
        marco = QFrame()
        marco.setStyleSheet(
            "QFrame{background:#f3f4f6;border:1px solid #d1d5db;border-radius:8px;}"
            "QLabel{border:none;background:transparent;color:#111827;font-size:15px;}"
        )
        grilla = QGridLayout(marco)
        grilla.setContentsMargins(16, 12, 16, 12)
        grilla.setHorizontalSpacing(12)
        grilla.setVerticalSpacing(6)
        grilla.setColumnStretch(1, 1)

        pasos = [
            ("1.", f"Intereses cobrados en el año {anio}", _dinero(intereses), False),
            ("2.", "Menos: salarios pagados", f"− {_dinero(salarios)}", False),
            ("3.", "Utilidad a repartir  (1 − 2)", _dinero(a_repartir), True),
            ("4.", "Total de aportes de todos los socios", _dinero(total_aportes), False),
            ("5.", "Factor  (3 ÷ 4)", _decimal(factor, 5), True),
        ]
        for fila, (num, texto, valor, resaltar) in enumerate(pasos):
            peso = "font-weight:bold;" if resaltar else ""
            n = QLabel(num)
            n.setStyleSheet(peso)
            t = QLabel(texto)
            t.setStyleSheet(peso)
            v = QLabel(valor)
            v.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            v.setStyleSheet(peso)
            grilla.addWidget(n, fila, 0)
            grilla.addWidget(t, fila, 1)
            grilla.addWidget(v, fila, 2)

        por_mil = QLabel(
            f"Esto significa que por cada $1.000 de aportes, "
            f"le corresponden <b>${_decimal(factor * 1000, 2)}</b> de utilidad."
        )
        por_mil.setWordWrap(True)
        por_mil.setStyleSheet("color:#374151;")
        grilla.addWidget(por_mil, len(pasos), 0, 1, 3)
        return marco

    def _tabla(self, detalle):
        table = QTableWidget(len(detalle), 3)
        table.setHorizontalHeaderLabels(["Socio", "Saldo de aportes", "Utilidad"])
        table.verticalHeader().setVisible(False)
        table.verticalHeader().setDefaultSectionSize(34)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setSelectionMode(QAbstractItemView.NoSelection)
        table.setAlternatingRowColors(True)
        table.setStyleSheet(
            "QTableWidget{font-size:15px;}"
            "QHeaderView::section{font-size:14px;font-weight:bold;padding:6px;}"
        )
        header = table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header.setMinimumSectionSize(150)

        # Se llena ANTES de activar el orden: con el orden activo, cada setItem
        # reordena la tabla y las celdas siguientes caen en otra fila (las
        # filas quedaban con el saldo y la utilidad vacíos).
        for row, d in enumerate(detalle):
            nombre_item = QTableWidgetItem(d["socio"])
            nombre_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            table.setItem(row, 0, nombre_item)

            saldo_item = _NumericItem(_dinero(d["saldo"]), d["saldo"])
            saldo_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            table.setItem(row, 1, saldo_item)

            utilidad_item = _NumericItem(_dinero(d["utilidad"]), d["utilidad"])
            utilidad_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            table.setItem(row, 2, utilidad_item)

        table.setSortingEnabled(True)
        table.sortByColumn(0, Qt.AscendingOrder)
        return table

    def _pie(self, a_repartir, repartido, diferencia, n_socios, total_aportes):
        pie = QLabel()
        pie.setWordWrap(True)
        pie.setStyleSheet("font-size:15px;color:#111827;")
        texto = (
            f"<b>Total repartido entre los socios: {_dinero(repartido)}</b><br>"
            f"Utilidad a repartir (paso 3): {_dinero(a_repartir)}"
        )
        if diferencia:
            # Dos redondeos explican una diferencia: el factor se redondea a 5
            # decimales (error máximo 0,000005 × total de aportes) y cada
            # utilidad a pesos enteros (medio peso por socio). Más que eso no
            # es redondeo, hay que revisar.
            tolerancia = total_aportes * 0.000005 + n_socios * 0.5 + 1
            if abs(diferencia) <= tolerancia:
                texto += (
                    f"<br>Diferencia por redondeo (del factor y de los pesos): "
                    f"{_dinero(diferencia)}"
                )
            else:
                texto += (
                    f"<br><span style='color:#b91c1c;'>Diferencia: {_dinero(diferencia)} "
                    "(es mayor al redondeo; conviene revisar los saldos)</span>"
                )
        pie.setText(texto)
        return pie
