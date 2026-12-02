"""Genera el «Balance Anual» personal de cada familia (y de cada socio sin familia).

Solo LEE la base de datos (la sesión se abre en modo solo lectura) y escribe los
archivos en una carpeta. Uso:

    DATABASE_URL=postgresql://... python scripts/generar_balances_familias.py \\
        --anio 2026 [--salida RUTA] [--caja-menor caja_menor.json] [--sin-pdf]

`caja_menor.json` (opcional) trae lo que no está en el sistema:
    {"saldo_anterior": 781000, "ingresos": 0,
     "gastos": [["Útiles de escritorio", 42000], ["Arreglo floral", 120000]]}
Sin ese archivo, las celdas de caja menor y gastos quedan amarillas para completar.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import psycopg
from openpyxl import Workbook
from openpyxl.styles import Font
from psycopg.rows import dict_row

from db.db_manager import DBManager
from utils.balance_anual_generator import generar_balance_anual


class _Lectura(DBManager):
    """DBManager sobre una conexión de SOLO LECTURA (no crea tablas ni migra nada)."""

    def __init__(self, url):
        self._url = url
        self._conn = psycopg.connect(url, row_factory=dict_row)
        self._conn.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
        self._conn.commit()

    @property
    def conn(self):
        return self._conn


def _nombre_archivo(texto):
    return re.sub(r'[\\/:*?"<>|]', "", texto).strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--anio", default="2026")
    ap.add_argument("--salida")
    ap.add_argument("--caja-menor")
    ap.add_argument("--sin-pdf", action="store_true")
    args = ap.parse_args()

    url = os.environ.get("DATABASE_URL")
    if not url:
        sys.exit("Falta la variable DATABASE_URL.")
    anio = str(args.anio)
    salida = args.salida or os.path.expanduser(f"~/Documents/Balance Anual {anio}")
    carpeta_xlsx = os.path.join(salida, "Excel")
    carpeta_pdf = os.path.join(salida, "PDF")
    os.makedirs(carpeta_xlsx, exist_ok=True)

    db = _Lectura(url)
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

    caja_menor = None
    if args.caja_menor:
        with open(args.caja_menor, encoding="utf-8") as f:
            caja_menor = json.load(f)
        caja_menor["gastos"] = [tuple(g) for g in caja_menor.get("gastos", [])]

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
    for clave, g in sorted(grupos.items(), key=lambda kv: (kv[0][0], kv[1]["archivo"].lower())):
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

    if not args.sin_pdf and shutil.which("soffice"):
        os.makedirs(carpeta_pdf, exist_ok=True)
        archivos = [r for _, r, _ in informes]
        subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", carpeta_pdf, *archivos],
                       capture_output=True, timeout=600)

    tot_u = sum(u for *_, u in informes)
    print(f"Informes: {len(informes)} ({sum(1 for k in grupos if k[0]=='f')} familias, "
          f"{sum(1 for k in grupos if k[0]=='s')} socios sin familia) → {salida}")
    print(f"Socios incluidos: {sum(len(g['socios']) for g, *_ in informes)} de {len(estado['socios'])}")
    print(f"Factor {comunes['factor']:.8f} | a repartir {a_repartir:,} | suma de utilidades de los informes {tot_u:,} "
          f"(diferencia por redondeo {a_repartir - tot_u:,})")
    print(f"Aportes: informes {sum(x['aportes'] for g,*_ in informes for x in g['socios']):,} | total {util['total_aportes']:,}")
    print(f"Saldo libro auxiliar: {comunes['saldo_libro']:,} | saldo créditos: {saldo_creditos:,}")
    db.conn.rollback()


if __name__ == "__main__":
    main()
