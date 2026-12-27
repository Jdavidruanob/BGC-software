"""Gráficas del tablero de datos, dibujadas con QPainter.

No se usa QtCharts ni ninguna librería externa: así el instalador no crece y
el aspecto sigue la paleta de la app (`docs/paleta-bgc.html`). Todas son de
solo lectura: reciben los datos ya calculados y solo los pintan.

Comportamiento común (`_ChartBase`):
  - Entran con una animación corta la primera vez que se muestran.
  - Al pasar el mouse resaltan el elemento y muestran el valor exacto.
"""

import math

from PySide6.QtCore import Qt, QRectF, QPointF, QVariantAnimation, QEasingCurve
from PySide6.QtGui import QPainter, QColor, QFont, QPainterPath, QPen, QLinearGradient, QBrush
from PySide6.QtWidgets import QWidget, QSizePolicy, QToolTip

from config import format_miles_colombian_int

# --- Paleta (tokens de docs/paleta-bgc.html) ---
AZUL_900 = "#12294a"
AZUL_800 = "#1a365d"
AZUL_700 = "#2a4a80"
AZUL_600 = "#2563eb"
AZUL_400 = "#60a5fa"
AZUL_200 = "#bfdbfe"
AZUL_100 = "#dbeafe"
AZUL_50 = "#eff6ff"
VERDE_700 = "#15803d"
VERDE_100 = "#dcfce7"
ROJO_700 = "#b91c1c"
ROJO_100 = "#fee2e2"
AMBAR_700 = "#b45309"
AMBAR_400 = "#f59e0b"
AMBAR_100 = "#fef3c7"
G100 = "#f3f4f6"
G200 = "#e5e7eb"
G300 = "#d1d5db"
G500 = "#6b7280"
G600 = "#4b5563"
G700 = "#374151"
NEGRO = "#111827"


def money(v):
    """'$1.234.567' (con signo menos si es negativo)."""
    v = int(v or 0)
    return f"-${format_miles_colombian_int(-v)}" if v < 0 else f"${format_miles_colombian_int(v)}"


def money_compact(v):
    """Monto corto para ejes y etiquetas: '$12,5 M', '$850 mil', '$900'."""
    v = int(v or 0)
    signo = "-" if v < 0 else ""
    a = abs(v)
    if a >= 1_000_000:
        txt = f"{a / 1_000_000:.1f}".replace(".", ",")
        if txt.endswith(",0"):
            txt = txt[:-2]
        txt += " M"
    elif a >= 1_000:
        txt = f"{round(a / 1_000)} mil"
    else:
        txt = str(a)
    return f"{signo}${txt}"


def _nice_scale(vmin, vmax, ticks=4):
    """Escala con pasos redondos (1, 2, 5 × 10^k): (mínimo, máximo, paso)."""
    vmin, vmax = min(vmin, 0), max(vmax, 0)
    bruto = (vmax - vmin) / ticks or 1
    exp = math.floor(math.log10(bruto))
    base = 10 ** exp
    paso = next(m * base for m in (1, 2, 2.5, 5, 10) if bruto <= m * base)
    lo = math.floor(vmin / paso) * paso
    hi = math.ceil(vmax / paso) * paso
    if hi == lo:
        hi = lo + paso
    return lo, hi, paso


def _font(pt, bold=False):
    f = QFont()
    f.setPointSizeF(pt)
    f.setBold(bold)
    return f


