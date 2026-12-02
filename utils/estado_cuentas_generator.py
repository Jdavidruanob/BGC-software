"""Excel «Estado de cuentas» de la cooperativa (el que se arma a mano cada 30 de noviembre).

Se construye de cero (no hay plantilla) copiando el aspecto de la hoja original:
Arial 12, títulos en amarillo, una fila por socio, subtotales y el bloque final
con el salario, la caja y los dividendos.

Las cifras que se calculan quedan como **fórmulas de Excel vivas** (factor,
utilidad de cada socio, subtotales, saldo del libro auxiliar), igual que en la
hoja original, para que cualquiera pueda hacer clic en una celda y comprobar
la cuenta. Los datos base (aportes, intereses, saldo de crédito, salario,
caja) los entrega `DBManager.estado_de_cuentas`.
"""

import os

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.properties import PageSetupProperties

MESES = [
    "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
]

_AMARILLO = PatternFill("solid", fgColor="FFFF00")
_GRIS = PatternFill("solid", fgColor="F2F2F2")
_FINO = Side(style="thin", color="000000")
_BORDE = Border(left=_FINO, right=_FINO, top=_FINO, bottom=_FINO)

_NUM = "#,##0"
_NUM_CONTABLE = '_ * #,##0_ ;_ * \\-#,##0_ ;_ * "-"??_ ;_ @_ '
_FACTOR = "0.000000000000000"


def _fuente(negrita=False, cursiva=False, color=None):
    return Font(name="Arial", size=12, bold=negrita, italic=cursiva, color=color)


def _anio_con_punto(anio):
    """2026 → '2.026', como se escribe en la hoja original."""
    anio = int(anio)
    return f"{anio // 1000}.{anio % 1000:03d}"


def _fecha_texto(iso):
    """'2026-11-30' → '30 de Noviembre de 2.026'."""
    a, m, d = iso.split("-")
    return f"{int(d)} de {MESES[int(m) - 1]} de {_anio_con_punto(a)}"


def _fecha_corta(iso):
    """'2026-11-30' → '30 Nov. 2.026' (para las etiquetas angostas del pie)."""
    a, m, d = iso.split("-")
    return f"{int(d)} {MESES[int(m) - 1][:3]}. {_anio_con_punto(a)}"


