import os

from PySide6.QtWidgets import (
    QWidget, QLabel, QVBoxLayout, QHBoxLayout, QGridLayout, QFrame,
    QScrollArea, QPushButton
)
from PySide6.QtCore import Qt, QSize

from config import (
    load_styles, format_miles_colombian_int, STYLES_DIR, PRIMARY_COLOR, get_anio_vista,
    viendo_anio_pasado, load_svg_icon_tinted, get_hoy,
)
from views.widgets.utilidades_dialog import UtilidadesDialog
from views.widgets.charts import (
    BarChart, AreaChart, DonutChart, HBarList, GaugeRing, Sparkline, money_compact,
    AZUL_800, AZUL_600, AZUL_400, AZUL_200, AZUL_100, AZUL_50,
    VERDE_700, VERDE_100, ROJO_700, AMBAR_700, AMBAR_400, AMBAR_100,
    G300, G500, G600,
)

VERDE = VERDE_700
ROJO = ROJO_700
AMBAR = AMBAR_700

MESES = {
    "01": "Ene", "02": "Feb", "03": "Mar", "04": "Abr", "05": "May", "06": "Jun",
    "07": "Jul", "08": "Ago", "09": "Sep", "10": "Oct", "11": "Nov", "12": "Dic",
}
MESES_LARGOS = {
    1: "enero", 2: "febrero", 3: "marzo", 4: "abril", 5: "mayo", 6: "junio",
    7: "julio", 8: "agosto", 9: "septiembre", 10: "octubre", 11: "noviembre", 12: "diciembre",
}

# Colores de las clases de movimiento en las donas de entradas y salidas.
COLORES_ENTRADAS = {
    "Cuotas de crédito": AZUL_800,
    "Abonos a capital": AZUL_600,
    "Aportes": VERDE_700,
    "Intereses de abonos": AZUL_400,
    "Otros ingresos": G300,
}
COLORES_SALIDAS = {
    "Créditos entregados": AZUL_800,
    "Retiros de aportes": AMBAR_700,
    "Salario": AZUL_400,
    "Utilidades pagadas": VERDE_700,
    "Ajustes y otros": G300,
}


def _mes_label(yyyymm):
    try:
        y, m = yyyymm.split("-")
        return f"{MESES.get(m, m)} {y[2:]}"
    except Exception:
        return yyyymm


def money(x):
    return f"${format_miles_colombian_int(x)}"


