from PySide6.QtWidgets import (
    QWidget, QLabel, QVBoxLayout, QHBoxLayout, QPushButton, QFrame,
    QTableWidget, QTableWidgetItem, QHeaderView, QLineEdit, QComboBox,
    QDateEdit, QMenu, QMessageBox
)
from PySide6.QtCore import Qt, QDate, QSize
from PySide6.QtGui import QIntValidator # ¡Asegúrate de que QIntValidator esté importado!
import os

from config import load_svg_icon_tinted, numero_de_recibo, id_de_numero, get_base_recibos, load_styles, format_miles_colombian_int, STYLES_DIR, ASSETS_DIR, DYNAMIC_DATA_BASE_DIR, RECIBOS_OUTPUT_DIR, get_anio_vista, fiscal_year_bounds
from utils.sync_recibos import sincronizar_recibos
from utils.message_boxes import show_info

class AssistantPage(QWidget):
    def __init__(self, db_manager, reversion_service=None, notificacion_whatsapp_service=None):
        super().__init__()
        self.db_manager = db_manager
        self._reversion = reversion_service
        self._notificaciones = notificacion_whatsapp_service
        self.page_size = 100        # ajuste razonable
        self.current_page = 0
        self.no_more_pages = False
        self.loading = False
        
        # --- ATRIBUTOS PARA FILTROS ---
        self.filter_start_date = None
        self.filter_end_date = None
        self.filter_operation_type = None
        self.filter_socio_name = None
        self.filter_numero = None 
        self.filter_id_credito = None # Cambiado a filter_id_credito para claridad, almacenará el texto de "Cuota/Letra"
        # --- FIN ATRIBUTOS ---

        self.setObjectName("assistantPage")
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(32, 24, 32, 20)
        main_layout.setSpacing(15)


        # --- Zona de Filtros ---
        filters_frame = QFrame()
        filters_frame.setObjectName("filtersFrame")
        filters_layout = QVBoxLayout(filters_frame)
        filters_layout.setContentsMargins(20, 20, 20, 20)
        filters_layout.setSpacing(10)
        # (Opcional) Puedes agregar un pequeño título aquí si quieres:
        # filters_title = QLabel("Filtros de búsqueda")
        # filters_title.setObjectName("filtersTitle")
        # filters_layout.addWidget(filters_title)

        # Fila 1 de filtros: Fechas, Número y Cuota/Letra
        date_number_cuota_layout = QHBoxLayout()

        date_number_cuota_layout.addWidget(QLabel("Desde:"))
        self.date_start_edit = QDateEdit(calendarPopup=True)
        self._anio_filtros = get_anio_vista()   # año al que corresponden las fechas por defecto
        self.date_start_edit.setDate(QDate(int(self._anio_filtros)-1, 12, 1)) # 1 diciembre del año anterior
        self.date_start_edit.setDisplayFormat("yyyy-MM-dd")
        date_number_cuota_layout.addWidget(self.date_start_edit)

        date_number_cuota_layout.addWidget(QLabel("Hasta:"))
        self.date_end_edit = QDateEdit(calendarPopup=True)
        self.date_end_edit.setDate(QDate(int(self._anio_filtros), 11, 30))
        self.date_end_edit.setDisplayFormat("yyyy-MM-dd")
        date_number_cuota_layout.addWidget(self.date_end_edit)

        # Filtro por Número Recibo
        date_number_cuota_layout.addWidget(QLabel("Número Recibo:"))
        self.numero_search_input = QLineEdit()
        self.numero_search_input.setPlaceholderText("Recibo")
        self.numero_search_input.setValidator(QIntValidator())
        self.numero_search_input.setFixedWidth(80)
        date_number_cuota_layout.addWidget(self.numero_search_input)

        # --- NUEVO: Filtro por Cuota/Letra (que usará id_credito para la DB) ---
        date_number_cuota_layout.addWidget(QLabel("Letra:")) # Etiqueta para el usuario
        self.cuota_letra_search_input = QLineEdit()
        self.cuota_letra_search_input.setPlaceholderText("ID o número de cuota")
        # ¡IMPORTANTE!: Removemos QIntValidator aquí, ya que id_credito es TEXT (alfanumérica)
        # Esto permite buscar por "CR001", "Letra A", etc.
        self.cuota_letra_search_input.setFixedWidth(120)
        date_number_cuota_layout.addWidget(self.cuota_letra_search_input)
        # --- FIN NUEVO ---

        date_number_cuota_layout.addStretch() # Espaciador

        date_number_cuota_layout.addWidget(QLabel("Tipo Operación:"))
        self.type_combo = QComboBox()
        self.type_combo.addItem("Todos", None)
        self.type_combo.addItem("Aporte", "Aporte")
        self.type_combo.addItem("Retiro", "Retiro")
        self.type_combo.addItem("Nuevo Credito", "Nuevo Credito")
        self.type_combo.addItem("Pago Credito", "Pago Credito")
        date_number_cuota_layout.addWidget(self.type_combo)

        filters_layout.addLayout(date_number_cuota_layout)

        # Fila 2 de filtros: Socio y Botones
        socio_buttons_layout = QHBoxLayout()
        socio_buttons_layout.addWidget(QLabel("Socio:"))
        self.socio_search_input = QLineEdit()
        self.socio_search_input.setPlaceholderText("Buscar por nombre o apellido del socio")
        socio_buttons_layout.addWidget(self.socio_search_input)

        self.apply_filters_btn = QPushButton("Aplicar Filtros")
        self.apply_filters_btn.setObjectName("applyFiltersButton")
        self.apply_filters_btn.clicked.connect(self.apply_filters)
        socio_buttons_layout.addWidget(self.apply_filters_btn)

        self.clear_filters_btn = QPushButton("Limpiar Filtros")
        self.clear_filters_btn.setObjectName("clearFiltersButton")
        self.clear_filters_btn.clicked.connect(self.clear_filters)
        socio_buttons_layout.addWidget(self.clear_filters_btn)

        # Refrescar: recarga la lista y baja al computador los recibos que el
        # bot haya generado y que aún no estén en la carpeta.
        self.refresh_btn = QPushButton("  Refrescar")
        self.refresh_btn.setIcon(load_svg_icon_tinted("icons/refresh.svg", "#374151", QSize(24, 24)))
        self.refresh_btn.setObjectName("clearFiltersButton")
        self.refresh_btn.clicked.connect(self.on_refrescar)
        socio_buttons_layout.addWidget(self.refresh_btn)

        filters_layout.addLayout(socio_buttons_layout)

        main_layout.addWidget(filters_frame)
        # --- Fin Zona de Filtros ---

        # --- QTableWidget (manteniendo tus columnas originales) ---
        self.table_widget = QTableWidget()
        self.table_widget.setObjectName("operationsTable")
        self.table_widget.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table_widget.setSelectionBehavior(QTableWidget.SelectRows)
        self.table_widget.setSelectionMode(QTableWidget.SingleSelection)
        self.table_widget.setAlternatingRowColors(False)
        self.table_widget.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table_widget.customContextMenuRequested.connect(self.open_context_menu)

        # Tus encabezados de columna originales (sin la columna "Letra Crédito" visible)
        column_headers = ["Fecha", "Motivo", "Socio", "Recibo", "Letra", "Cuota", "Monto", "Saldo en Caja"]
        self.table_widget.setColumnCount(len(column_headers))
        self.table_widget.setHorizontalHeaderLabels(column_headers)

        header = self.table_widget.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Interactive)
        self.table_widget.setColumnWidth(0, 150) # Fecha
        self.table_widget.setColumnWidth(1, 160) # Tipo (para el badge)
        self.table_widget.setColumnWidth(2, 560) # Socio (más grande)
        self.table_widget.setColumnWidth(3, 80)  # Recibo (Nuevo)
        self.table_widget.setColumnWidth(4, 80)  # Letra (Nuevo)
        self.table_widget.setColumnWidth(5, 80)  # Cuota
        self.table_widget.setColumnWidth(6, 130) # Monto
        self.table_widget.setColumnWidth(7, 183.5) # Saldo en Caja
        self.table_widget.verticalHeader().setVisible(False)
        self.table_widget.verticalHeader().setDefaultSectionSize(50) 
        
        # Conectar scroll para auto-load (carga más cuando esté cerca del final)
        self.table_widget.verticalScrollBar().valueChanged.connect(self.on_table_scroll) 
        # ValueChanged emite el valor actual del scrollbar
        # Así podemos detectar cuando está cerca del final
        # .conect() conecta la señal al slot on_table_scroll
        # recibiendo self.on_table_scroll() que devuelve None y no interfiere con la señal. pero si recibe el valor del scrollbar.
        # no es necesario pasar value porque QT lo hace automáticamente con connect().
        
        """ # Botón opcional "Cargar más" (fallback)
        self.load_more_btn = QPushButton("Cargar más operaciones")
        self.load_more_btn.setObjectName("loadMoreButton")
        self.load_more_btn.clicked.connect(self.load_next_page)
        self.load_more_btn.setVisible(False)  # visible solo si hay más
        main_layout.addWidget(self.load_more_btn, alignment=Qt.AlignCenter) """

        main_layout.addWidget(self.table_widget)

        # --- FIN QTableWidget ---

        #self.load_more_btn = QPushButton("Cargar más operaciones")
        #self.load_more_btn.setObjectName("loadMoreButton")
        #self.load_more_btn.clicked.connect(self.load_next_page)
        #main_layout.addWidget(self.load_more_btn, alignment=Qt.AlignCenter)

        qss_path = os.path.join(STYLES_DIR, "assistant_page.qss")
        load_styles(self, qss_path)
        # Cargar la primera página con los filtros iniciales
        self.apply_filters() 


    def load_next_page(self):
        if self.no_more_pages or self.loading:
            return
        self.loading = True

        try:
            ops = self.db_manager.get_auxiliary_operations(
                limit=self.page_size,
                offset=self.current_page * self.page_size,
                start_date=self.filter_start_date,
                end_date=self.filter_end_date,
                operation_type=self.filter_operation_type,
                socio_name=self.filter_socio_name,
                numero=self.filter_numero,
                letra_credito=self.filter_id_credito
            )
            
            if not ops:
                self.no_more_pages = True
                return

            current_row_count = self.table_widget.rowCount()
            self.table_widget.setRowCount(current_row_count + len(ops))

            for i, op in enumerate(ops):
                row_index = current_row_count + i
                self.build_operation_row(op, row_index)

            self.current_page += 1
            #print(f"len(ops) < page_size: {len(ops)} < {self.page_size}") # FIXME
            if len(ops) < self.page_size:
                
                self.no_more_pages = True
                
        finally:
            self.loading = False

    def on_table_scroll(self, value):
        """
        Detecta cuando el scrollbar está cerca del final y pide la siguiente página.
        """
        #print("🔽 Scroll value:", value)  # FIXME
        if self.no_more_pages or self.loading:
            return
        sb = self.table_widget.verticalScrollBar()
        threshold = 100  # Ajusta este valor si es necesario
        
        #print(f"sb.maximum(): {sb.maximum()}, threshold: {threshold}")  # FIXME
        
        if value >= sb.maximum() - threshold:
            self.load_next_page()

    def apply_filters(self):
        """
        Recopila los valores de los filtros y recarga la tabla desde la primera página.
        """
        self.filter_start_date = self.date_start_edit.date().toString("yyyy-MM-dd")
        self.filter_end_date = self.date_end_edit.date().toString("yyyy-MM-dd")
        self.filter_operation_type = self.type_combo.currentData() 
        self.filter_socio_name = self.socio_search_input.text().strip()
        
        numero_text = self.numero_search_input.text().strip()
        if numero_text:
            try:
                self.filter_numero = id_de_numero(numero_text) if get_base_recibos() else int(numero_text)
            except ValueError:
                self.filter_numero = None 
        else:
            self.filter_numero = None

        self.filter_id_credito = self.cuota_letra_search_input.text().strip()
        if not self.filter_id_credito:
            self.filter_id_credito = None

        # Reiniciar la tabla y la paginación para aplicar los nuevos filtros
        self.table_widget.setRowCount(0)
        self.current_page = 0
        self.no_more_pages = False
        
        self.load_next_page()  # ← ¡ASEGÚRATE QUE ESTÉ AQUÍ!

    def clear_filters(self):
        """
        Limpia todos los filtros y recarga la tabla.
        """
        # Año contable que se está viendo (no el año del calendario: el año
        # fiscal va del 1 de diciembre al 30 de noviembre, así que en diciembre
        # ya es el siguiente).
        inicio, fin = fiscal_year_bounds(get_anio_vista())
        self.date_start_edit.setDate(QDate.fromString(inicio, "yyyy-MM-dd"))
        self.date_end_edit.setDate(QDate.fromString(fin, "yyyy-MM-dd"))
        self.type_combo.setCurrentIndex(0) 
        self.socio_search_input.clear()
        self.numero_search_input.clear() 
        self.cuota_letra_search_input.clear() # Limpiar el campo del filtro de cuota/letra (id_credito)
        
        self.apply_filters()

    def add_operation(self, op):
        """
        Agrega una nueva operación a la tabla si cumple con los filtros actuales.
        Para mantener la coherencia con los filtros aplicados y la paginación,
        lo mejor es refrescar toda la vista.
        """
        self.refresh_view() 
        
    def _matches_current_filters(self, op):
        """
        Verifica si una operación dada coincide con los filtros actualmente aplicados.
        Este método es útil si decides añadir operaciones una por una sin recargar toda la tabla.
        Si add_operation() siempre llama a refresh_view(), este método no es estrictamente necesario.
        """
        op_date = QDate.fromString(op["fecha"], "yyyy-MM-dd")
        filter_start_date_obj = QDate.fromString(self.filter_start_date, "yyyy-MM-dd")
        filter_end_date_obj = QDate.fromString(self.filter_end_date, "yyyy-MM-dd")

        if not (filter_start_date_obj <= op_date <= filter_end_date_obj):
            return False
        if self.filter_operation_type and op["tipo"] != self.filter_operation_type:
            return False
        if self.filter_socio_name:
            socio_lower = op["socio"].lower()
            search_lower = self.filter_socio_name.lower()
            if search_lower not in socio_lower:
                return False
        if self.filter_numero is not None:
            if op.get("numero") != self.filter_numero:
                return False
        
        # --- NUEVO en _matches_current_filters (filtrando por id_credito) ---
        if self.filter_id_credito: # Si hay un valor en el filtro de Cuota/Letra
            # Comprueba si la operación tiene un 'id_credito' y si coincide
            if op.get("id_credito", "") != self.filter_id_credito:
                return False
        # --- FIN NUEVO ---
        return True

    def build_operation_row(self, op, row_index):
        """
        Construye una fila. Detecta tipos desconocidos para aplicar estilo 'custom' (café).
        """
        # Fecha
        item_fecha = QTableWidgetItem(op["fecha"])
        item_fecha.setTextAlignment(Qt.AlignCenter | Qt.AlignVCenter)
        item_fecha.setData(Qt.UserRole, op["id"])
        self.table_widget.setItem(row_index, 0, item_fecha)
        
        # --- CAMBIO 2: Lógica de estilos para el Tipo/Motivo ---
        tipo_texto = op["tipo"]
        # Normalizamos el texto (ej: "Pago Credito" -> "pago_credito")
        tipo_normalizado = tipo_texto.lower().replace(" ", "_")
        
        # Lista de tipos estándar que tienen su propio color definido
        tipos_estandar = ["aporte", "pago_credito", "nuevo_credito", "retiro", "abono_capital"]
        
        lbl_tipo = QLabel(tipo_texto)
        
        if tipo_normalizado in tipos_estandar:
            # Si es estándar, usa su ID específico (ej: #opTipo_aporte)
            lbl_tipo.setObjectName(f"opTipo_{tipo_normalizado}")
        else:
            # Si NO es estándar (es una edición manual), usa el estilo genérico (Café)
            lbl_tipo.setObjectName("opTipo_custom")

        lbl_tipo.setAlignment(Qt.AlignCenter | Qt.AlignVCenter)
        self.table_widget.setCellWidget(row_index, 1, lbl_tipo)
        # -------------------------------------------------------

        # Socio
        item_socio = QTableWidgetItem(op["socio"])
        item_socio.setTextAlignment(Qt.AlignCenter | Qt.AlignVCenter) 
        self.table_widget.setItem(row_index, 2, item_socio)
        
        # COLUMNA 3: Recibo
        recibo_val = str(numero_de_recibo(op["recibo"])) if op.get("recibo") is not None else ""
        item_recibo = QTableWidgetItem(recibo_val)
        item_recibo.setData(Qt.UserRole, op.get("recibo"))  # id real en la base
        item_recibo.setTextAlignment(Qt.AlignCenter | Qt.AlignVCenter)
        self.table_widget.setItem(row_index, 3, item_recibo)

        # COLUMNA 4: Letra (Usamos id_credito)
        letra_val = str(op.get("id_credito", "")) if op.get("id_credito") else ""
        item_letra = QTableWidgetItem(letra_val)
        item_letra.setTextAlignment(Qt.AlignCenter | Qt.AlignVCenter)
        self.table_widget.setItem(row_index, 4, item_letra)

        # COLUMNA 5: Cuota
        item_cuota = QTableWidgetItem("")
        # Mostrar cuota solo si aplica
        if op.get("cuota") is not None and op.get("cuota") != 0:
             item_cuota.setText(str(op["cuota"]))
        item_cuota.setTextAlignment(Qt.AlignCenter | Qt.AlignVCenter)
        self.table_widget.setItem(row_index, 5, item_cuota)

        # COLUMNA 6: Monto (Actualizar índice)
        lbl_monto = QLabel(f"{format_miles_colombian_int(op['monto'])}")
        lbl_monto.setObjectName("opMonto")
        lbl_monto.setProperty("montoTipo", "negativo" if op["monto"] < 0 else "positivo")
        lbl_monto.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.table_widget.setCellWidget(row_index, 6, lbl_monto)

        # COLUMNA 7: Saldo (Actualizar índice)
        lbl_saldo = QLabel(f"{format_miles_colombian_int(op['saldo'])}")
        lbl_saldo.setObjectName("opSaldo")
        lbl_saldo.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.table_widget.setCellWidget(row_index, 7, lbl_saldo)

        # No se añade ni se manipula la columna 7, ya que la has eliminado de los encabezados.

    def open_context_menu(self, position):
        """Muestra el menú clic derecho."""
        # Obtener el ítem bajo el mouse
        item = self.table_widget.itemAt(position)
        if not item: return
        
        # Seleccionar la fila completa visualmente
        self.table_widget.selectRow(item.row())
        
        # Crear menú
        menu = QMenu()
        delete_action = menu.addAction("🗑️ Eliminar Operación")

        # Si la fila viene de un recibo, se ofrece deshacerlo completo.
        recibo_id = self._recibo_de_fila(item.row())
        anular_action = None
        if recibo_id is not None and self._reversion is not None:
            anular_action = menu.addAction(
                f"↩️ Eliminar el recibo #{numero_de_recibo(recibo_id)} completo (deshace todo)"
            )

        # Envío manual por WhatsApp: mismo camino que usa el bot, encolado
        # desde acá (ver services/notificacion_whatsapp_service.py).
        enviar_recibo_action = None
        if recibo_id is not None and self._notificaciones is not None:
            enviar_recibo_action = menu.addAction(
                f"📤 Enviar recibo #{numero_de_recibo(recibo_id)} por WhatsApp"
            )

        letra_id = self._letra_de_fila(item.row())
        enviar_liquidacion_action = None
        if letra_id is not None and self._notificaciones is not None:
            enviar_liquidacion_action = menu.addAction(
                f"📤 Enviar liquidación de la letra #{letra_id} por WhatsApp"
            )

        # Ejecutar y esperar acción
        action = menu.exec(self.table_widget.mapToGlobal(position))

        if action == delete_action:
            self.delete_current_operation()
        elif anular_action is not None and action == anular_action:
            self.delete_receipt(recibo_id)
        elif enviar_recibo_action is not None and action == enviar_recibo_action:
            self.enviar_recibo_whatsapp(recibo_id)
        elif enviar_liquidacion_action is not None and action == enviar_liquidacion_action:
            self.enviar_liquidacion_whatsapp(letra_id)

    def _recibo_de_fila(self, row):
        """Número de recibo de una fila de la tabla, o None si no tiene."""
        item = self.table_widget.item(row, 3)
        if not item or not item.text().strip():
            return None
        real = item.data(Qt.UserRole)
        if real is not None:
            return int(real)  # id real en la base
        try:
            return int(item.text().strip())
        except ValueError:
            return None

    def _numero_de_fila(self, row):
        """Número del recibo tal como se le muestra al operador."""
        return numero_de_recibo(self._recibo_de_fila(row))

    def _letra_de_fila(self, row):
        """Letra del crédito de una fila de la tabla, o None si no tiene."""
        item = self.table_widget.item(row, 4)
        if not item or not item.text().strip():
            return None
        try:
            return int(item.text().strip())
        except ValueError:
            return None

    def enviar_recibo_whatsapp(self, recibo_id):
        """Encola el recibo #recibo_id para que el bot lo envíe por WhatsApp,
        exactamente como lo hace tras una operación por Telegram (ver
        services/notificacion_whatsapp_service.py)."""
        msg = QMessageBox(self)
        msg.setWindowTitle("Enviar recibo por WhatsApp")
        msg.setIcon(QMessageBox.Question)
        msg.setText(f"¿Enviar el recibo #{numero_de_recibo(recibo_id)} por WhatsApp al socio?")
        msg.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        msg.button(QMessageBox.Yes).setText("Sí, enviar")
        msg.button(QMessageBox.No).setText("Cancelar")
        msg.setDefaultButton(QMessageBox.No)
        msg.exec()

        if msg.clickedButton() != msg.button(QMessageBox.Yes):
            return

        try:
            socio = self._notificaciones.enviar_recibo(recibo_id)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"No se pudo encolar el envío:\n{e}")
            return

        show_info(
            self, "Recibo en camino",
            f"El recibo #{numero_de_recibo(recibo_id)} quedó en cola para enviarse a {socio} por "
            "WhatsApp. Le llegará en menos de un minuto.",
        )

    def enviar_liquidacion_whatsapp(self, letra_id):
        """Encola la liquidación de la letra #letra_id para cada socio del
        crédito (ver services/notificacion_whatsapp_service.py)."""
        msg = QMessageBox(self)
        msg.setWindowTitle("Enviar liquidación por WhatsApp")
        msg.setIcon(QMessageBox.Question)
        msg.setText(f"¿Enviar la liquidación de la letra #{letra_id} por WhatsApp?")
        msg.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        msg.button(QMessageBox.Yes).setText("Sí, enviar")
        msg.button(QMessageBox.No).setText("Cancelar")
        msg.setDefaultButton(QMessageBox.No)
        msg.exec()

        if msg.clickedButton() != msg.button(QMessageBox.Yes):
            return

        try:
            socios = self._notificaciones.enviar_liquidacion(letra_id)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"No se pudo encolar el envío:\n{e}")
            return

        show_info(
            self, "Liquidación en camino",
            f"La liquidación de la letra #{letra_id} quedó en cola para "
            f"enviarse a {', '.join(socios)} por WhatsApp. Le(s) llegará en "
            "menos de un minuto.",
        )

    def delete_receipt(self, recibo_id):
        """Elimina un recibo completo revirtiendo todo lo que hizo."""
        try:
            info = self._reversion.preview(recibo_id)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"No se pudo leer el recibo:\n{e}")
            return

        if not info["existe"] or info["bloqueos"]:
            QMessageBox.warning(
                self, "No se puede eliminar este recibo",
                "\n".join(f"• {b}" for b in info["bloqueos"]),
            )
            return

        detalle = "\n".join(f"  • {l}" for l in info["lineas"])
        caja = info["caja_delta"]
        movimiento_caja = (
            f"salen ${-caja:,} de la caja" if caja < 0 else f"entran ${caja:,} a la caja"
        )

        texto = (
            f"Se va a eliminar el recibo #{numero_de_recibo(recibo_id)} y a deshacer todo lo que hizo:\n\n"
            f"{detalle}\n\n"
            f"Con esto {movimiento_caja}."
        )
        if info["letras_recalculo"]:
            letras = ", ".join(str(l) for l in info["letras_recalculo"])
            texto += (
                f"\n\n⚠️ El recibo incluye un abono a capital (letra {letras}). "
                "Al deshacerlo, el plan de cuotas futuras de esa letra se "
                "recalculará automáticamente."
            )
        texto += "\n\nEsta acción no se puede deshacer. ¿Continuar?"

        msg = QMessageBox(self)
        msg.setWindowTitle("Eliminar recibo completo")
        msg.setIcon(QMessageBox.Warning)
        msg.setText(texto)
        msg.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        msg.button(QMessageBox.Yes).setText("Sí, eliminar el recibo")
        msg.button(QMessageBox.No).setText("Cancelar")
        msg.setDefaultButton(QMessageBox.No)
        msg.exec()

        if msg.clickedButton() != msg.button(QMessageBox.Yes):
            return

        try:
            resultado = self._reversion.delete(recibo_id)
        except ValueError as e:
            QMessageBox.warning(self, "No se puede eliminar este recibo", str(e))
            return
        except Exception as e:
            QMessageBox.critical(self, "Error", f"No se pudo eliminar el recibo:\n{e}")
            return

        self.db_manager.invalidate_members()
        # El Excel del recibo eliminado tiene que desaparecer también de la
        # carpeta: si no, queda un archivo de un recibo que ya no existe.
        sincronizar_recibos(self.db_manager.conn, RECIBOS_OUTPUT_DIR)
        aviso = f"El recibo #{numero_de_recibo(recibo_id)} se eliminó y sus movimientos se revirtieron."
        if resultado["letras_fallidas"]:
            letras = ", ".join(str(l) for l in resultado["letras_fallidas"])
            aviso += (
                f"\n\n⚠️ No se pudo recalcular el plan de cuotas de la letra {letras}. "
                "Revísalo en la liquidación del crédito."
            )
        show_info(self, "Recibo eliminado", aviso)
        self.refresh_view()

    def delete_current_operation(self):
        """Lógica para confirmar y borrar."""
        row = self.table_widget.currentRow()
        if row < 0: return

        # Recuperar datos para el mensaje
        item_fecha = self.table_widget.item(row, 0)
        op_id = item_fecha.data(Qt.UserRole) # Recuperamos el ID oculto
        
        # Obtenemos tipo y monto visualmente para confirmar
        widget_tipo = self.table_widget.cellWidget(row, 1) # Es un Label
        tipo_txt = widget_tipo.text() if widget_tipo else "Operación"
        
        widget_monto = self.table_widget.cellWidget(row, 6) # Es un Label
        monto_txt = widget_monto.text() if widget_monto else "$0"

        # --- ADVERTENCIA DE SEGURIDAD ---
        msg = QMessageBox(self)
        msg.setWindowTitle("Confirmar Eliminación")
        msg.setIcon(QMessageBox.Warning)
        
        texto_principal = f"¿Estás seguro de eliminar esta operación?\n\nID: {op_id}\nTipo: {tipo_txt}\nMonto: {monto_txt}"
        
        # Si es una operación del sistema, advertimos extra
        tipos_sistema = ["Aporte", "Pago Credito", "Nuevo Credito", "Retiro"]
        if tipo_txt in tipos_sistema:
            texto_principal += "\n\n⚠️ ¡ADVERTENCIA CRÍTICA! ⚠️\nEsta operación parece ser automática del sistema.\nEliminarla aquí SOLO ajustará el saldo en caja, pero NO anulará el crédito ni devolverá el saldo al socio.\nPara una corrección completa, deberías usar los módulos correspondientes."
        else:
            texto_principal += "\n\nEl saldo en caja y los registros posteriores se recalcularán automáticamente."

        msg.setText(texto_principal)
        msg.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        button_yes = msg.button(QMessageBox.Yes)
        button_yes.setText("Sí, Eliminar")
        button_no = msg.button(QMessageBox.No)
        button_no.setText("Cancelar")
        
        msg.exec()

        if msg.clickedButton() == button_yes:
            success = self.db_manager.delete_auxiliary_operation(op_id)
            if success:
                # Recargar todo para ver los saldos recalculados
                self.refresh_view()
                # Opcional: Mostrar éxito rápido en barra de estado si tuvieras
            else:
                QMessageBox.critical(self, "Error", "No se pudo eliminar la operación.")

    def on_refrescar(self):
        """Deja la carpeta de recibos igual a la base y recarga la lista."""
        # Este botón es el único refresco de la app que NO pasa por
        # MainWindow.show_view() (se dispara solo, sin navegar), así que
        # necesita su propio chequeo de conexión: si el internet se cayó, sin
        # esto la consulta fallaba en silencio una y otra vez y solo se
        # arreglaba reiniciando la app.
        if not self.db_manager.ensure_connection():
            QMessageBox.warning(
                self, "Sin conexión",
                "No se pudo conectar a la base de datos. Revisa tu internet e "
                "intenta de nuevo.",
            )
            return
        self.db_manager.invalidate_members()
        nuevos, borrados = sincronizar_recibos(self.db_manager.conn, RECIBOS_OUTPUT_DIR)
        self.apply_filters()
        if nuevos or borrados:
            partes = []
            if nuevos:
                partes.append(f"se descargaron {nuevos} recibo(s) nuevo(s)")
            if borrados:
                partes.append(f"se quitaron {borrados} que ya no están en la base")
            show_info(self, "", f"Carpeta de recibos actualizada: {' y '.join(partes)}.")
        else:
            show_info(self, "", "Todo actualizado. La carpeta ya coincide con la base.")

    def refresh_view(self):
        """
        Método conveniente para forzar un refresco completo de la vista de operaciones.
        """
        print("🔁 Refrescando vista auxiliar con filtros actuales")
        # Si se cambió el año contable en la barra superior, las fechas por
        # defecto pasan a ese año. Solo en ese caso: si no, se respetan los
        # filtros que el usuario haya puesto a mano.
        anio = get_anio_vista()
        if anio != self._anio_filtros:
            self._anio_filtros = anio
            inicio, fin = fiscal_year_bounds(anio)
            self.date_start_edit.setDate(QDate.fromString(inicio, "yyyy-MM-dd"))
            self.date_end_edit.setDate(QDate.fromString(fin, "yyyy-MM-dd"))
        self.apply_filters()
