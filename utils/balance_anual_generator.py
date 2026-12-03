"""Informe personal «Balance Anual» para entregar a cada socio o familia.

Replica la plantilla «Balance Anual.xlsx» de la cooperativa: arriba, la lista de
socios de la familia con sus aportes, saldo de crédito, interés pagado, factor y
utilidades; abajo, el balance anual de toda la cooperativa, la caja menor y los
gastos del año, y la firma del tesorero.

Las utilidades de cada socio y los totales son fórmulas de Excel vivas (aportes
× factor), para poder comprobarlas con un clic. Las cifras de caja menor y gastos
no están en el sistema: si no se entregan, quedan celdas amarillas para
completar y los totales se calculan solos al escribirlas.
"""

import os

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.properties import PageSetupProperties

_FINO = Side(style="thin", color="000000")
_MEDIO = Side(style="medium", color="000000")
_AMARILLO = PatternFill("solid", fgColor="FFF2CC")

_PESOS = '_("$"* #,##0_);_("$"* \\(#,##0\\);_("$"* "-"??_);_(@_)'
_NUM = "#,##0;-#,##0;\"-\""
_FACTOR = "0.0000000"

MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio",
         "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"]


def _anio_con_punto(anio):
    anio = int(anio)
    return f"{anio // 1000}.{anio % 1000:03d}"


def _fuente(tam=11, negrita=False, cursiva=False, nombre="Calibri"):
    return Font(name=nombre, size=tam, bold=negrita, italic=cursiva)


def _bordear(ws, r1, r2, c1, c2, **lados):
    """Pone los lados indicados (left/right/top/bottom) sobre el borde del rango."""
    for r in range(r1, r2 + 1):
        for c in range(c1, c2 + 1):
            celda = ws.cell(r, c)
            b = celda.border
            izq = lados.get("left") if c == c1 and "left" in lados else b.left
            der = lados.get("right") if c == c2 and "right" in lados else b.right
            arr = lados.get("top") if r == r1 and "top" in lados else b.top
            aba = lados.get("bottom") if r == r2 and "bottom" in lados else b.bottom
            celda.border = Border(left=izq, right=der, top=arr, bottom=aba)


def _celda(ws, ref, valor=None, fuente=None, formato=None, alinear=None, rango=None, relleno=None):
    """Escribe una celda (o un rango combinado) con su estilo y bordes finos."""
    if rango:
        ws.merge_cells(rango)
    c = ws[ref]
    if valor is not None:
        c.value = valor
    c.font = fuente or _fuente()
    if formato:
        c.number_format = formato
    if alinear:
        c.alignment = Alignment(horizontal=alinear, vertical="center", wrap_text=False)
    if relleno:
        c.fill = relleno
    return c


