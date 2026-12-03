"""Genera el «Balance Anual» personal de cada familia (y de cada socio sin familia).

Lo usan el botón de la app (Datos → Caja menor) y `scripts/generar_balances_familias.py`.
Solo LEE la base de datos y escribe los archivos en una carpeta.
"""

import os
import re
import shutil
import subprocess

from openpyxl import Workbook
from openpyxl.styles import Font

from utils.balance_anual_generator import generar_balance_anual


def _nombre_archivo(texto):
    return re.sub(r'[\\/:*?"<>|]', "", texto).strip()


def generar_balances(db, anio, salida, sin_pdf=False, caja_menor=None, progreso=None):
    """Escribe Excel/, PDF/ y el resumen en `salida`; devuelve un dict con los totales de control.

    `caja_menor` (opcional) reemplaza lo que `db.caja_menor(anio)` trae de la base.
    """
    anio = str(anio)
    carpeta_xlsx = os.path.join(salida, "Excel")
    carpeta_pdf = os.path.join(salida, "PDF")
    os.makedirs(carpeta_xlsx, exist_ok=True)
    cur = db.conn.cursor()
    estado = db.estado_de_cuentas(anio)
    util = db.calcular_utilidades(anio)
    if not estado["cerrado"]:
        print(f"⚠ El año {anio} todavía no está cerrado: las cifras son las de hoy.")

    cur.execute("SELECT id, nombres, apellidos, familia_id FROM socios")
    socios = {r["id"]: r for r in cur.fetchall()}
    cur.execute("SELECT id, nombre FROM familias ORDER BY id")
    familias = {r["id"]: r["nombre"] for r in cur.fetchall()}
    cur.execute("SELECT s.nombres, s.apellidos FROM config c JOIN socios s ON s.id = c.value::int "
                "WHERE c.key = 'tesorero_socio_id'")
    t = cur.fetchone()
    tesorero = (f"{t['nombres'].split()[0]} {t['apellidos']}".upper() if t else "TESORERO")

    if caja_menor is None:
        cm = db.caja_menor(anio)
        caja_menor = {
            "saldo_anterior": cm["saldo_anterior"],
            "ingresos_papeleria": cm["ingresos_papeleria"],
            "ingresos_mora": cm["ingresos_mora"],
            "gastos": [(g["motivo"], g["valor"]) for g in cm["gastos"]],
            "completo": cm["saldo_anterior"] is not None,
        }

    a_repartir = util["intereses"] - util["salarios"] + util["ajuste"]
    saldo_creditos = sum(f["saldo_credito"] for f in estado["socios"])
    comunes = {
        "anio": anio, "corte": estado["corte"], "factor": util["factor"],
        "total_intereses": util["intereses"], "salario": util["salarios"], "ajuste": util["ajuste"],
        "total_aportes": util["total_aportes"], "saldo_creditos": saldo_creditos,
        "saldo_libro": estado["caja"] - a_repartir, "tesorero": tesorero, "caja_menor": caja_menor,
    }

    # Grupos: una familia con sus socios, o un socio solo si no tiene familia.
    grupos = {}
    for fila in estado["socios"]:
        s = socios[fila["id"]]
        item = {"nombre": f"{s['nombres']} {s['apellidos']}", "aportes": fila["aportes"],
                "saldo_credito": fila["saldo_credito"], "intereses": fila["intereses"], "_id": fila["id"]}
        if s["familia_id"] in familias:
            clave = ("f", s["familia_id"]); titulo = f"FAMILIA {familias[s['familia_id']].upper()}"
            archivo = f"Familia {familias[s['familia_id']]}"
        else:
            clave = ("s", fila["id"]); titulo = item["nombre"].upper(); archivo = item["nombre"]
        grupos.setdefault(clave, {"titulo": titulo, "archivo": archivo, "socios": []})["socios"].append(item)

    informes = []
    ordenados = sorted(grupos.items(), key=lambda kv: (kv[0][0], kv[1]["archivo"].lower()))
    for n, (clave, g) in enumerate(ordenados, start=1):
        if progreso:
            progreso(f"Balance {n} de {len(ordenados)}: {g['archivo']}", n / len(ordenados))
        g["socios"].sort(key=lambda x: x["_id"])
        nombre = _nombre_archivo(f"Balance Anual {anio} - {g['archivo']}") + ".xlsx"
        ruta = generar_balance_anual(g, comunes, os.path.join(carpeta_xlsx, nombre))
        util_g = sum(round(x["aportes"] * comunes["factor"]) for x in g["socios"])
        informes.append((g, ruta, util_g))

    # Resumen de control
    wb = Workbook(); ws = wb.active; ws.title = "Resumen"
    ws.append(["Informe", "Socios", "Aportes", "Saldo crédito", "Interés pagado", "Utilidades"])
    for c in ws[1]:
        c.font = Font(bold=True)
    for g, ruta, util_g in informes:
        ws.append([os.path.basename(ruta)[:-5], " · ".join(x["nombre"] for x in g["socios"]),
                   sum(x["aportes"] for x in g["socios"]), sum(x["saldo_credito"] for x in g["socios"]),
                   sum(x["intereses"] for x in g["socios"]), util_g])
    fin = ws.max_row
    ws.append(["TOTAL", len(estado["socios"]), f"=SUM(C2:C{fin})", f"=SUM(D2:D{fin})",
               f"=SUM(E2:E{fin})", f"=SUM(F2:F{fin})"])
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
    for col, ancho in zip("ABCDEF", (46, 70, 16, 16, 16, 16)):
        ws.column_dimensions[col].width = ancho
    for fila in ws.iter_rows(min_row=2, min_col=3, max_col=6):
        for c in fila:
            c.number_format = "#,##0"
    wb.save(os.path.join(salida, f"Resumen por familia {anio}.xlsx"))

    if not sin_pdf and shutil.which("soffice"):
        os.makedirs(carpeta_pdf, exist_ok=True)
        archivos = [r for _, r, _ in informes]
        subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", carpeta_pdf, *archivos],
                       capture_output=True, timeout=600)

    tot_u = sum(u for *_, u in informes)
    return {
        "salida": salida, "informes": len(informes),
        "familias": sum(1 for k in grupos if k[0] == "f"),
        "individuales": sum(1 for k in grupos if k[0] == "s"),
        "socios_incluidos": sum(len(g["socios"]) for g, *_ in informes),
        "socios_total": len(estado["socios"]), "factor": comunes["factor"],
        "a_repartir": a_repartir, "suma_utilidades": tot_u,
        "aportes_informes": sum(x["aportes"] for g, *_ in informes for x in g["socios"]),
        "total_aportes": util["total_aportes"], "saldo_libro": comunes["saldo_libro"],
        "saldo_creditos": saldo_creditos, "cerrado": estado["cerrado"],
        "caja_menor": caja_menor,
    }
