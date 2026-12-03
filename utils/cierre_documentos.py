"""Documentos del cierre de año: se generan solos en una carpeta fija del año.

`Archivos_BGC/<año>/Cierre año <año>/` junto a los recibos del mismo año.
"""

import os

from utils.administracion_generator import generar_administracion
from utils.balances_familias import generar_balances
from utils.estado_cuentas_generator import generar_estado_de_cuentas


def carpeta_cierre(raiz, anio):
    return os.path.join(raiz, str(anio), f"Cierre año {anio}")


def generar_documentos_cierre(db, anio, carpeta, progreso=None):
    """Crea todos los documentos del cierre en `carpeta`; devuelve el resumen de los balances.

    Solo lee de la base. `progreso(texto, fraccion)` se llama antes de cada paso
    (fracción entre 0 y 1) para mostrar la pantalla de carga.
    """
    def avisar(texto, fraccion):
        if progreso:
            progreso(texto, fraccion)

    os.makedirs(carpeta, exist_ok=True)
    avisar("Calculando el estado de cuentas…", 0.05)
    generar_estado_de_cuentas(db.estado_de_cuentas(anio),
                              os.path.join(carpeta, f"Estado de cuentas {anio}.xlsx"))
    db.conn.rollback()

    avisar("Armando la hoja de gastos de administración…", 0.25)
    generar_administracion(db.administracion_del_anio(anio),
                           os.path.join(carpeta, f"Gastos de administración {anio}.xlsx"))
    db.conn.rollback()

    avisar("Generando el balance anual de cada familia…", 0.4)
    resumen = generar_balances(
        db, anio, os.path.join(carpeta, "Balances anuales"),
        progreso=lambda texto, f: avisar(texto, 0.4 + 0.55 * f))
    db.conn.rollback()

    avisar("Listo.", 1.0)
    return resumen
