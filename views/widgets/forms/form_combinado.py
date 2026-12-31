from config import numero_de_recibo
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QComboBox, QLineEdit, QPushButton,
    QHBoxLayout, QFrame, QSizePolicy, QCheckBox, QMessageBox
)
from PySide6.QtCore import Qt, QSize, Signal

from config import(
     load_styles, load_svg_icon, format_miles_colombian_int, 
     parse_miles_colombian, get_hoy_str, get_hoy, STYLES_DIR, ASSETS_DIR, DYNAMIC_DATA_BASE_DIR
)
from utils.message_boxes import show_success, show_error, show_warning, show_info
from views.widgets.abono_panel import AbonoPanel
from views.widgets.comboBox_custom import SearchableComboBox
import os

MAX_APORTE_ROWS_IN_TEMPLATE = 6
MAX_CREDITO_ROWS_IN_TEMPLATE= 6

class NoScrollComboBox(QComboBox):
    def wheelEvent(self, event):
        event.ignore()  # Evita que se cambie el valor al hacer scroll

class FormCombinado(QWidget):
    operation_registered = Signal()
    def __init__(self, service, db_manager, assistant_page):

        super().__init__()
        self.db = db_manager
        self.assistant_page = assistant_page
        self.socios_data = []
        self.aportes_widgets = []
        self.pagos_widgets = []
        self._service = service
        # Auto "Recibí de": el primer aporte y el primer pago reflejan al socio
        # que entrega, mientras el usuario no los cambie a mano.
        self._auto_first_aporte = True
        self._auto_first_pago = True
        
        # --- Layout principal ---
        main_layout = QVBoxLayout()
        main_layout.setAlignment(Qt.AlignTop)
        main_layout.setContentsMargins(20, 0, 20, 30)
        main_layout.setSpacing(16)
        self.setLayout(main_layout)

        # "Recibí de:"
        lbl_recibi = QLabel("Recibí de:")
        lbl_recibi.setObjectName("FormLabel")
        self.combo_recibi_de = SearchableComboBox(placeholder_text="Escribe para buscar un socio…")
        self.combo_recibi_de.setObjectName("ComboRecibiDe")
        self.combo_recibi_de.setMinimumHeight(50)
        self.combo_recibi_de.setMaximumHeight(50)

        self.combo_recibi_de.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.combo_recibi_de.selectionCommitted.connect(self._on_recibi_changed)
        main_layout.addWidget(lbl_recibi)
        main_layout.addWidget(self.combo_recibi_de)
        
        # APORTES
        # Sección dinámicos de aportes
        aporte_section_label = QLabel("Aportes a registrar:")
        aporte_section_label.setObjectName("FormLabel")
        main_layout.addWidget(aporte_section_label)

        self.aportes_container = QVBoxLayout()
        self.aportes_container.setSpacing(12)
        main_layout.addLayout(self.aportes_container)

        # Botón agregar nueva fila
        self.btn_agregar_aporte = QPushButton(" Agregar aporte")
        self.btn_agregar_aporte.setObjectName("AddAporteButton")
        self.btn_agregar_aporte.setIcon(load_svg_icon("icons/plus.svg"))
        self.btn_agregar_aporte.setIconSize(QSize(20, 20))
        self.btn_agregar_aporte.clicked.connect(self.agregar_aporte)
        main_layout.addWidget(self.btn_agregar_aporte, alignment=Qt.AlignLeft)

        # PAGOS
        # Sección dinámicos de pagos
        pagos_label = QLabel("Pagos a registrar:")
        pagos_label.setObjectName("FormLabel")
        main_layout.addWidget(pagos_label)

        self.pagos_container = QVBoxLayout()
        self.pagos_container.setSpacing(12)
        main_layout.addLayout(self.pagos_container)

        # Botón para agregar socio que pagará
        self.btn_agregar_pago = QPushButton(" Agregar pago de socio")
        self.btn_agregar_pago.setObjectName("AddPagoButton")
        self.btn_agregar_pago.setIcon(load_svg_icon("icons/plus.svg"))
        self.btn_agregar_pago.setIconSize(QSize(20, 20))
        self.btn_agregar_pago.setMinimumHeight(36)
        self.btn_agregar_pago.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.btn_agregar_pago.clicked.connect(self.agregar_pago)
        main_layout.addWidget(self.btn_agregar_pago, alignment=Qt.AlignLeft)

        # Espacio y botón general para crear el recibo
        main_layout.addStretch()
        self.btn_registrar = QPushButton("Crear Recibo")
        self.btn_registrar.setObjectName("createReceipt")
        self.btn_registrar.setMinimumHeight(44)
        self.btn_registrar.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.btn_registrar.clicked.connect(self.on_register_combinado)
        main_layout.addWidget(self.btn_registrar, alignment=Qt.AlignHCenter)

        # Carga inicial
        self.load_socios()
        # Estilos
        qss_path = os.path.join(
            STYLES_DIR, "forms", "form_combinado.qss"
        )
        load_styles(self, qss_path)


    def load_socios(self):
        """Carga lista de socios para combo_recibi_de."""
        try:
            self.socios_data = self.db.get_all_members_full()
            self.combo_recibi_de.populate_socios(self.socios_data)
        except Exception as e:
            show_error(self, "", f"Error cargando socios:\n{e}")

    def _pago_socio_combos(self):
        """Combos de socio de los bloques de pago, en orden."""
        combos = []
        for i in range(self.pagos_container.count()):
            w = self.pagos_container.itemAt(i).widget()
            if w:
                c = w.findChild(SearchableComboBox, "ComboSocioPago")
                if c:
                    combos.append(c)
        return combos

    def _on_recibi_changed(self):
        """Auto 'Recibí de': prellena el primer aporte y el primer pago con el socio que entrega."""
        recibi = self.combo_recibi_de.currentData()
        if not recibi:
            return
        if self.aportes_widgets and self._auto_first_aporte:
            self.aportes_widgets[0][0].set_socio_by_id(recibi["id"])
        pago_combos = self._pago_socio_combos()
        if pago_combos and self._auto_first_pago:
            pago_combos[0].set_socio_by_id(recibi["id"])

    def agregar_aporte(self):
        es_primero = len(self.aportes_widgets) == 0

        combo = SearchableComboBox(placeholder_text="Escribe para buscar un socio…")
        combo.setObjectName("ComboSocio")
        combo.setMinimumHeight(36)
        combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        combo.populate_socios(self.socios_data)

        recibi = self.combo_recibi_de.currentData()
        if es_primero and self._auto_first_aporte and recibi:
            combo.set_socio_by_id(recibi["id"])

        def _on_socio_manual():
            if self.aportes_widgets and self.aportes_widgets[0][0] is combo:
                self._auto_first_aporte = False
        combo.selectionCommitted.connect(_on_socio_manual)

        monto_input = QLineEdit()
        monto_input.setObjectName("MontoInput")
        monto_input.setPlaceholderText("Monto aporte")
        monto_input.setAlignment(Qt.AlignRight)
        monto_input.setFixedHeight(34)
        monto_input.setFixedWidth(140) # Ajustado un poco para que quepa todo

        def on_text_changed(text):
            raw = parse_miles_colombian(text)
            formatted = format_miles_colombian_int(raw)
            if formatted != text:
                monto_input.blockSignals(True)
                monto_input.setText(formatted)
                monto_input.setCursorPosition(len(formatted))
                monto_input.blockSignals(False)
        monto_input.textChanged.connect(on_text_changed)

        # --- NUEVO CHECKBOX (Igual que en form_aporte) ---
        chk_papeleria = QCheckBox() 
        chk_papeleria.setObjectName("ChkPapeleria")
        chk_papeleria.setChecked(True)
        chk_papeleria.setToolTip("Cobrar gastos de administración")
        chk_papeleria.setCursor(Qt.PointingHandCursor)
        
        # ------------------------------------------------

        btn_eliminar = QPushButton("")
        btn_eliminar.setObjectName("DeleteButton")
        btn_eliminar.setIcon(load_svg_icon("icons/x.svg"))
        btn_eliminar.setIconSize(QSize(20, 20))
        btn_eliminar.setFixedSize(28, 28)

        row_widget = QWidget()
        row_layout = QHBoxLayout(row_widget)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(8)
        
        row_layout.addWidget(combo)
        row_layout.addWidget(monto_input)
        row_layout.addWidget(chk_papeleria) # <--- Agregamos al layout
        row_layout.addWidget(btn_eliminar)

        container = QVBoxLayout()
        container.setContentsMargins(0, 0, 0, 0)
        container.addWidget(row_widget)

        wrapper = QWidget()
        wrapper.setLayout(container)
        self.aportes_container.addWidget(wrapper)
        
        # --- AQUÍ ESTABA EL ERROR ---
        # Antes guardabas 3, ahora guardamos 4:
        self.aportes_widgets.append((combo, monto_input, chk_papeleria, wrapper))

        def eliminar():
            wrapper.setParent(None)
            # Ahora sí funcionará porque la tupla tiene 4 elementos
            self.aportes_widgets[:] = [t for t in self.aportes_widgets if t[3] is not wrapper]
            
        btn_eliminar.clicked.connect(eliminar)

    def agregar_pago(self):
        """Agrega bloque para un socio + sus letras a pagar."""
        es_primero = len(self._pago_socio_combos()) == 0

        # Combo socio (buscable)
        combo = SearchableComboBox(placeholder_text="Escribe para buscar un socio…")
        combo.setObjectName("ComboSocioPago")
        combo.setMinimumHeight(36)
        combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        combo.populate_socios(self.socios_data)

        recibi = self.combo_recibi_de.currentData()
        if es_primero and self._auto_first_pago and recibi:
            combo.set_socio_by_id(recibi["id"])

        def _on_socio_manual():
            combos = self._pago_socio_combos()
            if combos and combos[0] is combo:
                self._auto_first_pago = False
        combo.selectionCommitted.connect(_on_socio_manual)

        # Botón agregar letra
        btn_add_letra = QPushButton(" Agregar letra a pagar")
        btn_add_letra.setObjectName("AddLetraButton")
        btn_add_letra.setIcon(load_svg_icon("icons/plus.svg"))
        btn_add_letra.setIconSize(QSize(16, 16))
        btn_add_letra.setMinimumHeight(36)
        btn_add_letra.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

        # Contenedor dinámico de letras
        letras_container = QVBoxLayout()
        letras_container.setSpacing(8)

        def agregar_letra():
            letra_row = QHBoxLayout()
            letra_row.setContentsMargins(0,0,0,0)

            letra_combo = NoScrollComboBox()
            letra_combo.setObjectName("LetraCombo")
            letra_combo.setMinimumHeight(34)
            letra_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

            socio = combo.currentData()
            if socio:
                letras = self.db.get_letras_by_socio_id(socio['id'])
                if not letras:
                    show_info(self, "Sin créditos", "Este socio no tiene letras activas.")
                    return
                for l in letras:
                    texto = (
                        f"Letra {l['letra']}  ·  "
                        f"${format_miles_colombian_int(l['capital'])}  ·  "
                        f"{l['no_cuotas']} cuotas"
                    )
                    letra_combo.addItem(texto, userData=l)

            # --- INPUT ABONO CAPITAL (Nuevo con formato en tiempo real) ---
            abono_input = QLineEdit()
            abono_input.setObjectName("AbonoInput")
            abono_input.setPlaceholderText("$ Abono capital")
            abono_input.setAlignment(Qt.AlignRight)
            abono_input.setFixedHeight(34)
            abono_input.setFixedWidth(140)
            abono_input.setToolTip(
                "Al escribir el valor, abajo se explica qué se va a cobrar."
            )

            def on_abono_changed(text):
                # Usamos las funciones de config.py para limpiar y formatear
                raw = parse_miles_colombian(text)
                formatted = format_miles_colombian_int(raw)
                if formatted != text:
                    abono_input.blockSignals(True)
                    abono_input.setText(formatted)
                    # Mantenemos el cursor al final para que no salte al inicio
                    abono_input.setCursorPosition(len(formatted))
                    abono_input.blockSignals(False)

            abono_input.textChanged.connect(on_abono_changed)       

            cuotas_input = QLineEdit()
            cuotas_input.setObjectName("CuotasInput")
            cuotas_input.setPlaceholderText("# Cuotas")
            cuotas_input.setAlignment(Qt.AlignRight)
            cuotas_input.setFixedHeight(34)
            cuotas_input.setFixedWidth(90)

            # --- CHECKBOX COBRAR MORA ---
            # La mora se calcula automática (services/amortization.calculate_mora).
            # Marcado por defecto: si el operador lo desmarca, esta letra no
            # cobra mora en este recibo, sin importar cuánto atraso tenga.
            chk_mora = QCheckBox("Cobrar mora")
            chk_mora.setObjectName("ChkMora")
            chk_mora.setChecked(True)
            chk_mora.setCursor(Qt.PointingHandCursor)
            chk_mora.setToolTip(
                "Desmárcalo para no cobrar mora en esta letra en este recibo."
            )

            btn_delete_letra = QPushButton("")
            btn_delete_letra.setObjectName("DeleteLetraButton")
            btn_delete_letra.setIcon(load_svg_icon("icons/x.svg"))
            btn_delete_letra.setIconSize(QSize(16,16))
            btn_delete_letra.setFixedSize(25,25)
            btn_delete_letra.setToolTip("Eliminar esta letra")
            btn_delete_letra.clicked.connect(lambda: letra_row_widget.setParent(None))

            letra_row.addWidget(letra_combo)
            letra_row.addWidget(abono_input) # <--- AGREGAMOS EL INPUT AQUÍ
            letra_row.addWidget(cuotas_input)
            letra_row.addWidget(chk_mora)
            letra_row.addWidget(btn_delete_letra)

            # Explica el abono y deja elegir si el valor es neto o todo lo entregado
            abono_panel = AbonoPanel(self._service.datos_abono)

            def actualizar_abono():
                letra = letra_combo.currentData()
                try:
                    abono_panel.actualizar(
                        letra["letra"] if letra else None,
                        parse_miles_colombian(abono_input.text()) or 0,
                        chk_mora.isChecked(),
                    )
                except Exception as e:
                    # Es solo la explicación: al registrar se vuelve a calcular.
                    print(f"No se pudo calcular el abono: {e}")
                    abono_panel.setVisible(False)

            abono_input.textChanged.connect(actualizar_abono)
            letra_combo.currentIndexChanged.connect(actualizar_abono)
            chk_mora.toggled.connect(actualizar_abono)

            letra_row_widget = QWidget()
            letra_layout = QVBoxLayout(letra_row_widget)
            letra_layout.setContentsMargins(0, 0, 0, 0)
            letra_layout.setSpacing(6)
            letra_layout.addLayout(letra_row)
            letra_layout.addWidget(abono_panel)
            letras_container.addWidget(letra_row_widget)

        btn_add_letra.clicked.connect(agregar_letra)

        # Botón eliminar todo el pago
        btn_delete_pago = QPushButton("")
        btn_delete_pago.setObjectName("DeletePagoButton")
        btn_delete_pago.setIcon(load_svg_icon("icons/x.svg"))
        btn_delete_pago.setIconSize(QSize(20,20))
        btn_delete_pago.setFixedSize(28,28)
        btn_delete_pago.setToolTip("Eliminar este pago")

        # Layout socio + acciones
        socio_row = QHBoxLayout()
        socio_row.setContentsMargins(0,0,0,0)
        socio_row.addWidget(combo)
        socio_row.addWidget(btn_add_letra)
        socio_row.addWidget(btn_delete_pago)

        wrapper_layout = QVBoxLayout()
        wrapper_layout.addLayout(socio_row)
        wrapper_layout.addLayout(letras_container)

        wrapper_widget = QWidget()
        wrapper_widget.setLayout(wrapper_layout)
        self.pagos_container.addWidget(wrapper_widget)

        # Conecta eliminación
        btn_delete_pago.clicked.connect(lambda: wrapper_widget.setParent(None))

        #self.pagos_widgets.append((combo, letras_container, wrapper_widget))


    def on_register_combinado(self):
        recibi = self.combo_recibi_de.currentData()
        if not recibi:
            show_warning(self, "", "Debe seleccionar quién entrega el dinero.")
            return

        aportes_input = []
        count_cobrables = 0
        for combo, monto_input, chk_papeleria, _ in self.aportes_widgets:
            socio = combo.currentData()
            if not socio:
                show_error(self, "", "Seleccione un socio para cada aporte.")
                return
            monto = parse_miles_colombian(monto_input.text())
            if monto <= 0:
                show_error(self, "", "El monto del aporte debe ser mayor a cero.")
                return
            if chk_papeleria.isChecked():
                count_cobrables += 1
            socio_full = next((s for s in self.socios_data if s["id"] == socio['id']), None)
            aportes_input.append({"socio_data": socio_full, "monto": monto})

        if len(aportes_input) > MAX_APORTE_ROWS_IN_TEMPLATE:
            show_warning(self, "Límite Excedido", f"Máximo {MAX_APORTE_ROWS_IN_TEMPLATE} aportes por recibo.")
            return

        pagos_input = []
        for i in range(self.pagos_container.count()):
            wrapper = self.pagos_container.itemAt(i).widget()
            if not wrapper:
                continue
            combo = wrapper.findChild(SearchableComboBox, "ComboSocioPago")
            wrapper_layout = wrapper.layout()
            if wrapper_layout.count() <= 1:
                continue
            letras_container = wrapper_layout.itemAt(1)
            socio_selected = combo.currentData()
            if not socio_selected:
                show_error(self, "", "Seleccione un socio para cada pago de crédito.")
                return
            socio_full = next((s for s in self.socios_data if s["id"] == socio_selected['id']), None)
            for j in range(letras_container.count()):
                w = letras_container.itemAt(j).widget()
                letra_selected = w.findChild(NoScrollComboBox, "LetraCombo").currentData()
                if not letra_selected:
                    show_error(self, "", "Seleccione una letra de crédito válida.")
                    return
                abono_txt = w.findChild(QLineEdit, "AbonoInput").text()
                cuotas_txt = w.findChild(QLineEdit, "CuotasInput").text()
                chk_mora = w.findChild(QCheckBox, "ChkMora")
                cobrar_mora = chk_mora.isChecked() if chk_mora else True
                dinero_abono = parse_miles_colombian(abono_txt) if abono_txt else 0
                try:
                    n_cuotas = int(cuotas_txt) if cuotas_txt else 0
                except:
                    n_cuotas = 0
                if dinero_abono == 0 and n_cuotas == 0:
                    continue
                pagos_input.append({
                    "socio_data": socio_full,
                    "letra_id": letra_selected['letra'],
                    "n_cuotas": n_cuotas,
                    "abono_capital": dinero_abono,
                    "abono_es_total": w.findChild(AbonoPanel).es_total(),
                    "cobrar_mora": cobrar_mora,
                })

        if not aportes_input and not pagos_input:
            show_warning(self, "", "No hay operaciones válidas para registrar.")
            return

        try:
            preview = self._service.preview(aportes_input, pagos_input)
        except ValueError as e:
            show_error(self, "", str(e))
            return

        if not self._confirmar_cobro(preview):
            return

        try:
            recibo_id, excel_path, reporte_global = self._service.register(
                recibi['id'], recibi, aportes_input, pagos_input, count_cobrables
            )
            if reporte_global:
                msg_final = ""
                for nombre, acciones in reporte_global.items():
                    msg_final += f"<b>{nombre}</b><br>"
                    for accion in acciones:
                        msg_final += f"&nbsp;&nbsp;• {accion}<br>"
                    msg_final += "<br>"
                show_info(self, "Resumen Transacción", msg_final)
            if excel_path:
                show_success(self, "", f"Recibo combinado #{numero_de_recibo(recibo_id)} creado.", file_path=excel_path)
            self.operation_registered.emit()
            self.limpiar_formulario()
        except ValueError as e:
            show_error(self, "", str(e))
        except Exception as e:
            show_error(self, "Error", f"Error crítico al registrar: {e}")
            import traceback
            traceback.print_exc()


    def _confirmar_cobro(self, preview: dict) -> bool:
        """Muestra exactamente qué se va a cobrar (incluida la mora) y pide
        confirmación antes de registrar el recibo."""
        if not preview:
            return True
        texto = ""
        for nombre, acciones in preview.items():
            texto += f"<b>{nombre}</b><br>"
            for accion in acciones:
                texto += f"&nbsp;&nbsp;• {accion}<br>"
            texto += "<br>"

        msg = QMessageBox(self)
        msg.setWindowTitle("Confirmar cobro")
        msg.setIcon(QMessageBox.Question)
        msg.setText("Se va a registrar este cobro:<br><br>" + texto)
        msg.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        msg.button(QMessageBox.Yes).setText("Sí, registrar")
        msg.button(QMessageBox.No).setText("Cancelar")
        msg.setDefaultButton(QMessageBox.No)
        msg.exec()
        return msg.clickedButton() == msg.button(QMessageBox.Yes)

    def limpiar_formulario(self):
        """Limpia todos los campos y reinicia el formulario."""
        self.combo_recibi_de.setCurrentIndex(-1)
        self._auto_first_aporte = True
        self._auto_first_pago = True

        # Limpiar aportes
        for _, _, _, wrapper in self.aportes_widgets:
            wrapper.setParent(None)
        self.aportes_widgets.clear()

        # Limpiar pagos de crédito dinámicamente del contenedor
        while self.pagos_container.count() > 0:
            item = self.pagos_container.takeAt(0)
            widget = item.widget()
            if widget:
                widget.setParent(None)

        self.load_socios()
    
    def refresh(self):
        """Recarga lista de socios en todos los combos."""
        self.load_socios()
