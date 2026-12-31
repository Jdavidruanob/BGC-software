"""Cálculo del abono a capital, compartido por el pago de crédito y el combinado.

Es el mismo cálculo de `coop_core/services/_pago_ops.py` en bgc-platform: si se
cambia, hay que cambiarlo en los dos. Las cuotas vencidas (10 días después de su
propia fecha) se pagan antes de abonar, completas: capital + interés + mora.
"""
from config import esta_vencida, format_miles_colombian_int
from services.amortization import calculate_mora


def pesos(monto) -> str:
    return f"${format_miles_colombian_int(monto) or 0}"


def cuotas_vencidas(liquidaciones, letra_id, hoy, tasa_mora) -> list:
    """Cuotas que hay que pagar antes de abonar, con la mora que tendría cada una."""
    vencidas = []
    for cuota in liquidaciones.find_pending(letra_id):
        # Una cuota marcada a mano en la liquidación NO es vencida, sin
        # importar la fecha: la marca del operador es la que manda.
        if cuota["mora_exenta"]:
            continue
        if not esta_vencida(cuota["fecha_vencimiento"], hoy):
            break
        vencidas.append({
            "data": cuota,
            "monto_base": cuota["valor_cuota"] + cuota["interes_mes"],
            "mora": calculate_mora(
                cuota["fecha_vencimiento"], hoy, cuota["valor_cuota"], tasa_mora),
        })
    return vencidas


def desglosar(vencidas, deuda, monto, es_total, cobrar_mora=True) -> dict:
    """Reparte un abono. Sin base de datos: la usan el formulario y el registro.

    es_total=False: `monto` es el abono NETO y las vencidas se cobran aparte.
    es_total=True:  `monto` es todo lo que entrega el socio; se pagan las vencidas
                    que alcance, de la más vieja a la más nueva, y el resto es el
                    abono. `alcanza` dice si cubre al menos la más vieja.
    """
    todas = []
    for v in vencidas:
        mora = v["mora"] if cobrar_mora else 0
        todas.append({**v, "mora": mora, "costo_total": v["monto_base"] + mora})
    # El abono solo baja lo que no está vencido: así una vencida que quede sin
    # pagar conserva su capital, su interés y su mora.
    deuda_futura = max(deuda - sum(v["data"]["valor_cuota"] for v in todas), 0)
    disponible, n = monto, len(todas)
    if es_total:
        n = 0
        while n < len(todas) and todas[n]["costo_total"] <= disponible:
            disponible -= todas[n]["costo_total"]
            n += 1
    cobradas, sin_pagar = todas[:n], todas[n:]
    alcanza = bool(cobradas) or not todas
    total_vencidas = sum(v["costo_total"] for v in cobradas)
    abono = min(disponible, deuda_futura) if alcanza else 0
    return {
        "vencidas": cobradas,
        "sin_pagar": sin_pagar,
        "alcanza": alcanza,
        "abono": abono,
        "total": total_vencidas + abono,
        "deuda_despues": deuda - sum(v["data"]["valor_cuota"] for v in cobradas) - abono,
    }


def describir_vencida(v) -> str:
    detalle = f"{pesos(v['data']['valor_cuota'])} + {pesos(v['data']['interes_mes'])} de interés"
    if v["mora"] > 0:
        detalle += f" + {pesos(v['mora'])} de mora"
    return f"Cuota #{v['data']['nro_cuota']} vencida: {pesos(v['costo_total'])} ({detalle})"


def preparar_abono(liquidaciones, socio_data, letra_id, monto, hoy, tasa_mora,
                   cobrar_mora=True, es_total=False) -> dict:
    """Operación de abono lista para registrar, con lo que se le muestra al operador."""
    r = desglosar(
        cuotas_vencidas(liquidaciones, letra_id, hoy, tasa_mora),
        liquidaciones.get_current_debt(letra_id), monto, es_total, cobrar_mora,
    )
    if not r["alcanza"]:
        vieja = r["sin_pagar"][0]
        nombre = f"{socio_data['nombres']} {socio_data['apellidos']}"
        raise ValueError(
            f"Abono insuficiente para {nombre} (Letra {letra_id}): entrega {pesos(monto)} y "
            f"la cuota vencida más vieja (#{vieja['data']['nro_cuota']}) vale "
            f"{pesos(vieja['costo_total'])}. Hay que pagarla antes de abonar."
        )
    mensajes = [describir_vencida(v) for v in r["vencidas"]]
    mensajes.append(f"Abono a capital: {pesos(r['abono'])}")
    if r["sin_pagar"]:
        mensajes.append(f"Cuotas vencidas que siguen pendientes: {len(r['sin_pagar'])}")
    mensajes.append(f"<b>Total a recibir: {pesos(r['total'])}</b>")
    mensajes.append(
        "Queda pagada toda la deuda" if r["deuda_despues"] == 0
        else f"La deuda queda en {pesos(r['deuda_despues'])}"
    )
    return {"tipo": "ABONO_CASCADA", "socio_data": socio_data, "letra_id": letra_id,
            "vencidas": r["vencidas"], "capital_puro": r["abono"], "mensajes": mensajes}


def validar_sin_cuotas_repetidas(ops) -> None:
    """Un abono ya cobra las vencidas: si otra fila del mismo recibo también las
    paga, el socio las pagaría dos veces."""
    vistas = set()
    for op in ops:
        if op["tipo"] == "ABONO_CASCADA":
            numeros = [v["data"]["nro_cuota"] for v in op["vencidas"]]
        else:
            numeros = [it["nro"] for it in op["items"]]
        for nro in numeros:
            if (op["letra_id"], nro) in vistas:
                raise ValueError(
                    f"La cuota #{nro} de la letra {op['letra_id']} se está cobrando dos veces en este "
                    "recibo. Si es un abono a capital, él mismo ya cobra las cuotas vencidas."
                )
            vistas.add((op["letra_id"], nro))