class _ChartBase(QWidget):
    """Animación de entrada + tooltip al pasar el mouse."""

    def __init__(self, height, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(height)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMouseTracking(True)
        self._t = 0.0           # progreso de la animación (0 → 1)
        self._hits = []         # [(QRectF | QPainterPath, clave, texto), ...]
        self._hover = None
        self._animada = False
        self._anim = QVariantAnimation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setDuration(750)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)

    def sizeHint(self):
        sh = super().sizeHint()
        sh.setHeight(self.minimumHeight())
        return sh

    def _on_anim(self, v):
        self._t = float(v)
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        if not self._animada:
            self._animada = True
            self._anim.start()

    def _hit_at(self, pos):
        for zona, clave, texto in self._hits:
            dentro = zona.contains(QPointF(pos)) if isinstance(zona, QPainterPath) else zona.contains(pos)
            if dentro:
                return clave, texto
        return None, None

    def mouseMoveEvent(self, event):
        pos = event.position()
        clave, texto = self._hit_at(pos)
        if clave != self._hover:
            self._hover = clave
            self.update()
        if texto:
            QToolTip.showText(event.globalPosition().toPoint(), texto, self)
        else:
            QToolTip.hideText()

    def leaveEvent(self, event):
        QToolTip.hideText()
        if self._hover is not None:
            self._hover = None
            self.update()
        super().leaveEvent(event)

    def _empty(self, p, texto="Sin datos aún"):
        p.setPen(QColor(G500))
        p.setFont(_font(10))
        p.drawText(self.rect(), Qt.AlignCenter, texto)

    def _grid_y(self, p, left, right, top, base_y, vmin, vmax, paso):
        """Líneas guía horizontales con su monto a la izquierda."""
        p.setFont(_font(8))
        span = (vmax - vmin) or 1
        n = int(round(span / paso))
        for i in range(n + 1):
            v = vmin + paso * i
            y = base_y - (base_y - top) * (v - vmin) / span
            p.setPen(QPen(QColor(G200), 1, Qt.SolidLine if v == 0 else Qt.DashLine))
            p.drawLine(QPointF(left, y), QPointF(right, y))
            p.setPen(QColor(G500))
            p.drawText(QRectF(0, y - 8, left - 8, 16), Qt.AlignRight | Qt.AlignVCenter,
                       money_compact(v))

    def _legend(self, p, items, x, y):
        """Leyenda horizontal: [(nombre, color), ...]."""
        p.setFont(_font(9))
        for nombre, color in items:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(color))
            p.drawRoundedRect(QRectF(x, y, 12, 12), 3, 3)
            p.setPen(QColor(G700))
            p.drawText(QPointF(x + 18, y + 11), nombre)
            x += 18 + p.fontMetrics().horizontalAdvance(nombre) + 22


def _rounded_top(rect, r):
    """Barra con las esquinas de arriba redondeadas (base recta)."""
    path = QPainterPath()
    r = min(r, rect.width() / 2, rect.height())
    if rect.height() <= 0:
        return path
    path.moveTo(rect.left(), rect.bottom())
    path.lineTo(rect.left(), rect.top() + r)
    path.quadTo(rect.left(), rect.top(), rect.left() + r, rect.top())
    path.lineTo(rect.right() - r, rect.top())
    path.quadTo(rect.right(), rect.top(), rect.right(), rect.top() + r)
    path.lineTo(rect.right(), rect.bottom())
    path.closeSubpath()
    return path


