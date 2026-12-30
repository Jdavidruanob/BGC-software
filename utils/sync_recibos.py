"""Mantiene la carpeta de recibos del computador igual a lo que hay en la base.

La base es la fuente de verdad. Todo recibo —lo cree el bot o lo cree la app—
guarda su Excel en `recibos_archivos`, así que esta carpeta es un reflejo de esa
tabla y no un almacén aparte:

  - Recibo en la base que no está en disco  → se descarga.
  - Archivo en disco cuyo recibo ya no está → se borra.

Lo segundo es lo que evita que un recibo eliminado siga apareciendo en la
carpeta como si existiera. Solo se tocan los archivos con el nombre que genera
el sistema (`Recibo_<n>.xlsx`); cualquier otro archivo que el usuario haya
dejado ahí se respeta.
"""

import io
import os
import re

import config
from utils.firma import firmar_excel, leer_firma

# Solo se administran los archivos que genera el propio sistema. El mismo
# recibo puede estar en disco con tres nombres distintos:
#
#   Recibo_7.xlsx                     → el que baja de la base (lo generó el bot)
#   Recibo_7_20260726.xlsx            → el que escribe la app al crearlo
#   Devolucion_total_7_20260726.xlsx  → idem, para devoluciones totales
#
# Reconocer las tres formas es lo que evita que un recibo creado en la app se
# vuelva a descargar bajo otro nombre y quede duplicado en la carpeta.
_PATRONES_RECIBO = (
    re.compile(r"^Recibo_(\d+)(?:_\d{8})?\.xlsx$", re.IGNORECASE),
    re.compile(r"^Devolucion_total_(\d+)(?:_\d{8})?\.xlsx$", re.IGNORECASE),
)


def _id_de_recibo(nombre):
    """Número de recibo al que pertenece el archivo, o None si no es nuestro."""
    for patron in _PATRONES_RECIBO:
        m = patron.match(nombre)
        if m:
            return int(m.group(1))
    return None


# Celdas donde las plantillas escriben el número de recibo (ver recibo_generator_*).
_CELDAS_NUMERO = ("D4", "B4", "B5", "B6")
_MARCA = ".numeracion"


def _renumerar(contenido, recibo_id, numero):
    """Cambia en el Excel el id del recibo por el número del año (si el archivo trae el id)."""
    try:
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(contenido))
        ws = wb.active
        for celda in _CELDAS_NUMERO:
            if str(ws[celda].value).strip() == str(recibo_id):
                ws[celda] = numero
                salida = io.BytesIO()
                wb.save(salida)
                return salida.getvalue()
    except Exception as e:
        print(f"⚠️ No se pudo renumerar el recibo {recibo_id}: {e}")
    return contenido


def _preparar_numeracion(output_dir, base):
    """Con numeración por año, la carpeta solo sirve si fue armada con esta misma base.

    Una carpeta armada antes (o con otra base) tiene archivos cuyo nombre es el
    id de la base, no el número del año; se borran para que se bajen de nuevo bien.
    """
    marca = os.path.join(output_dir, _MARCA)
    try:
        with open(marca) as f:
            if f.read().strip() == str(base):
                return
    except OSError:
        pass
    for nombre in os.listdir(output_dir):
        if _id_de_recibo(nombre) is not None:
            try:
                os.remove(os.path.join(output_dir, nombre))
            except Exception as e:
                print(f"❌ No se pudo limpiar {nombre}: {e}")
    with open(marca, "w") as f:
        f.write(str(base))


def _nombre_archivo(numero, fecha):
    """`Recibo_<n>_<YYYYMMDD>.xlsx` (sin fecha solo si no se pudo saber)."""
    return f"Recibo_{numero}_{fecha}.xlsx" if fecha else f"Recibo_{numero}.xlsx"


def _fechas_de_recibos(cur, ids):
    """{recibo_id: 'YYYYMMDD'}: la fecha que ve el operador (la del auxiliar; si no
    tiene movimientos, la de creación). Vacío si no se pudo leer: es un adorno."""
    if not ids:
        return {}
    try:
        cur.execute(
            "SELECT r.id, COALESCE((SELECT MIN(a.fecha) FROM auxiliar a WHERE a.recibo = r.id), "
            "to_char(r.fecha, 'YYYY-MM-DD')) AS fecha FROM recibos r WHERE r.id = ANY(%s)",
            (sorted(ids),),
        )
        return {row["id"]: str(row["fecha"])[:10].replace("-", "") for row in cur.fetchall() if row["fecha"]}
    except Exception as e:
        print(f"⚠️ No se pudieron leer las fechas de los recibos: {e}")
        return {}


