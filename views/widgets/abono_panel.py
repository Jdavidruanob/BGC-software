"""Explica, debajo de la letra, qué va a hacer un abono a capital y deja elegir
si el valor digitado es solo el abono o todo lo que entrega el socio."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QButtonGroup, QFrame, QLabel, QRadioButton, QVBoxLayout

from services.abono import describir_vencida, desglosar, pesos


class AbonoPanel(QFrame):
    def __init__(self, consultar, parent=None):
        """consultar(letra_id) -> {"vencidas", "deuda"} (`service.datos_abono`)."""
        super().__init__(parent)
        self.setObjectName("AbonoPanel")
        self._consultar = consultar
        self._datos = {}  # por letra: la base es remota, se consulta una sola vez

        self.lbl_info = QLabel()
        self.lbl_info.setObjectName("AbonoInfo")
        self.lbl_info.setTextFormat(Qt.RichText)
        self.lbl_info.setWordWrap(True)
        self.radio_neto = QRadioButton()
        self.radio_total = QRadioButton()
        self._grupo = QButtonGroup(self)
        for radio in (self.radio_total, self.radio_neto):
            radio.setObjectName("AbonoRadio")
            radio.setCursor(Qt.PointingHandCursor)
            self._grupo.addButton(radio)
        # Lo usual es que el socio llegue con una plata y se reparta: por defecto
        # nunca se cobra más de lo digitado.
        self.radio_total.setChecked(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(6)
        layout.addWidget(self.lbl_info)
        layout.addWidget(self.radio_total)
        layout.addWidget(self.radio_neto)
        self.setVisible(False)

    def es_total(self) -> bool:
        return self.radio_total.isChecked()

    def actualizar(self, letra_id, monto, cobrar_mora):
        if not letra_id or monto <= 0:
            self.setVisible(False)
            return
        if letra_id not in self._datos:
            self._datos[letra_id] = self._consultar(letra_id)
        datos = self._datos[letra_id]
        neto = desglosar(datos["vencidas"], datos["deuda"], monto, False, cobrar_mora)
        entregado = desglosar(datos["vencidas"], datos["deuda"], monto, True, cobrar_mora)

        hay_vencidas = bool(neto["vencidas"])
        self.radio_neto.setVisible(hay_vencidas)
        self.radio_total.setVisible(hay_vencidas)
        if not hay_vencidas:
            texto = f"Sin cuotas vencidas: {pesos(neto['abono'])} van completos a la deuda. "
            if neto["deuda_despues"] == 0:
                texto += "Con eso queda pagada."
            else:
                texto += f"Queda debiendo {pesos(neto['deuda_despues'])}."
            self.lbl_info.setText(texto)
            self.setVisible(True)
            return

        n = len(neto["vencidas"])
        titulo = "Tiene 1 cuota vencida" if n == 1 else f"Tiene {n} cuotas vencidas"
        lineas = [f"<b>{titulo}. Se paga antes de abonar:</b>"]
        lineas += [f"• {describir_vencida(v)}" for v in neto["vencidas"]]
        lineas.append(f"<br><b>¿Qué son los {pesos(monto)}?</b>")
        self.lbl_info.setText("<br>".join(lineas))
        self.radio_neto.setText(
            f"Solo el abono: el socio entrega {pesos(neto['total'])} en total "
            f"y {pesos(neto['abono'])} bajan la deuda"
        )
        pagadas = len(entregado["vencidas"])
        if not entregado["alcanza"]:
            texto = "no alcanza ni para la cuota vencida más vieja"
        else:
            texto = "se paga lo vencido" if pagadas == n else f"alcanza para {pagadas} de las {n} vencidas"
            if entregado["abono"]:
                texto += f" y se abonan {pesos(entregado['abono'])}"
            else:
                texto += " y no sobra para abonar"
        self.radio_total.setText(f"Todo lo que entrega: {texto}")
        self.setVisible(True)
