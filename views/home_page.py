import os
from PySide6.QtWidgets import (
    QWidget, QPushButton, QLabel, QVBoxLayout, QHBoxLayout, QFrame,
    QScrollArea, QStackedWidget, QSizePolicy, QInputDialog,
    QRadioButton, QDateEdit, QButtonGroup  # <--- IMPORTANTE: Faltaban estos
)
from PySide6.QtCore import Qt, QSize, QDate, QUrl # <--- IMPORTANTE: Faltaba QDate
from PySide6.QtGui import QDesktopServices, QIcon
from config import (
    load_styles, load_svg_icon, load_svg_icon_tinted, format_miles_colombian_int,
    STYLES_DIR, DYNAMIC_DATA_BASE_DIR, DATA_ROOT_FOLDER,
    get_hoy, get_hoy_str, set_fecha_simulada, reset_fecha_normal # <--- Funciones de tiempo
)
from views.widgets.forms.form_aporte import FormAporte
from views.widgets.forms.form_pago_credito import FormPagoCredito
from views.widgets.forms.form_combinado import FormCombinado
from views.widgets.forms.form_nuevo_credito import FormNuevoCredito
from views.widgets.forms.form_retiro import FormRetiro
from views.widgets.forms.form_devolucion_total import FormDevolucionTotal
from views.widgets.forms.form_salario import FormSalario
from views.widgets.flow_layout import FlowWidget
from views.widgets.adjust_balance_dialog import EditSaldoDialog
from views.widgets.edit_admin_dialog import EditAdminDialog 
from utils.message_boxes import show_error, show_success, show_warning, show_info


def _icono_operacion(ruta):
    """Icono de los botones de operación: gris oscuro normal, blanco cuando la
    operación está elegida (el fondo pasa a azul)."""
    tam = QSize(24, 24)
    icono = QIcon()
    gris = load_svg_icon_tinted(ruta, "#374151", tam).pixmap(tam)
    blanco = load_svg_icon_tinted(ruta, "#ffffff", tam).pixmap(tam)
    azul = load_svg_icon_tinted(ruta, "#1a365d", tam).pixmap(tam)
    icono.addPixmap(gris, QIcon.Normal, QIcon.Off)
    icono.addPixmap(azul, QIcon.Active, QIcon.Off)
    icono.addPixmap(blanco, QIcon.Normal, QIcon.On)
    icono.addPixmap(blanco, QIcon.Active, QIcon.On)
    return icono


