from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QFrame, QLabel, QPushButton,
    QComboBox, QWidget,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
)
from PySide6.QtCore import Qt

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices

from config import format_miles_colombian_int
from utils.message_boxes import show_error, show_success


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
    """Muestra la utilidad calculada por socio de un año fiscal a elección.

    Explica el cálculo paso a paso (para que cualquiera pueda comprobarlo) y
    lista a cada socio con su saldo de aportes y su utilidad. No exporta a
    Excel todavía, eso queda para una plantilla futura.

    `calcular(anio)` devuelve los datos de ese año (ver
    `DBManager.calcular_utilidades`); `anios` son los años ofrecidos en el
    selector y `anio_inicial` el que se muestra al abrir.
    """

    def __init__(self, calcular, anios, anio_inicial, generar_excel=None, parent=None):
        super().__init__(parent)
        self._calcular = calcular
        self._generar_excel = generar_excel
        self.setWindowTitle("Utilidades de socios")
        self.setModal(True)
        self.setMinimumSize(760, 720)

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(24, 20, 24, 20)
        self._layout.setSpacing(12)

        encabezado = QHBoxLayout()
        titulo = QLabel("Utilidades de socios — Año fiscal")
        titulo.setStyleSheet("font-size:20px;font-weight:bold;color:#111827;")
        encabezado.addWidget(titulo)
        self.selector = QComboBox()
        self.selector.setStyleSheet("font-size:18px;font-weight:bold;")
        self.selector.setMinimumHeight(36)
        for a in anios:
            self.selector.addItem(str(a), str(a))
        self.selector.setCurrentIndex(max(0, self.selector.findData(str(anio_inicial))))
        encabezado.addWidget(self.selector)
        encabezado.addStretch()
        self._layout.addLayout(encabezado)

        # Todo lo que depende del año vive aquí y se rehace al cambiar el selector.
        self._cuerpo = QWidget()
        self._cuerpo_layout = QVBoxLayout(self._cuerpo)
        self._cuerpo_layout.setContentsMargins(0, 0, 0, 0)
        self._cuerpo_layout.setSpacing(12)
        self._layout.addWidget(self._cuerpo, 1)

        botones = QHBoxLayout()
        if generar_excel is not None:
            btn_excel = QPushButton("📥  Descargar Estado de cuentas (Excel)")
            btn_excel.setCursor(Qt.PointingHandCursor)
            btn_excel.setMinimumHeight(40)
            btn_excel.setStyleSheet(
                "QPushButton{background:#1a365d;color:white;font-size:15px;"
                "font-weight:bold;border-radius:8px;padding:6px 18px;}"
                "QPushButton:hover{background:#2a4a80;}")
            btn_excel.setToolTip(
                "Genera el Excel del estado de cuentas del año elegido, con las "
                "mismas cifras de esta pantalla.")
            btn_excel.clicked.connect(self._descargar_excel)
            botones.addWidget(btn_excel)
        botones.addStretch()
        btn_cerrar = QPushButton("Cerrar")
        btn_cerrar.setCursor(Qt.PointingHandCursor)
        btn_cerrar.setMinimumHeight(36)
        btn_cerrar.clicked.connect(self.accept)
        botones.addWidget(btn_cerrar)
        self._layout.addLayout(botones)

        self.selector.currentIndexChanged.connect(self._al_cambiar_anio)
        self._mostrar(self.selector.currentData())

    def _descargar_excel(self):
        """Pide dónde guardar el Excel del año elegido, lo genera y lo abre."""
        anio = self.selector.currentData()
        try:
            ruta = self._generar_excel(anio)
        except PermissionError:
            show_error(self, "Estado de cuentas",
                       "No se pudo guardar el archivo. Si ya lo tienes abierto en "
                       "Excel, ciérralo e inténtalo de nuevo.")
            return
        except Exception as e:
            print(f"❌ Error generando el estado de cuentas {anio}: {e}")
            show_error(self, "Estado de cuentas",
                       "No se pudo generar el Excel del estado de cuentas.")
            return
        if ruta:  # None = canceló el cuadro de guardar
            show_success(self, "Estado de cuentas", f"Se guardó el archivo:\n{ruta}")
            QDesktopServices.openUrl(QUrl.fromLocalFile(ruta))

    def _al_cambiar_anio(self, _indice):
        self._mostrar(self.selector.currentData())

    def _mostrar(self, anio):
        """Calcula y dibuja el año elegido, reemplazando lo que hubiera."""
        while self._cuerpo_layout.count():
            item = self._cuerpo_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        try:
            data = self._calcular(anio)
        except Exception as e:
            print(f"❌ Error calculando utilidades {anio}: {e}")
            aviso = QLabel("No se pudieron calcular las utilidades de este año.")
            aviso.setStyleSheet("font-size:16px;color:#b91c1c;")
            self._cuerpo_layout.addWidget(aviso)
            self._cuerpo_layout.addStretch()
            return

        self.setWindowTitle(f"Utilidades de socios — Año {data['anio']}")
        intereses = data["intereses"]
        salarios = data["salarios"]
        total_aportes = data["total_aportes"]
        factor = data["factor"]
        ajuste = data.get("ajuste", 0)
        a_repartir = intereses - salarios + ajuste
        repartido = sum(d["utilidad"] for d in data["detalle"])
        diferencia = a_repartir - repartido
        lay = self._cuerpo_layout

        lay.addWidget(self._periodo(data))

        lay.addWidget(self._cuadro_calculo(
            data["anio"], intereses, salarios, a_repartir, total_aportes, factor,
            data.get("pagos_salario"), ajuste, data.get("ajuste_nota", "")))

        if data["cerrado"] and data.get("pagos_salario") != 12:
            aviso = QLabel(
                f"⚠ Se encontraron <b>{data.get('pagos_salario')} pagos de salario</b> en el "
                f"libro auxiliar dentro de este año; lo normal son 12 (uno por mes). "
                f"Conviene revisar que no falte ni sobre ninguno."
            )
            aviso.setWordWrap(True)
            aviso.setStyleSheet(
                "font-size:14px;color:#92400e;background:#fef3c7;"
                "border:1px solid #f59e0b;border-radius:6px;padding:6px 10px;")
            lay.addWidget(aviso)

        regla = QLabel(
            "<b>Utilidad de cada socio</b> = su saldo de aportes × el factor"
        )
        regla.setStyleSheet("font-size:15px;color:#111827;")
        lay.addWidget(regla)

        lay.addWidget(self._tabla(data["detalle"]), 1)

        lay.addWidget(self._pie(a_repartir, repartido, diferencia, len(data["detalle"])))

    def _periodo(self, data):
        def fecha(iso):
            a, m, d = iso.split("-")
            return f"{int(d)}/{int(m)}/{a}"

        corte = (
            f"Los saldos de aportes y los salarios son los que había al "
            f"<b>{fecha(data['fin'])}</b>, sin contar lo que se haya hecho después."
            if data["cerrado"] else
            "Año fiscal en curso: los saldos de aportes son los de hoy."
        )
        lbl = QLabel(
            f"Periodo: del <b>{fecha(data['inicio'])}</b> al <b>{fecha(data['fin'])}</b>. {corte}"
        )
        lbl.setWordWrap(True)
        lbl.setStyleSheet("font-size:14px;color:#374151;")
        return lbl

    # ------------------------------------------------------------------ partes
    def _cuadro_calculo(self, anio, intereses, salarios, a_repartir, total_aportes, factor,
                        pagos_salario=None, ajuste=0, ajuste_nota=""):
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

        texto_pagos = f" ({pagos_salario} pagos)" if pagos_salario is not None else ""
        pasos = [
            ("1.", f"Intereses cobrados en el año {anio} (cuotas y abonos)", _dinero(intereses), False),
            ("2.", f"Menos: salarios pagados{texto_pagos}", f"− {_dinero(salarios)}", False),
        ]
        formula = "1 − 2"
        n = 3
        if ajuste:
            if ajuste < 0:
                pasos.append((f"{n}.", "Menos: ajuste de cierre (ver nota)", f"− {_dinero(-ajuste)}", False))
                formula += f" − {n}"
            else:
                pasos.append((f"{n}.", "Más: ajuste de cierre (ver nota)", f"+ {_dinero(ajuste)}", False))
                formula += f" + {n}"
            n += 1
        pasos += [
            (f"{n}.", f"Utilidad a repartir  ({formula})", _dinero(a_repartir), True),
            (f"{n + 1}.", "Total de aportes de todos los socios", _dinero(total_aportes), False),
            (f"{n + 2}.", f"Factor  ({n} ÷ {n + 1})", _decimal(factor, 5), True),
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
        if ajuste and ajuste_nota:
            nota = QLabel(f"<i>Nota sobre el ajuste:</i> {ajuste_nota}")
            nota.setWordWrap(True)
            nota.setStyleSheet("color:#92400e;font-size:13px;")
            grilla.addWidget(nota, len(pasos) + 1, 0, 1, 3)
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

    def _pie(self, a_repartir, repartido, diferencia, n_socios):
        pie = QLabel()
        pie.setWordWrap(True)
        pie.setStyleSheet("font-size:15px;color:#111827;")
        texto = (
            f"<b>Total repartido entre los socios: {_dinero(repartido)}</b><br>"
            f"Utilidad a repartir: {_dinero(a_repartir)}"
        )
        if diferencia:
            # El factor es exacto: solo el redondeo de cada utilidad a pesos
            # enteros (máximo medio peso por socio) puede explicar una
            # diferencia. Más que eso no es redondeo, hay que revisar.
            if abs(diferencia) <= n_socios * 0.5 + 1:
                texto += f"<br>Diferencia por redondeo a pesos enteros: {_dinero(diferencia)}"
            else:
                texto += (
                    f"<br><span style='color:#b91c1c;'>Diferencia: {_dinero(diferencia)} "
                    "(es mayor al redondeo; conviene revisar los saldos)</span>"
                )
        pie.setText(texto)
        return pie
