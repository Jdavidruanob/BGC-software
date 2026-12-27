"""
Fachada de compatibilidad. Delega a los repositorios del paquete db/.
Los servicios usan repos directamente (inyectados desde app.py via las propiedades
db_conn, config_repo, auxiliar_repo, etc.). Esta fachada permanece solo para
las vistas de solo lectura y el wiring en app.py.
"""
from db.connection import DBConnection
from db.schema import SchemaManager
from db.migration import MigrationService
from db.repositories.socios_repo import SociosRepository
from db.repositories.creditos_repo import CreditosRepository
from db.repositories.liquidaciones_repo import LiquidacionesRepository
from db.repositories.recibos_repo import RecibosRepository
from db.repositories.auxiliar_repo import AuxiliarRepository
from db.repositories.config_repo import ConfigRepository


class DBManager:
    # Caché corta de la lista de socios: colapsa las consultas repetidas que
    # disparan varios formularios/vistas en la misma ráfaga de refresco. Con la
    # base en la nube (~130 ms por consulta) esto evita muchos viajes de ida y
    # vuelta. Se invalida al crear/editar/eliminar socios o créditos.
    _MEMBERS_TTL = 4.0  # segundos

    def __init__(self, db_path=None):
        self._db = DBConnection(db_path)
        self.db_path = db_path
        self._schema = None
        self._migration = None
        self._socios = None
        self._creditos = None
        self._liquidaciones = None
        self._recibos = None
        self._auxiliar = None
        self._config = None
        self._cache_full = None       # get_all_members_full
        self._cache_short = None      # get_all_members
        self._cache_ts = 0.0

    def _members_cache_fresh(self):
        import time
        return (time.monotonic() - self._cache_ts) < self._MEMBERS_TTL

    def invalidate_members(self):
        """Fuerza recargar la lista de socios en la próxima consulta."""
        self._cache_full = None
        self._cache_short = None
        self._cache_ts = 0.0

    @property
    def conn(self):
        return self._db.conn

    # --- Accessors para app.py: construye servicios inyectando repos ---
    @property
    def db_conn(self): return self._db
    @property
    def config_repo(self): return self._config
    @property
    def auxiliar_repo(self): return self._auxiliar
    @property
    def liquidaciones_repo(self): return self._liquidaciones
    @property
    def creditos_repo(self): return self._creditos
    @property
    def socios_repo(self): return self._socios
    @property
    def ultimo_error(self): return self._db.ultimo_error

    def ensure_connection(self):
        """Recupera la conexión si se cayó o quedó envenenada (ver
        DBConnection.ensure_alive). Se llama al inicio de cada refresco de
        pantalla, ANTES de volver a consultar."""
        return self._db.ensure_alive()

    def connect(self):
        result = self._db.connect()
        if result:
            self._schema = SchemaManager(self._db)
            self._migration = MigrationService(self._db, self._schema)
            self._socios = SociosRepository(self._db)
            self._creditos = CreditosRepository(self._db)
            self._liquidaciones = LiquidacionesRepository(self._db)
            self._recibos = RecibosRepository(self._db)
            self._auxiliar = AuxiliarRepository(self._db)
            self._config = ConfigRepository(self._db)
        return result

    # --- Schema / Migración (DESACTIVADOS contra la base compartida) ---
    # La estructura de la base la administra la API. Estos métodos se conservan
    # solo por compatibilidad de firma y NO deben ejecutarse: crear/alterar
    # tablas o reinicializar la config borraría datos reales (saldo_en_caja, etc.).
    def create_tables(self): self._schema.create_tables()
    def initialize_config_values(self): self._schema.initialize_config_values()
    def set_sequence_start_value(self, table_name, start_value): self._schema.set_sequence_start_value(table_name, start_value)
    def run_annual_migration(self, prev_db_path): self._migration.run_annual_migration(prev_db_path)

    # --- Socios ---
    def get_all_members(self):
        if self._cache_short is not None and self._members_cache_fresh():
            return self._cache_short
        if not self.ensure_connection():
            # Sin conexión: se devuelve el caché viejo (mejor que nada) y NO
            # se toca _cache_ts, para que el próximo llamado reintente ya
            # mismo en vez de quedar hasta _MEMBERS_TTL devolviendo lo mismo.
            return self._cache_short or []
        import time
        self._cache_short = self._socios.find_all()
        self._cache_ts = time.monotonic()
        return self._cache_short

    def get_all_members_full(self):
        if self._cache_full is not None and self._members_cache_fresh():
            return self._cache_full
        if not self.ensure_connection():
            return self._cache_full or []
        import time
        self._cache_full = self._socios.find_all_full()
        self._cache_ts = time.monotonic()
        return self._cache_full
    def search_members_by_name(self, search_term): return self._socios.search_by_name(search_term)
    def get_member_by_id(self, member_id): return self._socios.find_by_id(member_id)
    def add_member(self, nombres, apellidos, phone, photo_path, saldo=0):
        self._socios.save(nombres, apellidos, phone, photo_path, saldo)
        self.invalidate_members()
    def update_member(self, socio_id, nombres, apellidos, phone, photo_path, nuevo_saldo):
        r = self._socios.update(socio_id, nombres, apellidos, phone, photo_path, nuevo_saldo)
        self.invalidate_members()
        return r
    def delete_member(self, socio_id):
        r = self._socios.delete(socio_id)
        self.invalidate_members()
        return r
    def member_history_counts(self, socio_id): return self._socios.history_counts(socio_id)

    # --- Creditos (solo lectura para vistas) ---
    def get_active_credits_by_member(self, member_id): return self._creditos.find_active_by_socio_id(member_id)
    def get_letras_by_socio_id(self, socio_id): return self._creditos.find_active_by_socio_id(socio_id)
    def get_credit_by_letra(self, letra): return self._creditos.find_by_letra(letra)
    def add_historical_credit(self, letra, capital, interes, no_cuotas, fecha_inicio, socios_ids, cuotas_data): return self._creditos.save_historical(letra, capital, interes, no_cuotas, fecha_inicio, socios_ids, cuotas_data)
    def add_manual_credit(self, socio_ids, capital, interes, n_cuotas, cuota_inicial, fecha_inicio=None):
        r = self._creditos.register_manual(socio_ids, capital, interes, n_cuotas, cuota_inicial, fecha_inicio)
        self.invalidate_members()  # cambia el conteo de créditos por socio
        return r

    def rebalance_credit_installments(self, letra_id, overrides):
        return self._liquidaciones.rebalance_installments(letra_id, overrides)

    def set_mora_exenta(self, letra_id, nro_cuota, exenta: bool):
        return self._liquidaciones.set_mora_exenta(letra_id, nro_cuota, exenta)

    # --- Numeración: recibo y letra actuales ---------------------------------
    # Permite fijar "en qué número vamos" (recibo y letra). Una vez fijado, el
    # sistema sigue automático desde ahí. Útil para armar el historial.
    def get_next_recibo(self):
        cur = self.conn.cursor()
        cur.execute("SELECT COALESCE(MAX(id), 0) + 1 AS n FROM recibos")
        return int(cur.fetchone()["n"])

    def get_next_letra(self):
        cur = self.conn.cursor()
        cur.execute("SELECT COALESCE(MAX(letra), 0) + 1 AS n FROM creditos")
        return int(cur.fetchone()["n"])

    def set_next_recibo(self, numero):
        """Fija el número del PRÓXIMO recibo. De ahí sigue automático."""
        self._reiniciar_secuencia("recibos", "id", numero)

    def set_next_letra(self, numero):
        """Fija el número de la PRÓXIMA letra. De ahí sigue automático."""
        self._reiniciar_secuencia("creditos", "letra", numero)

    def _reiniciar_secuencia(self, tabla, columna, numero):
        numero = int(numero)
        if numero < 1:
            raise ValueError("El número debe ser mayor o igual a 1.")
        cur = self.conn.cursor()
        # lock_timeout: si otra ventana/operación tiene la tabla ocupada, falla
        # rápido con un aviso en vez de colgar la app.
        cur.execute("SET LOCAL lock_timeout = '5s'")
        # tabla/columna son constantes internas (no input del usuario); numero
        # es un int validado. ALTER no acepta parámetros, por eso va formateado.
        cur.execute(f"ALTER TABLE {tabla} ALTER COLUMN {columna} RESTART WITH {numero}")
        self.conn.commit()

    # --- Inicio: próximos pagos, mora y movimientos ---
    def upcoming_installments(self, limit=5, dias=30):
        from config import get_hoy
        from datetime import timedelta
        hoy = get_hoy()
        hasta = (hoy + timedelta(days=dias)).strftime("%Y-%m-%d")
        return self._liquidaciones.find_upcoming(hoy.strftime("%Y-%m-%d"), hasta, limit)

    def overdue_installments(self, limit=5):
        from config import get_hoy_str
        return self._liquidaciones.find_overdue(get_hoy_str(), limit)

    def recent_movements(self, limit=5):
        return self._auxiliar.find_all(limit=limit)

    # --- Dashboard de datos ---
    def dashboard_metrics(self):
        """Devuelve un dict con los indicadores del tablero de datos.

        Todos los indicadores escalares se calculan en UNA sola consulta con
        subconsultas (un único viaje a la base en vez de ~9), y la tendencia y
        los mayores deudores en una consulta cada una: 3 viajes en total.
        """
        from config import get_hoy_str, parse_db_date, fecha_limite_vencida
        hoy = get_hoy_str()
        mes = hoy[:7]
        limite_vencida = fecha_limite_vencida(parse_db_date(hoy))
        cur = self.conn.cursor()

        recaudo_tipos = ["Aporte", "Pago Credito", "Abono Capital"]

        def _i(v):
            return int(v) if v is not None else 0

        # 1) Todos los indicadores en un solo SELECT.
        cur.execute("""
            WITH prox AS (
                SELECT credito_letra, MIN(nro_cuota) AS nro
                FROM liquidaciones WHERE fecha_pago IS NULL GROUP BY credito_letra
            )
            SELECT
              (SELECT value FROM config WHERE key = 'saldo_en_caja') AS saldo_caja,
              (SELECT value FROM config WHERE key = 'total_admin')   AS papeleria,
              (SELECT value FROM config WHERE key = 'total_salarios') AS total_salarios,
              (SELECT value FROM config WHERE key = 'total_mora')     AS mora_acumulada,
              (SELECT COALESCE(SUM(saldo),0) FROM socios) AS aportes_socios,
              (SELECT COUNT(*) FROM socios) AS socios_activos,
              (SELECT COUNT(DISTINCT credito_letra) FROM liquidaciones WHERE fecha_pago IS NULL) AS creditos_vigentes,
              (SELECT COUNT(DISTINCT p.credito_letra)
                 FROM prox p
                 JOIN liquidaciones l ON l.credito_letra = p.credito_letra AND l.nro_cuota = p.nro
                 JOIN creditos c ON c.letra = p.credito_letra
                 LEFT JOIN liquidaciones prev
                   ON prev.credito_letra = p.credito_letra AND prev.nro_cuota = p.nro - 1
                 WHERE COALESCE(prev.fecha_vencimiento, c.fecha_inicio) <= %s
                   AND COALESCE(l.mora_exenta, 0) = 0) AS creditos_en_mora,
              (SELECT COALESCE(SUM(monto),0) FROM auxiliar
                 WHERE tipo = ANY(%s) AND substr(fecha,1,7) = %s) AS recaudo_mes,
              (SELECT COALESCE(SUM(l.saldo_capital + l.valor_cuota),0)
                 FROM prox p JOIN liquidaciones l
                 ON l.credito_letra = p.credito_letra AND l.nro_cuota = p.nro) AS cartera
        """, (limite_vencida, recaudo_tipos, mes))
        m = cur.fetchone()

        saldo_caja = _i(m["saldo_caja"])
        papeleria = _i(m["papeleria"])
        total_salarios = _i(m["total_salarios"])
        # La mora sale del contador `total_mora` (el mismo que muestra Inicio), no de
        # sumar los recibos: el contador incluye saldos de apertura y ajustes de
        # "Editar Admin" que no tienen recibo, y las dos pantallas deben coincidir.
        mora_acumulada = _i(m["mora_acumulada"])
        aportes_socios = _i(m["aportes_socios"])
        socios_activos = _i(m["socios_activos"])
        creditos_vigentes = _i(m["creditos_vigentes"])
        creditos_en_mora = _i(m["creditos_en_mora"])
        recaudo_mes = _i(m["recaudo_mes"])
        cartera = _i(m["cartera"])

        # 2) Tendencia por mes.
        cur.execute(
            "SELECT substr(fecha,1,7) AS mes, COALESCE(SUM(monto),0) AS total FROM auxiliar "
            "WHERE tipo = ANY(%s) GROUP BY substr(fecha,1,7) ORDER BY mes DESC LIMIT 6",
            (recaudo_tipos,))
        tendencia = [{"mes": r["mes"], "total": int(r["total"] or 0)} for r in cur.fetchall()][::-1]

        # 3) Mayores deudores.
        cur.execute(
            "WITH prox AS (SELECT credito_letra, MIN(nro_cuota) AS nro "
            "FROM liquidaciones WHERE fecha_pago IS NULL GROUP BY credito_letra) "
            "SELECT l.credito_letra, (l.saldo_capital + l.valor_cuota) AS deuda, "
            "STRING_AGG(s.nombres || ' ' || s.apellidos, ', ') AS socios "
            "FROM prox p JOIN liquidaciones l "
            "ON l.credito_letra = p.credito_letra AND l.nro_cuota = p.nro "
            "JOIN socio_credito sc ON sc.credito_letra = l.credito_letra "
            "JOIN socios s ON s.id = sc.socio_id "
            "GROUP BY l.credito_letra, l.saldo_capital, l.valor_cuota "
            "ORDER BY deuda DESC LIMIT 5")
        mayores_deudores = [
            {"letra": r["credito_letra"], "deuda": int(r["deuda"] or 0), "socios": r["socios"]}
            for r in cur.fetchall()
        ]

        return {
            "saldo_caja": saldo_caja,
            "aportes_socios": aportes_socios,
            "cartera": cartera,
            "administracion": papeleria + mora_acumulada,
            "papeleria": papeleria,
            "mora_acumulada": mora_acumulada,
            # Acumulado de salarios pagados al administrador. Es una suma única
            # que lleva `SalarioService`; sirve para saber a fin de año cuánto
            # se destinó a esto sin recorrer todo el histórico.
            "total_salarios": total_salarios,
            "socios_activos": socios_activos,
            "creditos_vigentes": creditos_vigentes,
            "creditos_en_mora": creditos_en_mora,
            "creditos_al_dia": max(creditos_vigentes - creditos_en_mora, 0),
            "recaudo_mes": recaudo_mes,
            "tendencia": tendencia,
            "mayores_deudores": mayores_deudores,
        }

    def dashboard_charts(self, meses=12):
        """Datasets para las gráficas ampliadas del tablero (solo lectura).

        Devuelve, en pocas consultas:
          - aportes_mes / intereses_mes: series mensuales del año fiscal en curso.
          - aportes_total / intereses_total: acumulados del año fiscal en curso.

        Todo se limita al año fiscal actual (ver `config.fiscal_year_bounds`):
        la cooperativa reinicia numeración cada año, pero el histórico de años
        anteriores (créditos cargados a mano con cuotas ya pagadas antes de
        empezar el año fiscal) no debe mezclarse en estas cifras. Esto es
        distinto del "Saldo de aportes" del tablero (`aportes_socios` en
        `dashboard_metrics`), que sí es histórico acumulado.

        Aportes: se leen de `auxiliar` (tipo 'Aporte') y `detalle_recibo`
        (tipo_operacion 'aporte', usando la fecha del recibo al que pertenece).
        Intereses: la parte de interés de cada cuota pagada vive en
        `liquidaciones.interes_mes`.
        """
        from config import fiscal_year_bounds
        inicio, fin = fiscal_year_bounds()
        cur = self.conn.cursor()

        # 1) Aportes por mes.
        cur.execute(
            "SELECT substr(fecha,1,7) AS mes, COALESCE(SUM(monto),0) AS total "
            "FROM auxiliar WHERE tipo = 'Aporte' AND fecha BETWEEN %s AND %s "
            "GROUP BY substr(fecha,1,7) ORDER BY mes DESC LIMIT %s", (inicio, fin, meses))
        aportes_mes = [{"mes": r["mes"], "total": int(r["total"] or 0)}
                       for r in cur.fetchall()][::-1]

        # 2) Intereses pagados por mes (cuotas ya pagadas).
        cur.execute(
            "SELECT mes, SUM(total) AS total FROM ("
            " SELECT substr(fecha_pago,1,7) AS mes, SUM(interes_mes) AS total "
            " FROM liquidaciones WHERE fecha_pago BETWEEN %s AND %s GROUP BY 1 "
            " UNION ALL "
            f" SELECT substr(a.fecha,1,7), SUM(a.monto) FROM auxiliar a "
            f" WHERE {self._INTERES_ABONO_SQL} AND a.fecha BETWEEN %s AND %s GROUP BY 1"
            ") x GROUP BY mes ORDER BY mes DESC LIMIT %s",
            (inicio, fin, inicio, fin, meses))
        intereses_mes = [{"mes": r["mes"], "total": int(r["total"] or 0)}
                         for r in cur.fetchall()][::-1]

        # 3) Acumulados del año fiscal en curso.
        cur.execute(
            "SELECT COALESCE(SUM(interes_mes),0) AS t FROM liquidaciones "
            "WHERE fecha_pago BETWEEN %s AND %s", (inicio, fin))
        intereses_total = int(cur.fetchone()["t"] or 0)
        cur.execute(
            f"SELECT COALESCE(SUM(a.monto),0) AS t FROM auxiliar a "
            f"WHERE {self._INTERES_ABONO_SQL} AND a.fecha BETWEEN %s AND %s", (inicio, fin))
        intereses_total += int(cur.fetchone()["t"] or 0)

        # 4) Administración DEL AÑO, sumada de los recibos del año (fecha local):
        #    papelería cobrada (3.000 por aporte, salvo que no se cobre) y mora
        #    cobrada. No incluye el saldo anterior que trae el contador de Inicio
        #    (`total_admin` / `total_mora`): sirve para compararlo con lo que la
        #    cooperativa cuadra a mano cada año.
        cur.execute(
            f"SELECT COALESCE(SUM(d.papeleria),0) AS pap, COALESCE(SUM(d.abono_mora),0) AS mora "
            f"FROM detalle_recibo d JOIN recibos r ON r.id = d.recibo_id "
            f"WHERE {self._FECHA_RECIBO_SQL} BETWEEN %s AND %s", (inicio, fin))
        adm = cur.fetchone()
        papeleria_total = int(adm["pap"] or 0)
        mora_total = int(adm["mora"] or 0)
        cur.execute("SELECT COALESCE(SUM(value::int),0) AS t FROM config "
                    "WHERE key LIKE %s", (f"mora\\_inicial\\_{int(inicio[:4]) + 1}\\_socio\\_%",))
        mora_total += int(cur.fetchone()["t"] or 0)
        cur.execute(
            "SELECT COALESCE(SUM(dr.monto),0) AS t FROM detalle_recibo dr "
            "JOIN recibos r ON r.id = dr.recibo_id "
            f"WHERE dr.tipo_operacion = 'aporte' AND {self._FECHA_RECIBO_SQL} BETWEEN %s AND %s",
            (inicio, fin))
        aportes_total = int(cur.fetchone()["t"] or 0)

        return {
            "aportes_mes": aportes_mes,
            "intereses_mes": intereses_mes,
            "aportes_total": aportes_total,
            "intereses_total": intereses_total,
            "papeleria_total": papeleria_total,
            "mora_total": mora_total,
        }

    def dashboard_tablero(self, meses_proyeccion=6):
        """Datos para las gráficas nuevas del tablero (solo lectura).

        Complementa a `dashboard_metrics` y `dashboard_charts` sin cambiarlos:
          - flujo_mes: entradas, salidas y saldo de caja al cierre de cada mes
            del año que se consulta (`fiscal_year_bounds`), según el libro
            auxiliar. El saldo es el del último renglón del mes.
          - entradas / salidas: totales del año por clase de movimiento.
          - desembolsos_mes: créditos entregados en el año (capital y cantidad),
            según `creditos.fecha_inicio`.
          - creditos: cada crédito vigente con su deuda (saldo + cuota en curso,
            igual que "Cartera por cobrar") y si está en mora (mismo criterio que
            `dashboard_metrics`).
          - cobros_proximos: cuotas sin pagar por mes de vencimiento, desde el
            mes de hoy; lo vencido antes va junto como "atrasado".
          - top_aportantes: socios con más aportes.
          - socios_activos / socios_total / socios_con_credito.
        """
        try:
            return self._dashboard_tablero(meses_proyeccion)
        finally:
            self.conn.rollback()  # solo lectura: no dejar la transacción abierta

    def _dashboard_tablero(self, meses_proyeccion):
        import re
        from config import fiscal_year_bounds, get_hoy_str, parse_db_date, fecha_limite_vencida
        inicio, fin = fiscal_year_bounds()
        hoy = get_hoy_str()
        limite_vencida = fecha_limite_vencida(parse_db_date(hoy))
        cur = self.conn.cursor()

        # 1) Movimientos del año por mes y tipo, y saldo al cierre de cada mes.
        cur.execute(
            "SELECT substr(fecha,1,7) AS mes, tipo, COALESCE(SUM(monto),0) AS total "
            "FROM auxiliar WHERE fecha BETWEEN %s AND %s GROUP BY 1, 2", (inicio, fin))
        filas = cur.fetchall()
        cur.execute(
            "SELECT DISTINCT ON (substr(fecha,1,7)) substr(fecha,1,7) AS mes, saldo "
            "FROM auxiliar WHERE fecha BETWEEN %s AND %s "
            "ORDER BY substr(fecha,1,7), fecha DESC, id DESC", (inicio, fin))
        saldo_fin = {r["mes"]: int(r["saldo"] or 0) for r in cur.fetchall()}

        def clase_entrada(tipo):
            if tipo == "Aporte":
                return "Aportes"
            if tipo == "Pago Credito":
                return "Cuotas de crédito"
            if tipo == "Abono Capital":
                return "Abonos a capital"
            if tipo.startswith("Interes Abono"):
                return "Intereses de abonos"
            return "Otros ingresos"

        def clase_salida(tipo):
            if tipo == "Nuevo Credito" or re.match(r"^L ?\d+", tipo):
                return "Créditos entregados"
            if tipo in ("Retiro", "Devolución total"):
                return "Retiros de aportes"
            if tipo == "Pago Salario":
                return "Salario"
            if tipo == "Pago Utilidades":
                return "Utilidades pagadas"
            return "Ajustes y otros"

        por_mes = {}
        entradas, salidas = {}, {}
        for r in filas:
            total = int(r["total"] or 0)
            tipo = r["tipo"] or ""
            mes = por_mes.setdefault(r["mes"], {"entradas": 0, "salidas": 0})
            if total >= 0:
                mes["entradas"] += total
                k = clase_entrada(tipo)
                entradas[k] = entradas.get(k, 0) + total
            else:
                mes["salidas"] += -total
                k = clase_salida(tipo)
                salidas[k] = salidas.get(k, 0) + -total
        flujo_mes = [
            {"mes": m, "entradas": v["entradas"], "salidas": v["salidas"],
             "saldo_fin": saldo_fin.get(m, 0)}
            for m, v in sorted(por_mes.items())
        ]

        # 2) Créditos entregados en el año.
        cur.execute(
            "SELECT substr(fecha_inicio,1,7) AS mes, COUNT(*) AS n, COALESCE(SUM(capital),0) AS total "
            "FROM creditos WHERE fecha_inicio BETWEEN %s AND %s GROUP BY 1 ORDER BY 1",
            (inicio, fin))
        desembolsos_mes = [{"mes": r["mes"], "cantidad": int(r["n"]), "total": int(r["total"] or 0)}
                           for r in cur.fetchall()]

        # 3) Créditos vigentes: deuda y si están en mora.
        cur.execute("""
            WITH prox AS (
                SELECT credito_letra, MIN(nro_cuota) AS nro
                FROM liquidaciones WHERE fecha_pago IS NULL GROUP BY credito_letra
            )
            SELECT p.credito_letra AS letra,
                   (l.saldo_capital + l.valor_cuota) AS deuda,
                   (COALESCE(prev.fecha_vencimiento, c.fecha_inicio) <= %s
                    AND COALESCE(l.mora_exenta, 0) = 0) AS en_mora,
                   (SELECT STRING_AGG(s.nombres || ' ' || s.apellidos, ', ')
                      FROM socio_credito sc JOIN socios s ON s.id = sc.socio_id
                     WHERE sc.credito_letra = p.credito_letra) AS socios
            FROM prox p
            JOIN liquidaciones l ON l.credito_letra = p.credito_letra AND l.nro_cuota = p.nro
            JOIN creditos c ON c.letra = p.credito_letra
            LEFT JOIN liquidaciones prev
              ON prev.credito_letra = p.credito_letra AND prev.nro_cuota = p.nro - 1
            ORDER BY deuda DESC
        """, (limite_vencida,))
        creditos = [{"letra": r["letra"], "deuda": int(r["deuda"] or 0),
                     "en_mora": bool(r["en_mora"]), "socios": r["socios"] or ""}
                    for r in cur.fetchall()]

        # 4) Cuotas por cobrar en los próximos meses (y lo ya atrasado).
        mes_hoy = hoy[:7]
        cur.execute(
            "SELECT substr(fecha_vencimiento,1,7) AS mes, COUNT(*) AS n, "
            "COALESCE(SUM(valor_cuota),0) AS total "
            "FROM liquidaciones WHERE fecha_pago IS NULL GROUP BY 1 ORDER BY 1")
        atrasado = {"cantidad": 0, "total": 0}
        cobros_proximos = []
        for r in cur.fetchall():
            if r["mes"] < mes_hoy:
                atrasado["cantidad"] += int(r["n"])
                atrasado["total"] += int(r["total"] or 0)
            elif len(cobros_proximos) < meses_proyeccion:
                cobros_proximos.append({"mes": r["mes"], "cantidad": int(r["n"]),
                                        "total": int(r["total"] or 0)})

        # 5) Socios.
        cur.execute(
            "SELECT nombres || ' ' || apellidos AS nombre, saldo FROM socios "
            "WHERE COALESCE(activo, 1) = 1 AND saldo > 0 ORDER BY saldo DESC LIMIT 8")
        top_aportantes = [{"nombre": r["nombre"], "saldo": int(r["saldo"] or 0)}
                          for r in cur.fetchall()]
        cur.execute("""
            SELECT COUNT(*) FILTER (WHERE COALESCE(activo, 1) = 1) AS activos,
                   COUNT(*) AS total,
                   (SELECT COUNT(DISTINCT sc.socio_id) FROM socio_credito sc
                     WHERE EXISTS (SELECT 1 FROM liquidaciones l
                                    WHERE l.credito_letra = sc.credito_letra
                                      AND l.fecha_pago IS NULL)) AS con_credito
            FROM socios
        """)
        s = cur.fetchone()

        return {
            "flujo_mes": flujo_mes,
            "entradas": entradas,
            "salidas": salidas,
            "desembolsos_mes": desembolsos_mes,
            "creditos": creditos,
            "cobros_proximos": cobros_proximos,
            "cobros_atrasados": atrasado,
            "top_aportantes": top_aportantes,
            "socios_activos": int(s["activos"] or 0),
            "socios_total": int(s["total"] or 0),
            "socios_con_credito": int(s["con_credito"] or 0),
        }

    # Intereses cobrados en un abono a capital. El abono lo registra la app solo
    # como capital, y la cooperativa cobra aparte el interés (1% del abono): se
    # anota como un renglón del libro auxiliar con motivo «Interes Abono R###» y
    # la letra del crédito en `id_credito`. Se cuentan como interés pagado por
    # el/los dueños de ese crédito. Solo valen los que tienen un crédito real.
    _INTERES_ABONO_SQL = (
        "a.tipo LIKE 'Interes Abono%%' AND EXISTS ("
        "SELECT 1 FROM socio_credito sc WHERE sc.credito_letra::text = a.id_credito)"
    )

    # Fecha LOCAL (Colombia) de un recibo. `recibos.fecha` se guarda con
    # CURRENT_TIMESTAMP del servidor, que está en UTC: un recibo hecho el 30
    # de noviembre después de las 7 pm quedaría como 1 de diciembre. La fecha
    # que ve el operador es la del libro auxiliar (`auxiliar.fecha`, texto
    # 'YYYY-MM-DD'), así que se prefiere esa; la del recibo solo es respaldo si
    # el recibo no tiene renglón en el auxiliar. Se usa dentro de consultas
    # que tienen `recibos r`.
    _FECHA_RECIBO_SQL = (
        "COALESCE((SELECT MIN(a.fecha) FROM auxiliar a WHERE a.recibo = r.id), "
        "to_char(r.fecha, 'YYYY-MM-DD'))"
    )

    def administracion_del_anio(self, anio=None):
        """Datos del Excel «Cálculo Mora y Administración» de un año fiscal.

        Todo sale de los recibos del año (fecha local del libro auxiliar, igual
        que `dashboard_charts`): por socio, la mora cobrada en el año y la
        papelería cobrada mes a mes (de diciembre a noviembre).
        """
        from config import fiscal_year_bounds, fiscal_year_actual
        anio = int(anio or fiscal_year_actual())
        inicio, fin = fiscal_year_bounds(anio)
        cur = self.conn.cursor()
        cur.execute(
            f"SELECT s.id, s.nombres, s.apellidos, "
            f"       substr({self._FECHA_RECIBO_SQL}, 1, 7) AS mes, "
            f"       COALESCE(SUM(d.papeleria),0) AS pap, "
            f"       COALESCE(SUM(d.abono_mora),0) AS mora "
            f"FROM detalle_recibo d JOIN recibos r ON r.id = d.recibo_id "
            f"JOIN socios s ON s.id = r.socio_id "
            f"WHERE {self._FECHA_RECIBO_SQL} BETWEEN %s AND %s "
            f"GROUP BY s.id, s.nombres, s.apellidos, mes", (inicio, fin))
        meses_fiscales = [(anio - 1, 12)] + [(anio, m) for m in range(1, 12)]
        indice = {f"{a}-{m:02d}": i for i, (a, m) in enumerate(meses_fiscales)}
        por_socio = {}
        for r in cur.fetchall():
            if not (r["pap"] or r["mora"]):
                continue
            fila = por_socio.setdefault(r["id"], {
                "id": r["id"],
                "nombre": f"{r['apellidos']} {r['nombres']}".strip().upper(),
                "mora": 0, "papeleria": [0] * 12})
            fila["mora"] += int(r["mora"] or 0)
            fila["papeleria"][indice[r["mes"]]] += int(r["pap"] or 0)
        # Mora anterior a los recibos (`mora_inicial_<año>_socio_<id>` en config): la mora
        # empezó a cobrarse este año, así que cuenta como mora del año del socio.
        cur.execute("SELECT key, value FROM config WHERE key LIKE %s",
                    (f"mora\\_inicial\\_{anio}\\_socio\\_%",))
        iniciales = {int(r["key"].rsplit("_", 1)[1]): int(r["value"] or 0)
                     for r in cur.fetchall()}
        # Todos los socios con cifras en el estado de cuentas salen en la hoja,
        # aunque no hayan pagado papelería ni mora este año.
        for e in self.estado_de_cuentas(anio)["socios"]:
            por_socio.setdefault(e["id"], {"id": e["id"], "nombre": e["nombre"],
                                           "mora": 0, "papeleria": [0] * 12})
        for sid, base in iniciales.items():
            if sid not in por_socio:
                cur.execute("SELECT nombres, apellidos FROM socios WHERE id = %s", (sid,))
                r = cur.fetchone()
                if not r:
                    continue
                por_socio[sid] = {"id": sid, "mora": 0, "papeleria": [0] * 12,
                                  "nombre": f"{r['apellidos']} {r['nombres']}".strip().upper()}
            por_socio[sid]["mora"] += base
        filas = sorted(por_socio.values(), key=lambda f: f["id"])
        return {"anio": anio, "inicio": inicio, "fin": fin, "socios": filas}

    def caja_menor(self, anio=None):
        """Caja menor de un año fiscal: lo que producen papelería y mora, menos los gastos.

        - `saldo_anterior`: lo que quedó al cierre del año anterior. Se guarda en
          config (`caja_menor_saldo_inicial_<año>`); si ese año no lo tiene, se
          arrastra el cierre del año anterior; `None` si no hay de dónde sacarlo.
        - `ingresos_papeleria` / `ingresos_mora`: cobrados en los recibos del año
          (la mora incluye `mora_inicial_<año>_socio_<id>`).
        - `gastos`: lista de {fecha, motivo, valor} guardada en config
          (`caja_menor_gastos_<año>`, JSON). Se lleva aparte de la caja de los socios.
        """
        import json
        from config import fiscal_year_bounds, fiscal_year_actual
        anio = int(anio or fiscal_year_actual())
        cur = self.conn.cursor()

        def valor(clave):
            cur.execute("SELECT value FROM config WHERE key = %s", (clave,))
            r = cur.fetchone()
            return r["value"] if r else None

        def del_anio(a):
            inicio, fin = fiscal_year_bounds(a)
            cur.execute(
                f"SELECT COALESCE(SUM(d.papeleria),0) AS pap, COALESCE(SUM(d.abono_mora),0) AS mora "
                f"FROM detalle_recibo d JOIN recibos r ON r.id = d.recibo_id "
                f"WHERE {self._FECHA_RECIBO_SQL} BETWEEN %s AND %s", (inicio, fin))
            r = cur.fetchone()
            cur.execute("SELECT COALESCE(SUM(value::int),0) AS t FROM config WHERE key LIKE %s",
                        (f"mora\\_inicial\\_{a}\\_socio\\_%",))
            base = int(cur.fetchone()["t"] or 0)
            gastos = json.loads(valor(f"caja_menor_gastos_{a}") or "[]")
            return int(r["pap"] or 0), int(r["mora"] or 0) + base, gastos

        def saldo_inicial(a, profundidad=0):
            fijo = valor(f"caja_menor_saldo_inicial_{a}")
            if fijo is not None:
                return int(fijo)
            if profundidad >= 5:
                return None
            ant = saldo_inicial(a - 1, profundidad + 1)
            if ant is None:
                return None
            pap, mora, gastos = del_anio(a - 1)
            return ant + pap + mora - sum(int(g["valor"]) for g in gastos)

        pap, mora, gastos = del_anio(anio)
        anterior = saldo_inicial(anio)
        total_gastos = sum(int(g["valor"]) for g in gastos)
        gastos = sorted(gastos, key=lambda g: g.get("fecha", ""))
        return {
            "anio": anio, "saldo_anterior": anterior,
            "ingresos_papeleria": pap, "ingresos_mora": mora,
            "ingresos": pap + mora, "gastos": gastos, "total_gastos": total_gastos,
            "saldo": (anterior or 0) + pap + mora - total_gastos,
        }

    def guardar_caja_menor(self, anio, saldo_anterior=None, gastos=None):
        """Guarda el saldo inicial y/o la lista de gastos de la caja menor de un año."""
        import json
        cur = self.conn.cursor()
        try:
            for clave, valor in (
                (f"caja_menor_saldo_inicial_{int(anio)}",
                 None if saldo_anterior is None else str(int(saldo_anterior))),
                (f"caja_menor_gastos_{int(anio)}",
                 None if gastos is None else json.dumps(
                     [{"fecha": g["fecha"], "motivo": g["motivo"], "valor": int(g["valor"])}
                      for g in gastos], ensure_ascii=False)),
            ):
                if valor is None:
                    continue
                cur.execute(
                    "INSERT INTO config (key, value) VALUES (%s, %s) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (clave, valor))
            if gastos is not None:  # cambiaron los gastos: hay que volver a confirmarlos
                cur.execute("DELETE FROM config WHERE key = %s",
                            (f"caja_menor_gastos_confirmados_{int(anio)}",))
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    # Primer año contable que se cierra con la pantalla «Cierre de año». Los
    # anteriores se cerraron a mano y no se vuelven a pedir.
    PRIMER_CIERRE = 2026

    def cierre_pendiente(self):
        """Año contable ya terminado cuyo cierre no se ha aplicado (o None).

        Mientras haya uno, el sistema queda congelado en el 30 de noviembre de ese
        año (`config.set_fecha_tope`): lo que se registre cuenta como de ese año.
        El cierre se marca aplicado con `cierre_aplicado_<año>` en config.
        """
        from datetime import date
        from config import fiscal_year_bounds
        hoy = date.today().strftime("%Y-%m-%d")  # reloj real, sin el tope
        cur = self.conn.cursor()
        try:
            for anio in range(self.PRIMER_CIERRE, date.today().year + 2):
                if fiscal_year_bounds(anio)[1] >= hoy:
                    break  # ese año todavía no termina
                cur.execute("SELECT 1 FROM config WHERE key = %s", (f"cierre_aplicado_{anio}",))
                if not cur.fetchone():
                    return anio
            return None
        finally:
            self.conn.rollback()  # solo lectura: no dejar la transacción abierta

    def actualizar_tope_de_cierre(self):
        """Pone o quita la fecha tope según haya un cierre pendiente; devuelve el año."""
        from datetime import date
        import config
        anio = self.cierre_pendiente()
        config.set_fecha_tope(date(anio, 11, 30) if anio else None)
        self.actualizar_base_recibos()
        return anio

    def actualizar_base_recibos(self):
        """Fija desde qué id se numeran los recibos del año fiscal en curso (ver config)."""
        import config
        anio = int(config.fiscal_year_actual())
        base = 0
        if anio >= config.PRIMER_ANIO_NUMERACION:
            cur = self.conn.cursor()
            try:
                cur.execute(
                    f"SELECT COALESCE(MAX(r.id), 0) AS base FROM recibos r "
                    f"WHERE {self._FECHA_RECIBO_SQL} < %s", (f"{anio - 1}-12-01",))
                base = cur.fetchone()["base"]
            finally:
                self.conn.rollback()  # solo lectura: no dejar la transacción abierta
        config.set_base_recibos(base)
        return base

    def confirmar_gastos_caja_menor(self, anio):
        """Deja constancia de que los gastos de caja menor del año ya están completos."""
        cur = self.conn.cursor()
        try:
            cur.execute(
                "INSERT INTO config (key, value) VALUES (%s, '1') "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (f"caja_menor_gastos_confirmados_{int(anio)}",))
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    def revision_cierre(self, anio, caja_menor=None, util=None, estado=None):
        """Lista de verificación para poder cerrar un año contable.

        Devuelve {anio, aplicado, checks: [{clave, titulo, ok, detalle}], listo}.
        Cada punto tiene que estar en verde para poder generar los documentos.
        `caja_menor`, `util` y `estado` son opcionales: si el que llama ya los calculó,
        se reutilizan en vez de volver a consultarlos (cada uno son varios viajes a la base).
        """
        anio = int(anio)
        cur = self.conn.cursor()
        cur.execute("SELECT key, value FROM config WHERE key IN (%s, %s)",
                    (f"cierre_aplicado_{anio}", f"caja_menor_gastos_confirmados_{anio}"))
        cfg = {r["key"]: r["value"] for r in cur.fetchall()}
        caja_menor = caja_menor or self.caja_menor(anio)
        util = util or self.calcular_utilidades(anio)
        estado = estado or self.estado_de_cuentas(anio)
        d = lambda x: f"${x:,}".replace(",", ".")
        checks = []

        ant = caja_menor["saldo_anterior"]
        checks.append({
            "clave": "saldo_caja_menor", "titulo": f"Saldo de la caja menor al cierre de {anio - 1}",
            "ok": ant is not None,
            "detalle": d(ant) if ant is not None else "Falta: escríbelo en «Caja menor»."})

        n = util["pagos_salario"]
        checks.append({
            "clave": "salarios", "titulo": "12 pagos de salario en el libro auxiliar",
            "ok": n == 12, "detalle": f"{n} pagos ({d(util['salarios'])})"})

        a_repartir = util["intereses"] - util["salarios"] + util["ajuste"]
        saldo_creditos = sum(f["saldo_credito"] for f in estado["socios"])
        diferencia = (util["total_aportes"] - saldo_creditos) - (estado["caja"] - a_repartir)
        checks.append({
            "clave": "cuadre", "titulo": "Cuadre de caja (aportes − créditos = libro auxiliar)",
            "ok": diferencia == 0,
            "detalle": "Cuadra exacto." if diferencia == 0 else f"Diferencia de {d(diferencia)}."})

        gastos = caja_menor["gastos"]
        confirmado = cfg.get(f"caja_menor_gastos_confirmados_{anio}") == "1"
        checks.append({
            "clave": "gastos", "titulo": "Gastos de la caja menor confirmados",
            "ok": confirmado,
            "detalle": (f"{len(gastos)} gastos por {d(caja_menor['total_gastos'])}"
                        if confirmado else "Pendiente: agrégalos y confirma que no hay más.")})

        self.conn.rollback()
        return {"anio": anio, "aplicado": f"cierre_aplicado_{anio}" in cfg,
                "checks": checks, "listo": all(c["ok"] for c in checks)}

    def listar_familias(self):
        """Familias y socios para la pantalla «Familias».

        Devuelve {familias: [{id, nombre}], socios: [{id, nombre, activo, familia_id}]}.
        La familia de un socio (`socios.familia_id`) es la que usa también el bot para
        los aportes familiares, y el cierre para agrupar los balances.
        """
        cur = self.conn.cursor()
        try:
            cur.execute("SELECT id, nombre FROM familias ORDER BY lower(nombre), id")
            familias = [{"id": r["id"], "nombre": r["nombre"] or ""} for r in cur.fetchall()]
            cur.execute("SELECT id, nombres, apellidos, COALESCE(activo, 1) AS activo, familia_id "
                        "FROM socios ORDER BY apellidos, nombres")
            socios = [{"id": r["id"], "nombre": f"{r['apellidos']} {r['nombres']}".strip(),
                       "activo": int(r["activo"]), "familia_id": r["familia_id"]}
                      for r in cur.fetchall()]
            return {"familias": familias, "socios": socios}
        finally:
            self.conn.rollback()

    def guardar_familias(self, nuevas, renombradas, eliminadas, asignaciones):
        """Aplica de una vez los cambios de la pantalla «Familias» (todo o nada).

        - `nuevas`: [(id_temporal, nombre)] (ids temporales negativos);
        - `renombradas`: [(id, nombre)];
        - `eliminadas`: [id] (sus socios quedan sin familia, salvo que se reasignen);
        - `asignaciones`: {socio_id: familia_id | None}, donde la familia puede ser un id temporal.
        """
        cur = self.conn.cursor()
        try:
            cur.execute("SELECT id, nombre FROM familias")
            actuales = {r["id"]: (r["nombre"] or "") for r in cur.fetchall()}
            nombres = dict(actuales)
            for fid in eliminadas:
                nombres.pop(fid, None)
            for fid, nombre in renombradas:
                nombres[fid] = nombre
            for tmp, nombre in nuevas:
                nombres[tmp] = nombre
            vistos = set()
            for nombre in nombres.values():
                clave = " ".join(nombre.lower().split())
                if not clave:
                    raise ValueError("Toda familia necesita un nombre.")
                if clave in vistos:
                    raise ValueError(f"Hay dos familias con el nombre «{nombre}».")
                vistos.add(clave)
            nuevos_ids = {}
            for tmp, nombre in nuevas:
                cur.execute("INSERT INTO familias (nombre) VALUES (%s) RETURNING id", (nombre.strip(),))
                nuevos_ids[tmp] = cur.fetchone()["id"]
            for fid, nombre in renombradas:
                cur.execute("UPDATE familias SET nombre = %s WHERE id = %s", (nombre.strip(), fid))
            for sid, fid in asignaciones.items():
                fid = nuevos_ids.get(fid, fid)
                if fid is not None and fid not in nombres and fid not in nuevos_ids.values():
                    raise ValueError("Se intentó asignar un socio a una familia que ya no existe.")
                cur.execute("UPDATE socios SET familia_id = %s WHERE id = %s", (fid, sid))
            for fid in eliminadas:
                cur.execute("UPDATE socios SET familia_id = NULL WHERE familia_id = %s", (fid,))
                cur.execute("DELETE FROM familias WHERE id = %s", (fid,))
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise
        self.invalidate_members()

    def cierre_aplicado(self, anio):
        cur = self.conn.cursor()
        try:
            cur.execute("SELECT 1 FROM config WHERE key = %s", (f"cierre_aplicado_{int(anio)}",))
            return cur.fetchone() is not None
        finally:
            self.conn.rollback()

    def vista_previa_apertura(self, anio, caja_menor=None, util=None, estado=None):
        """Cómo termina `anio` y con qué cifras arranca el año siguiente (solo lectura).

        Las utilidades se pagan en efectivo y salen de caja: un pago por socio,
        `aportes × factor` redondeado. Mora y papelería vuelven a 0; la
        administración arranca con lo que sobró de la caja menor.
        """
        anio = int(anio)
        util = util or self.calcular_utilidades(anio)
        estado = estado or self.estado_de_cuentas(anio)
        cm = caja_menor or self.caja_menor(anio)
        cur = self.conn.cursor()
        cur.execute("SELECT key, value FROM config WHERE key IN ('total_admin', 'total_mora')")
        cfg = {r["key"]: int(r["value"] or 0) for r in cur.fetchall()}
        self.conn.rollback()
        pagos = [{"socio": d["socio"], "aportes": d["saldo"], "utilidad": d["utilidad"]}
                 for d in util["detalle"] if d["utilidad"] > 0]
        total_pagos = sum(p["utilidad"] for p in pagos)
        return {
            "anio": anio, "siguiente": anio + 1, "factor": util["factor"],
            "pagos": pagos, "total_pagos": total_pagos,
            "caja_antes": estado["caja"], "caja_despues": estado["caja"] - total_pagos,
            "total_aportes": util["total_aportes"],
            "saldo_creditos": sum(f["saldo_credito"] for f in estado["socios"]),
            "total_admin_actual": cfg.get("total_admin", 0),
            "total_mora_actual": cfg.get("total_mora", 0),
            "caja_menor_inicial_siguiente": cm["saldo"],
        }

    def aplicar_cierre(self, anio):
        """Aplica el cierre de `anio`: paga las utilidades, reinicia mora y papelería y descongela.

        Todo en una sola transacción (o se hace completo, o no se hace nada):
        1. un renglón «Pago Utilidades» por socio en el libro auxiliar, fechado el
           30-nov (negativo, saldo corrido) y `saldo_en_caja` baja en el total;
        2. el saldo final de la caja menor queda fijado como saldo inicial del año
           siguiente y `total_admin` / `total_mora` vuelven a 0;
        3. se guarda una foto de las cifras (`cierre_foto_<año>`) y se marca
           `cierre_aplicado_<año>`.
        """
        import json
        from datetime import datetime
        from config import fiscal_year_bounds
        anio = int(anio)
        if anio != self.cierre_pendiente():
            raise ValueError(f"El cierre de {anio} no está pendiente.")
        revision = self.revision_cierre(anio)
        if not revision["listo"]:
            raise ValueError("Faltan puntos por completar en la lista del cierre.")
        prev = self.vista_previa_apertura(anio)
        fin = fiscal_year_bounds(anio)[1]
        cur = self.conn.cursor()
        try:
            cur.execute("SELECT value FROM config WHERE key = 'saldo_en_caja' FOR UPDATE")
            caja = int(cur.fetchone()["value"])
            cur.execute("SELECT saldo FROM auxiliar ORDER BY fecha DESC, id DESC LIMIT 1")
            ultimo = cur.fetchone()
            if ultimo is None or int(ultimo["saldo"]) != caja:
                raise ValueError("El saldo en caja no coincide con el último renglón del libro "
                                 "auxiliar; no se aplica el cierre.")
            if caja != prev["caja_antes"]:
                raise ValueError("La caja cambió desde la vista previa; vuelve a revisarla.")
            saldo = caja
            for p in prev["pagos"]:
                saldo -= p["utilidad"]
                cur.execute(
                    "INSERT INTO auxiliar (fecha, tipo, socio, recibo, monto, saldo, cuota, id_credito) "
                    "VALUES (%s, 'Pago Utilidades', %s, NULL, %s, %s, NULL, NULL)",
                    (fin, p["socio"], -p["utilidad"], saldo))
            if saldo != prev["caja_despues"]:
                raise ValueError("Los pagos no cuadran con la caja esperada.")
            cur.execute("UPDATE config SET value = %s WHERE key = 'saldo_en_caja'", (str(saldo),))
            foto = {
                "aplicado_en": datetime.now().isoformat(timespec="seconds"),
                "factor": prev["factor"], "pagos": len(prev["pagos"]),
                "total_pagos": prev["total_pagos"],
                "caja_antes": prev["caja_antes"], "caja_despues": saldo,
                "total_aportes": prev["total_aportes"], "saldo_creditos": prev["saldo_creditos"],
                "total_admin": prev["total_admin_actual"], "total_mora": prev["total_mora_actual"],
                "caja_menor_final": prev["caja_menor_inicial_siguiente"],
            }
            for clave, valor in (
                (f"caja_menor_saldo_inicial_{anio + 1}", str(prev["caja_menor_inicial_siguiente"])),
                ("total_admin", "0"), ("total_mora", "0"),
                (f"cierre_foto_{anio}", json.dumps(foto)),
                (f"cierre_aplicado_{anio}", foto["aplicado_en"]),
            ):
                cur.execute(
                    "INSERT INTO config (key, value) VALUES (%s, %s) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (clave, valor))
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise
        self.actualizar_tope_de_cierre()
        return foto

    def _saldos_al_cierre(self, cur, fin):
        """Saldo de aportes de cada socio a la fecha `fin` ('YYYY-MM-DD').

        = saldo actual menos el efecto neto de lo ocurrido después (aportes
        suman, retiros y devoluciones restan; quedan en `detalle_recibo` con la
        fecha de su recibo). Si `fin` es hoy o futuro no hay nada posterior y
        da el saldo actual.
        """
        cur.execute(f"""
            SELECT s.id, s.nombres, s.apellidos, COALESCE(s.activo,1) AS activo,
                   COALESCE(s.saldo,0) - COALESCE((
                     SELECT SUM(CASE dr.tipo_operacion
                                  WHEN 'aporte' THEN dr.monto
                                  WHEN 'retiro' THEN -dr.monto
                                  WHEN 'devolucion_total' THEN -dr.monto
                                  ELSE 0 END)
                     FROM detalle_recibo dr JOIN recibos r ON r.id = dr.recibo_id
                     WHERE dr.socio_id = s.id AND {self._FECHA_RECIBO_SQL} > %s
                   ), 0) AS saldo
            FROM socios s ORDER BY s.nombres
        """, (fin,))
        return [
            {"id": r["id"], "nombres": r["nombres"], "apellidos": r["apellidos"],
             "saldo": int(r["saldo"] or 0), "activo": int(r["activo"])}
            for r in cur.fetchall()
        ]

    def _salarios_del_anio(self, cur, inicio, corte):
        """(total, cantidad de pagos) de salario del libro auxiliar entre `inicio` y `corte`.

        Se suman los renglones 'Pago Salario' dentro del año (con la fecha
        local, la del auxiliar), y no el contador acumulado `total_salarios`,
        que arrastra todos los años. El salario se paga una vez al mes, así
        que en un año completo deben ser 12 pagos.
        """
        cur.execute("""
            SELECT COALESCE(-SUM(monto), 0) AS total, COUNT(*) AS pagos
            FROM auxiliar
            WHERE tipo = 'Pago Salario' AND fecha BETWEEN %s AND %s
        """, (inicio, corte))
        r = cur.fetchone()
        return int(r["total"] or 0), int(r["pagos"] or 0)

    def _ajuste_utilidades(self, cur, anio):
        """(ajuste, nota) de cierre del año, de las claves `utilidades_ajuste_<año>`.

        Es un valor que se suma (o resta, si es negativo) a lo que se reparte,
        para dejar a la vista una diferencia de caja que todavía no se ha podido
        explicar. Se guarda en `config`; si no existe, es 0.
        """
        cur.execute(
            "SELECT key, value FROM config WHERE key IN (%s, %s)",
            (f"utilidades_ajuste_{anio}", f"utilidades_ajuste_{anio}_nota"))
        cfg = {r["key"]: r["value"] for r in cur.fetchall()}
        return int(cfg.get(f"utilidades_ajuste_{anio}") or 0), \
            cfg.get(f"utilidades_ajuste_{anio}_nota") or ""

    def calcular_utilidades(self, anio=None):
        """Utilidades por socio de un año fiscal (por defecto, el que está en curso).

            factor = (intereses del año - salarios pagados) / total de aportes
                      de socios
            utilidad_socio = saldo de aportes del socio * factor

        El factor se usa **exacto** (sin redondear), igual que la hoja de Excel
        de la cooperativa; la pantalla lo muestra con 5 decimales. La utilidad
        de cada socio se redondea a pesos enteros, como el resto de cifras de
        dinero de la app.

        Los salarios son los pagos 'Pago Salario' del libro auxiliar dentro del
        año (`_salarios_del_anio`), no el contador acumulado. Al reparto se le
        suma el ajuste de cierre del año, si existe (`_ajuste_utilidades`).

        Para que el resultado de un año fiscal ya cerrado no cambie con lo que
        se haga después (aportes, retiros o salarios de diciembre en adelante),
        los saldos y los salarios se toman **a la fecha de cierre** (30 de
        noviembre): a lo actual se le deshacen los movimientos posteriores. En
        el año en curso no hay movimientos posteriores al cierre, así que da lo
        mismo que antes.
        """
        from config import fiscal_year_bounds, fiscal_year_actual, hoy_efectivo
        from datetime import date
        anio = str(anio or fiscal_year_actual())
        inicio, fin = fiscal_year_bounds(anio)
        cerrado = hoy_efectivo().strftime("%Y-%m-%d") > fin
        cur = self.conn.cursor()

        cur.execute("""
            SELECT COALESCE(SUM(interes_mes),0) AS intereses FROM liquidaciones
            WHERE fecha_pago BETWEEN %s AND %s
        """, (inicio, fin))
        intereses = int(cur.fetchone()["intereses"] or 0)
        cur.execute(
            f"SELECT COALESCE(SUM(a.monto),0) AS t FROM auxiliar a "
            f"WHERE {self._INTERES_ABONO_SQL} AND a.fecha BETWEEN %s AND %s", (inicio, fin))
        intereses_abonos = int(cur.fetchone()["t"] or 0)
        intereses += intereses_abonos
        salarios, pagos_salario = self._salarios_del_anio(
            cur, inicio, fin if cerrado else hoy_efectivo().strftime("%Y-%m-%d"))

        socios = self._saldos_al_cierre(cur, fin)
        for s in socios:
            s["socio"] = f"{s['nombres']} {s['apellidos']}"

        total_aportes = sum(s["saldo"] for s in socios)
        ajuste, ajuste_nota = self._ajuste_utilidades(cur, anio)
        factor = ((intereses - salarios + ajuste) / total_aportes) if total_aportes else 0.0

        # En un año cerrado solo se listan los socios con saldo a esa fecha; en
        # el año en curso, como siempre, los activos.
        detalle = [
            {
                "socio": s["socio"],
                "saldo": s["saldo"],
                "utilidad": round(s["saldo"] * factor),
            }
            for s in socios
            if s["saldo"] > 0 or (s["activo"] == 1 and not cerrado)
        ]

        return {
            "anio": anio,
            "inicio": inicio,
            "fin": fin,
            "cerrado": cerrado,
            "intereses": intereses,
            "intereses_abonos": intereses_abonos,
            "salarios": salarios,
            "pagos_salario": pagos_salario,
            "ajuste": ajuste,
            "ajuste_nota": ajuste_nota,
            "total_aportes": total_aportes,
            "factor": factor,
            "detalle": detalle,
        }

    def estado_de_cuentas(self, anio=None):
        """Datos del «Estado de cuentas» de un año fiscal, uno por socio.

        Es la hoja que la cooperativa arma a mano cada 30 de noviembre:
        aportes, intereses pagados en el año, saldo de crédito y, al pie, el
        salario del año y la caja. Todo se toma **a la fecha de cierre** (para
        un año ya cerrado) con las mismas reglas que `calcular_utilidades`.

        - `aportes`: saldo de aportes a la fecha de cierre (`_saldos_al_cierre`).
        - `intereses`: intereses pagados DENTRO del año: los de las cuotas (por
          `fecha_pago`) más los cobrados en abonos a capital («Interes Abono»).
        - `saldo_credito`: capital que se debía a la fecha de cierre. Mismo
          criterio que el tablero ("Cartera por cobrar"): en la primera cuota
          sin pagar a esa fecha, `saldo_capital + valor_cuota`. Un crédito con
          varios socios se reparte en partes iguales.
        - `salario`: pagos de salario del libro auxiliar dentro del año
          (`_salarios_del_anio`); se espera que sean 12, si no se avisa.
        - `caja`: hoy, `saldo_en_caja`; en un año cerrado, el saldo del último
          renglón del libro auxiliar con fecha hasta el cierre (el saldo es
          corrido; el último se elige por fecha y luego por id).

        Lo que no se puede reconstruir con certeza va en `advertencias` para
        que el Excel lo diga, en vez de dar una cifra que parece exacta.
        """
        import unicodedata
        from config import fiscal_year_bounds, fiscal_year_actual, hoy_efectivo
        from datetime import date
        anio = str(anio or fiscal_year_actual())
        inicio, fin = fiscal_year_bounds(anio)
        hoy = hoy_efectivo().strftime("%Y-%m-%d")
        cerrado = hoy > fin
        corte = fin if cerrado else hoy
        cur = self.conn.cursor()
        advertencias = []

        saldos = {s["id"]: s for s in self._saldos_al_cierre(cur, fin)}

        cur.execute("""
            WITH socios_por_letra AS (
                SELECT credito_letra, COUNT(*) AS n
                FROM socio_credito GROUP BY credito_letra
            ),
            prox AS (
                SELECT l.credito_letra, MIN(l.nro_cuota) AS nro
                FROM liquidaciones l JOIN creditos c ON c.letra = l.credito_letra
                WHERE (l.fecha_pago IS NULL OR l.fecha_pago > %s)
                  AND substr(c.fecha_inicio, 1, 10) <= %s
                GROUP BY l.credito_letra
            ),
            deuda_por_socio AS (
                SELECT sc.socio_id,
                       SUM((l.saldo_capital + l.valor_cuota)::numeric / spl.n) AS deuda
                FROM prox p
                JOIN liquidaciones l
                  ON l.credito_letra = p.credito_letra AND l.nro_cuota = p.nro
                JOIN socio_credito sc ON sc.credito_letra = l.credito_letra
                JOIN socios_por_letra spl ON spl.credito_letra = l.credito_letra
                GROUP BY sc.socio_id
            ),
            intereses_por_socio AS (
                SELECT sc.socio_id, SUM(l.interes_mes::numeric / spl.n) AS intereses
                FROM liquidaciones l
                JOIN socio_credito sc ON sc.credito_letra = l.credito_letra
                JOIN socios_por_letra spl ON spl.credito_letra = l.credito_letra
                WHERE l.fecha_pago BETWEEN %s AND %s
                GROUP BY sc.socio_id
            ),
            intereses_abono AS (
                SELECT sc.socio_id, SUM(a.monto::numeric / spl.n) AS intereses
                FROM auxiliar a
                JOIN socio_credito sc ON sc.credito_letra::text = a.id_credito
                JOIN socios_por_letra spl ON spl.credito_letra = sc.credito_letra
                WHERE a.tipo LIKE 'Interes Abono%%' AND a.fecha BETWEEN %s AND %s
                GROUP BY sc.socio_id
            )
            SELECT s.id,
                   COALESCE(ROUND(d.deuda), 0)::bigint AS saldo_credito,
                   (COALESCE(ROUND(i.intereses), 0) + COALESCE(ROUND(ia.intereses), 0))::bigint
                       AS intereses
            FROM socios s
            LEFT JOIN deuda_por_socio d      ON d.socio_id = s.id
            LEFT JOIN intereses_por_socio i  ON i.socio_id = s.id
            LEFT JOIN intereses_abono ia     ON ia.socio_id = s.id
        """, (fin, fin, inicio, fin, inicio, fin))
        extra = {r["id"]: r for r in cur.fetchall()}

        def sin_tildes(t):
            return unicodedata.normalize("NFD", t).encode("ascii", "ignore").decode().lower()

        filas = []
        for sid, s in saldos.items():
            e = extra.get(sid, {})
            aportes = s["saldo"]
            intereses = int(e.get("intereses", 0) or 0)
            credito = int(e.get("saldo_credito", 0) or 0)
            if aportes == 0 and intereses == 0 and credito == 0:
                continue  # sin movimiento ni saldo en ese año: no aparece
            filas.append({
                "id": sid,
                "nombre": f"{s['apellidos']} {s['nombres']}".strip().upper(),
                "aportes": aportes,
                "intereses": intereses,
                "saldo_credito": credito,
                "_orden": (sin_tildes(s["apellidos"]), sin_tildes(s["nombres"])),
            })
        filas.sort(key=lambda f: f["_orden"])
        for f in filas:
            del f["_orden"]

        salario, pagos_salario = self._salarios_del_anio(cur, inicio, corte)
        ajuste, ajuste_nota = self._ajuste_utilidades(cur, anio)
        if cerrado and pagos_salario != 12:
            advertencias.append(
                f"Se encontraron {pagos_salario} pagos de salario en el libro auxiliar "
                f"dentro del año; lo normal son 12 (uno por mes). Revisa que no falte "
                f"ni sobre ninguno.")

        if cerrado:
            # Por fecha y luego por id: un renglón agregado después con una fecha
            # pasada no debe quedar como "el último" solo por tener un id alto.
            cur.execute(
                "SELECT saldo FROM auxiliar WHERE fecha <= %s AND tipo <> 'Pago Utilidades' "
                "ORDER BY fecha DESC, id DESC LIMIT 1", (fin,))
            r = cur.fetchone()
            if r is None:
                caja = 0
                advertencias.append(
                    "No hay renglones en el libro auxiliar hasta la fecha de cierre; "
                    "la caja al cierre aparece en 0.")
            else:
                caja = int(r["saldo"])

            # Un abono a capital hecho después del cierre reescribe las cuotas
            # futuras del crédito: su saldo al cierre ya no se puede
            # reconstruir exacto desde las cuotas actuales.
            cur.execute("""
                SELECT DISTINCT id_credito FROM auxiliar
                WHERE tipo = 'Abono Capital' AND fecha > %s AND id_credito IS NOT NULL
                ORDER BY id_credito
            """, (fin,))
            letras = [r["id_credito"] for r in cur.fetchall()]
            if letras:
                advertencias.append(
                    "Estos créditos recibieron abonos a capital después del cierre, "
                    "así que su saldo al cierre puede no ser exacto: "
                    + ", ".join(f"L{l}" for l in letras) + ".")
        else:
            cur.execute("SELECT value FROM config WHERE key = 'saldo_en_caja'")
            r = cur.fetchone()
            caja = int(r["value"] or 0) if r else 0

        return {
            "anio": anio,
            "inicio": inicio,
            "fin": fin,
            "cerrado": cerrado,
            "corte": corte,
            "socios": filas,
            "salario": salario,
            "pagos_salario": pagos_salario,
            "ajuste": ajuste,
            "ajuste_nota": ajuste_nota,
            "caja": caja,
            "advertencias": advertencias,
        }

    def add_multiple_historical_credits(self, credits_list):
        print(f"\n📋 Iniciando carga masiva de {len(credits_list)} créditos...\n")
        resultados = []
        for i, credit in enumerate(credits_list, 1):
            letra_especifica = credit.get("letra")
            print(f"[{i}/{len(credits_list)}] Procesando Letra: {letra_especifica}")
            res = self._creditos.save_historical(
                letra=letra_especifica,
                capital=credit["capital"],
                interes=credit["interes"],
                no_cuotas=credit["no_cuotas"],
                fecha_inicio=credit["fecha_inicio"],
                socios_ids=credit["socios_ids"],
                cuotas_data=credit["cuotas"],
            )
            resultados.append(res)
        exitosos = len([l for l in resultados if l])
        print(f"\n✅ Proceso finalizado: {exitosos} créditos creados correctamente.")
        return resultados

    # --- Auxiliar (solo lectura para vistas) ---
    def get_auxiliary_operations(self, limit=10, offset=0, start_date=None, end_date=None, operation_type=None, socio_name=None, numero=None, letra_credito=None): return self._auxiliar.find_all(limit, offset, start_date, end_date, operation_type, socio_name, numero, letra_credito)
    def delete_auxiliary_operation(self, op_id): return self._auxiliar.delete(op_id)
