from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDialog, QHBoxLayout, QHeaderView, QInputDialog, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout,
)

from utils.message_boxes import show_error, show_info, show_success, show_warning

_BTN = ("QPushButton{{background:{c};color:white;font-size:14px;font-weight:bold;padding:8px 16px;"
        "border-radius:8px;border:none;}}QPushButton:hover{{background:{h};}}"
        "QPushButton:disabled{{background:#d1d5db;color:#6b7280;}}")
_TABLA = ("QTableWidget{background:white;alternate-background-color:#f3f4f6;border:1px solid #e5e7eb;"
          "border-radius:8px;font-size:14px;color:#111827;}QTableWidget::item{padding:4px 10px;}"
          "QTableWidget::item:selected{background:#dbeafe;color:#111827;}"
          "QHeaderView::section{background:#f3f4f6;color:#1f2937;font-weight:bold;font-size:14px;"
          "padding:8px 12px;border:none;border-bottom:2px solid #1a365d;}")


def _boton(texto, color="#1a365d", hover="#2a4a80"):
    b = QPushButton(texto)
    b.setCursor(Qt.PointingHandCursor)
    b.setStyleSheet(_BTN.format(c=color, h=hover))
    return b


_BTN_SEC = ("QPushButton{background:#ffffff;color:#1a365d;font-size:14px;font-weight:bold;"
            "padding:8px 16px;border-radius:8px;border:2px solid #8b95a1;}"
            "QPushButton:hover{background:#f3f4f6;border-color:#1a365d;}"
            "QPushButton:disabled{color:#8b95a1;border-color:#d1d5db;}")


def _boton_sec(texto):
    """Botón secundario (contorno): acciones que no confirman nada."""
    b = QPushButton(texto)
    b.setCursor(Qt.PointingHandCursor)
    b.setStyleSheet(_BTN_SEC)
    return b