class DataPage(QWidget):
    """Tablero de datos: indicadores clave, caja, cartera y rankings."""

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
    @staticmethod
    def _frame(nombre, estilo):
        card = QFrame()
        card.setObjectName(nombre)
        card.setAttribute(Qt.WA_StyledBackground, True)
        card.setStyleSheet(estilo)
        return card

    @staticmethod
    def _icon_chip(icono, color, fondo, size=40):
        chip = QLabel()
        chip.setFixedSize(size, size)
        chip.setAlignment(Qt.AlignCenter)
        chip.setStyleSheet(f"background:{fondo};border-radius:{size // 3}px;")
        chip.setPixmap(load_svg_icon_tinted(f"icons/{icono}", color, QSize(22, 22)).pixmap(22, 22))
        return chip

    def _hero(self, titulo, valor, subtitulo=None, icono=None, color=AZUL_800,
              fondo_icono=AZUL_50, extra=None):
        """Tarjeta grande de indicador: ícono, título, valor y detalle."""
        card = self._frame(
            "heroCard",
            "#heroCard{background:#ffffff;border:1px solid #e5e7eb;border-radius:14px;}"
            "#heroCard:hover{border:1px solid #93c5fd;}")
        if str(valor).strip() in ("$0", "0"):
            color = G500   # cero: gris, no verde ni rojo
        lay = QVBoxLayout(card)
        lay.setContentsMargins(18, 16, 18, 14)
        lay.setSpacing(4)
        top = QHBoxLayout()
        top.setSpacing(10)
        if icono:
            top.addWidget(self._icon_chip(icono, color if color != G500 else G600, fondo_icono))
        t = QLabel(titulo)
        t.setWordWrap(True)
        t.setStyleSheet("color:#4b5563;font-size:14px;font-weight:600;")
        top.addWidget(t, 1)
        lay.addLayout(top)
        v = QLabel(valor)
        v.setStyleSheet(f"color:{color};font-size:28px;font-weight:bold;margin-top:6px;")
        lay.addWidget(v)
        if subtitulo:
            s = QLabel(subtitulo)
            s.setWordWrap(True)
            s.setTextFormat(Qt.RichText)
            s.setStyleSheet("color:#4b5563;font-size:12px;")
            lay.addWidget(s)
        if extra is not None:
            lay.addWidget(extra)
        lay.addStretch()
        return card

    def _kpi(self, titulo, valor, color=PRIMARY_COLOR, subtitulo=None, acento=None):
        """Tarjeta compacta de indicador con filo de color a la izquierda."""
        acento = acento or color
        if str(valor).strip() in ("$0", "0"):
            color = G500
            acento = G300
        card = self._frame(
            "kpiCard",
            f"#kpiCard{{background:#ffffff;border:1px solid #e5e7eb;"
            f"border-left:4px solid {acento};border-radius:12px;}}"
            f"#kpiCard:hover{{background:#f9fafb;}}")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(2)
        t = QLabel(titulo)
        t.setWordWrap(True)
        t.setStyleSheet("color:#4b5563;font-size:13px;font-weight:600;border:none;")
        v = QLabel(valor)
        v.setStyleSheet(f"color:{color};font-size:22px;font-weight:bold;border:none;")
        lay.addWidget(t)
        lay.addWidget(v)
        if subtitulo:
            s = QLabel(subtitulo)
            s.setWordWrap(True)
            s.setTextFormat(Qt.RichText)
            s.setStyleSheet("color:#6b7280;font-size:12px;border:none;")
            lay.addWidget(s)
        return card

    def _seccion_titulo(self, texto, detalle=None):
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 14, 0, 0)
        lay.setSpacing(2)
        fila = QHBoxLayout()
        fila.setSpacing(10)
        barra = QFrame()
        barra.setFixedSize(5, 22)
        barra.setStyleSheet(f"background:{AZUL_800};border-radius:2px;")
        fila.addWidget(barra)
        lbl = QLabel(texto)
        lbl.setStyleSheet("font-size:19px;font-weight:bold;color:#1a365d;")
        fila.addWidget(lbl)
        fila.addStretch()
        lay.addLayout(fila)
        if detalle:
            d = QLabel(detalle)
            d.setWordWrap(True)
            d.setStyleSheet("color:#6b7280;font-size:13px;margin-left:15px;")
            lay.addWidget(d)
        return box

    def _chart_card(self, titulo, widget, subtitulo=None, pie=None):
        """Tarjeta blanca que envuelve un gráfico."""
        card = self._frame(
            "chartCard",
            "#chartCard{background:#ffffff;border:1px solid #e5e7eb;border-radius:14px;}")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(4)
        t = QLabel(titulo)
        t.setStyleSheet("font-size:16px;font-weight:bold;color:#1f2937;")
        lay.addWidget(t)
        if subtitulo:
            s = QLabel(subtitulo)
            s.setWordWrap(True)
            s.setTextFormat(Qt.RichText)
            s.setStyleSheet("font-size:12px;color:#6b7280;")
            lay.addWidget(s)
        lay.addSpacing(6)
        lay.addWidget(widget)
        if pie is not None:
            lay.addWidget(pie)
        lay.addStretch()
        return card

    @staticmethod
    def _pildora(texto, color, fondo):
        lbl = QLabel(texto)
        lbl.setTextFormat(Qt.RichText)
        lbl.setStyleSheet(
            f"background:{fondo};color:{color};border-radius:10px;padding:6px 12px;"
            f"font-size:13px;font-weight:600;")
        return lbl

    @staticmethod
    def _grid(stretches):
        g = QGridLayout()
        g.setHorizontalSpacing(16)
        g.setVerticalSpacing(16)
        for i, s in enumerate(stretches):
            g.setColumnStretch(i, s)
        return g

    def _build(self):
        content = QWidget()
        content.setObjectName("dataContent")
        content.setStyleSheet("#dataContent{background:#f3f4f6;}")
        root = QVBoxLayout(content)
        root.setContentsMargins(32, 24, 32, 32)
        root.setSpacing(16)
        root.setAlignment(Qt.AlignTop)

        anio = get_anio_vista()
        hoy = get_hoy()

        header = QHBoxLayout()
        tbox = QVBoxLayout()
        tbox.setSpacing(2)
        titulo = QLabel("Tablero de datos")
        titulo.setStyleSheet("font-size:26px;font-weight:bold;color:#111827;")
        tbox.addWidget(titulo)
        detalle = f"Año contable {anio} · cifras al {hoy.day} de {MESES_LARGOS[hoy.month]} de {hoy.year}"
        if viendo_anio_pasado():
            detalle = (f"Consultando el año contable {anio} · caja, cartera y socios "
                       f"muestran cómo están hoy")
        sub = QLabel(detalle)
        sub.setStyleSheet("font-size:14px;color:#4b5563;")
        tbox.addWidget(sub)
        header.addLayout(tbox)
        header.addStretch()

        btn_utilidades = QPushButton("Calcular Utilidades")
        btn_utilidades.setCursor(Qt.PointingHandCursor)
        btn_utilidades.setStyleSheet(
            f"QPushButton{{background:{PRIMARY_COLOR};color:white;font-size:15px;"
            f"font-weight:bold;padding:12px 22px;border-radius:8px;border:none;}}"
            f"QPushButton:hover{{background:#2a4a80;}}"
        )
        btn_utilidades.clicked.connect(self._on_calcular_utilidades)
        header.addWidget(btn_utilidades, 0, Qt.AlignVCenter)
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

        try:
            extra = self.db_manager.dashboard_charts()
        except Exception as e:
            print(f"❌ Error cargando gráficas de aportes/intereses: {e}")
            extra = None

        try:
            tab = self.db_manager.dashboard_tablero()
        except Exception as e:
            print(f"❌ Error cargando gráficas del tablero: {e}")
            try:
                self.db_manager.conn.rollback()
            except Exception:
                pass
            tab = None

        self._build_resumen(root, m, extra, tab, anio)
        if tab:
            self._build_caja(root, tab, anio)
        if extra:
            self._build_aportes(root, m, extra, anio)
        self._build_cartera(root, m, tab)
        self._build_rankings(root, m, tab)

        self.scroll.setWidget(content)

    # --------------------------------------------------------- secciones
    def _build_resumen(self, root, m, extra, tab, anio):
        """Indicadores clave arriba (los mismos de siempre, con más contexto)."""
        row = self._grid([1, 1, 1, 1])

        spark = None
        sub_caja = "Dinero disponible hoy"
        if tab and len(tab["flujo_mes"]) >= 2:
            saldos = [f["saldo_fin"] for f in tab["flujo_mes"]]
            spark = Sparkline(saldos, AZUL_800)
            sub_caja = "Saldo al cierre de cada mes del año"
        row.addWidget(self._hero("Saldo en caja", money(m["saldo_caja"]), sub_caja,
                                 "cash.svg", extra=spark), 0, 0)

        sub_aportes = None
        if tab:
            sub_aportes = (f"<b>{tab['socios_activos']}</b> socios activos de "
                           f"{tab['socios_total']}")
        row.addWidget(self._hero("Aportes de socios", money(m["aportes_socios"]),
                                 sub_aportes, "pig-money.svg"), 0, 1)

        sub_cartera = f"<b>{m['creditos_vigentes']}</b> créditos vigentes"
        if tab:
            sub_cartera += f" · {tab['socios_con_credito']} socios con crédito"
        if m["aportes_socios"]:
            pct = 100 * m["cartera"] / m["aportes_socios"]
            sub_cartera += f"<br>Prestado: <b>{pct:.0f}%</b> de los aportes"
        row.addWidget(self._hero("Cartera por cobrar", money(m["cartera"]),
                                 sub_cartera, "credit-card.svg"), 0, 2)

        row.addWidget(self._hero(
            "Administración (acumulado)", money(m["administracion"]),
            f"Papelería {money(m['papeleria'])} · Mora {money(m['mora_acumulada'])} · como en Inicio",
            "library.svg"), 0, 3)
        root.addLayout(row)

        # Fila de indicadores del año y del gasto de salarios.
        row2 = self._grid([1, 1, 1, 1, 1])
        # Salarios pagados: es un gasto, no un activo de la cooperativa.
        row2.addWidget(self._kpi(
            "Salarios pagados (acumulado)", money(m["total_salarios"]), PRIMARY_COLOR,
            "Sale de la caja", acento=AZUL_400), 0, 0)
        if extra:
            # KPIs del año fiscal que se consulta (no histórico: ver docstring
            # de dashboard_charts en db_manager.py).
            row2.addWidget(self._kpi(
                f"Aportes registrados ({anio})", money(extra["aportes_total"]), VERDE), 0, 1)
            row2.addWidget(self._kpi(
                f"Intereses recaudados ({anio})", money(extra["intereses_total"]), PRIMARY_COLOR), 0, 2)
            # Administración DEL AÑO: solo lo cobrado en los recibos de este año,
            # sin el saldo anterior que trae el acumulado de arriba. Es lo que se
            # puede comparar con la hoja de gastos de administración del año.
            row2.addWidget(self._kpi(
                f"Papelería cobrada ({anio})", money(extra["papeleria_total"]), VERDE,
                "Suma de los recibos del año"), 0, 3)
            row2.addWidget(self._kpi(
                f"Mora cobrada ({anio})", money(extra["mora_total"]), VERDE,
                "Suma de los recibos del año"), 0, 4)
        root.addLayout(row2)

    def _build_caja(self, root, tab, anio):
        flujo = tab["flujo_mes"]
        tot_ent = sum(tab["entradas"].values())
        tot_sal = sum(tab["salidas"].values())
        root.addWidget(self._seccion_titulo(
            f"Movimiento de caja (año {anio})",
            "Todo lo que entró y salió de la caja según el libro auxiliar."))

        pills = QHBoxLayout()
        pills.setSpacing(10)
        pills.addWidget(self._pildora(f"Entró {money(tot_ent)}", VERDE_700, VERDE_100))
        pills.addWidget(self._pildora(f"Salió {money(tot_sal)}", AMBAR_700, AMBAR_100))
        neto = tot_ent - tot_sal
        pills.addWidget(self._pildora(
            f"Diferencia {'+' if neto >= 0 else '−'}{money(abs(neto))}",
            AZUL_800, AZUL_100))
        pills.addStretch()
        root.addLayout(pills)

        labels = [_mes_label(f["mes"]) for f in flujo]
        g = self._grid([3, 2])
        g.addWidget(self._chart_card(
            "Saldo de caja al cierre de cada mes",
            AreaChart(labels, [f["saldo_fin"] for f in flujo], AZUL_800, height=270),
            "Cuánto dinero quedó en caja el último día de cada mes."), 0, 0)
        entradas = sorted(tab["entradas"].items(), key=lambda kv: -kv[1])
        g.addWidget(self._chart_card(
            "¿De dónde entra el dinero?",
            DonutChart([(k, v, COLORES_ENTRADAS.get(k, G300)) for k, v in entradas],
                       "Entradas del año", height=270)), 0, 1)

        series = [
            {"name": "Entradas", "color": VERDE_700, "values": [f["entradas"] for f in flujo]},
            {"name": "Salidas", "color": AMBAR_400, "values": [f["salidas"] for f in flujo]},
        ]
        g.addWidget(self._chart_card(
            "Entradas vs. salidas por mes", BarChart(labels, series, height=270),
            "Pase el mouse sobre una barra para ver el valor exacto."), 1, 0)
        salidas = sorted(tab["salidas"].items(), key=lambda kv: -kv[1])
        g.addWidget(self._chart_card(
            "¿En qué sale el dinero?",
            DonutChart([(k, v, COLORES_SALIDAS.get(k, G300)) for k, v in salidas],
                       "Salidas del año", height=270)), 1, 1)
        root.addLayout(g)

    def _build_aportes(self, root, m, extra, anio):
        root.addWidget(self._seccion_titulo(f"Aportes e intereses (año {anio})"))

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
        g = self._grid([3, 2])
        g.addWidget(self._chart_card(
            "Aportes vs. Intereses por mes", BarChart(labels, series, height=270)), 0, 0)

        # Recaudo por mes: últimos 6 meses (aportes + cuotas + abonos).
        datos = m["tendencia"]
        colores = [AZUL_200] * len(datos)
        if colores:
            colores[-1] = AZUL_800   # el mes más reciente, resaltado
        rec = BarChart(
            [_mes_label(t["mes"]) for t in datos],
            [{"name": "", "color": AZUL_200, "values": [t["total"] for t in datos],
              "colors": colores}],
            height=270, show_values=True)
        g.addWidget(self._chart_card(
            "Recaudo por mes", rec, "Aportes, cuotas y abonos de los últimos 6 meses."), 0, 1)
        root.addLayout(g)

    def _build_cartera(self, root, m, tab):
        root.addWidget(self._seccion_titulo(
            "Salud de la cartera", "Cómo están hoy los créditos vigentes."))

        vigentes = m["creditos_vigentes"]
        al_dia, en_mora = m["creditos_al_dia"], m["creditos_en_mora"]
        pct_al_dia = 100 * al_dia / vigentes if vigentes else 0

        g = self._grid([2, 1, 1])
        # Tarjeta con el anillo de créditos al día.
        anillo = QWidget()
        al = QHBoxLayout(anillo)
        al.setContentsMargins(0, 0, 0, 0)
        al.setSpacing(22)
        color_anillo = VERDE_700 if pct_al_dia >= 70 else (AMBAR_700 if pct_al_dia >= 40 else ROJO_700)
        al.addWidget(GaugeRing(pct_al_dia, color_anillo, "al día", height=150), 0, Qt.AlignVCenter)
        datos = QVBoxLayout()
        datos.setSpacing(8)

        def linea(color, texto):
            lbl = QLabel(f"<span style='color:{color};font-size:16px;'>●</span>&nbsp; {texto}")
            lbl.setTextFormat(Qt.RichText)
            lbl.setStyleSheet("font-size:14px;color:#374151;")
            return lbl

        datos.addWidget(linea(VERDE_700, f"<b>{al_dia}</b> créditos al día"))
        datos.addWidget(linea(ROJO_700, f"<b>{en_mora}</b> créditos con cuota vencida"))
        if tab:
            en_riesgo = sum(c["deuda"] for c in tab["creditos"] if c["en_mora"])
            datos.addWidget(linea(AMBAR_700, f"Deuda de esos créditos: <b>{money(en_riesgo)}</b>"))
            atr = tab["cobros_atrasados"]
            if atr["cantidad"]:
                datos.addWidget(linea(G500, f"{atr['cantidad']} cuotas de meses anteriores sin pagar "
                                            f"({money(atr['total'])})"))
        datos.addStretch()
        al.addLayout(datos, 1)
        g.addWidget(self._chart_card("Estado de los créditos", anillo), 0, 0, 2, 1)

        # Recaudo del mes, con la comparación contra el mes anterior.
        sub_recaudo = None
        t = m["tendencia"]
        mes_hoy = get_hoy().strftime("%Y-%m")
        if len(t) >= 2 and t[-1]["mes"] == mes_hoy and t[-2]["total"]:
            var = 100 * (t[-1]["total"] - t[-2]["total"]) / t[-2]["total"]
            arriba = var >= 0
            sub_recaudo = (f"<span style='color:{VERDE_700 if arriba else ROJO_700};font-weight:600;'>"
                           f"{'▲' if arriba else '▼'} {abs(var):.0f}%</span> frente a "
                           f"{_mes_label(t[-2]['mes'])}")
        g.addWidget(self._kpi("Créditos al día", str(al_dia), VERDE), 0, 1)
        g.addWidget(self._kpi("Créditos en mora", str(en_mora), ROJO), 0, 2)
        g.addWidget(self._kpi("Recaudo del mes", money(m["recaudo_mes"]), VERDE, sub_recaudo), 1, 1)
        g.addWidget(self._kpi(
            "Socios / Créditos vigentes",
            f"{m['socios_activos']} / {vigentes}", PRIMARY_COLOR), 1, 2)
        root.addLayout(g)

        if not tab:
            return
        g2 = self._grid([1, 1])
        # Cuotas por cobrar en los próximos meses.
        prox = tab["cobros_proximos"]
        atr = tab["cobros_atrasados"]
        labels, valores, colores, tips = [], [], [], []
        if atr["total"]:
            labels.append("Atrasado")
            valores.append(atr["total"])
            colores.append(ROJO_700)
            tips.append(f"Atrasado: {money(atr['total'])} · {atr['cantidad']} cuotas")
        for c in prox:
            labels.append(_mes_label(c["mes"]))
            valores.append(c["total"])
            colores.append(AZUL_600)
            tips.append(f"{_mes_label(c['mes'])}: {money(c['total'])} · {c['cantidad']} cuotas")
        g2.addWidget(self._chart_card(
            "Cuotas por cobrar en los próximos meses",
            BarChart(labels, [{"name": "", "color": AZUL_600, "values": valores,
                               "colors": colores, "tips": tips}], height=250, show_values=True),
            "Valor de las cuotas pendientes según su fecha de vencimiento."), 0, 0)

        # Créditos entregados por mes en el año.
        des = tab["desembolsos_mes"]
        total_des = sum(d["total"] for d in des)
        n_des = sum(d["cantidad"] for d in des)
        g2.addWidget(self._chart_card(
            "Créditos entregados por mes",
            BarChart([_mes_label(d["mes"]) for d in des],
                     [{"name": "", "color": AZUL_800, "values": [d["total"] for d in des],
                       "tips": [f"{_mes_label(d['mes'])}: {money(d['total'])} · "
                                f"{d['cantidad']} crédito{'s' if d['cantidad'] != 1 else ''}"
                                for d in des]}],
                     height=250, show_values=True),
            f"<b>{n_des}</b> créditos por <b>{money(total_des)}</b> en el año"
            + (f" · promedio {money_compact(total_des // n_des)}" if n_des else "")), 0, 1)
        root.addLayout(g2)

    def _build_rankings(self, root, m, tab):
        root.addWidget(self._seccion_titulo("Socios y créditos"))
        g = self._grid([1, 1])

        if tab:
            items = [
                (f"Letra {c['letra']} · {c['socios']}", c["deuda"],
                 ROJO_700 if c["en_mora"] else AZUL_800,
                 "Con cuota vencida" if c["en_mora"] else "Al día")
                for c in tab["creditos"][:8]
            ]
            sub = (f"Deuda pendiente por crédito. "
                   f"<span style='color:{ROJO_700};'>■</span> con cuota vencida · "
                   f"<span style='color:{AZUL_800};'>■</span> al día")
        else:
            items = [(f"Letra {d['letra']} · {d['socios']}", d["deuda"], AZUL_800, None)
                     for d in m["mayores_deudores"]]
            sub = "Deuda pendiente por crédito."
        g.addWidget(self._chart_card(
            "Mayores deudores", HBarList(items, "Sin créditos vigentes."), sub), 0, 0)

        if tab:
            total_aportes = m["aportes_socios"] or 1
            aport = [(a["nombre"], a["saldo"], VERDE_700,
                      f"{100 * a['saldo'] / total_aportes:.1f}% de todos los aportes".replace(".", ","))
                     for a in tab["top_aportantes"]]
            g.addWidget(self._chart_card(
                "Mayores aportantes", HBarList(aport, "Sin aportes registrados."),
                "Saldo de aportes de cada socio."), 0, 1)
        root.addLayout(g)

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