def generar_estado_de_cuentas(data, ruta):
    """Escribe el Excel en `ruta` (.xlsx) y devuelve la ruta.

    `data` es el diccionario de `DBManager.estado_de_cuentas`.
    """
    wb = Workbook()
    ws = wb.active
    ws.title = "Estado de cuentas"
    ws.sheet_view.showGridLines = False

    socios = data["socios"]
    anio = data["anio"]
    corte = data["corte"]
    n = len(socios)

    primera = 8
    ultima = primera + n - 1
    ajuste = data.get("ajuste", 0)
    sub = ultima + 1            # SUB TOTAL
    sal = sub + 1               # Salario 12 meses
    ajr = sub + 2 if ajuste else None   # Ajuste de cierre (solo si existe)
    d = 1 if ajuste else 0
    saldo_int = sub + 2 + d     # Saldo intereses - dividendos
    caja = sub + 3 + d          # Total libro auxiliar al corte
    divid = sub + 4 + d         # Dividendos del periodo
    sdo = sub + 5 + d           # Saldo libro auxiliar después de repartir
    a_ajuste = f"+D{ajr}" if ajuste else ""

    for col, ancho in zip("ABCDEF", (6, 40, 18, 16, 18, 18)):
        ws.column_dimensions[col].width = ancho

    # --- Títulos ---------------------------------------------------------
    titulos = [
        ("B1:F1", "COOPERATIVA DE AHORRO Y CREDITO B. G. C."),
        ("A2:F2", '"OPCIÓN FUTURO"'),
        ("A3:F3", f"Estado de cuentas a {_fecha_texto(corte)}"),
    ]
    for rango, texto in titulos:
        ws.merge_cells(rango)
        celda = ws[rango.split(":")[0]]
        celda.value = texto
        for fila in ws[rango]:
            for c in fila:
                c.fill = _AMARILLO
                c.border = _BORDE
        celda.font = _fuente(negrita=True)
        celda.alignment = Alignment(horizontal="center", vertical="center")
    ws["A1"].fill = _AMARILLO
    ws["A1"].border = _BORDE

    # --- Factor ----------------------------------------------------------
    ws["B5"] = "Factor dividendos"
    ws["B5"].font = _fuente(negrita=True)
    ws["B5"].alignment = Alignment(horizontal="left")
    ws.merge_cells("C5:D5")
    ws["C5"] = f"=IF(C{sub}=0,0,(D{sub}-D{sal}{a_ajuste})/C{sub})"
    ws["C5"].number_format = _FACTOR
    ws["C5"].font = _fuente(negrita=True)
    ws["C5"].alignment = Alignment(horizontal="center")
    for c in ("B5", "C5", "D5"):
        ws[c].border = _BORDE
    ws.merge_cells("A6:F6")

    # --- Encabezado de la tabla -----------------------------------------
    for col, texto in zip("ABCDEF", ("No.", "NOMBRES", "Aportes", "Int. Pagados",
                                       "S/Crédito", "Utilidades")):
        c = ws[f"{col}7"]
        c.value = texto
        c.font = _fuente(negrita=True)
        c.border = _BORDE
        c.alignment = Alignment(horizontal="center", vertical="center")
        c.fill = _GRIS

    # --- Una fila por socio ---------------------------------------------
    for i, s in enumerate(socios):
        r = primera + i
        ws[f"A{r}"] = i + 1
        ws[f"B{r}"] = s["nombre"]
        ws[f"C{r}"] = s["aportes"]
        ws[f"D{r}"] = s["intereses"] or None      # vacío si no pagó intereses
        ws[f"E{r}"] = s["saldo_credito"] or None  # vacío si no debe
        ws[f"F{r}"] = f"=C{r}*$C$5"
        for col in "ABCDEF":
            c = ws[f"{col}{r}"]
            c.font = _fuente()
            c.border = _BORDE
        ws[f"A{r}"].alignment = Alignment(horizontal="center")
        for col in "CDE":
            ws[f"{col}{r}"].number_format = _NUM
        ws[f"F{r}"].number_format = _NUM_CONTABLE

    # --- Subtotales y bloque final --------------------------------------
    ws[f"B{sub}"] = "SUB TOTAL:"
    for col in "CDEF":
        ws[f"{col}{sub}"] = f"=SUM({col}{primera}:{col}{ultima})" if n else 0
    ws[f"B{sal}"] = "Salario  12 Meses"
    ws[f"D{sal}"] = data["salario"]
    if ajuste:
        ws[f"B{ajr}"] = "Ajuste de cierre (ver hoja Notas)"
        ws[f"D{ajr}"] = ajuste
    ws[f"B{saldo_int}"] = f"Saldo intereses - dividendos- periodo {anio}"
    ws[f"D{saldo_int}"] = f"=D{sub}-D{sal}{a_ajuste}"
    ws[f"B{caja}"] = f"Total Libro Aux {_fecha_corta(corte)}"
    ws[f"C{caja}"] = data["caja"]
    ws[f"B{divid}"] = f"Dividendos periodo {_anio_con_punto(anio)}"
    ws[f"C{divid}"] = f"=D{saldo_int}"
    ws[f"B{sdo}"] = f"Sdo Libro Auxiliar {_fecha_corta(corte)}"
    ws[f"C{sdo}"] = f"=C{caja}-C{divid}"

    for r in range(sub, sdo + 1):
        for col in "BCDEF":
            c = ws[f"{col}{r}"]
            c.font = _fuente(negrita=True)
            c.border = _BORDE
            c.fill = _GRIS
            if col in "CDEF":
                c.number_format = _NUM
    ws[f"F{sub}"].number_format = _NUM_CONTABLE
    # Las dos etiquetas largas ocupan B:C, como en la hoja original.
    ws.merge_cells(f"B{sal}:C{sal}")
    if ajuste:
        ws.merge_cells(f"B{ajr}:C{ajr}")
    ws.merge_cells(f"B{saldo_int}:C{saldo_int}")

    # --- Avisos y notas --------------------------------------------------
    avisos = list(data.get("advertencias") or [])
    notas_texto = list(avisos)
    if ajuste:
        nota = data.get("ajuste_nota") or "Sin nota."
        notas_texto.append(f"Ajuste de cierre de {ajuste:,}: {nota}".replace(",", "."))
    if notas_texto:
        fila = sdo + 2
        ws[f"B{fila}"] = (
            "Ver la hoja «Notas»: hay cifras que no se pudieron reconstruir con certeza."
            if avisos else "Ver la hoja «Notas»: el reparto incluye un ajuste de cierre.")
        ws[f"B{fila}"].font = _fuente(negrita=True, color="C00000")
        notas = wb.create_sheet("Notas")
        notas.column_dimensions["A"].width = 120
        notas["A1"] = "Notas sobre este estado de cuentas"
        notas["A1"].font = _fuente(negrita=True)
        for i, texto in enumerate(notas_texto, start=3):
            notas[f"A{i}"] = texto
            notas[f"A{i}"].font = _fuente()
            notas[f"A{i}"].alignment = Alignment(wrap_text=True, vertical="top")

    # --- Impresión -------------------------------------------------------
    ws.freeze_panes = f"A{primera}"
    ws.page_setup.orientation = "portrait"
    ws.page_setup.paperSize = ws.PAPERSIZE_LETTER
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.print_title_rows = "7:7"
    ws.print_area = f"A1:F{sdo + (2 if notas_texto else 0)}"

    carpeta = os.path.dirname(ruta)
    if carpeta:
        os.makedirs(carpeta, exist_ok=True)
    wb.save(ruta)
    return ruta