class BarChart(_ChartBase):
    """Barras verticales, una o varias series agrupadas por etiqueta.

    series: [{"name": str, "color": str, "values": [int, ...],
              "colors": [str, ...] (opcional, color por barra),
              "tips": [str, ...] (opcional, texto del tooltip por barra)}]
    """

    def __init__(self, labels, series, height=260, show_values=False,
                 legend=True, parent=None):
        super().__init__(height, parent)
        self._labels = list(labels)
        self._series = series
        self._show_values = show_values
        self._legend_on = legend and len(series) > 1

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self._hits = []
        if not self._labels or not any(v for s in self._series for v in s["values"]):
            self._empty(p)
            return

        w, h = self.width(), self.height()
        left, right = 64, w - 12
        top = 40 if self._legend_on else 22
        base_y = h - 30
        _, vmax, paso = _nice_scale(0, max(v for s in self._series for v in s["values"]))
        self._grid_y(p, left, right, top, base_y, 0, vmax, paso)
        if self._legend_on:
            self._legend(p, [(s["name"], s["color"]) for s in self._series], left, 8)

        n = len(self._labels)
        ns = max(len(self._series), 1)
        slot = (right - left) / n
        group_w = min(slot * 0.72, 34 * ns + 6 * (ns - 1))
        gap = 4 if ns > 1 else 0
        bar_w = (group_w - gap * (ns - 1)) / ns

        p.setFont(_font(8))
        for i, label in enumerate(self._labels):
            cx = left + i * slot + slot / 2
            hovered_group = self._hover is not None and self._hover[0] == i
            if hovered_group:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(AZUL_50))
                p.drawRoundedRect(QRectF(cx - slot / 2 + 2, top - 6, slot - 4, base_y - top + 6), 6, 6)
            for j, s in enumerate(self._series):
                val = s["values"][i]
                bh = (base_y - top) * (val / vmax) * self._t
                x = cx - group_w / 2 + j * (bar_w + gap)
                rect = QRectF(x, base_y - bh, bar_w, bh)
                color = QColor((s.get("colors") or [None] * n)[i] or s["color"])
                if self._hover == (i, j):
                    color = color.lighter(118)
                p.setPen(Qt.NoPen)
                p.setBrush(color)
                p.drawPath(_rounded_top(rect, 5))
                if self._show_values and val and self._t > 0.95:
                    p.setPen(QColor(G700))
                    p.drawText(QRectF(cx - slot / 2, base_y - bh - 18, slot, 16),
                               Qt.AlignCenter, money_compact(val))
                hit = QRectF(x, top, bar_w, base_y - top)
                if s.get("tips"):
                    texto = s["tips"][i]
                else:
                    nombre = f"{s['name']} · " if s["name"] else ""
                    texto = f"{nombre}{label}: {money(val)}"
                self._hits.append((hit, (i, j), texto))
            p.setPen(QColor(G700) if not hovered_group else QColor(AZUL_800))
            p.drawText(QRectF(cx - slot / 2, base_y + 6, slot, 18), Qt.AlignCenter, label)


