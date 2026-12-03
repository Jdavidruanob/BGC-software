"""Genera el «Balance Anual» personal de cada familia (y de cada socio sin familia).

Solo LEE la base de datos (la sesión se abre en modo solo lectura) y escribe los
archivos en una carpeta. Uso:

    DATABASE_URL=postgresql://... python scripts/generar_balances_familias.py \\
        --anio 2026 [--salida RUTA] [--caja-menor caja_menor.json] [--sin-pdf]

`caja_menor.json` (opcional) trae lo que no está en el sistema:
    {"saldo_anterior": 780800, "ingresos_papeleria": 0, "ingresos_mora": 0,
     "gastos": [["Útiles de escritorio", 42000], ["Arreglo floral", 120000]]}
Sin ese archivo, la caja menor y los gastos salen de la base (Datos → Caja menor).
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import psycopg
from psycopg.rows import dict_row

from db.db_manager import DBManager
from utils.balances_familias import generar_balances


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
    caja_menor = None
    if args.caja_menor:
        with open(args.caja_menor, encoding="utf-8") as f:
            caja_menor = json.load(f)
        caja_menor["gastos"] = [tuple(g) for g in caja_menor.get("gastos", [])]

    db = _Lectura(url)
    r = generar_balances(db, anio, salida, sin_pdf=args.sin_pdf, caja_menor=caja_menor)
    db.conn.rollback()
    print(f"Informes: {r['informes']} ({r['familias']} familias, {r['individuales']} socios sin familia) → {salida}")
    print(f"Socios incluidos: {r['socios_incluidos']} de {r['socios_total']}")
    print(f"Factor {r['factor']:.8f} | a repartir {r['a_repartir']:,} | suma de utilidades de los informes "
          f"{r['suma_utilidades']:,} (diferencia por redondeo {r['a_repartir'] - r['suma_utilidades']:,})")
    print(f"Aportes: informes {r['aportes_informes']:,} | total {r['total_aportes']:,}")
    print(f"Saldo libro auxiliar: {r['saldo_libro']:,} | saldo créditos: {r['saldo_creditos']:,}")


if __name__ == "__main__":
    main()
