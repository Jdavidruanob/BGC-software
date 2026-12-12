# views/liquidation_page.py

from PySide6.QtWidgets import (
    QWidget, QLabel, QVBoxLayout, QHBoxLayout, QPushButton, QFrame,
    QTableWidget, QTableWidgetItem, QHeaderView
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
import os
from datetime import datetime
from config import load_styles, format_miles_colombian_int, get_hoy, db_date_str, esta_vencida, STYLES_DIR
from utils.archivos_db import guardar_liquidacion
from utils.credit_liquidation_generator import generar_liquidacion_actual
from utils.message_boxes import show_success, show_error
from views.widgets.edit_installments_dialog import EditInstallmentsDialog
from views.widgets.ui_helpers import back_button
 

class CreditLiquidationPage(QWidget):
    def __init__(self, credit, member_id, main_window, db_manager):
        super().__init__()
        self.setObjectName("creditLiquidationPage")
        self.credit = credit
        self.main_window = main_window
        self.member_id = member_id
        self.db_manager = db_manager

        self.setMinimumSize(900, 600)
        self.setWindowTitle("Liquidación del Crédito")

        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(32, 24, 32, 24)
        main_layout.setSpacing(15)

        # Top bar
        top_bar = QFrame()
        top_bar.setObjectName("liqTopBar")
        top_bar_layout = QHBoxLayout()
        top_bar_layout.setContentsMargins(20, 10, 20, 10)

        back_btn = back_button(lambda: self.main_window.show_view(f"member_detail_{member_id}"))

        title = QLabel("Liquidación del Crédito")
        title.setObjectName("liqTitle")

        edit_btn = QPushButton("Editar cuotas")
        edit_btn.setObjectName("liqEditButton")
        edit_btn.setCursor(Qt.PointingHandCursor)
        edit_btn.clicked.connect(self.editar_cuotas)

        generate_btn = QPushButton("Generar liquidación actual")
        generate_btn.setObjectName("liqGenButton")
        generate_btn.setCursor(Qt.PointingHandCursor)
        generate_btn.clicked.connect(self.generar_liquidacion_actual)

        top_bar_layout.addWidget(back_btn)
        top_bar_layout.addStretch()
        top_bar_layout.addWidget(title)
        top_bar_layout.addStretch()
        top_bar_layout.addWidget(edit_btn)
        top_bar_layout.addWidget(generate_btn)
        top_bar.setLayout(top_bar_layout)
        main_layout.addWidget(top_bar)

        # Info del crédito
        credit_info = QFrame()
        credit_info.setObjectName("liqHeader")
        info_layout = QHBoxLayout()
        info_layout.setContentsMargins(20, 5, 20, 5)
        info_layout.setSpacing(20)

        fields = [
            f"Letra: {credit['letra']}",
            f"Capital: ${format_miles_colombian_int(credit['capital'])}",
            f"Fecha: {db_date_str(credit['fecha_inicio'])}",
            f"Cuotas: {credit['no_cuotas']}"
        ]
        for f in fields:
            lbl = QLabel(f)
            lbl.setObjectName("liqInfoLabel")
            info_layout.addWidget(lbl)

        credit_info.setLayout(info_layout)
        main_layout.addWidget(credit_info)

        socios_label = QLabel(f"👥 Socios participantes: {credit['socios']}")
        socios_label.setObjectName("liqSocios")
        main_layout.addWidget(socios_label)

        # Tabla
        headers = [
            "Fecha Venc.", "Cuota", "Valor Capital", "Intereses",
            "Total Cuota", "Saldo Restante", "Estado / Pago" 
        ]
        self.table = QTableWidget(0, len(headers))
        self.table.setObjectName("liqTableWidget") # ID para el QSS
        self.table.setHorizontalHeaderLabels(headers)
        
        # Ocultar header vertical (números de fila)
        self.table.verticalHeader().setVisible(False)
        
        # Ajustar columnas
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        
        # --- DESACTIVAR INTERACCIÓN (Evita el azul y el click) ---
        self.table.setSelectionMode(QTableWidget.NoSelection)
        self.table.setFocusPolicy(Qt.NoFocus) # <--- IMPORTANTE: Quita el foco azul al hacer click
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setShowGrid(False) # Opcional: Quita la rejilla para un look más limpio
        self.table.setAlternatingRowColors(True)
        self.table.cellDoubleClicked.connect(self.toggle_mora_exenta)

        hint = QLabel("Doble clic en una cuota para marcarla como PENDIENTE aunque ya esté vencida "
                      "(no se muestra como VENCIDA y un abono a capital no la cobra). "
                      "Doble clic otra vez para devolverla a la normalidad.")
        hint.setObjectName("liqInfoLabel")
        hint.setWordWrap(True)
        hint.setStyleSheet("color:#4b5563;font-size:13px;")
        main_layout.addWidget(hint)

        main_layout.addWidget(self.table)
        self.setLayout(main_layout)

        qss_path = os.path.join(STYLES_DIR, "liquidation_page.qss")
        load_styles(self, qss_path)

        # Cargar datos
        self.load_liquidation_from_db()

    def load_liquidation_from_db(self):
        """Lee cuotas de la BD y aplica colores a TODA LA FILA según estado."""
        letra = self.credit["letra"]
        try:
            cursor = self.db_manager.conn.cursor()
            cursor.execute("""
                SELECT fecha_vencimiento, nro_cuota, valor_cuota, interes_mes,
                       cuota_mensual, saldo_capital, fecha_pago, mora_exenta
                FROM liquidaciones
                WHERE credito_letra = %s
                ORDER BY nro_cuota ASC
            """, (letra,))

            cuotas = cursor.fetchall()
            self.table.setRowCount(len(cuotas))

            hoy = get_hoy()
            # El plazo de gracia se cuenta desde el vencimiento de la cuota
            # ANTERIOR (o desde el inicio del crédito para la cuota #1), no
            # desde el vencimiento de la cuota misma (ver config.esta_vencida).
            fecha_referencia = self.credit["fecha_inicio"]

            for i, c in enumerate(cuotas):
                # Datos básicos (fecha normalizada a 'YYYY-MM-DD' venga como texto o date)
                f_venc = db_date_str(c["fecha_vencimiento"])
                nro = str(c["nro_cuota"])
                v_cap = f"${format_miles_colombian_int(c['valor_cuota'])}"
                v_int = f"${format_miles_colombian_int(c['interes_mes'])}"
                v_total = f"${format_miles_colombian_int(c['cuota_mensual'])}"
                v_saldo = f"${format_miles_colombian_int(c['saldo_capital'])}"

                f_pago = db_date_str(c["fecha_pago"]) if c["fecha_pago"] else None
                exenta = bool(c["mora_exenta"])

                # LÓGICA DE ESTADO
                estado_text = "Pendiente"
                color_texto = QColor("#1f2937") # Negro suave por defecto
                es_bold = False

                if f_pago:
                    # PAGADA: Verde y solo fecha
                    estado_text = f_pago
                    color_texto = QColor("#15803d") # Verde
                    es_bold = True
                elif exenta:
                    # MARCADA A MANO: nunca se muestra ni se trata como vencida
                    estado_text = "Pendiente (marcada)"
                    color_texto = QColor("#2a4a80") # Azul
                    es_bold = True
                else:
                    # NO PAGADA
                    if esta_vencida(fecha_referencia, hoy):
                        # VENCIDA: Rojo
                        estado_text = "VENCIDA"
                        color_texto = QColor("#b91c1c") # Rojo
                        es_bold = True
                    else:
                        # PENDIENTE: Negro
                        estado_text = "Pendiente"

                fecha_referencia = c["fecha_vencimiento"]

                # Armar fila
                row_data = [f_venc, nro, v_cap, v_int, v_total, v_saldo, estado_text]

                for col, val in enumerate(row_data):
                    item = QTableWidgetItem(val)
                    item.setTextAlignment(Qt.AlignCenter)

                    # Aplicar color a toda la fila
                    item.setForeground(color_texto)

                    # Aplicar negrita si corresponde (Pagada o Vencida)
                    if es_bold:
                        font = item.font()
                        font.setBold(True)
                        item.setFont(font)

                    # Nos aseguramos de quitar flags de selección por si acaso
                    item.setFlags(Qt.ItemIsEnabled)

                    # Guardamos datos crudos para el toggle de doble clic
                    item.setData(Qt.UserRole, c["nro_cuota"])
                    item.setData(Qt.UserRole + 1, f_pago is not None)
                    item.setData(Qt.UserRole + 2, exenta)

                    self.table.setItem(i, col, item)

        except Exception as e:
            print(f"❌ Error al cargar liquidación visual: {e}")

    def toggle_mora_exenta(self, row, _col):
        """Doble clic sobre una cuota pendiente: la marca (o desmarca) como
        pendiente forzada, para que nunca cuente como vencida."""
        item = self.table.item(row, 0)
        if item is None:
            return
        nro_cuota = item.data(Qt.UserRole)
        ya_pagada = item.data(Qt.UserRole + 1)
        exenta_actual = item.data(Qt.UserRole + 2)

        if ya_pagada:
            show_error(self, "Cuota pagada", "Esta cuota ya fue pagada; no se puede modificar.")
            return

        nueva_exenta = not exenta_actual
        try:
            self.db_manager.set_mora_exenta(self.credit["letra"], nro_cuota, nueva_exenta)
            accion = (
                "marcada como PENDIENTE: no se tomará como vencida ni en un abono a capital"
                if nueva_exenta else "vuelta a la normalidad (se rige por su fecha)"
            )
            show_success(self, "Cuota actualizada", f"La cuota #{nro_cuota} quedó {accion}.")
            self.refresh_view()
        except Exception as e:
            show_error(self, "Error", f"No se pudo actualizar la cuota:\n{e}")


    def get_current_balance(self, credit_data):
        """Calcula el saldo actual basandose en la ultima cuota pagada."""
        try:
            cursor = self.db_manager.conn.cursor()
            cursor.execute("""
                SELECT saldo_capital 
                FROM liquidaciones 
                WHERE credito_letra = %s AND fecha_pago IS NOT NULL 
                ORDER BY nro_cuota DESC LIMIT 1
            """, (credit_data['letra'],))
            row = cursor.fetchone()
            return row['saldo_capital'] if row else credit_data['capital']
        except:
            return credit_data['capital']

    def refresh_view(self):
        self.table.clearContents()
        self.load_liquidation_from_db()

    def editar_cuotas(self):
        """Abre el diálogo para editar el valor de una cuota y reajustar las demás."""
        letra = self.credit["letra"]
        try:
            cursor = self.db_manager.conn.cursor()
            cursor.execute("""
                SELECT nro_cuota, valor_cuota, fecha_pago
                FROM liquidaciones
                WHERE credito_letra = %s
                ORDER BY nro_cuota ASC
            """, (letra,))
            cuotas = [dict(r) for r in cursor.fetchall()]
        except Exception as e:
            show_error(self, "Error", f"No se pudieron cargar las cuotas: {e}")
            return

        if not cuotas:
            show_error(self, "Sin cuotas", "Este crédito no tiene cuotas registradas.")
            return

        dialog = EditInstallmentsDialog(
            self.credit["capital"], self.credit["interes"], cuotas, self
        )
        if dialog.exec():
            overrides = dialog.get_overrides()
            try:
                self.db_manager.rebalance_credit_installments(letra, overrides)
                show_success(self, "Cuotas reajustadas",
                             "Las cuotas se reajustaron correctamente.")
                self.refresh_view()
            except ValueError as e:
                show_error(self, "No se pudo reajustar", str(e))
            except Exception as e:
                show_error(self, "Error", f"Error al reajustar las cuotas:\n{e}")

    def generar_liquidacion_actual(self):
        letra = self.credit["letra"]
        try:
            cursor = self.db_manager.conn.cursor()
            cursor.execute("""
                SELECT nro_cuota, fecha_vencimiento, valor_cuota, interes_mes,
                       cuota_mensual, saldo_capital, fecha_pago
                FROM liquidaciones
                WHERE credito_letra = %s
                ORDER BY nro_cuota ASC
            """, (letra,))
            cuotas = cursor.fetchall()

            if not cuotas:
                show_error(self, "Sin datos", "Este crédito no tiene cuotas registradas.")
                return

            path = generar_liquidacion_actual(
                credit_data=self.credit,
                socios_str=self.credit["socios"],
                cuotas_rows=cuotas,
            )
            if path:
                # Se guarda también en la base para que quede disponible desde
                # cualquier equipo y el bot pueda enviarla.
                guardar_liquidacion(self.db_manager.conn, letra, path)
                show_success(self, "Liquidación generada",
                             f"Archivo Excel generado en:\n{path}")
            else:
                show_error(self, "Error", "No se pudo generar el archivo.")
        except Exception as e:
            show_error(self, "Error", f"Error generando liquidación actual: {e}")