class HomePage(QWidget):
    def __init__(self, aporte_svc, retiro_svc, pago_svc, credito_svc, combinado_svc,
                 caja_svc, db_manager, assistant_page, window, devolucion_total_svc=None,
                 salario_svc=None):
        super().__init__()
        self.setObjectName("HomePage")
        self.db_manager = db_manager
        self.assistant_page = assistant_page
        self.main_window = window
        self._caja_service = caja_svc

        main_layout = QHBoxLayout()
        main_layout.setContentsMargins(32, 24, 32, 20)
        main_layout.setSpacing(24)

        # =================================================
        # 1. PANEL IZQUIERDO (Formularios)
        # =================================================
        self.left_panel = QWidget()
        left_layout = QVBoxLayout()
        left_layout.setContentsMargins(0, 0, 0, 0)
        self._left_layout = left_layout

        self.container = QFrame()
        self.container.setObjectName("HomeCard")

        container_layout = QVBoxLayout()
        container_layout.setContentsMargins(0, 0, 0, 0)

        # --- Header ---
        header = QFrame()
        header.setObjectName("HomeCardHeader")
        header_layout = QVBoxLayout()
        header_layout.setContentsMargins(20, 20, 20, 12)

        title = QLabel("Operaciones")
        title.setObjectName("homeTitle")
        subtitle = QLabel("Aportes, créditos, pagos y retiros")
        subtitle.setObjectName("homeSubtitle")

        header_layout.addWidget(title)
        header_layout.addWidget(subtitle)
        header.setLayout(header_layout)

        # --- Botones de Operación ---
        # Envuelven a una segunda fila si no caben a lo ancho. Con un
        # QHBoxLayout el ancho mínimo de la ventana era la SUMA de los botones,
        # y al llegar al sexto la ventana empezó a pedir más ancho que la
        # pantalla. Ver views/widgets/flow_layout.py.
        # espaciado=0 a propósito: la QSS ya da `margin: 0 4px` a cada botón,
        # que es exactamente la separación que tenían con el QHBoxLayout
        # original (que usaba setSpacing(0)). Añadir espaciado aquí los
        # separaría más de lo que estaban.
        button_row = FlowWidget(margenes=(14, 12, 14, 12), espaciado=0)
        button_row.setObjectName("OperationsBar")
        # QWidget (a diferencia de QFrame) no pinta fondo/borde de QSS a menos
        # que se active esto explícitamente.
        button_row.setAttribute(Qt.WA_StyledBackground, True)

        self.btn_aporte = QPushButton(" Aporte")
        self.btn_aporte.setIconSize(QSize(24, 24))
        self.btn_aporte.setIcon(_icono_operacion("icons/pig-money.svg"))
        self.btn_aporte.setCheckable(True)
        self.btn_aporte.setProperty("btnType", "operacion")
        self.btn_aporte.clicked.connect(self.toggle_aporte)

        self.btn_pago_credito = QPushButton(" Pago Crédito")
        self.btn_pago_credito.setIconSize(QSize(24, 24))
        self.btn_pago_credito.setIcon(_icono_operacion("icons/cash.svg"))
        self.btn_pago_credito.setCheckable(True)
        self.btn_pago_credito.setProperty("btnType", "operacion")
        self.btn_pago_credito.clicked.connect(self.toggle_pago_credito)

        self.btn_nuevo_credito = QPushButton(" Nuevo Crédito")
        self.btn_nuevo_credito.setIconSize(QSize(24, 24))
        self.btn_nuevo_credito.setIcon(_icono_operacion("icons/circle-plus.svg"))
        self.btn_nuevo_credito.setCheckable(True)
        self.btn_nuevo_credito.setProperty("btnType", "operacion")
        self.btn_nuevo_credito.clicked.connect(self.toggle_nuevo_credito)

        self.btn_retiro = QPushButton(" Retiro")
        self.btn_retiro.setIconSize(QSize(26, 26))
        self.btn_retiro.setIcon(_icono_operacion("icons/cash-move.svg"))
        self.btn_retiro.setCheckable(True)
        self.btn_retiro.setProperty("btnType", "operacion")
        self.btn_retiro.clicked.connect(self.toggle_retiro)

        self.btn_devolucion_total = QPushButton(" Devolución Total")
        self.btn_devolucion_total.setIconSize(QSize(26, 26))
        self.btn_devolucion_total.setIcon(_icono_operacion("icons/cash-move.svg"))
        self.btn_devolucion_total.setCheckable(True)
        self.btn_devolucion_total.setProperty("btnType", "operacion")
        self.btn_devolucion_total.clicked.connect(self.toggle_devolucion_total)

        self.btn_salario = QPushButton(" Pagar Salario")
        self.btn_salario.setIconSize(QSize(24, 24))
        self.btn_salario.setIcon(_icono_operacion("icons/cash.svg"))
        self.btn_salario.setCheckable(True)
        self.btn_salario.setProperty("btnType", "operacion")
        self.btn_salario.clicked.connect(self.toggle_salario)

        button_row.addWidget(self.btn_aporte)
        button_row.addWidget(self.btn_pago_credito)
        button_row.addWidget(self.btn_nuevo_credito)
        button_row.addWidget(self.btn_retiro)
        button_row.addWidget(self.btn_devolucion_total)
        button_row.addWidget(self.btn_salario)

        # --- Stack de Formularios ---
        self.form_container = QFrame()
        self.form_container.setObjectName("DynamicForm")
        self.form_layout = QVBoxLayout()
        self.form_container.setLayout(self.form_layout)

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.NoFrame)

        self.stack = QStackedWidget()

        self.form_aporte = FormAporte(aporte_svc, self.db_manager, self.assistant_page)
        self.page_pago = FormPagoCredito(pago_svc, self.db_manager, self.assistant_page)
        self.form_nuevo_credito = FormNuevoCredito(credito_svc, self.db_manager, self.main_window, self.assistant_page)
        self.form_retiro = FormRetiro(retiro_svc, self.db_manager)
        self.form_aporte_pago = FormCombinado(combinado_svc, self.db_manager, self.assistant_page)
        self.form_devolucion_total = FormDevolucionTotal(devolucion_total_svc, self.db_manager)
        self.form_salario = FormSalario(salario_svc, self.db_manager)

        # Conectar señales de actualización
        self.form_aporte.operation_registered.connect(self.refresh_view)
        self.page_pago.operation_registered.connect(self.refresh_view)
        self.form_nuevo_credito.operation_registered.connect(self.refresh_view)
        self.form_retiro.operation_registered.connect(self.refresh_view)
        self.form_aporte_pago.operation_registered.connect(self.refresh_view)
        self.form_devolucion_total.operation_registered.connect(self.refresh_view)
        self.form_salario.operation_registered.connect(self.refresh_view)

        self.stack.addWidget(self.form_aporte)             # 0
        self.stack.addWidget(self.page_pago)               # 1
        self.stack.addWidget(self.form_nuevo_credito)      # 2
        self.stack.addWidget(self.form_retiro)             # 3
        self.stack.addWidget(self.form_aporte_pago)        # 4
        self.stack.addWidget(self.form_devolucion_total)   # 5
        self.stack.addWidget(self.form_salario)            # 6

        scroll_area.setWidget(self.stack)
        self.form_layout.addWidget(scroll_area)
        self._mostrar_form(False)

        # --- Armado del Panel Izquierdo ---
        container_layout.addWidget(header)
        container_layout.addWidget(button_row)
        container_layout.addWidget(self.form_container, 1)
        self.container.setLayout(container_layout)

        left_layout.addWidget(self.container)
        left_layout.addStretch(1)
        self.left_panel.setLayout(left_layout)

        # =================================================
        # 2. PANEL DERECHO (Resumen + Admin + Fecha)
        # =================================================
        self.right_panel = QWidget()
        right_layout = QVBoxLayout()
        right_layout.setAlignment(Qt.AlignTop)
        right_layout.setSpacing(20)

        # 1) Resumen Widget
        resumen = self.create_resumen_widget()
        right_layout.addWidget(resumen)

        # 1b) Notificaciones de inicio (próximos pagos, mora, movimientos)
        right_layout.addWidget(self.create_notificaciones_widget())

        # --- Panel de Administración ---
        self.admin_panel = QWidget()
        admin_layout = QVBoxLayout()
        admin_layout.setContentsMargins(0, 16, 0, 0)
        admin_layout.setSpacing(12)

        # Fila 1: Editar Saldo y Admin
        row_admin_actions = QHBoxLayout()
        row_admin_actions.setSpacing(10)
        
        btn_editar_saldo = QPushButton(" Ajuste Caja")
        btn_editar_saldo.setObjectName("btnEditarSaldo")
        btn_editar_saldo.setIcon(load_svg_icon("icons/edit.svg"))
        btn_editar_saldo.clicked.connect(self.editar_saldo_en_caja)
        btn_editar_saldo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        
        btn_editar_admin = QPushButton(" Editar Admin")
        btn_editar_admin.setObjectName("btnEditarAdmin")
        btn_editar_admin.setIcon(load_svg_icon("icons/edit.svg"))
        btn_editar_admin.clicked.connect(self.editar_gastos_admin)
        btn_editar_admin.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        row_admin_actions.addWidget(btn_editar_saldo)
        row_admin_actions.addWidget(btn_editar_admin)
        admin_layout.addLayout(row_admin_actions)

        # Antes: btn_cambiar_bd
        self.btn_abrir_archivos = QPushButton("  Abrir Carpeta de Archivos")
        self.btn_abrir_archivos.setObjectName("btnCambiarBD") # Mantenemos ID para estilo (o crea uno nuevo)
        # Usamos icono de carpeta si tienes 'folder.svg', sino mantenemos 'database.svg' o cambias a otro
        self.btn_abrir_archivos.setIcon(load_svg_icon("icons/folder.svg")) 
        self.btn_abrir_archivos.clicked.connect(self.abrir_carpeta_archivos)
        admin_layout.addWidget(self.btn_abrir_archivos)

        # --- SECCIÓN DE FECHA (NUEVO) ---
        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet("color: #6b7280; margin-top: 10px; margin-bottom: 5px;")
        admin_layout.addWidget(sep)

        lbl_fecha = QLabel("Configuración de Fecha")
        lbl_fecha.setStyleSheet("font-weight: bold; color: #374151;")
        admin_layout.addWidget(lbl_fecha)

        # Radio Buttons
        self.rb_normal = QRadioButton("Fecha Normal (Hoy)")
        self.rb_simulada = QRadioButton("Modo Simulación")
        self.rb_normal.setChecked(True) # Por defecto

        self.bg_fecha = QButtonGroup(self)
        self.bg_fecha.addButton(self.rb_normal)
        self.bg_fecha.addButton(self.rb_simulada)

        # Conectar cambios
        self.bg_fecha.buttonClicked.connect(self.on_date_mode_changed)

        row_radios = QHBoxLayout()
        row_radios.addWidget(self.rb_normal)
        row_radios.addWidget(self.rb_simulada)
        admin_layout.addLayout(row_radios)

        # Widget oculto para elegir fecha
        self.widget_simulacion = QWidget()
        layout_sim = QVBoxLayout(self.widget_simulacion)
        layout_sim.setContentsMargins(0, 5, 0, 0)
        
        row_picker = QHBoxLayout()
        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("yyyy-MM-dd")
        self.date_edit.setDate(QDate.currentDate())
        self.date_edit.setMinimumHeight(32)
        
        btn_confirmar_fecha = QPushButton("Confirmar Fecha")
        btn_confirmar_fecha.setCursor(Qt.PointingHandCursor)
        btn_confirmar_fecha.setObjectName("confirmDate")
        btn_confirmar_fecha.clicked.connect(self.aplicar_fecha_simulada)

        row_picker.addWidget(self.date_edit)
        row_picker.addWidget(btn_confirmar_fecha)
        
        layout_sim.addLayout(row_picker)
        
        # Inicialmente oculto
        self.widget_simulacion.setVisible(False)
        admin_layout.addWidget(self.widget_simulacion)

        # -------------------------------

        self.admin_panel.setLayout(admin_layout)
        right_layout.addWidget(self.admin_panel)

        # =================================================
        # 3. ARMADO PRINCIPAL
        # =================================================
        self.right_panel.setLayout(right_layout)
        main_layout.addWidget(self.left_panel, 2.5)
        main_layout.addWidget(self.right_panel, 1.5)
        
        self.setLayout(main_layout)
        qss_path = os.path.join(STYLES_DIR , "home_page.qss")
        load_styles(self, qss_path)

    # --- LÓGICA DE FECHA NUEVA ---

    def on_date_mode_changed(self, button):
        if button == self.rb_normal:
            self.widget_simulacion.setVisible(False)
            reset_fecha_normal()
            show_success(self, "Modo Normal", f"Fecha reestablecida a hoy: {get_hoy()}")
            self.refresh_forms() # Refrescar formularios para que tomen la nueva fecha
        else:
            self.widget_simulacion.setVisible(True)
            # No aplicamos nada aún, esperamos al botón confirmar

    def aplicar_fecha_simulada(self):
        qdate = self.date_edit.date()
        fecha_py = qdate.toPython() # Convertir a datetime.date
        set_fecha_simulada(fecha_py)
        
        show_success(self, "Viaje en el Tiempo", f"Sistema configurado al: {fecha_py}")
        self.refresh_forms() # IMPORTANTE: Refrescar formularios

    def _mostrar_form(self, visible):
        """Muestra u oculta el formulario; cuando está visible ocupa todo el
        alto libre de la tarjeta (sin scroll interno innecesario)."""
        self.form_container.setVisible(visible)
        self._left_layout.setStretch(0, 100 if visible else 0)

    def create_resumen_widget(self):
        """Construye el widget 'Resumen de Caja' con desglose de Administración."""
        # Un solo viaje a la base para saldo, papelería, mora y conteo de créditos.
        cursor = self.db_manager.conn.cursor()
        cursor.execute("""
            SELECT
              (SELECT value FROM config WHERE key = 'saldo_en_caja') AS caja,
              (SELECT value FROM config WHERE key = 'total_admin')   AS admin,
              (SELECT value FROM config WHERE key = 'total_mora')    AS mora,
              (SELECT COUNT(*) FROM creditos) AS ncred
        """)
        r = cursor.fetchone()
        saldo_caja = int(r["caja"]) if r and r["caja"] is not None else 0
        papeleria = int(r["admin"]) if r and r["admin"] is not None else 0
        total_mora = int(r["mora"]) if r and r["mora"] is not None else 0
        gran_total_admin = papeleria + total_mora
        # Con el cierre del año anterior aplicado, Administración es la caja menor:
        # lo que sobró del año pasado + papelería y mora de este año - gastos.
        caja_menor = None
        try:
            from config import fiscal_year_actual
            anio_actual = int(fiscal_year_actual())
            if self.db_manager.cierre_aplicado(anio_actual - 1):
                caja_menor = self.db_manager.caja_menor(anio_actual)
        except Exception:
            self.db_manager.conn.rollback()
        total_creditos = int(r["ncred"]) if r and r["ncred"] is not None else 0


        # --- Construcción visual ---
        frame = QFrame()
        frame.setObjectName("summaryCard")
        v = QVBoxLayout(frame)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        # Header
        header = QFrame()
        header.setObjectName("summaryHeader")
        hl = QHBoxLayout(header)
        hl.setContentsMargins(10, 6, 10, 6)
        lbl = QLabel("Resumen de Caja")
        lbl.setObjectName("summaryTitle")
        hl.addWidget(lbl)
        header.setLayout(hl)

        # Body
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(16, 16, 16, 16)
        bl.setSpacing(6) # Espaciado un poco más ajustado

        # Función helper mejorada con indentación
        def add_row(label, value, is_bold=False, is_subitem=False, destacado=False):
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            
            # Label
            lbl_text = QLabel(label)
            row.addWidget(lbl_text, alignment=Qt.AlignLeft)
            
            # Valor
            val_lbl = QLabel(value)
            val_lbl.setObjectName("summaryValueBold") # Estilo negrita grande
            if destacado:
                val_lbl.setObjectName("summaryValueMain")   # cifra clave en verde
                lbl_text.setStyleSheet("font-weight: 700; font-size: 15px;")
            

            row.addStretch()
            row.addWidget(val_lbl, alignment=Qt.AlignRight)
            bl.addLayout(row)

        # --- Filas ---
        add_row("Saldo en Caja:", f"$ {format_miles_colombian_int(saldo_caja)}", is_bold=True, destacado=True)
        
        # Sección Admin con desglose
        if caja_menor:
            m = lambda x: f"$ {format_miles_colombian_int(x)}"
            add_row("Administración Total:", m(caja_menor["saldo"]), is_bold=True)
            add_row("- Saldo año anterior:", m(caja_menor["saldo_anterior"] or 0), is_subitem=True)
            add_row("- Papelería:", m(caja_menor["ingresos_papeleria"]), is_subitem=True)
            add_row("- Por Mora:", m(caja_menor["ingresos_mora"]), is_subitem=True)
            add_row("- Gastos:", "- " + m(caja_menor["total_gastos"]), is_subitem=True)
        else:
            add_row("Administración Total:", f"$ {format_miles_colombian_int(gran_total_admin)}", is_bold=True)
            add_row("- Papelería:", f"$ {format_miles_colombian_int(papeleria)}", is_subitem=True)
            add_row("- Por Mora:", f"$ {format_miles_colombian_int(total_mora)}", is_subitem=True)
        
        # Separador visual opcional o espacio
        spacer = QFrame()
        spacer.setFrameShape(QFrame.HLine)
        spacer.setStyleSheet("color: #6b7280;")
        bl.addWidget(spacer)

        add_row("Créditos Activos:", str(total_creditos), is_bold=True)

        v.addWidget(header)
        v.addWidget(body)

        return frame

    def create_notificaciones_widget(self):
        """Panel 'Al día de hoy': próximos pagos, cuotas en mora y movimientos recientes."""
        frame = QFrame()
        frame.setObjectName("summaryCard")
        v = QVBoxLayout(frame)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        header = QFrame()
        header.setObjectName("summaryHeader")
        hl = QHBoxLayout(header)
        hl.setContentsMargins(10, 6, 10, 6)
        lbl = QLabel("Al día de hoy")
        lbl.setObjectName("summaryTitle")
        hl.addWidget(lbl)
        v.addWidget(header)

        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(12, 8, 14, 12)   # margen derecho: no tapar el scroll
        bl.setSpacing(3)

        def corto_socios(socios):
            """Primer socio (dos palabras) + '+N' si hay más, para no envolver."""
            if not socios:
                return ""
            partes = [p.strip() for p in socios.split(",") if p.strip()]
            if not partes:
                return ""
            primero = " ".join(partes[0].split()[:2])
            return primero if len(partes) == 1 else f"{primero} +{len(partes) - 1}"

        MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]

        def fecha_corta(f):
            """'2026-12-12' -> '12 dic' (el año completo queda en el tooltip)."""
            try:
                y, m, d = str(f)[:10].split("-")
                return f"{int(d)} {MESES[int(m) - 1]}"
            except Exception:
                return str(f)

        def fila(fecha, etiqueta, nombre, monto, mora=False):
            marco = QFrame()
            marco.setAttribute(Qt.WA_StyledBackground, True)
            marco.setObjectName("notifRowMora" if mora else "notifRow")
            marco.setToolTip(f"{fecha} · {etiqueta} · {nombre} · {monto}")
            h = QHBoxLayout(marco)
            h.setContentsMargins(8, 5, 8, 5)
            h.setSpacing(6)
            lf = QLabel(fecha_corta(fecha))
            lf.setObjectName("notifFecha")
            lf.setFixedWidth(44)
            le = QLabel(etiqueta)
            le.setObjectName("notifTag")
            ln = QLabel(nombre)
            ln.setObjectName("notifNombre")
            ln.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            lm = QLabel(monto)
            lm.setObjectName("notifMontoMora" if mora else "notifMonto")
            lm.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            h.addWidget(lf)
            h.addWidget(le)
            h.addWidget(ln, 1)
            h.addWidget(lm)
            return marco

        def seccion(titulo, items, armar, vacio, mora=False):
            t = QLabel(titulo.upper())
            t.setObjectName("notifSeccionMora" if mora else "notifSeccion")
            bl.addWidget(t)
            if not items:
                e = QLabel(vacio)
                e.setObjectName("notifVacio")
                bl.addWidget(e)
                return
            for it in items:
                bl.addWidget(armar(it))

        try:
            proximos = self.db_manager.upcoming_installments(limit=6)
            mora = self.db_manager.overdue_installments(limit=6)
            movimientos = self.db_manager.recent_movements(limit=6)
        except Exception as e:
            print(f"❌ Error cargando notificaciones de inicio: {e}")
            proximos, mora, movimientos = [], [], []

        def dinero(x):
            return f"${format_miles_colombian_int(x)}"

        seccion(
            "Próximos pagos", proximos,
            lambda c: fila(c["fecha_vencimiento"], f"L{c['credito_letra']}",
                           corto_socios(c["socios"]), dinero(c["cuota_mensual"])),
            "No hay cuotas por vencer en los próximos 30 días.",
        )
        seccion(
            "En mora", mora,
            lambda c: fila(c["fecha_vencimiento"], f"L{c['credito_letra']}",
                           corto_socios(c["socios"]), dinero(c["cuota_mensual"]), mora=True),
            "Sin cuotas en mora.",
            mora=True,
        )
        seccion(
            "Movimientos recientes", movimientos,
            lambda m: fila(m["fecha"], str(m["tipo"]).replace("_", " ").title()[:10],
                           corto_socios(m["socio"]), dinero(m["monto"])),
            "Sin movimientos recientes.",
        )
        bl.addStretch()

        # El cuerpo va dentro de un área con scroll y alto máximo; el encabezado
        # "Al día de hoy" queda fijo arriba (fuera del scroll).
        scroll = QScrollArea()
        scroll.setObjectName("notifScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setMaximumHeight(360)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll.setStyleSheet("QScrollArea#notifScroll{background:transparent;border:none;}")
        scroll.setWidget(body)
        v.addWidget(scroll)
        return frame

    def editar_saldo_en_caja(self):
        saldo_actual = self._caja_service.get_saldo_caja()
        dlg = EditSaldoDialog(saldo_actual, self)
        if dlg.exec():
            monto_ajuste, motivo, nuevo_saldo = dlg.get_data()
            self._caja_service.adjust_caja(monto_ajuste, motivo, nuevo_saldo)
            show_success(self, "Ajuste Realizado",
                         f"Se registró un ajuste de: {format_miles_colombian_int(monto_ajuste)}\n"
                         f"Nuevo saldo: $ {format_miles_colombian_int(nuevo_saldo)}")
            self.refresh_view()

    def editar_gastos_admin(self):
        """Abre el diálogo para editar papelería, % de mora y la numeración
        (próximo recibo / próxima letra)."""
        current_papeleria = self._caja_service.get_total_admin()
        current_mora = self._caja_service.get_porcentaje_mora()
        current_fondo_mora = self._caja_service.get_total_mora()
        cur_recibo = self.db_manager.get_next_recibo()
        cur_letra = self.db_manager.get_next_letra()
        dlg = EditAdminDialog(current_papeleria, current_mora, cur_recibo, cur_letra, self,
                              current_fondo_mora=current_fondo_mora)
        if dlg.exec():
            new_papeleria, new_mora, new_recibo, new_letra, new_fondo_mora = dlg.get_data()
            self._caja_service.set_admin_config(new_papeleria, new_mora, new_fondo_mora)
            mensajes = [
                f"Papelería: $ {format_miles_colombian_int(new_papeleria)}",
                f"Fondo mora: $ {format_miles_colombian_int(new_fondo_mora)}",
                f"Tasa Mora: {new_mora}",
            ]
            # Solo se toca la numeración si el usuario la cambió (evita reinicios
            # accidentales de las secuencias).
            try:
                if new_recibo != cur_recibo:
                    self.db_manager.set_next_recibo(new_recibo)
                    mensajes.append(f"Próximo recibo: {new_recibo}")
                if new_letra != cur_letra:
                    self.db_manager.set_next_letra(new_letra)
                    mensajes.append(f"Próxima letra: {new_letra}")
            except Exception as e:
                show_error(self, "Numeración",
                           f"No se pudo cambiar la numeración (¿otra ventana ocupada?):\n{e}")
                return
            show_success(self, "Configuración Actualizada", "\n".join(mensajes))
            self.refresh_view()

    # --- NUEVA FUNCIÓN: ABRIR CARPETA ---
    def abrir_carpeta_archivos(self):
        """Abre directamente la carpeta 'Archivos_BGC' en el explorador."""
        import os
        folder_path = DATA_ROOT_FOLDER
        os.makedirs(folder_path, exist_ok=True)

        # QUrl.fromLocalFile crea una URL compatible con el SO
        # QDesktopServices.openUrl abre esa URL con el programa predeterminado (Explorador de archivos)
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(folder_path)):
            show_error(self, "Error", f"No se pudo abrir la carpeta:\n{folder_path}")

    def cambiar_base_datos(self):
        """Abre el explorador de archivos para seleccionar una BD de año anterior."""
        from PySide6.QtWidgets import QFileDialog
        
        # Comienza en la carpeta de la aplicación (Archivos_BGC)
        start_dir = os.path.join(DYNAMIC_DATA_BASE_DIR, "Archivos_BGC")
        
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar Base de Datos",
            start_dir,
            "Base de Datos SQLite (*.db);;Todos los archivos (*.*)"
        )

        if not file_path:
            return  # Usuario canceló

        if not os.path.exists(file_path):
            show_error(self, "Error", "El archivo seleccionado no existe.")
            return

        try:
            # Desconectar la BD actual
            if self.db_manager.conn:
                self.db_manager.conn.close()
            
            # Cambiar la ruta de la BD en el mismo db_manager
            self.db_manager.db_path = file_path
            
            # Conectar a la nueva BD
            if not self.db_manager.connect():
                show_error(self, "Error", "No se pudo conectar a la base de datos seleccionada.")
                return
            
            # Refrescar toda la vista con los datos de la nueva BD
            show_success(self, "BD Cambiada", f"Ahora estás consultando:\n{os.path.basename(file_path)}")
            self.refresh_view()
            self.refresh_forms()
            
        except Exception as e:
            show_error(self, "Error", f"Error al cambiar la base de datos:\n{str(e)}")

    def update_form(self):
        if self.btn_nuevo_credito.isChecked():
            self.stack.setCurrentIndex(2)
            self._mostrar_form(True)
            return
        if self.btn_retiro.isChecked():
            self.stack.setCurrentIndex(3)
            self._mostrar_form(True)
            return
        if self.btn_devolucion_total.isChecked():
            self.stack.setCurrentIndex(5)
            self._mostrar_form(True)
            return
        if self.btn_salario.isChecked():
            self.stack.setCurrentIndex(6)
            self._mostrar_form(True)
            return
        if self.btn_aporte.isChecked() and self.btn_pago_credito.isChecked():
            self.stack.setCurrentIndex(4)
            self._mostrar_form(True)
            return
        if self.btn_aporte.isChecked():
            self.stack.setCurrentIndex(0)
            self._mostrar_form(True)
            return
        if self.btn_pago_credito.isChecked():
            self.stack.setCurrentIndex(1)
            self._mostrar_form(True)
            return

        # Nada seleccionado
        self._mostrar_form(False)
        self.stack.setCurrentIndex(-1)

    def toggle_aporte(self):
        if self.btn_nuevo_credito.isChecked():
            self.btn_nuevo_credito.setChecked(False)
        if self.btn_retiro.isChecked():
            self.btn_retiro.setChecked(False)
        if self.btn_devolucion_total.isChecked():
            self.btn_devolucion_total.setChecked(False)
        if self.btn_salario.isChecked():
            self.btn_salario.setChecked(False)
        self.update_form()
        #print(f"Aporte seleccionado: {self.btn_aporte.isChecked()}")

    def toggle_pago_credito(self):
        if self.btn_nuevo_credito.isChecked():
            self.btn_nuevo_credito.setChecked(False)
        if self.btn_retiro.isChecked():
            self.btn_retiro.setChecked(False)
        if self.btn_devolucion_total.isChecked():
            self.btn_devolucion_total.setChecked(False)
        if self.btn_salario.isChecked():
            self.btn_salario.setChecked(False)
        self.update_form()
        #print(f"Pago Crédito seleccionado: {self.btn_pago_credito.isChecked()}")

    def toggle_nuevo_credito(self):
        if self.btn_nuevo_credito.isChecked():
            self.btn_aporte.setChecked(False)
            self.btn_pago_credito.setChecked(False)
            self.btn_retiro.setChecked(False)
            self.btn_devolucion_total.setChecked(False)
            self.btn_salario.setChecked(False)
        self.update_form()
        #print(f"Nuevo Crédito seleccionado: {self.btn_nuevo_credito.isChecked()}")

    def toggle_retiro(self):
        if self.btn_retiro.isChecked():
            self.btn_aporte.setChecked(False)
            self.btn_pago_credito.setChecked(False)
            self.btn_nuevo_credito.setChecked(False)
            self.btn_devolucion_total.setChecked(False)
            self.btn_salario.setChecked(False)
        self.update_form()
        #print(f"Retiro seleccionado: {self.btn_retiro.isChecked()}")

    def toggle_devolucion_total(self):
        if self.btn_devolucion_total.isChecked():
            self.btn_aporte.setChecked(False)
            self.btn_pago_credito.setChecked(False)
            self.btn_nuevo_credito.setChecked(False)
            self.btn_retiro.setChecked(False)
            self.btn_salario.setChecked(False)
        self.update_form()

    def toggle_salario(self):
        if self.btn_salario.isChecked():
            self.btn_aporte.setChecked(False)
            self.btn_pago_credito.setChecked(False)
            self.btn_nuevo_credito.setChecked(False)
            self.btn_retiro.setChecked(False)
            self.btn_devolucion_total.setChecked(False)
        self.update_form()

    def refresh_forms(self):
        """Actualiza todos los formularios de la HomePage si implementan .refresh()"""
        print("🔄 Actualizando formularios...")
        # Tras una operación el saldo cambió: refrescar el caché de socios una vez,
        # y que los 5 formularios reusen esa única consulta (en vez de 5 iguales).
        self.db_manager.invalidate_members()
        # Aporte
        self.form_aporte.refresh()
        # Pago Crédito
        self.page_pago.refresh()
        # Aporte + Pago Crédito
        self.form_aporte_pago.refresh()
        # Nuevo Crédito
        self.form_nuevo_credito.refresh()
        # Devolución Total
        self.form_devolucion_total.refresh()
        # Retiro (más adelante)
        self.form_retiro.refresh()
        # Pago de salario
        self.form_salario.refresh()

        

        print("✅ Formularios actualizados.")

    def refresh_view(self):
        print("🔁 Refrescando vista home")
        self.refresh_forms()
        
        # 🔄 1. LIMPIAR EL PANEL DERECHO
        layout = self.right_panel.layout()
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
            else:
                child_layout = item.layout()
                if child_layout is not None:
                    while child_layout.count():
                        child_item = child_layout.takeAt(0)
                        child_w = child_item.widget()
                        if child_w: child_w.deleteLater()
        
        # 🔄 2. RE-CREAR EL RESUMEN
        resumen_widget = self.create_resumen_widget()
        layout.addWidget(resumen_widget)

        # 🔄 2b. NOTIFICACIONES DE INICIO
        layout.addWidget(self.create_notificaciones_widget())

        # 🔄 3. RE-CREAR EL PANEL DE ADMINISTRACIÓN COMPLETO
        # (Incluye Botones y Configuración de Fecha)
        self.admin_panel = QWidget()
        admin_layout = QVBoxLayout()
        admin_layout.setContentsMargins(0, 16, 0, 0)
        admin_layout.setSpacing(12)

        # --- A. BOTONES DE ACCIÓN ---
        row_admin_actions = QHBoxLayout()
        row_admin_actions.setSpacing(10)
        
        btn_editar_saldo = QPushButton(" Ajuste Caja")
        btn_editar_saldo.setObjectName("btnEditarSaldo")
        btn_editar_saldo.setIcon(load_svg_icon("icons/edit.svg"))
        btn_editar_saldo.clicked.connect(self.editar_saldo_en_caja)
        btn_editar_saldo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        
        btn_editar_admin = QPushButton(" Editar Admin")
        btn_editar_admin.setObjectName("btnEditarAdmin")
        btn_editar_admin.setIcon(load_svg_icon("icons/edit.svg"))
        btn_editar_admin.clicked.connect(self.editar_gastos_admin)
        btn_editar_admin.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        row_admin_actions.addWidget(btn_editar_saldo)
        row_admin_actions.addWidget(btn_editar_admin)
        admin_layout.addLayout(row_admin_actions)

        # Botón Abrir Archivos (Reemplaza a Cambiar BD)
        self.btn_abrir_archivos = QPushButton("  Abrir Carpeta de Archivos")
        self.btn_abrir_archivos.setObjectName("btnCambiarBD")
        self.btn_abrir_archivos.setIcon(load_svg_icon("icons/folder.svg")) 
        self.btn_abrir_archivos.clicked.connect(self.abrir_carpeta_archivos)
        admin_layout.addWidget(self.btn_abrir_archivos)

        # --- B. SECCIÓN DE FECHA ---
        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet("color: #6b7280; margin-top: 10px; margin-bottom: 5px;")
        admin_layout.addWidget(sep)

        lbl_fecha = QLabel("Configuración de Fecha")
        lbl_fecha.setStyleSheet("font-weight: bold; color: #374151;")
        admin_layout.addWidget(lbl_fecha)

        # Radio Buttons
        self.rb_normal = QRadioButton("Fecha Normal (Hoy)")
        self.rb_simulada = QRadioButton("Modo Simulación")
        
        # Verificar estado actual para marcar el correcto
        from config import hoy_efectivo
        if get_hoy() != hoy_efectivo():
            self.rb_simulada.setChecked(True)
            mostrar_selector = True
        else:
            self.rb_normal.setChecked(True)
            mostrar_selector = False

        self.bg_fecha = QButtonGroup(self)
        self.bg_fecha.addButton(self.rb_normal)
        self.bg_fecha.addButton(self.rb_simulada)
        self.bg_fecha.buttonClicked.connect(self.on_date_mode_changed)

        row_radios = QHBoxLayout()
        row_radios.addWidget(self.rb_normal)
        row_radios.addWidget(self.rb_simulada)
        admin_layout.addLayout(row_radios)

        # Widget selector de fecha
        self.widget_simulacion = QWidget()
        layout_sim = QVBoxLayout(self.widget_simulacion)
        layout_sim.setContentsMargins(0, 5, 0, 0)
        
        row_picker = QHBoxLayout()
        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("yyyy-MM-dd")
        
        # Poner la fecha que esté configurada actualmente (real o simulada)
        fecha_actual_config = get_hoy()
        self.date_edit.setDate(QDate(fecha_actual_config.year, fecha_actual_config.month, fecha_actual_config.day))
        self.date_edit.setMinimumHeight(32)
        
        btn_confirmar_fecha = QPushButton("Confirmar Fecha")
        btn_confirmar_fecha.setCursor(Qt.PointingHandCursor)
        btn_confirmar_fecha.setObjectName("confirmDate")
        btn_confirmar_fecha.clicked.connect(self.aplicar_fecha_simulada)

        row_picker.addWidget(self.date_edit)
        row_picker.addWidget(btn_confirmar_fecha)
        layout_sim.addLayout(row_picker)
        
        # Visibilidad según estado
        self.widget_simulacion.setVisible(mostrar_selector)
        admin_layout.addWidget(self.widget_simulacion)

        # -------------------------------
        self.admin_panel.setLayout(admin_layout)
        layout.addWidget(self.admin_panel)
