"""Pone la firma escaneada del tesorero en el Excel de los recibos.

La firma NUNCA va en el repositorio ni en `assets/`: el repo y los instaladores
son públicos. Se guarda en la tabla `config` de la base (clave
`firma_tesorero_png`, PNG transparente en base64) y la app la lee de ahí. Si no
está, los recibos salen sin firmar, como siempre.

Solo se firma la copia del computador. La que se sube a `recibos_archivos` va
sin firma, porque la API estampa la suya al generar el PDF: si el Excel ya la
trajera, el PDF saldría firmado dos veces.

Se firman los recibos que traen el nombre del tesorero y debajo «Tesorero»
(aportes, pagos y combinados). En retiros y devoluciones firma el socio.
"""

import base64
import io

from openpyxl import load_workbook
from openpyxl.drawing.image import Image
from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, OneCellAnchor
from openpyxl.drawing.xdr import XDRPositiveSize2D
from openpyxl.utils import get_column_letter
from openpyxl.utils.units import pixels_to_EMU, points_to_pixels

CLAVE = "firma_tesorero_png"

# Mismas medidas que usa la API en el PDF, respecto al ancho del recuadro.
_ANCHO_RELATIVO = 0.264
_SUBIR = 0.05  # cuánto sube su centro respecto al del nombre, en altos de la firma

_firma = None


def leer_firma(conn):
    """Bytes del PNG, o None si no hay firma o no se pudo leer. Nunca lanza.

    Se recuerda mientras la app esté abierta, para no traerla en cada recibo."""
    global _firma
    if _firma is None:
        try:
            cur = conn.cursor()
            cur.execute("SELECT value FROM config WHERE key = %s", (CLAVE,))
            fila = cur.fetchone()
            if fila and fila["value"]:
                _firma = base64.b64decode(fila["value"], validate=True)
        except Exception as e:
            print(f"⚠️ No se pudo leer la firma del tesorero: {e}")
            try:
                conn.rollback()
            except Exception:
                pass
    return _firma


def firmar_excel(contenido, firma):
    """Bytes del Excel con la firma puesta. Devuelve el mismo contenido si no hay
    firma, si el recibo no lleva la del tesorero o si algo falla."""
    if not firma:
        return contenido
    try:
        wb = load_workbook(io.BytesIO(contenido))
        ws = wb.active
        celda = _celda_del_nombre(ws)
        if celda is None or ws._images:
            return contenido

        imagen = Image(io.BytesIO(firma))
        izquierda, ancho_recuadro = _recuadro(ws, celda)
        ancho = ancho_recuadro * _ANCHO_RELATIVO
        alto = ancho * imagen.height / imagen.width
        x = izquierda + (ancho_recuadro - ancho) / 2
        arriba = sum(_alto_fila(ws, f) for f in range(1, celda.row))
        y = arriba + _alto_fila(ws, celda.row) / 2 - alto / 2 - alto * _SUBIR

        columna, dx = _ubicar(x, lambda i: _ancho_columna(ws, i))
        fila, dy = _ubicar(y, lambda i: _alto_fila(ws, i))
        imagen.anchor = OneCellAnchor(
            _from=AnchorMarker(col=columna - 1, colOff=pixels_to_EMU(dx),
                               row=fila - 1, rowOff=pixels_to_EMU(dy)),
            ext=XDRPositiveSize2D(pixels_to_EMU(ancho), pixels_to_EMU(alto)),
        )
        ws.add_image(imagen)
        salida = io.BytesIO()
        wb.save(salida)
        return salida.getvalue()
    except Exception as e:
        print(f"⚠️ No se pudo firmar el recibo; queda sin firma: {e}")
        return contenido


def firmar_archivo(ruta, firma):
    """Firma el Excel ya guardado en el computador. Nunca lanza."""
    if not firma or not ruta:
        return
    try:
        with open(ruta, "rb") as f:
            original = f.read()
        firmado = firmar_excel(original, firma)
        if firmado is not original:
            with open(ruta, "wb") as f:
                f.write(firmado)
    except Exception as e:
        print(f"⚠️ No se pudo firmar {ruta}: {e}")


def _celda_del_nombre(ws):
    """La celda con el nombre del tesorero: la que está justo encima de «Tesorero»."""
    for fila in ws.iter_rows(min_row=2):
        for celda in fila:
            if isinstance(celda.value, str) and celda.value.strip().lower() == "tesorero":
                return ws.cell(row=celda.row - 1, column=celda.column)
    return None


def _recuadro(ws, celda):
    """(izquierda, ancho) en píxeles de la celda combinada donde va el nombre."""
    inicio = fin = celda.column
    for rango in ws.merged_cells.ranges:
        if celda.coordinate in rango:
            inicio, fin = rango.min_col, rango.max_col
    izquierda = sum(_ancho_columna(ws, i) for i in range(1, inicio))
    return izquierda, sum(_ancho_columna(ws, i) for i in range(inicio, fin + 1))


def _ancho_columna(ws, indice):
    """Píxeles de una columna. openpyxl agrupa las columnas iguales y seguidas
    bajo la primera, por eso se busca el grupo al que pertenece."""
    for dim in ws.column_dimensions.values():
        if dim.min and dim.max and dim.min <= indice <= dim.max:
            return 0 if dim.hidden else int(dim.width * 7)
    propia = ws.column_dimensions.get(get_column_letter(indice))
    if propia is not None and propia.width:
        return int(propia.width * 7)
    return int((ws.sheet_format.defaultColWidth or ws.sheet_format.baseColWidth + 5 / 7) * 7)


def _alto_fila(ws, indice):
    puntos = ws.row_dimensions[indice].height or ws.sheet_format.defaultRowHeight or 15
    return points_to_pixels(puntos)


def _ubicar(posicion, medida):
    """(índice, desplazamiento): en qué columna o fila cae una posición en píxeles."""
    indice = 1
    while posicion >= medida(indice):
        posicion -= medida(indice)
        indice += 1
    return indice, max(0, posicion)
