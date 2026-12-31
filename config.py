from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLineEdit, QPushButton, QLabel, QScrollArea
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor
from PySide6.QtSvg import QSvgRenderer
import os
import sys # <-- Importa sys
from datetime import date, datetime, timedelta


# --- Definición de BASE_APP_DIR para desarrollo y ejecutable ---

# ==========================================
# 🕒 SISTEMA DE GESTIÓN DE TIEMPO DINÁMICO
# ==========================================

# Variable interna (Privada) para almacenar la fecha simulada
_FECHA_SIMULADA = None 

# Fecha tope: mientras el cierre de un año contable está pendiente, el sistema
# queda "congelado" en el 30 de noviembre de ese año (ver DBManager.cierre_pendiente).
_FECHA_TOPE = None


def set_fecha_tope(fecha):
    """Congela el sistema en `fecha` (date) hasta que se aplique el cierre; None lo libera."""
    global _FECHA_TOPE
    _FECHA_TOPE = fecha


def get_fecha_tope():
    return _FECHA_TOPE


def hoy_efectivo():
    """Hoy según el reloj, sin pasar de la fecha tope del cierre (ignora la simulación)."""
    hoy = date.today()
    return min(hoy, _FECHA_TOPE) if _FECHA_TOPE else hoy


def get_hoy():
    """
    Retorna la fecha actual del sistema O la fecha simulada si se configuró.
    Usa esta función en lugar de date.today() en toda la app.
    Con un cierre de año pendiente nunca pasa de la fecha tope (30 de nov).
    """
    base = _FECHA_SIMULADA or date.today()
    return min(base, _FECHA_TOPE) if _FECHA_TOPE else base

def get_hoy_str():
    """Retorna la fecha actual en formato string 'YYYY-MM-DD'."""
    return get_hoy().strftime("%Y-%m-%d")

def set_fecha_simulada(nueva_fecha):
    """Establece una fecha fija para simulación."""
    global _FECHA_SIMULADA
    _FECHA_SIMULADA = nueva_fecha
    print(f"🕒 MODO VIAJE EN EL TIEMPO ACTIVO: {_FECHA_SIMULADA}")

def reset_fecha_normal():
    """Vuelve al modo normal (fecha real)."""
    global _FECHA_SIMULADA
    _FECHA_SIMULADA = None
    print(f"🕒 MODO NORMAL ACTIVO: {date.today()}")


