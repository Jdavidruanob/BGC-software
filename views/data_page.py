import os

from PySide6.QtWidgets import (
    QWidget, QLabel, QVBoxLayout, QHBoxLayout, QGridLayout, QFrame,
    QScrollArea, QSizePolicy, QToolTip, QPushButton
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QColor, QFont

from config import load_styles, format_miles_colombian_int, STYLES_DIR, PRIMARY_COLOR, get_anio_vista, viendo_anio_pasado
from views.widgets.utilidades_dialog import UtilidadesDialog
from utils.message_boxes import show_error

VERDE = "#2E7D32"
ROJO = "#D32F2F"
AMBAR = "#F9A825"

MESES = {
    "01": "Ene", "02": "Feb", "03": "Mar", "04": "Abr", "05": "May", "06": "Jun",
    "07": "Jul", "08": "Ago", "09": "Sep", "10": "Oct", "11": "Nov", "12": "Dic",
}


def _mes_label(yyyymm):
    try:
        y, m = yyyymm.split("-")
        return f"{MESES.get(m, m)} {y[2:]}"
    except Exception:
        return yyyymm


class _BarChart(QWidget):
    """Gráfico de barras simple (recaudo por mes), dibujado con QPainter."""

    def __init__(self, data, color=PRIMARY_COLOR, parent=None):
        super().__init__(parent)
        self._data = data  # lista de (label, value)
        self._color = color
        self.setMinimumHeight(200)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        if not self._data:
            p.setPen(QColor("#888"))
            p.drawText(self.rect(), Qt.AlignCenter, "Sin datos de recaudo aún")
            return

        max_v = max((v for _, v in self._data), default=1) or 1
        pad_x, top, base_y = 16, 24, h - 34
        n = len(self._data)
        slot = (w - 2 * pad_x) / n
        bar_w = min(slot * 0.55, 90)

        p.setFont(QFont("", 8))
        for i, (label, val) in enumerate(self._data):
            cx = pad_x + i * slot + slot / 2
            bh = (base_y - top) * (val / max_v)
            x = cx - bar_w / 2
            p.fillRect(int(x), int(base_y - bh), int(bar_w), int(bh), QColor(self._color))
            p.setPen(QColor("#333"))
            p.drawText(int(cx - slot / 2), int(base_y + 6), int(slot), 16,
                       Qt.AlignCenter, label)
            p.setPen(QColor("#555"))
            p.drawText(int(cx - slot / 2), int(base_y - bh - 18), int(slot), 16,
                       Qt.AlignCenter, f"${format_miles_colombian_int(val)}")
        p.setPen(QColor("#DDD"))
        p.drawLine(pad_x, base_y, w - pad_x, base_y)


class _GroupedBarChart(QWidget):
    """Barras agrupadas para comparar dos series por mes (ej. Aportes vs Intereses)."""

    def __init__(self, labels, series, parent=None):
        # labels: lista de etiquetas de mes.
        # series: lista de dicts {"name": str, "color": str, "values": [int,...]}.
        super().__init__(parent)
        self._labels = labels
        self._series = series
        self._bar_rects = []  # [(QRect, serie_name, mes_label, valor), ...] para el tooltip al pasar el mouse.
        self.setMinimumHeight(240)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMouseTracking(True)

    def paintEvent(self, event):
        from PySide6.QtCore import QRect
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        self._bar_rects = []
        if not self._labels:
            p.setPen(QColor("#888"))
            p.drawText(self.rect(), Qt.AlignCenter, "Sin datos aún")
            return

        all_vals = [v for s in self._series for v in s["values"]]
        max_v = max(all_vals, default=1) or 1
        pad_x, top, base_y = 24, 40, h - 34
        n = len(self._labels)
        slot = (w - 2 * pad_x) / n
        ns = max(len(self._series), 1)
        group_w = min(slot * 0.7, 90)
        bar_w = group_w / ns

        # Leyenda (arriba).
        p.setFont(QFont("", 9))
        lx = pad_x
        for s in self._series:
            p.fillRect(lx, 12, 12, 12, QColor(s["color"]))
            p.setPen(QColor("#374151"))
            p.drawText(lx + 16, 22, s["name"])
            lx += 16 + p.fontMetrics().horizontalAdvance(s["name"]) + 24

        p.setFont(QFont("", 8))
        for i, label in enumerate(self._labels):
            cx = pad_x + i * slot + slot / 2
            for j, s in enumerate(self._series):
                val = s["values"][i]
                bh = (base_y - top) * (val / max_v)
                x = cx - group_w / 2 + j * bar_w
                rect = QRect(int(x), int(base_y - bh), int(max(bar_w - 2, 1)), int(bh))
                p.fillRect(rect, QColor(s["color"]))
                # Zona sensible al mouse: desde el techo del gráfico hasta la
                # base, no solo el alto de la barra, para poder leer el valor
                # aunque sea pequeño frente a las demás series.
                hit_rect = QRect(int(x), int(top), int(max(bar_w - 2, 1)), int(base_y - top))
                self._bar_rects.append((hit_rect, s["name"], label, val))
            p.setPen(QColor("#333"))
            p.drawText(int(cx - slot / 2), int(base_y + 6), int(slot), 16,
                       Qt.AlignCenter, label)
        p.setPen(QColor("#DDD"))
        p.drawLine(pad_x, base_y, w - pad_x, base_y)

    def mouseMoveEvent(self, event):
        pos = event.position().toPoint()
        for rect, name, label, val in self._bar_rects:
            if rect.contains(pos):
                QToolTip.showText(
                    event.globalPosition().toPoint(),
                    f"{name} · {label}: ${format_miles_colombian_int(val)}",
                    self,
                )
                return
        QToolTip.hideText()

    def leaveEvent(self, event):
        QToolTip.hideText()
        super().leaveEvent(event)


class DataPage(QWidget):
    """Tablero de datos: indicadores clave, salud de cartera y tendencia."""

    def __init__(self, db_manager=None):
        super().__init__()
        self.db_manager = db_manager
        self.setObjectName("dataPage")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        outer.addWidget(self.scroll)

        qss_path = os.path.join(STYLES_DIR, "home_page.qss")
        load_styles(self, qss_path)

        self._build()

    # ------------------------------------------------------------------ UI
    def _kpi(self, titulo, valor, color=PRIMARY_COLOR, subtitulo=None):
        card = QFrame()
        card.setObjectName("kpiCard")
        card.setStyleSheet(
            f"#kpiCard{{background:#FFFFFF;border:1px solid #E5E7EB;border-radius:12px;"
            f"border-left:6px solid {color};}}"
        )
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(2)
        t = QLabel(titulo)
        t.setStyleSheet("color:#6B7280;font-size:13px;")
        v = QLabel(valor)
        v.setStyleSheet(f"color:{color};font-size:22px;font-weight:bold;")
        lay.addWidget(t)
        lay.addWidget(v)
        if subtitulo:
            s = QLabel(subtitulo)
            s.setStyleSheet("color:#9CA3AF;font-size:11px;")
            lay.addWidget(s)
        return card

    def _seccion_titulo(self, texto):
        lbl = QLabel(texto)
        lbl.setStyleSheet("font-size:16px;font-weight:bold;color:#374151;margin-top:8px;")
        return lbl

    def _chart_card(self, titulo, widget, color=PRIMARY_COLOR):
        """Tarjeta blanca con acento lateral que envuelve un gráfico."""
        card = QFrame()
        card.setObjectName("chartCard")
        card.setStyleSheet(
            f"#chartCard{{background:#FFFFFF;border:1px solid #E5E7EB;border-radius:12px;"
            f"border-left:6px solid {color};}}"
        )
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(8)
        t = QLabel(titulo)
        t.setStyleSheet("font-size:15px;font-weight:bold;color:#374151;")
        lay.addWidget(t)
        lay.addWidget(widget)
        return card

    def _build(self):
        content = QWidget()
        root = QVBoxLayout(content)
        root.setContentsMargins(60, 30, 60, 30)
        root.setSpacing(16)
        root.setAlignment(Qt.AlignTop)

        header = QHBoxLayout()
        titulo = QLabel("Tablero de datos")
        titulo.setStyleSheet("font-size:24px;font-weight:bold;color:#111827;")
        header.addWidget(titulo)
        header.addStretch()

        btn_utilidades = QPushButton("Calcular Utilidades")
        btn_utilidades.setCursor(Qt.PointingHandCursor)
        btn_utilidades.setStyleSheet(
            f"QPushButton{{background:{AMBAR};color:white;font-size:15px;"
            f"font-weight:bold;padding:12px 22px;border-radius:8px;border:none;}}"
            f"QPushButton:hover{{background:#C77C02;}}"
        )
        btn_utilidades.clicked.connect(self._on_calcular_utilidades)
        btn_caja_menor = QPushButton("Caja menor y balances")
        btn_caja_menor.setCursor(Qt.PointingHandCursor)
        btn_caja_menor.setStyleSheet(
            "QPushButton{background:white;color:#92400E;font-size:15px;font-weight:bold;"
            "padding:12px 22px;border-radius:8px;border:2px solid #D97706;}"
            "QPushButton:hover{background:#FEF3C7;}"
        )
        btn_caja_menor.clicked.connect(lambda: self._on_caja_menor())
        header.addWidget(btn_caja_menor)
        btn_cierre = QPushButton("Cierre de año")
        btn_cierre.setCursor(Qt.PointingHandCursor)
        btn_cierre.setStyleSheet(
            "QPushButton{background:#1a365d;color:white;font-size:15px;font-weight:bold;"
            "padding:12px 22px;border-radius:8px;border:none;}"
            "QPushButton:hover{background:#2a4a7d;}"
        )
        btn_cierre.clicked.connect(self._on_cierre)
        header.addWidget(btn_cierre)
        header.addWidget(btn_utilidades)
        root.addLayout(header)

        if not self.db_manager:
            root.addWidget(QLabel("Sin conexión a datos."))
            self.scroll.setWidget(content)
            return

        try:
            m = self.db_manager.dashboard_metrics()
        except Exception as e:
            print(f"❌ Error cargando métricas del tablero: {e}")
            root.addWidget(QLabel("No se pudieron cargar las métricas."))
            self.scroll.setWidget(content)
            return

        def money(x):
            return f"${format_miles_colombian_int(x)}"

        # --- Arriba: indicadores clave ---
        row1 = QGridLayout()
        row1.setSpacing(14)
        row1.addWidget(self._kpi("Saldo en caja", money(m["saldo_caja"]), PRIMARY_COLOR), 0, 0)
        row1.addWidget(self._kpi("Aportes de socios", money(m["aportes_socios"]), PRIMARY_COLOR), 0, 1)
        row1.addWidget(self._kpi("Cartera por cobrar", money(m["cartera"]), PRIMARY_COLOR), 0, 2)
        row1.addWidget(self._kpi(
            "Administración (acumulado)", money(m["administracion"]), PRIMARY_COLOR,
            f"Papelería {money(m['papeleria'])} · Mora {money(m['mora_acumulada'])} · como en Inicio"), 0, 3)
        root.addLayout(row1)

        # Salarios pagados: acumulado del año. Va en su propia fila porque no
        # es un activo de la cooperativa como los de arriba, sino un gasto.
        row1b = QGridLayout()
        row1b.setSpacing(14)
        row1b.addWidget(self._kpi(
            "Salarios pagados (acumulado)", money(m["total_salarios"]), ROJO,
            "Sale de la caja"), 0, 0)
        root.addLayout(row1b)

        # --- Aportes e intereses (año fiscal en curso) ---
        try:
            extra = self.db_manager.dashboard_charts()
        except Exception as e:
            print(f"❌ Error cargando gráficas de aportes/intereses: {e}")
            extra = None

        if extra:
            root.addWidget(self._seccion_titulo(f"Aportes e intereses (año {get_anio_vista()})"))

            # KPIs del año fiscal en curso (no histórico: ver docstring de
            # dashboard_charts en db_manager.py).
            rowk = QGridLayout()
            rowk.setSpacing(14)
            rowk.addWidget(self._kpi(
                f"Aportes registrados ({get_anio_vista()})", money(extra["aportes_total"]), VERDE), 0, 0)
            rowk.addWidget(self._kpi(
                f"Intereses recaudados ({get_anio_vista()})", money(extra["intereses_total"]), PRIMARY_COLOR), 0, 1)
            root.addLayout(rowk)

            # Administración DEL AÑO: solo lo cobrado en los recibos de este año,
            # sin el saldo anterior que trae el acumulado de arriba. Es lo que se
            # puede comparar con la hoja de gastos de administración del año.
            rowa = QGridLayout()
            rowa.setSpacing(14)
            rowa.addWidget(self._kpi(
                f"Papelería cobrada ({get_anio_vista()})", money(extra["papeleria_total"]), VERDE,
                "Suma de los recibos del año"), 0, 0)
            rowa.addWidget(self._kpi(
                f"Mora cobrada ({get_anio_vista()})", money(extra["mora_total"]), VERDE,
                "Suma de los recibos del año"), 0, 1)
            root.addLayout(rowa)

            # Comparativo mensual: Aportes vs Intereses (barras agrupadas).
            meses_union = sorted(
                {d["mes"] for d in extra["aportes_mes"]}
                | {d["mes"] for d in extra["intereses_mes"]}
            )
            ap_map = {d["mes"]: d["total"] for d in extra["aportes_mes"]}
            it_map = {d["mes"]: d["total"] for d in extra["intereses_mes"]}
            labels = [_mes_label(mm) for mm in meses_union]
            series = [
                {"name": "Aportes", "color": VERDE,
                 "values": [ap_map.get(mm, 0) for mm in meses_union]},
                {"name": "Intereses", "color": PRIMARY_COLOR,
                 "values": [it_map.get(mm, 0) for mm in meses_union]},
            ]
            root.addWidget(self._chart_card(
                "Aportes vs. Intereses por mes", _GroupedBarChart(labels, series), PRIMARY_COLOR))

        # --- Medio: salud de cartera ---
        root.addWidget(self._seccion_titulo("Salud de la cartera"))
        row2 = QGridLayout()
        row2.setSpacing(14)
        row2.addWidget(self._kpi("Créditos al día", str(m["creditos_al_dia"]), VERDE), 0, 0)
        row2.addWidget(self._kpi("Créditos en mora", str(m["creditos_en_mora"]), ROJO), 0, 1)
        row2.addWidget(self._kpi("Recaudo del mes", money(m["recaudo_mes"]), VERDE), 0, 2)
        row2.addWidget(self._kpi(
            "Socios / Créditos vigentes",
            f"{m['socios_activos']} / {m['creditos_vigentes']}", PRIMARY_COLOR), 0, 3)
        root.addLayout(row2)

        # --- Abajo: mayores deudores + tendencia ---
        row3 = QHBoxLayout()
        row3.setSpacing(20)

        deudores_card = QFrame()
        deudores_card.setObjectName("summaryCard")
        dl = QVBoxLayout(deudores_card)
        dl.setContentsMargins(16, 12, 16, 12)
        dl.setSpacing(6)
        dl.addWidget(self._seccion_titulo("Mayores deudores"))
        if m["mayores_deudores"]:
            for d in m["mayores_deudores"]:
                row = QLabel(f"Letra {d['letra']} · {d['socios']} · {money(d['deuda'])}")
                row.setWordWrap(True)
                dl.addWidget(row)
        else:
            dl.addWidget(QLabel("Sin créditos vigentes."))
        dl.addStretch()
        row3.addWidget(deudores_card, 1)

        tendencia_card = QFrame()
        tendencia_card.setObjectName("summaryCard")
        tl = QVBoxLayout(tendencia_card)
        tl.setContentsMargins(16, 12, 16, 12)
        tl.setSpacing(6)
        tl.addWidget(self._seccion_titulo("Recaudo por mes"))
        datos = [(_mes_label(t["mes"]), t["total"]) for t in m["tendencia"]]
        tl.addWidget(_BarChart(datos))
        row3.addWidget(tendencia_card, 1)

        root.addLayout(row3)

        self.scroll.setWidget(content)

    def _on_cierre(self):
        from config import fiscal_year_actual, hoy_efectivo
        from views.widgets.cierre_anio_dialog import CierreAnioDialog

        db = self.db_manager
        # Año que se cierra: el que está pendiente; si no hay, el año contable en curso
        # (en diciembre, el que acaba de terminar).
        anio = db.cierre_pendiente() or int(fiscal_year_actual())
        if hoy_efectivo().month == 12:
            anio -= 1

        def seguro(fn):
            def envoltura(*a, **k):
                try:
                    return fn(*a, **k)
                except Exception:
                    db.conn.rollback()
                    raise
            return envoltura

        from config import DATA_ROOT_FOLDER
        from utils.cierre_documentos import carpeta_cierre, generar_documentos_cierre
        carpeta = carpeta_cierre(DATA_ROOT_FOLDER, anio)

        def generar(progreso):
            generar_documentos_cierre(db, anio, carpeta, progreso)
            return carpeta

        def vista_previa():
            """Muestra cómo termina el año y cómo empieza el siguiente; True si se aplicó."""
            from views.widgets.vista_previa_cierre_dialog import VistaPreviaCierreDialog
            datos = seguro(lambda: db.vista_previa_apertura(anio))()
            dlg = VistaPreviaCierreDialog(datos, seguro(lambda: db.aplicar_cierre(anio)), parent=self)
            dlg.exec()
            return dlg.aplicado

        dialogo = CierreAnioDialog(anio, seguro(lambda: db.revision_cierre(anio)),
                                   lambda: self._on_caja_menor(anio),
                                   seguro(lambda: db.confirmar_gastos_caja_menor(anio)),
                                   seguro(generar), carpeta, vista_previa=vista_previa, parent=self)
        dialogo.exec()
        if dialogo.aplicado:
            ventana = self.window()
            if hasattr(ventana, "aviso_cierre"):
                ventana.aviso_cierre.mostrar(db.cierre_pendiente())
            self.refresh_view()

    def _on_caja_menor(self, anio_inicial=None):
        import os
        from config import fiscal_year_actual, hoy_efectivo
        from views.widgets.caja_menor_dialog import CajaMenorDialog
        from utils.balances_familias import generar_balances

        actual = int(fiscal_year_actual())
        inicial = anio_inicial or (actual - 1 if hoy_efectivo().month == 12 else actual)
        db = self.db_manager

        def seguro(fn):
            def envoltura(*a, **k):
                try:
                    return fn(*a, **k)
                except Exception:
                    db.conn.rollback()  # una consulta fallida deja la sesión abortada
                    raise
            return envoltura

        def generar(anio, carpeta):
            salida = os.path.join(carpeta, f"Balance Anual {anio}")
            generar_balances(db, anio, salida)
            db.conn.rollback()  # solo lecturas: no deja la transacción abierta
            return salida

        CajaMenorDialog(seguro(db.caja_menor), seguro(db.guardar_caja_menor), seguro(generar),
                        [actual, actual - 1], inicial, parent=self).exec()

    def _on_calcular_utilidades(self):
        from config import fiscal_year_actual, hoy_efectivo

        actual = int(fiscal_year_actual())
        # Del 1 al 31 de diciembre arranca el año fiscal nuevo (casi sin datos);
        # lo que se quiere ver entonces es el que acaba de cerrar.
        inicial = actual - 1 if hoy_efectivo().month == 12 else actual
        if viendo_anio_pasado() and int(get_anio_vista()) in (actual, actual - 1):
            inicial = int(get_anio_vista())  # el que se está consultando

        def calcular(anio):
            try:
                return self.db_manager.calcular_utilidades(anio)
            except Exception:
                # Una consulta fallida deja la sesión de Postgres en
                # "transacción abortada"; se limpia para no arrastrar el error.
                self.db_manager.conn.rollback()
                raise

        def generar_excel(anio):
            """Pide dónde guardar y genera el Excel; None si se cancela."""
            import os
            from PySide6.QtWidgets import QFileDialog
            from config import DATA_ROOT_FOLDER
            from utils.estado_cuentas_generator import generar_estado_de_cuentas
            try:
                data = self.db_manager.estado_de_cuentas(anio)
            except Exception:
                self.db_manager.conn.rollback()
                raise
            sugerido = os.path.join(DATA_ROOT_FOLDER, str(anio),
                                    f"Estado de cuentas {anio}.xlsx")
            ruta, _ = QFileDialog.getSaveFileName(
                self, "Guardar Estado de cuentas", sugerido, "Excel (*.xlsx)")
            if not ruta:
                return None
            if not ruta.lower().endswith(".xlsx"):
                ruta += ".xlsx"
            return generar_estado_de_cuentas(data, ruta)

        UtilidadesDialog(calcular, [actual, actual - 1], inicial,
                         generar_excel=generar_excel, parent=self).exec()

    def refresh_view(self):
        print("🔁 Refrescando vista data")
        self._build()
