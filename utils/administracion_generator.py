"""Excel «Gastos de administración» (papelería mes a mes e intereses por mora).

Replica la hoja que la cooperativa arma a mano cada 30 de noviembre: una fila
por socio, la mora cobrada en el año, la papelería de cada mes (diciembre a
noviembre) y los totales. Las sumas quedan como fórmulas vivas. Los datos los
entrega `DBManager.administracion_del_anio` (salen de los recibos del año).
"""

import os

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.properties import PageSetupProperties

_MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio",
          "Agosto", "Sept.", "Octubre", "Nov."]
_FINO = Side(style="thin", color="000000")
_BORDE = Border(left=_FINO, right=_FINO, top=_FINO, bottom=_FINO)
_GRIS = PatternFill("solid", fgColor="F2F2F2")
_AZUL = PatternFill("solid", fgColor="DDEBF7")
_NUM = "#,##0"


def _fuente(negrita=False, tam=10):
    return Font(name="Arial", size=tam, bold=negrita)


def _anio_con_punto(anio):
    return f"{anio // 1000}.{anio % 1000:03d}"


def generar_administracion(data, ruta):
    """Escribe el Excel en `ruta` (.xlsx) y devuelve la ruta."""
    anio = int(data["anio"])
    socios = data["socios"]
    n = len(socios)
    wb = Workbook()
    ws = wb.active
    ws.title = "Administración"
    ws.sheet_view.showGridLines = False

    primera = 4
    ultima = primera + max(n, 1) - 1
    tot = ultima + 1        # sumas por columna
    pie = tot + 1           # intereses por mora + total de gastos
    ultcol = 15             # O = TOTALES

    encabezados = (["NOMBRES Y APELLIDOS", "INT-MORA", f"Dic. {str(anio - 1)[2:]}"]
                   + _MESES + ["TOTALES"])
    ws.column_dimensions["A"].width = 46
    for c in range(2, ultcol + 1):
        ws.column_dimensions[get_column_letter(c)].width = 11
    ws.column_dimensions["B"].width = 12
    ws.column_dimensions["O"].width = 13

    for fila, texto in ((1, "COOPERATIVA B. G. C."),
                        (2, f"GASTOS DE ADMINISTRACION  NOVIEMBRE  30 - {_anio_con_punto(anio)}")):
        ws.merge_cells(start_row=fila, start_column=1, end_row=fila, end_column=ultcol)
        c = ws.cell(fila, 1, texto)
        c.font = _fuente(True, 12)
        c.alignment = Alignment(horizontal="center", vertical="center")
        for col in range(1, ultcol + 1):
            ws.cell(fila, col).border = _BORDE
            ws.cell(fila, col).fill = _AZUL

    for col, texto in enumerate(encabezados, start=1):
        c = ws.cell(3, col, texto)
        c.font = _fuente(True)
        c.border = _BORDE
        c.fill = _GRIS
        c.alignment = Alignment(horizontal="center", vertical="center")

    for i, s in enumerate(socios):
        r = primera + i
        ws.cell(r, 1, s["nombre"])
        ws.cell(r, 2, s["mora"] or None)
        for m, valor in enumerate(s["papeleria"]):
            ws.cell(r, 3 + m, valor or None)
        ws.cell(r, ultcol, f"=SUM(C{r}:N{r})")
        for col in range(1, ultcol + 1):
            c = ws.cell(r, col)
            c.font = _fuente()
            c.border = _BORDE
            if col > 1:
                c.number_format = _NUM
    for col in range(3, ultcol + 1):
        letra = get_column_letter(col)
        ws.cell(tot, col, f"=SUM({letra}{primera}:{letra}{ultima})")
    for col in range(1, ultcol + 1):
        c = ws.cell(tot, col)
        c.font = _fuente(True)
        c.border = _BORDE
        c.fill = _GRIS
        c.number_format = _NUM
    ws.cell(tot, 1, "TOTAL PAPELERÍA POR MES")

    ws.cell(pie, 1, "Intereses por mora")
    ws.cell(pie, 2, f"=SUM(B{primera}:B{ultima})")
    ws.merge_cells(start_row=pie, start_column=3, end_row=pie, end_column=14)
    ws.cell(pie, 3, f"TOTAL GASTOS ADMINISTRACION A 30 DE NOVIEMBRE  DE {_anio_con_punto(anio)}")
    ws.cell(pie, 3).alignment = Alignment(horizontal="center")
    ws.cell(pie, ultcol, f"=SUM(O{primera}:O{ultima})")
    for col in range(1, ultcol + 1):
        c = ws.cell(pie, col)
        c.font = _fuente(True)
        c.border = _BORDE
        c.fill = _GRIS
        if col in (2, ultcol):
            c.number_format = _NUM

    ws.freeze_panes = "B4"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_LETTER
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 1
    ws.print_area = f"A1:O{pie}"

    carpeta = os.path.dirname(ruta)
    if carpeta:
        os.makedirs(carpeta, exist_ok=True)
    wb.save(ruta)
    return ruta