class FamiliasDialog(QDialog):
    """Configura las familias: crear, renombrar, eliminar y decidir quién va en cada una.

    Los cambios se acumulan en pantalla y solo se escriben en la base al pulsar «Guardar
    cambios». La familia de cada socio la usan el bot (aportes familiares) y el cierre de año
    (un balance por familia).

    `cargar()` devuelve `DBManager.listar_familias`; `guardar(nuevas, renombradas, eliminadas,
    asignaciones)` es `DBManager.guardar_familias`.
    """

    def __init__(self, cargar, guardar, parent=None):
        super().__init__(parent)
        self._cargar, self._guardar = cargar, guardar
        self.guardado = False
        self.setWindowTitle("Configurar familias")
        self.setModal(True)
        self.setMinimumSize(980, 640)

        datos = cargar()
        self._orig_fams = {f["id"]: f["nombre"] for f in datos["familias"]}
        self._fams = dict(self._orig_fams)      # id (o id temporal negativo) → nombre
        self._socios = {s["id"]: s for s in datos["socios"]}
        self._orig_asig = {s["id"]: s["familia_id"] for s in datos["socios"]}
        self._asig = dict(self._orig_asig)
        self._sig_tmp = -1

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(24, 20, 24, 20)
        raiz.setSpacing(12)
        t = QLabel("Configurar familias")
        t.setStyleSheet("font-size:22px;font-weight:bold;color:#111827;")
        raiz.addWidget(t)
        sub = QLabel("Elige una familia a la izquierda y marca a sus integrantes. Los cambios se "
                     "aplican al pulsar «Guardar cambios». Afectan al bot (aportes familiares) y a "
                     "los balances del cierre de año.")
        sub.setWordWrap(True)
        sub.setStyleSheet("color:#6b7280;font-size:13px;")
        raiz.addWidget(sub)

        cuerpo = QHBoxLayout()
        cuerpo.setSpacing(16)
        izq = QVBoxLayout()
        self.lista = QListWidget()
        self.lista.setFixedWidth(280)
        self.lista.setStyleSheet(
            "QListWidget{border:1px solid #e5e7eb;border-radius:10px;background:white;font-size:15px;}"
            "QListWidget::item{padding:10px 12px;border-bottom:1px solid #f3f4f6;}"
            "QListWidget::item:selected{background:#dbeafe;color:#1a365d;font-weight:bold;}")
        self.lista.currentRowChanged.connect(lambda _: self._pintar_socios())
        izq.addWidget(self.lista, 1)
        b_nueva = _boton("＋ Nueva familia")
        b_nueva.clicked.connect(self._nueva)
        self.b_renombrar = _boton_sec("Renombrar")
        self.b_renombrar.clicked.connect(self._renombrar)
        self.b_eliminar = _boton("Eliminar familia", "#b91c1c", "#991b1b")
        self.b_eliminar.clicked.connect(self._eliminar)
        izq.addWidget(b_nueva)
        fila = QHBoxLayout()
        fila.addWidget(self.b_renombrar)
        fila.addWidget(self.b_eliminar)
        izq.addLayout(fila)
        cuerpo.addLayout(izq)

        der = QVBoxLayout()
        self.lbl_sel = QLabel()
        self.lbl_sel.setStyleSheet("font-size:16px;font-weight:bold;color:#111827;")
        der.addWidget(self.lbl_sel)
        filtros = QHBoxLayout()
        self.buscar = QLineEdit()
        self.buscar.setPlaceholderText("Buscar socio…")
        self.buscar.textChanged.connect(lambda _: self._pintar_socios())
        self.filtro = QComboBox()
        self.filtro.addItems(["Todos los socios", "Solo los de esta familia", "Solo sin familia"])
        self.filtro.currentIndexChanged.connect(lambda _: self._pintar_socios())
        filtros.addWidget(self.buscar, 1)
        filtros.addWidget(self.filtro)
        der.addLayout(filtros)
        self.tabla = QTableWidget(0, 3)
        self.tabla.setHorizontalHeaderLabels(["En esta familia", "Socio", "Familia actual"])
        cab = self.tabla.horizontalHeader()
        cab.setFixedHeight(40)
        cab.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        cab.setSectionResizeMode(1, QHeaderView.Stretch)
        cab.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.verticalHeader().setDefaultSectionSize(36)
        self.tabla.setAlternatingRowColors(True)
        self.tabla.setShowGrid(False)
        self.tabla.setFocusPolicy(Qt.NoFocus)
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabla.setStyleSheet(_TABLA)
        self.tabla.itemChanged.connect(self._marcar)
        der.addWidget(self.tabla, 1)
        cuerpo.addLayout(der, 1)
        raiz.addLayout(cuerpo, 1)

        pie = QHBoxLayout()
        self.lbl_cambios = QLabel()
        self.lbl_cambios.setStyleSheet("font-size:13px;color:#78350f;")
        pie.addWidget(self.lbl_cambios, 1)
        cancelar = _boton_sec("Cerrar")
        cancelar.clicked.connect(self._cerrar)
        self.b_guardar = _boton("Guardar cambios", "#15803d", "#166534")
        self.b_guardar.clicked.connect(self._on_guardar)
        pie.addWidget(cancelar)
        pie.addWidget(self.b_guardar)
        raiz.addLayout(pie)

        self._pintar_familias()

    # --- estado -----------------------------------------------------------
    def _fid(self):
        item = self.lista.currentItem()
        return item.data(Qt.UserRole) if item else None

    def _miembros(self, fid):
        return [sid for sid, f in self._asig.items() if f == fid]

    def _nombre_fam(self, fid):
        return self._fams.get(fid, "—") if fid is not None else "Sin familia"

    def _cambios(self):
        nuevas = [(f, n) for f, n in self._fams.items() if f < 0]
        renombradas = [(f, n) for f, n in self._fams.items() if f > 0 and f in self._orig_fams
                       and n != self._orig_fams[f]]
        eliminadas = [f for f in self._orig_fams if f not in self._fams]
        asignaciones = {s: f for s, f in self._asig.items() if f != self._orig_asig[s]}
        return nuevas, renombradas, eliminadas, asignaciones

    def _pintar_familias(self, elegir=None):
        actual = elegir if elegir is not None else self._fid()
        self.lista.blockSignals(True)
        self.lista.clear()
        for fid, nombre in sorted(self._fams.items(), key=lambda kv: kv[1].lower()):
            it = QListWidgetItem(f"{nombre}   ({len(self._miembros(fid))})")
            it.setData(Qt.UserRole, fid)
            self.lista.addItem(it)
        self.lista.blockSignals(False)
        fila = 0
        for i in range(self.lista.count()):
            if self.lista.item(i).data(Qt.UserRole) == actual:
                fila = i
        if self.lista.count():
            self.lista.setCurrentRow(fila)
        self._pintar_socios()

    def _pintar_socios(self):
        fid = self._fid()
        hay = fid is not None
        self.b_renombrar.setEnabled(hay)
        self.b_eliminar.setEnabled(hay)
        self.lbl_sel.setText(f"Integrantes de «{self._fams[fid]}»" if hay
                             else "Crea una familia para empezar")
        texto = self.buscar.text().strip().lower()
        modo = self.filtro.currentIndex()
        self.tabla.blockSignals(True)
        self.tabla.setRowCount(0)
        for sid, s in sorted(self._socios.items(), key=lambda kv: kv[1]["nombre"].lower()):
            actual = self._asig[sid]
            if texto and texto not in s["nombre"].lower():
                continue
            if modo == 1 and actual != fid:
                continue
            if modo == 2 and actual is not None:
                continue
            r = self.tabla.rowCount()
            self.tabla.insertRow(r)
            chk = QTableWidgetItem()
            chk.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            chk.setCheckState(Qt.Checked if hay and actual == fid else Qt.Unchecked)
            chk.setData(Qt.UserRole, sid)
            chk.setTextAlignment(Qt.AlignCenter)
            if not hay:
                chk.setFlags(Qt.ItemIsEnabled)
            nombre = QTableWidgetItem(s["nombre"] + ("  (retirado)" if not s["activo"] else ""))
            fam = QTableWidgetItem(self._nombre_fam(actual) + ("   ● cambia" if actual != self._orig_asig[sid] else ""))
            if actual is None:
                fam.setForeground(Qt.gray)
            self.tabla.setItem(r, 0, chk)
            self.tabla.setItem(r, 1, nombre)
            self.tabla.setItem(r, 2, fam)
        self.tabla.blockSignals(False)
        n = sum(len(c) if isinstance(c, (list, dict)) else 0 for c in self._cambios())
        self.lbl_cambios.setText(f"{n} cambio(s) sin guardar." if n else "")
        self.b_guardar.setEnabled(n > 0)

    # --- acciones ---------------------------------------------------------
    def _marcar(self, item):
        if item.column() != 0:
            return
        fid, sid = self._fid(), item.data(Qt.UserRole)
        if fid is None:
            return
        if item.checkState() == Qt.Checked:
            self._asig[sid] = fid
        elif self._asig[sid] == fid:
            self._asig[sid] = None
        self._pintar_familias(elegir=fid)

    def _pedir_nombre(self, titulo, inicial=""):
        nombre, ok = QInputDialog.getText(self, titulo, "Nombre de la familia:", text=inicial)
        nombre = " ".join(nombre.split())
        if not ok or not nombre:
            return None
        otros = [n for n in self._fams.values() if n.lower() == nombre.lower() and n.lower() != inicial.lower()]
        if otros:
            show_warning(self, "Familias", f"Ya existe una familia llamada «{nombre}».")
            return None
        return nombre

    def _nueva(self):
        nombre = self._pedir_nombre("Nueva familia")
        if nombre:
            fid = self._sig_tmp
            self._sig_tmp -= 1
            self._fams[fid] = nombre
            self._pintar_familias(elegir=fid)

    def _renombrar(self):
        fid = self._fid()
        nombre = self._pedir_nombre("Renombrar familia", self._fams[fid])
        if nombre and nombre != self._fams[fid]:
            self._fams[fid] = nombre
            self._pintar_familias(elegir=fid)

    def _eliminar(self):
        fid = self._fid()
        n = len(self._miembros(fid))
        if show_warning(self, "Eliminar familia",
                        f"¿Eliminar la familia «{self._fams[fid]}»? Sus {n} integrantes quedarán "
                        "sin familia (los socios no se borran). Se aplica al guardar.",
                        ask_confirmation=True) != QMessageBox.Yes:
            return
        for sid in self._miembros(fid):
            self._asig[sid] = None
        del self._fams[fid]
        self._pintar_familias()

    def _resumen(self):
        nuevas, renombradas, eliminadas, asig = self._cambios()
        lineas = []
        if nuevas:
            lineas.append(f"• Familias nuevas: {', '.join(n for _, n in nuevas)}")
        if renombradas:
            lineas.append("• Renombradas: " + ", ".join(f"{self._orig_fams[f]} → {n}" for f, n in renombradas))
        if eliminadas:
            lineas.append("• Eliminadas: " + ", ".join(self._orig_fams[f] for f in eliminadas))
        if asig:
            lineas.append(f"• Socios que cambian de familia: {len(asig)}")
        return "\n".join(lineas)

    def _on_guardar(self):
        if show_info(self, "Guardar familias",
                     "Se van a aplicar estos cambios:\n\n" + self._resumen() +
                     "\n\nEsto cambia cómo el bot reparte los aportes familiares y cómo se agrupan "
                     "los balances del cierre. ¿Guardar?", ask_confirmation=True) != QMessageBox.Yes:
            return
        try:
            self._guardar(*self._cambios())
        except Exception as e:
            show_error(self, "No se guardó", f"No se hizo ningún cambio. Motivo: {e}")
            return
        self.guardado = True
        show_success(self, "Familias", "Las familias quedaron guardadas.")
        self.accept()

    def _cerrar(self):
        n = sum(len(c) for c in self._cambios())
        if n and show_warning(self, "Cambios sin guardar", "Tienes cambios sin guardar. ¿Salir sin guardarlos?",
                              ask_confirmation=True) != QMessageBox.Yes:
            return
        self.reject()