class AreaChart(_ChartBase):
    """Línea con área degradada (ej. saldo de caja al cierre de cada mes)."""

    def __init__(self, labels, values, color=AZUL_800, height=260, parent=None):
        super().__init__(height, parent)
        self._labels = list(labels)
        self._values = [int(v or 0) for v in values]
        self._color = color

    def _hit_at(self, pos):
        if not self._values:
            return None, None
        w = self.width()
        left, right = 64, w - 30
        n = len(self._values)
        step = (right - left) / max(n - 1, 1)
        i = int(round((pos.x() - left) / step)) if n > 1 else 0
        if 0 <= i < n and left - step / 2 <= pos.x() <= right + step / 2:
            return i, f"{self._labels[i]}: {money(self._values[i])}"
        return None, None

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self._values:
            self._empty(p)
            return
        w, h = self.width(), self.height()
        left, right, top, base_y = 64, w - 30, 20, h - 30
        vmin, vmax, paso = _nice_scale(min(self._values), max(self._values))
        self._grid_y(p, left, right, top, base_y, vmin, vmax, paso)
        span = (vmax - vmin) or 1
        n = len(self._values)
        step = (right - left) / max(n - 1, 1)

        def y_of(v):
            return base_y - (base_y - top) * (v - vmin) / span

        y0 = y_of(0)
        pts = [QPointF(left + i * step if n > 1 else (left + right) / 2,
                       y0 + (y_of(v) - y0) * self._t) for i, v in enumerate(self._values)]

        # Curva suave (Catmull-Rom → Bézier) para que no se vea a escalones.
        line = QPainterPath(pts[0])
        for i in range(len(pts) - 1):
            p0 = pts[i - 1] if i > 0 else pts[i]
            p1, p2 = pts[i], pts[i + 1]
            p3 = pts[i + 2] if i + 2 < len(pts) else p2
            c1 = p1 + (p2 - p0) / 6
            c2 = p2 - (p3 - p1) / 6
            line.cubicTo(c1, c2, p2)

        area = QPainterPath(line)
        area.lineTo(pts[-1].x(), y0)
        area.lineTo(pts[0].x(), y0)
        area.closeSubpath()
        grad = QLinearGradient(0, top, 0, base_y)
        c_top = QColor(self._color)
        c_top.setAlpha(90)
        c_bot = QColor(self._color)
        c_bot.setAlpha(8)
        grad.setColorAt(0, c_top)
        grad.setColorAt(1, c_bot)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(grad))
        p.drawPath(area)

        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(self._color), 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(line)

        if vmin < 0:
            p.setPen(QPen(QColor(G500), 1))
            p.drawLine(QPointF(left, y0), QPointF(right, y0))

        if self._hover is not None:
            hx = pts[self._hover].x()
            p.setPen(QPen(QColor(G300), 1, Qt.DashLine))
            p.drawLine(QPointF(hx, top), QPointF(hx, base_y))

        p.setFont(_font(8))
        for i, pt in enumerate(pts):
            neg = self._values[i] < 0
            hov = i == self._hover
            r = 6 if hov else 4
            p.setPen(QPen(QColor(ROJO_700 if neg else self._color), 2))
            p.setBrush(QColor(ROJO_700 if neg else self._color) if hov else QColor("#ffffff"))
            p.drawEllipse(pt, r, r)
            p.setPen(QColor(AZUL_800) if hov else QColor(G700))
            p.drawText(QRectF(pt.x() - step / 2, base_y + 6, step, 18), Qt.AlignCenter,
                       self._labels[i])
        # Último valor destacado.
        if self._t > 0.95:
            last = pts[-1]
            p.setFont(_font(9, True))
            p.setPen(QColor(self._color))
            txt = money_compact(self._values[-1])
            tw = p.fontMetrics().horizontalAdvance(txt)
            p.drawText(QPointF(min(last.x() - tw / 2, right - tw), last.y() - 12), txt)