def _poner_fecha_en_el_nombre(en_disco, fechas):
    """Renombra `Recibo_<n>.xlsx` a `Recibo_<n>_<fecha>.xlsx` cuando el recibo está en la base."""
    for rid, rutas in en_disco.items():
        fecha = fechas.get(rid)
        if not fecha:
            continue
        for i, ruta in enumerate(rutas):
            carpeta, nombre = os.path.split(ruta)
            m = re.match(r"^Recibo_(\d+)\.xlsx$", nombre, re.IGNORECASE)
            if not m:
                continue
            nuevo = os.path.join(carpeta, _nombre_archivo(m.group(1), fecha))
            try:
                if os.path.exists(nuevo):
                    # La app ya lo creó con fecha: el bajado sin fecha sobra.
                    os.remove(ruta)
                    rutas[i] = nuevo
                else:
                    os.replace(ruta, nuevo)
                    rutas[i] = nuevo
            except Exception as e:
                print(f"⚠️ No se pudo renombrar {nombre}: {e}")


def sincronizar_recibos(conn, output_dir):
    """Deja `output_dir` igual a la tabla `recibos_archivos`.

    Desde 2027 la carpeta solo tiene los recibos del año fiscal en curso, con el
    número que arranca en 1 (ver `config.numero_de_recibo`).

    Devuelve (descargados, borrados). Nunca lanza: cualquier fallo se reporta
    por consola y no interrumpe el arranque ni el refresco de la app.
    """
    try:
        os.makedirs(output_dir, exist_ok=True)
        cur = conn.cursor()
        base = config.get_base_recibos()
        if base:
            _preparar_numeracion(output_dir, base)

        # 1) IDs que hay en la base (barato: sin traer los binarios). Con
        #    numeración por año, solo los del año en curso.
        cur.execute("SELECT recibo_id FROM recibos_archivos WHERE recibo_id > %s "
                    "ORDER BY recibo_id", (base,))
        ids_remotos = {row["recibo_id"] for row in cur.fetchall()}
        fechas = _fechas_de_recibos(cur, ids_remotos)

        # 2) Lo que hay en disco, solo archivos con nombre de recibo. Un mismo
        #    recibo puede tener más de un archivo (distintas formas del nombre),
        #    así que se guardan todos para poder borrarlos todos.
        en_disco = {}
        for nombre in os.listdir(output_dir):
            numero = _id_de_recibo(nombre)
            if numero is not None:
                rid = config.id_de_numero(numero) if base else numero
                en_disco.setdefault(rid, []).append(os.path.join(output_dir, nombre))

        # Los archivos bajados antes sin fecha en el nombre se renombran a la forma
        # que usa la app al crear un recibo: Recibo_<n>_<YYYYMMDD>.xlsx.
        _poner_fecha_en_el_nombre(en_disco, fechas)

        # 3) Descargar los que faltan.
        faltantes = sorted(ids_remotos - set(en_disco))
        descargados = 0
        if faltantes:
            firma = leer_firma(conn)
            cur.execute(
                "SELECT recibo_id, xlsx_bytes FROM recibos_archivos WHERE recibo_id = ANY(%s)",
                (faltantes,),
            )
            for row in cur.fetchall():
                rid = row["recibo_id"]
                if row["xlsx_bytes"] is None:
                    continue
                try:
                    numero = config.numero_de_recibo(rid)
                    contenido = bytes(row["xlsx_bytes"])
                    if numero != rid:
                        contenido = _renumerar(contenido, rid, numero)
                    contenido = firmar_excel(contenido, firma)
                    destino = os.path.join(output_dir, _nombre_archivo(numero, fechas.get(rid)))
                    with open(destino, "wb") as f:
                        f.write(contenido)
                    descargados += 1
                except Exception as e:
                    print(f"❌ No se pudo guardar el recibo {rid}: {e}")

        # 4) Borrar los que ya no existen en la base.
        sobrantes = sorted(set(en_disco) - ids_remotos)
        borrados = 0
        for rid in sobrantes:
            for ruta in en_disco[rid]:
                try:
                    os.remove(ruta)
                    borrados += 1
                except Exception as e:
                    print(f"❌ No se pudo borrar el recibo {rid} de la carpeta: {e}")

        if descargados:
            print(f"📥 {descargados} recibo(s) nuevo(s) descargado(s) a {output_dir}")
        if borrados:
            print(f"🗑️ {borrados} recibo(s) eliminado(s) de la carpeta (ya no están en la base)")
        return descargados, borrados

    except Exception as e:
        print(f"❌ Error sincronizando recibos: {e}")
        return 0, 0