def generar_balance_anual(familia, comunes, ruta):
    """Escribe el informe en `ruta` (.xlsx) y devuelve la ruta.

    familia: {"titulo": str, "socios": [{"nombre", "aportes", "saldo_credito", "intereses"}]}
    comunes: {"anio", "corte" (YYYY-MM-DD), "factor", "total_intereses", "salario",
              "ajuste", "total_aportes", "saldo_creditos", "saldo_libro", "tesorero",
              "caja_menor": None | {"saldo_anterior", "ingresos", "gastos": [(concepto, valor)]}}
    """
    wb = Workbook()
    ws = wb.active
    ws.title = "Balance Anual"
    ws.sheet_view.showGridLines = False
    for col, ancho in zip("ABCDEFGHIJK", (1.9, 13, 11, 11, 15, 15, 15, 12, 14, 4, 1.9)):
        ws.column_dimensions[col].width = ancho

    anio = comunes["anio"]
    a, m, d = comunes["corte"].split("-")
    socios = familia["socios"]
    n = len(socios)
    COL_B, COL_J = 2, 10

    # --- Encabezado ------------------------------------------------------
    _celda(ws, "B1", "COOPERATIVA DE AHORRO Y CRÉDITO B. G. C. ",
           _fuente(14, cursiva=True, nombre="Arial Rounded MT Bold"), alinear="center", rango="B1:J1")
    _celda(ws, "B2", '"Opción Futuro"',
           _fuente(14, cursiva=True, nombre="Arial Rounded MT Bold"), alinear="center", rango="B2:J2")
    _celda(ws, "B4", f"ESTADO DE CUENTAS A {MESES[int(m) - 1].upper()} {int(d)} DE {_anio_con_punto(a)}",
           _fuente(12, negrita=True), alinear="center", rango="B4:J4")
    _celda(ws, "B6", familia["titulo"], _fuente(12, negrita=True), alinear="center", rango="B6:J6")
    for r in (4, 6):
        _bordear(ws, r, r, COL_B, COL_J, left=_MEDIO, right=_MEDIO, top=_MEDIO, bottom=_MEDIO)
    ws.row_dimensions[1].height = 18
    ws.row_dimensions[2].height = 18

    # --- Tabla de socios -------------------------------------------------
    f0 = 8
    _celda(ws, f"B{f0}", "SOCIO", _fuente(11, True), alinear="center", rango=f"B{f0}:D{f0}")
    for col, txt in zip("EFGH", ("Aportes", "Saldo crédito", "Interés pagado", "Factor")):
        _celda(ws, f"{col}{f0}", txt, _fuente(11, True), alinear="center")
    _celda(ws, f"I{f0}", "Utilidades", _fuente(11, True), alinear="center", rango=f"I{f0}:J{f0}")
    _bordear(ws, f0, f0, COL_B, COL_J, left=_MEDIO, right=_MEDIO, top=_MEDIO, bottom=_MEDIO)
    for c in range(COL_B, COL_J + 1):
        _bordear(ws, f0, f0, c, c, left=_FINO, right=_FINO)

    primera = f0 + 1
    for i, s in enumerate(socios):
        r = primera + i
        _celda(ws, f"B{r}", s["nombre"], _fuente(), alinear="left", rango=f"B{r}:D{r}")
        _celda(ws, f"E{r}", s["aportes"], formato=_PESOS)
        _celda(ws, f"F{r}", s["saldo_credito"] or None, formato=_PESOS)
        _celda(ws, f"G{r}", s["intereses"] or None, formato=_PESOS)
        _celda(ws, f"H{r}", comunes["factor"], formato=_FACTOR, alinear="center")
        _celda(ws, f"I{r}", f"=ROUND(E{r}*H{r},0)", formato=_PESOS, rango=f"I{r}:J{r}")
        for c in range(COL_B, COL_J + 1):
            _bordear(ws, r, r, c, c, left=_FINO, right=_FINO, top=_FINO, bottom=_FINO)
    ultima = primera + n - 1
    fin_tabla = ultima
    if n > 1:
        r = ultima + 1
        _celda(ws, f"B{r}", "TOTAL", _fuente(11, True), alinear="left", rango=f"B{r}:D{r}")
        for col in "EFG":
            _celda(ws, f"{col}{r}", f"=SUM({col}{primera}:{col}{ultima})", _fuente(11, True), formato=_PESOS)
        _celda(ws, f"I{r}", f"=SUM(I{primera}:I{ultima})", _fuente(11, True), formato=_PESOS, rango=f"I{r}:J{r}")
        for c in range(COL_B, COL_J + 1):
            _bordear(ws, r, r, c, c, left=_FINO, right=_FINO, top=_FINO, bottom=_FINO)
        fin_tabla = r

    # --- Balance anual de la cooperativa --------------------------------
    r = fin_tabla + 2
    _celda(ws, f"B{r}", "BALANCE ANUAL", _fuente(12, True), alinear="center", rango=f"B{r}:J{r}")
    _bordear(ws, r, r, COL_B, COL_J, left=_MEDIO, right=_MEDIO, top=_MEDIO, bottom=_MEDIO)
    r += 2

    def linea(fila, texto, valor, negrita=False, entrada=False):
        _celda(ws, f"B{fila}", texto, _fuente(11, negrita), alinear="left", rango=f"B{fila}:G{fila}")
        _celda(ws, f"H{fila}", valor, _fuente(11, negrita), formato=_NUM, alinear="right",
               rango=f"H{fila}:J{fila}", relleno=_AMARILLO if entrada else None)
        for c in range(COL_B, COL_J + 1):
            _bordear(ws, fila, fila, c, c, left=_FINO, right=_FINO, top=_FINO, bottom=_FINO)

    l_int = r; linea(r, f"Total Intereses {int(d)} {MESES[int(m) - 1]} - {_anio_con_punto(a)}", comunes["total_intereses"] + (comunes.get("ajuste") or 0)); r += 1
    l_sal = r; linea(r, "Salario Administrador por 12 meses", comunes["salario"]); r += 1
    # El ajuste de cierre va implícito dentro del total de intereses (así la resta cuadra).
    formula = f"=H{l_int}-H{l_sal}"
    linea(r, "Total Utilidades a entregar", formula, negrita=True); r += 2
    linea(r, f"Total aportes {int(d)} {MESES[int(m) - 1]} - {_anio_con_punto(a)}", comunes["total_aportes"]); r += 1
    linea(r, f"Saldo Créditos a {int(d)} {MESES[int(m) - 1]} - {_anio_con_punto(a)}", comunes["saldo_creditos"]); r += 1
    linea(r, f"Saldo Libro Auxiliar {int(d)} {MESES[int(m) - 1]} - {_anio_con_punto(a)}", comunes["saldo_libro"]); r += 2

    # --- Caja menor y gastos (no están en el sistema) -------------------
    cm = comunes.get("caja_menor") or {}
    hay = bool(cm)
    anio_ant = int(anio) - 1
    completo = cm.get("completo", hay)
    l_ant = r; linea(r, f"Saldo Caja Menor {anio_ant}", cm.get("saldo_anterior"), entrada=not completo); r += 1
    if "ingresos_papeleria" in cm:
        linea(r, f"Más Papelería cobrada año {anio}", cm["ingresos_papeleria"]); r += 1
        l_ing = r; linea(r, f"Más Intereses por mora cobrados año {anio}", cm["ingresos_mora"]); r += 1
    else:
        l_ing = r; linea(r, f"Más Ingresos Caja Menor año {anio}", cm.get("ingresos"), entrada=not hay); r += 1
    l_tot = r; linea(r, f"Total Caja Menor a {MESES[int(m) - 1]} {anio}", f"=SUM(H{l_ant}:H{l_ing})", negrita=True); r += 2
    _celda(ws, f"B{r}", f"GASTOS AÑO {anio}", _fuente(11, True), alinear="left", rango=f"B{r}:J{r}")
    _bordear(ws, r, r, COL_B, COL_J, left=_FINO, right=_FINO, top=_FINO, bottom=_FINO)
    r += 1
    gastos = list(cm.get("gastos") or [])
    filas_g = max(len(gastos), 3)
    g0 = r
    for i in range(filas_g):
        concepto, valor = gastos[i] if i < len(gastos) else ("", None)
        linea(r, concepto or None, valor, entrada=not hay and not gastos)
        if not gastos and not hay and i == 0:
            ws[f"B{r}"].value = "(concepto del gasto)"
        r += 1
    g1 = r - 1
    l_tg = r; linea(r, f"TOTAL GASTOS AÑO {anio}", f"=SUM(H{g0}:H{g1})", negrita=True); r += 1
    linea(r, f"Saldo Caja Menor a {MESES[int(m) - 1]} {anio}", f"=H{l_tot}-H{l_tg}", negrita=True); r += 1
    if not completo:
        _celda(ws, f"B{r}", "Las celdas amarillas (caja menor y gastos) las completa el tesorero: falta el saldo inicial en el sistema.",
               _fuente(9, cursiva=True), alinear="left", rango=f"B{r}:J{r}")
        r += 1

    # --- Firma ----------------------------------------------------------
    r += 2
    _celda(ws, f"B{r}", comunes["tesorero"], _fuente(11, True), alinear="center", rango=f"B{r}:J{r}")
    _celda(ws, f"B{r + 1}", "Tesorero", _fuente(11, True), alinear="center", rango=f"B{r + 1}:J{r + 1}")
    ultima_fila = r + 1

    # Marco exterior medio
    _bordear(ws, 1, ultima_fila, COL_B, COL_J, left=_MEDIO, right=_MEDIO)
    _bordear(ws, 1, 1, COL_B, COL_J, top=_MEDIO)
    _bordear(ws, ultima_fila, ultima_fila, COL_B, COL_J, bottom=_MEDIO)

    ws.print_area = f"A1:K{ultima_fila + 1}"
    ws.page_setup.orientation = "portrait"
    ws.page_setup.paperSize = ws.PAPERSIZE_LETTER
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 1
    ws.print_options.horizontalCentered = True

    carpeta = os.path.dirname(ruta)
    if carpeta:
        os.makedirs(carpeta, exist_ok=True)
    wb.save(ruta)
    return ruta