class DonutChart(_ChartBase):
    """Dona con leyenda a la derecha: [(nombre, valor, color), ...]."""

    def __init__(self, items, centro_titulo="Total", height=230, parent=None):
        super().__init__(height, parent)
        self._items = [(n, int(v or 0), c) for n, v, c in items if int(v or 0) > 0]
        self._centro = centro_titulo

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self._hits = []
        total = sum(v for _, v, _ in self._items)
        if not total:
            self._empty(p)
            return
        w, h = self.width(), self.height()
        d = min(h - 20, w * 0.42)
        cx, cy = 12 + d / 2, h / 2
        grosor = d * 0.2

        barrido_total = 360.0 * self._t
        for i, (nombre, v, color) in enumerate(self._items):
            span = 360.0 * v / total
            # El barrido animado avanza en sentido horario desde las 12.
            consumido = sum(360.0 * vv / total for _, vv, _ in self._items[:i])
            visible = max(0.0, min(span, barrido_total - consumido))
            if visible <= 0:
                break
            extra = 5 if self._hover == i else 0
            r_out = d / 2 + extra
            r_in = d / 2 - grosor
            rect_o = QRectF(cx - r_out, cy - r_out, 2 * r_out, 2 * r_out)
            rect_i = QRectF(cx - r_in, cy - r_in, 2 * r_in, 2 * r_in)
            start = 90.0 - consumido
            path = QPainterPath()
            path.arcMoveTo(rect_o, start)
            path.arcTo(rect_o, start, -visible)
            path.arcTo(rect_i, start - visible, visible)
            path.closeSubpath()
            p.setPen(QPen(QColor("#ffffff"), 2))
            p.setBrush(QColor(color))
            p.drawPath(path)
            pct = 100.0 * v / total
            self._hits.append((path, i, f"{nombre}: {money(v)} ({pct:.1f}%)".replace(".", ",")))

        # Centro: total, o el segmento resaltado.
        if self._hover is not None:
            nombre, v, color = self._items[self._hover]
            titulo, valor = nombre, money_compact(v)
            sub = f"{100.0 * v / total:.1f}%".replace(".", ",")
        else:
            titulo, valor, sub = self._centro, money_compact(total), None
        inner = d - 2 * grosor
        p.setPen(QColor(G600))
        p.setFont(_font(8))
        fm = p.fontMetrics()
        titulo = fm.elidedText(titulo, Qt.ElideRight, int(inner - 10))
        p.drawText(QRectF(cx - inner / 2, cy - 26, inner, 16), Qt.AlignCenter, titulo)
        p.setPen(QColor(NEGRO))
        p.setFont(_font(11.5, True))
        p.drawText(QRectF(cx - inner / 2, cy - 10, inner, 22), Qt.AlignCenter, valor)
        if sub:
            p.setPen(QColor(G600))
            p.setFont(_font(8.5))
            p.drawText(QRectF(cx - inner / 2, cy + 12, inner, 16), Qt.AlignCenter, sub)

        # Leyenda.
        lx = cx + d / 2 + 24
        lw = w - lx - 4
        fila = 34
        ly = cy - fila * len(self._items) / 2
        for i, (nombre, v, color) in enumerate(self._items):
            y = ly + i * fila
            zona = QRectF(lx - 6, y - 2, lw + 6, fila - 2)
            if self._hover == i:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(G100))
                p.drawRoundedRect(zona, 6, 6)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(color))
            p.drawRoundedRect(QRectF(lx, y + 4, 10, 10), 3, 3)
            p.setFont(_font(9, True))
            p.setPen(QColor(NEGRO))
            pct = 100.0 * v / total
            pct = "<1%" if pct < 1 else f"{pct:.0f}%"
            fm = p.fontMetrics()
            pw = fm.horizontalAdvance(pct)
            p.drawText(QRectF(lx + lw - pw - 6, y, pw + 4, 16), Qt.AlignRight | Qt.AlignVCenter, pct)
            p.setFont(_font(9))
            p.setPen(QColor(G700))
            p.drawText(QRectF(lx + 16, y, lw - pw - 30, 16), Qt.AlignLeft | Qt.AlignVCenter,
                       fm.elidedText(nombre, Qt.ElideRight, int(lw - pw - 30)))
            p.setFont(_font(8))
            p.setPen(QColor(G500))
            p.drawText(QRectF(lx + 16, y + 15, lw - 20, 14), Qt.AlignLeft | Qt.AlignVCenter, money(v))
            self._hits.append((zona, i, f"{nombre}: {money(v)}"))


class HBarList(_ChartBase):
    """Ranking con barras horizontales: [(nombre, valor, color, detalle), ...]."""

    FILA = 44

    def __init__(self, items, vacio="Sin datos", parent=None):
        super().__init__(max(len(items), 1) * self.FILA + 8, parent)
        self._items = items
        self._vacio = vacio

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self._hits = []
        if not self._items:
            self._empty(p, self._vacio)
            return
        w = self.width()
        vmax = max(v for _, v, _, _ in self._items) or 1
        rank_w = 26
        for i, (nombre, v, color, detalle) in enumerate(self._items):
            y = 4 + i * self.FILA
            zona = QRectF(0, y, w, self.FILA - 4)
            if self._hover == i:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(G100))
                p.drawRoundedRect(zona, 8, 8)
            # Puesto.
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(AZUL_100 if i else AZUL_800))
            p.drawEllipse(QRectF(4, y + 8, 22, 22))
            p.setPen(QColor(AZUL_800 if i else "#ffffff"))
            p.setFont(_font(8.5, True))
            p.drawText(QRectF(4, y + 8, 22, 22), Qt.AlignCenter, str(i + 1))

            x0 = rank_w + 12
            monto = money(v)
            p.setFont(_font(9.5, True))
            mw = p.fontMetrics().horizontalAdvance(monto)
            p.setPen(QColor(NEGRO))
            p.drawText(QRectF(w - mw - 8, y + 2, mw + 4, 18), Qt.AlignRight | Qt.AlignVCenter, monto)
            p.setFont(_font(9.5))
            p.setPen(QColor(G700))
            fm = p.fontMetrics()
            p.drawText(QRectF(x0, y + 2, w - x0 - mw - 20, 18), Qt.AlignLeft | Qt.AlignVCenter,
                       fm.elidedText(nombre, Qt.ElideRight, int(w - x0 - mw - 20)))
            # Barra.
            track = QRectF(x0, y + 24, w - x0 - 8, 8)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(G100 if self._hover != i else G200))
            p.drawRoundedRect(track, 4, 4)
            bar = QRectF(track.x(), track.y(), max(track.width() * v / vmax * self._t, 8), 8)
            p.setBrush(QColor(color))
            p.drawRoundedRect(bar, 4, 4)
            self._hits.append((zona, i, f"{nombre}: {monto}" + (f"\n{detalle}" if detalle else "")))