def parse_db_date(value):
    """Convierte un valor de fecha de la BD a un date de Python.

    Tolerante a los tipos que devuelven SQLite (texto 'YYYY-MM-DD[...]') y
    PostgreSQL (objetos date/datetime). Retorna None si el valor es nulo.
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()


def db_date_str(value):
    """Como parse_db_date pero retorna 'YYYY-MM-DD' (o '' si el valor es nulo)."""
    d = parse_db_date(value)
    return d.strftime("%Y-%m-%d") if d else ""


def paso_su_fecha(fecha_vencimiento, hoy=None) -> bool:
    """True si la cuota ya está vencida para quien la mira: desde el día
    siguiente a SU PROPIA fecha de vencimiento. Es la regla de todo lo que se
    muestra (liquidación, «En mora» de Inicio, tablero de Datos). La mora se
    cobra aparte, con su propio plazo (`DIAS_GRACIA_MORA`)."""
    f_venc = parse_db_date(fecha_vencimiento)
    return f_venc is not None and (hoy or get_hoy()) > f_venc


# SOLO PARA EL ABONO A CAPITAL: qué cuotas hay que cobrar antes de abonar. No
# usar para mostrar una cuota como vencida (ver `paso_su_fecha`): aquí el plazo
# se cuenta desde el vencimiento de la cuota ANTERIOR (o la fecha de inicio del
# crédito si es la cuota #1), así que incluye la del mes en curso aunque no haya
# llegado su fecha: si la anterior vencía el 25 de junio, la siguiente se cobra
# en un abono desde el 5 de julio, aunque venza el 25 de julio.
DIAS_GRACIA_VENCIDA = 10


def esta_vencida(fecha_referencia, hoy=None) -> bool:
    """True si un abono a capital debe cobrar antes una cuota cuya cuota ANTERIOR (o el inicio del
    crédito, si es la #1) vence en `fecha_referencia`, dando
    DIAS_GRACIA_VENCIDA días de plazo desde esa fecha."""
    f_ref = parse_db_date(fecha_referencia)
    if f_ref is None:
        return False
    if hoy is None:
        hoy = get_hoy()
    return hoy >= f_ref + timedelta(days=DIAS_GRACIA_VENCIDA)


def fecha_limite_vencida(hoy=None) -> str:
    """Fecha 'YYYY-MM-DD' tal que una cuota cuya fecha de referencia (ver
    `esta_vencida`) sea <= este valor ya está vencida. Pensada para usar
    directo en consultas SQL."""
    if hoy is None:
        hoy = get_hoy()
    return (hoy - timedelta(days=DIAS_GRACIA_VENCIDA)).strftime("%Y-%m-%d")

# Mantenemos estas constantes por compatibilidad, pero 
# RECOMENDACIÓN: Usar get_hoy() dentro de las funciones.
HOY = get_hoy() 
HOY_STR = get_hoy_str()


# 1. Base para archivos empaquetados (Assets, Styles)
if getattr(sys, 'frozen', False):
    STATIC_BASE_DIR = sys._MEIPASS
else:
    STATIC_BASE_DIR = os.path.abspath(os.path.dirname(__file__))

# 2. Base para archivos de usuario (DB, Recibos, Liquidaciones)
if getattr(sys, 'frozen', False):
    DYNAMIC_DATA_BASE_DIR = os.path.dirname(sys.executable)
else:
    DYNAMIC_DATA_BASE_DIR = os.path.abspath(os.path.dirname(__file__))

# --- Definir el Año Fiscal ---
from datetime import date
today = date.today()
if today.month == 12:
    # Si estamos en Diciembre, el año fiscal es el siguiente año calendario.
    FISCAL_YEAR = str(today.year + 1)
else:
    # Si estamos de Enero a Noviembre, es el año calendario actual.
    FISCAL_YEAR = str(today.year)


def fiscal_year_actual(hoy=None):
    """Año fiscal (str) de `hoy`, calculado en el momento de la llamada.

    `FISCAL_YEAR` se fija una sola vez al abrir la app; si queda abierta de un
    30 de noviembre al 1 de diciembre no cambia. Esta función sí.
    """
    hoy = hoy or hoy_efectivo()
    return str(hoy.year + 1) if hoy.month == 12 else str(hoy.year)


# Año contable que se está CONSULTANDO en pantalla (selector de la barra
# superior). Es solo para ver: no cambia la fecha con la que se registra nada
# (eso sigue siendo get_hoy()). None = el año fiscal en curso.
_ANIO_VISTA = None


def get_anio_vista():
    """Año contable (str) que las pantallas de consulta deben mostrar."""
    return _ANIO_VISTA or fiscal_year_actual()


def set_anio_vista(anio):
    """Elige el año contable a consultar; el año en curso vuelve al modo normal."""
    global _ANIO_VISTA
    anio = str(anio)
    _ANIO_VISTA = None if anio == fiscal_year_actual() else anio


def viendo_anio_pasado():
    return get_anio_vista() != fiscal_year_actual()


def anios_contables(cantidad=3):
    """Años que se ofrecen en el selector: el en curso y los anteriores."""
    actual = int(fiscal_year_actual())
    return [actual - i for i in range(cantidad)]


# --- Numeración de recibos por año ---------------------------------------
# En la base cada recibo tiene un id único para siempre (no se puede reiniciar).
# Lo que ve el operador —el número en el Excel, en el nombre del archivo, en los
# mensajes y en el Libro Auxiliar— arranca en 1 cada año fiscal desde 2027:
# número = id − (id del último recibo del año anterior). Hasta 2026 el número
# es el id, como siempre.
PRIMER_ANIO_NUMERACION = 2027
_BASE_RECIBOS = 0


def set_base_recibos(base):
    """Id del último recibo de los años anteriores (0 si todavía no aplica)."""
    global _BASE_RECIBOS
    _BASE_RECIBOS = int(base or 0)


def get_base_recibos():
    return _BASE_RECIBOS


def numero_de_recibo(recibo_id):
    """Número que se muestra de un recibo del año en curso (los viejos conservan su id)."""
    if recibo_id is None:
        return None
    recibo_id = int(recibo_id)
    return recibo_id - _BASE_RECIBOS if recibo_id > _BASE_RECIBOS else recibo_id


def id_de_numero(numero):
    """Inverso de `numero_de_recibo` para el año en curso."""
    return int(numero) + _BASE_RECIBOS


def fiscal_year_bounds(anio=None):
    """Rango (inicio, fin) de un año fiscal, como 'YYYY-MM-DD'.

    El año fiscal `anio` va del 1 de diciembre del año calendario anterior al
    30 de noviembre de `anio`. Sin `anio` se usa el año que se está consultando
    (`get_anio_vista`), que normalmente es el año fiscal en curso. Se usa para
    limitar los reportes (aportes, intereses, utilidades) a ese año fiscal, sin
    arrastrar historial de otros años.
    """
    anio = int(anio or get_anio_vista())
    inicio = date(anio - 1, 12, 1)
    fin = date(anio, 11, 30)
    return inicio.strftime("%Y-%m-%d"), fin.strftime("%Y-%m-%d")


# Rutas que necesitan sys._MEIPASS para funcionar
ASSETS_DIR = os.path.join(STATIC_BASE_DIR, "assets")
STYLES_DIR = os.path.join(STATIC_BASE_DIR, "styles")
#  C:\App\Archivos_BGC\
DATA_ROOT_FOLDER = os.path.join(DYNAMIC_DATA_BASE_DIR, "Archivos_BGC")
#  C:\App\Archivos_BGC\2026\
YEAR_DATA_DIR = os.path.join(DATA_ROOT_FOLDER, FISCAL_YEAR)

# DB y Archivos de salida deben usar la carpeta del año fiscal
DB_PATH = os.path.join(YEAR_DATA_DIR, "BGC-software.db")
RECIBOS_OUTPUT_DIR = os.path.join(YEAR_DATA_DIR, "Recibos")
LIQUIDACIONES_OUTPUT_DIR = os.path.join(YEAR_DATA_DIR, "Liquidaciones")

# Asegura que la carpeta del año fiscal exista (la primera vez que se ejecuta)
if not os.path.exists(YEAR_DATA_DIR):
    os.makedirs(YEAR_DATA_DIR)

DB_FILE_NAME = "BGC-software.db"

DB_PATH_FINAL = os.path.join(YEAR_DATA_DIR, DB_FILE_NAME)  # RUTA FINAL: Apunta a la carpeta del año fiscal


# --- Colores globales ---

PRIMARY_COLOR = "#1a365d"        # Azul oscuro (fondo navbar)
PRIMARY_HOVER_COLOR = "#2a4a80"  # Azul hover (botones primarios)
SECONDARY_COLOR = "#8C5B2F"      # Marrón (hover y botón activo)
TEXT_COLOR = "#FFFFFF"           # Texto blanco

# Tamaño de fuente base de la app (pensado para adulto mayor: letra grande).
# Afecta tablas, listas y etiquetas sin tamaño explícito en el QSS.
BASE_FONT_PT = 11


# --- Metodos Globales ---

def load_styles(widget, qss_path):
    """Carga shared.qss + el QSS del componente y aplica los colores y rutas globales."""
    substitutions = {
        "PRIMARY_COLOR": PRIMARY_COLOR,
        "PRIMARY_HOVER_COLOR": PRIMARY_HOVER_COLOR,
        "SECONDARY_COLOR": SECONDARY_COLOR,
        "TEXT_COLOR": TEXT_COLOR,
        "ASSETS_DIR": ASSETS_DIR.replace("\\", "/")
    }
    try:
        combined = ""
        shared_path = os.path.join(STYLES_DIR, "shared.qss")
        # encoding="utf-8" explícito: sin esto, en Windows open() usa cp1252 y
        # los .qss con tildes/ñ/emojis lanzan UnicodeDecodeError, dejando la
        # vista sin estilos (fallaba sobre todo en auxiliar).
        if os.path.exists(shared_path):
            with open(shared_path, "r", encoding="utf-8") as f:
                combined = f.read() % substitutions
        with open(qss_path, "r", encoding="utf-8") as f:
            combined += "\n" + f.read() % substitutions
        widget.setStyleSheet(combined)
    except Exception as e:
        print(f"❌ Error cargando estilos de {qss_path}: {e}")

def load_svg_icon(relative_path: str, size: QSize = QSize(24, 24)) -> QIcon:
    """
    Carga un archivo SVG combinando la ruta base de assets con la ruta relativa.
    
    :param relative_path: La ruta del ícono *dentro* de la carpeta 'assets'. 
                          Ej: "icons/pig-money.svg"
    """
    # Combina la ruta absoluta donde PyInstaller colocó 'assets' con la ruta del ícono.
    absolute_path = os.path.join(ASSETS_DIR, relative_path)
    
    # Carga y Renderizado
    renderer = QSvgRenderer(absolute_path)
    if not renderer.isValid():
        # Manejo de error si el ícono no se encuentra
        print(f"Error: No se pudo cargar el ícono SVG en la ruta: {absolute_path}")
        return QIcon() # Retorna un ícono vacío para evitar fallos
        
    pixmap = QPixmap(size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter)
    painter.end()

    return QIcon(pixmap)

def load_svg_icon_tinted(relative_path: str, color: str, size: QSize = QSize(24, 24)) -> QIcon:
    """Como load_svg_icon, pero tiñe el ícono al color dado (efecto 'currentColor').

    Renderiza el SVG y luego reemplaza su color por `color`, respetando la forma
    (alfa). Sirve para que los íconos del navbar hereden el color del texto.
    """
    absolute_path = os.path.join(ASSETS_DIR, relative_path)
    renderer = QSvgRenderer(absolute_path)
    if not renderer.isValid():
        return QIcon()

    base = QPixmap(size)
    base.fill(Qt.transparent)
    p = QPainter(base)
    renderer.render(p)
    p.end()

    tinted = QPixmap(size)
    tinted.fill(Qt.transparent)
    p2 = QPainter(tinted)
    p2.drawPixmap(0, 0, base)
    p2.setCompositionMode(QPainter.CompositionMode_SourceIn)
    p2.fillRect(tinted.rect(), QColor(color))
    p2.end()
    return QIcon(tinted)

def format_miles_colombian_int(value: int) -> str:
    """
    Recibe un entero (100000) y devuelve '100.000'.
    """
    return f"{value:,}".replace(",", ".")

def parse_miles_colombian(text: str) -> int:
    """
    Recibe un texto con puntos (p.ej. '123.456') 
    y devuelve el entero 123456.
    Cualquier caracter no dígito se elimina.
    """
    clean = "".join(ch for ch in text if ch.isdigit())
    return int(clean) if clean else 0

def format_full_name_for_excel(nombres, apellidos, max_length=24):
    """
    Formatea un nombre completo (nombres + apellidos) para que se ajuste a una longitud máxima,
    reduciendo el segundo apellido o segundo nombre a una inicial si es necesario.
    """
    original_full_name = f"{nombres} {apellidos}"
    
    if len(original_full_name) <= max_length:
        return original_full_name

    parts_nombres = nombres.split()
    parts_apellidos = apellidos.split()

    # Intentar reducir solo el segundo apellido (si existe)
    if len(parts_apellidos) > 1:
        temp_apellidos = f"{parts_apellidos[0]} {parts_apellidos[1][0]}."
        temp_full_name = f"{nombres} {temp_apellidos}"
        if len(temp_full_name) <= max_length:
            return temp_full_name
    
    # Intentar reducir solo el segundo nombre (si existe)
    if len(parts_nombres) > 1:
        temp_nombres = f"{parts_nombres[0]} {parts_nombres[1][0]}."
        temp_full_name = f"{temp_nombres} {apellidos}"
        if len(temp_full_name) <= max_length:
            return temp_full_name

    # Intentar reducir segundo nombre Y segundo apellido (si ambos existen)
    if len(parts_nombres) > 1 and len(parts_apellidos) > 1:
        reduced_nombres = f"{parts_nombres[0]} {parts_nombres[1][0]}."
        reduced_apellidos = f"{parts_apellidos[0]} {parts_apellidos[1][0]}."
        final_name = f"{reduced_nombres} {reduced_apellidos}"
        if len(final_name) <= max_length:
            return final_name
            
    # Último recurso: si nada funcionó, truncar de la manera más sensata
    # Mantener primer nombre y primer apellido. Si hay espacio, agregar iniciales.
    final_parts = [parts_nombres[0]] if parts_nombres else []
    
    if len(parts_nombres) > 1:
        initial = f"{parts_nombres[1][0]}."
        if len(" ".join(final_parts + [initial, parts_apellidos[0] if parts_apellidos else ""])) <= max_length:
            final_parts.append(initial)

    if parts_apellidos:
        final_parts.append(parts_apellidos[0])

    if len(parts_apellidos) > 1:
        initial = f"{parts_apellidos[1][0]}."
        if len(" ".join(final_parts + [initial])) <= max_length:
            final_parts.append(initial)
            
    return " ".join(final_parts) # Podría ser un poco más sofisticado, pero esto ya cubre la mayoría de los casos.