class GaugeRing(_ChartBase):
    """Anillo de progreso con el porcentaje en el centro."""

    def __init__(self, pct, color=AZUL_800, etiqueta="", height=150, parent=None):
        super().__init__(height, parent)
        self._pct = max(0.0, min(float(pct or 0), 100.0))
        self._color = color
        self._etiqueta = etiqueta
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.setFixedSize(height, height)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s = min(self.width(), self.height())
        g = s * 0.11
        rect = QRectF(g / 2 + 2, g / 2 + 2, s - g - 4, s - g - 4)
        p.setPen(QPen(QColor(G200), g, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(rect, 0, 360 * 16)
        span = -int(360 * 16 * self._pct / 100 * self._t)
        p.setPen(QPen(QColor(self._color), g, Qt.SolidLine, Qt.RoundCap))
        if span:
            p.drawArc(rect, 90 * 16, span)
        p.setPen(QColor(NEGRO))
        p.setFont(_font(s / 8.5, True))
        p.drawText(QRectF(0, s / 2 - s * 0.16, s, s * 0.24), Qt.AlignCenter,
                   f"{self._pct * self._t:.0f}%")
        if self._etiqueta:
            p.setPen(QColor(G600))
            p.setFont(_font(8))
            p.drawText(QRectF(0, s / 2 + s * 0.08, s, 16), Qt.AlignCenter, self._etiqueta)


class Sparkline(QWidget):
    """Mini línea de tendencia para las tarjetas de indicadores."""

    def __init__(self, values, color=AZUL_800, parent=None):
        super().__init__(parent)
        self._values = [int(v or 0) for v in values]
        self._color = color
        self.setFixedHeight(34)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def paintEvent(self, event):
        if len(self._values) < 2:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        vmin, vmax = min(self._values), max(self._values)
        span = (vmax - vmin) or 1
        n = len(self._values)
        pts = [QPointF(2 + (w - 4) * i / (n - 1), h - 3 - (h - 6) * (v - vmin) / span)
               for i, v in enumerate(self._values)]
        line = QPainterPath(pts[0])
        for pt in pts[1:]:
            line.lineTo(pt)
        area = QPainterPath(line)
        area.lineTo(pts[-1].x(), h)
        area.lineTo(pts[0].x(), h)
        area.closeSubpath()
        grad = QLinearGradient(0, 0, 0, h)
        c1 = QColor(self._color)
        c1.setAlpha(70)
        c2 = QColor(self._color)
        c2.setAlpha(0)
        grad.setColorAt(0, c1)
        grad.setColorAt(1, c2)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(grad))
        p.drawPath(area)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(self._color), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(line)
        p.setBrush(QColor(self._color))
        p.drawEllipse(pts[-1], 3, 3)
