# Diagnóstico UI/UX — BGC-software

Rama: `feat/mejora-ui-ux` · Fecha: 2026-12-12 · Versión revisada: 1.4.1

**Cómo se hizo la revisión.** Se abrió la app real (PySide6) contra la base de **pruebas**, se capturó cada pantalla (`docs/ui-diagnostico/*.png`) y se leyeron los 17 archivos `.qss` y los 84 `setStyleSheet(...)` dispersos por las vistas. Los contrastes están medidos con la fórmula WCAG 2.1 (mínimo 4.5:1 para texto normal, 3:1 para texto grande y bordes de controles).

> Nota: las capturas salen de un render sin pantalla (Linux). Algunos detalles (grosor de scrollbars, algún ícono que no aparece) pueden verse distinto en Windows; los hallazgos de abajo se marcaron solo cuando también se confirman en el código.

---

## 1. Resumen ejecutivo

La app tiene una **base buena**: tipografía Inter, barra superior azul con píldora activa, tarjetas con esquinas redondeadas, iconos coherentes. El problema no es el concepto, es la **falta de un sistema**:

| Hallazgo | Evidencia |
|---|---|
| No hay paleta definida | **123 colores hex distintos** en estilos y vistas; 4 verdes, 6 naranjas/ámbar, 4 rojos, ≥8 azules/azul‑grises |
| El "azul de marca" se usa en 8+ tonos | `#1a365d`, `#153a66`, `#12294a`, `#2a4a80`, `#2a4a7d`, `#2563eb`, `#3b82f6`, `#1e293b`, `#334155` |
| Mucho texto auxiliar con contraste insuficiente | placeholders y textos auxiliares 2.5:1, botón ámbar con texto blanco 2.0:1 |
| Poca jerarquía: "todo blanco" | Lienzo `#ffffff` global (`main.qss`), tarjetas blancas sobre blanco, solo un borde gris muy claro las separa |
| Espacio mal repartido | ~100 px de vacío bajo la barra superior; formularios de operación metidos en un recuadro con scroll interno mientras la pantalla queda vacía abajo |
| Estilos duplicados | 84 `setStyleSheet` en código + 17 `.qss` → cambiar un color implica tocar decenas de sitios |

**Prioridad:** (1) definir tokens de color y centralizarlos, (2) subir el contraste del texto secundario y de los controles, (3) dar fondo de página gris suave para que las tarjetas blancas "floten", (4) reordenar Inicio y Cierre. Con esto solo ya se ve un cambio grande.

---

## 2. Paleta propuesta

Se mantiene el azul actual (`#1a365d`) como color de marca, se añade un **verde** como color de acción positiva/éxito y se ordenan los neutros. Cada color tiene un nombre y un único valor.

### 2.1 Marca

| Token | Hex | Uso | Contraste |
|---|---|---|---|
| `azul-900` | `#12294a` | Borde inferior de la barra, texto sobre fondos claros de máximo énfasis | 14.6:1 sobre blanco |
| `azul-800` **(marca)** | `#1a365d` | Barra superior, encabezados de tabla, botón primario | 12.1:1 |
| `azul-700` | `#2a4a80` | Hover del primario, píldoras activas secundarias | 8.8:1 con blanco |
| `azul-600` | `#2563eb` | Enlaces, foco de inputs, botones secundarios (outline) | 5.2:1 |
| `azul-100` | `#dbeafe` | Fondo de selección/fila activa | texto `azul-800` 9.9:1 |
| `azul-50`  | `#eff6ff` | Fondo de resalte suave | — |

> Eliminar `#3b82f6` (3.7:1, no pasa en texto) y los dos "casi iguales" `#2a4a7d`/`#153a66`.

### 2.2 Verde (nuevo)

| Token | Hex | Uso | Contraste |
|---|---|---|---|
| `verde-700` | `#15803d` | Botón de confirmar/registrar, importes positivos, "Cuadra" | 5.0:1 con blanco |
| `verde-800` | `#166534` | Texto sobre fondo verde claro | 7.1:1 |
| `verde-100` | `#dcfce7` | Fondo de aviso/estado correcto | texto `verde-800` 6.5:1 |

Reemplaza `#2e7d32`, `#28a745`, `#16a34a` y `#15803d` (hoy mezclados).

### 2.3 Estado

| Token | Hex | Uso | Contraste |
|---|---|---|---|
| `rojo-700` | `#b91c1c` | Eliminar, errores, mora | 6.5:1 |
| `rojo-100` | `#fee2e2` | Fondo de error | texto `#991b1b` 6.8:1 |
| `ambar-700` | `#b45309` | Advertencia, "Pendiente" | 5.0:1 con blanco |
| `ambar-100` | `#fef3c7` | Fondo de advertencia | texto `#78350f` 8.2:1 |

Reemplaza los 6 naranjas/ámbar (`#f59e0b`, `#d97706`, `#c77c02`, `#fd7e14`, `#ffca1a`, `#f9a825`).

### 2.4 Neutros

| Token | Hex | Uso |
|---|---|---|
| `negro` | `#111827` | Texto principal (17.7:1) |
| `gris-700` | `#374151` | Texto de cuerpo secundario (10.3:1) |
| `gris-600` | `#4b5563` | Etiquetas, subtítulos (7.6:1) |
| `gris-500` | `#6b7280` | **Mínimo** para texto auxiliar y placeholders (4.8:1 sobre blanco; 4.4 sobre gris‑100, úsese solo en texto grande allí) |
| `gris-300` | `#d1d5db` | Bordes de controles |
| `gris-200` | `#e5e7eb` | Divisores y bordes de tarjetas |
| `gris-100` | `#f3f4f6` | **Fondo de página** |
| `blanco` | `#ffffff` | Tarjetas, inputs, tablas |

**Regla de oro:** el fondo de la página es `gris-100`, las tarjetas son `blanco` con borde `gris-200`. Hoy todo es `#ffffff` y por eso "se ve todo blanco".

---

## 3. Problemas de contraste (medidos)

| # | Dónde | Hoy | Contraste | Debe ser |
|---|---|---|---|---|
| C1 | Placeholders de buscadores y campos (`Escribe para buscar un socio…`, `Buscar socio…`) | `#9ca3af` | **2.5:1** | `gris-500` ≥ 4.5:1 |
| C2 | Textos auxiliares de las tarjetas de Datos ("Suma de los recibos del año", "Sale de la caja"), `data_page.py:192`, 11 px | `#9CA3AF` | **2.5:1** (y a 11 px) | `gris-600`, mínimo 12 px |
| C3 | Botón "Calcular Utilidades" (`data_page.py:16`, texto blanco sobre ámbar `#F9A825`) | blanco / `#F9A825` | **2.0:1** | fondo `ambar-700` o `azul-800`; texto blanco |
| C4 | Botones outline "Ajuste Caja" / "Editar Admin" | `#3b82f6` sobre blanco | **3.7:1** | `azul-600` (5.2:1) |
| C5 | Pestañas de operación inactivas (Pago Crédito, Retiro, etc.) | gris‑azulado `#64748b` sobre `#f1f5f9` | **4.3:1** y borde casi invisible | texto `gris-700`, borde `gris-300` |
| C6 | Botones de la barra de navegación inactivos | `#94a3b8` sobre azul | 4.7:1 (justo) | `#cbd5e1` (8.2:1) |
| C7 | Íconos de "Acciones" en Socios (copiar/editar/eliminar) | ícono gris claro con fondo gris claro | bajo | íconos `gris-600`; eliminar `rojo-700` |
| C8 | Mensajes "—" y `#888` en gráfico de Datos | `#888` | 3.5:1 | `gris-600` |
| C9 | Verde mezclado en importes de Datos (`#2e7d32`) | 5.1:1 pero distinto verde del resto | — | `verde-700` unificado |

---

## 4. Consistencia: el azul "que no cuadra"

El usuario lo percibió bien: en la barra superior el azul es `#1a365d`, en el panel de filtros del Auxiliar los inputs son `#2a4a80` y su borde blanco, en los botones de operación activos `#1a365d`, en "Aporte"/"Pago" seleccionados `#153a66`, en la tabla de Socios el encabezado es casi blanco y en Auxiliar es azul oscuro.

**Inconsistencias concretas**

1. **Dos estilos de tabla**: Auxiliar con encabezado azul oscuro y texto blanco; Socios con encabezado claro y texto gris. Deben ser uno solo (recomendado: encabezado `gris-100` con texto `gris-700` en negrita y borde inferior `azul-800`, más legible y menos pesado).
2. **Tres estilos de botón secundario**: outline azul (Ajuste Caja), borde gris (Abrir Carpeta, Crédito manual) y "pill" blanca (Aplicar Filtros dentro del panel azul).
3. **Dos "cabeceras de tarjeta"**: azul oscuro grande (Operaciones) y gris claro pequeña (Resumen de Caja, Al día de hoy).
4. **Barras laterales de color** en las tarjetas de Datos: azul, verde y rojo sin una regla clara (rojo = salida de dinero, pero verde = "aportes registrados" y azul = "intereses"; no queda claro qué significa cada color).
5. **Radios de borde**: 12 valores distintos (4, 5, 6, 7, 8, 10, 12, 14 px). Unificar en 3: `6` (controles), `10` (tarjetas), `999` (píldoras).
6. **Tamaños de letra**: 15, 16, 14, 13, 18, 22, 32… sin escala. Proponer escala: 13 (auxiliar), 15 (cuerpo), 17 (subtítulo), 22 (título de página), 28 (cifras clave).

---

## 5. Diagnóstico por pantalla

### 5.1 Barra superior (todas las páginas)
Fortalezas: marca clara, píldora blanca para la página activa, buen contraste del activo.
Problemas:
- El **selector "Año contable"** es lo más llamativo de la barra (caja blanca con borde azul claro), pero es una función secundaria; compite con la navegación. → moverlo a la derecha de la barra y hacerlo más discreto.
- Los ítems inactivos son poco visibles (C6) y no hay separación entre navegación principal y herramientas.
- Falta un indicador de entorno claro cuando se trabaja en pruebas (existe `env_banner`, pero conviene que use los tokens `ambar`).
- **Cierre** tiene el mismo peso que las demás secciones aunque se usa una vez al año. → mantenerlo pero con estilo secundario (texto, sin competir) o moverlo a un menú de "Administración".

### 5.2 Inicio
![Inicio](ui-diagnostico/home.png) ![Operación Aporte](ui-diagnostico/f_aporte.png)

Problemas:
- **~100 px de aire muerto** bajo la barra (márgenes 80/40 + espaciado 30) y la tarjeta "Operaciones" arranca en y≈200. En una pantalla de 768 px de alto, el formulario queda cortado y con **scrollbar interna** (la barra vertical oscura de 12 px dentro del formulario) mientras hay espacio libre.
- Los botones de operación (6 pestañas) **se parten en dos filas** y la segunda queda a medio recortar cuando no hay formulario abierto; sin formulario abierto la zona inferior está vacía (no hay estado vacío ni instrucción tipo "Elige una operación").
- Está claro cuál botón está activo, pero las pestañas inactivas casi no parecen botones (C5).
- La columna derecha mezcla **estado** (Resumen de Caja), **agenda** (Próximos pagos) y **acciones** (Ajuste Caja, Editar Admin, Abrir carpeta) y **configuración** (modo simulación) en el mismo plano. La tarjeta "Al día de hoy" **corta el texto** ("…Luis Fernando · $257") y su scroll es diminuto.
- "Configuración de Fecha / Modo Simulación" es una función de riesgo (cambia fechas de operaciones) pero se presenta como radio discreto sin advertencia visual.

Propuesta:
1. Reducir márgenes superiores a 24 px y laterales a 32 px.
2. Dar a la fila de operaciones una sola línea (iconos arriba, texto abajo, 6 botones iguales) o un selector tipo segmentado, y que el formulario use todo el alto disponible sin scroll interno.
3. Columna derecha: arriba **Saldo en caja** destacado (cifra grande), debajo **Próximos pagos** en lista a ancho completo, abajo acciones agrupadas ("Caja" y "Archivos"). Mover "Modo simulación" a un menú de herramientas y, cuando esté activo, mostrar una **franja ámbar permanente** arriba.
4. Estado vacío del formulario: "Elige una operación para empezar".

### 5.3 Auxiliar
![Auxiliar](ui-diagnostico/assistant.png)

Problemas:
- Panel de filtros azul oscuro de **dos filas** con 7 controles y 3 botones: pesado visualmente y con inputs más oscuros que el panel (`#2a4a80`) y **borde blanco grueso** (parece error de foco). Placeholders ilegibles (C1).
- Los botones "Aplicar", "Limpiar" y "Refrescar" son del mismo nivel; "Refrescar" tiene hueco de ícono sin ícono. Debe haber un único primario ("Aplicar") y el resto secundario.
- Columna "Socio" enorme y el resto de columnas apretadas/cortadas a la derecha (necesita scroll horizontal innecesario). Los anchos no se reparten bien.
- Sin resultados el área queda **en blanco**, sin mensaje ("No hay movimientos en 2026-12-01 → 2027-11-30").

Propuesta: filtros en una barra clara (`blanco`, borde `gris-200`) con los inputs normales, un solo primario azul; chips de filtros activos; tabla con anchos proporcionales; estado vacío con texto e ícono.

### 5.4 Socios
![Socios](ui-diagnostico/members.png)

Mejor pantalla de la app: título + subtítulo, tabla limpia con filas alternas.
Problemas:
- Botones de la barra: "Nuevo Socio" azul sólido, "Crédito manual" y "Familias" en outline; **"Familias" no muestra ícono** (hueco a la izquierda) y "Crédito manual" tiene un ícono verde aislado: estilo inconsistente.
- Los tres botones de acción por fila (copiar/editar/eliminar) son **del mismo tamaño y casi iguales de gris**; "eliminar" está junto a "editar", sin confirmación visual. Riesgo de error con datos reales → separar eliminar del resto, y que solo salga al pasar el mouse sobre la fila.
- El primer encabezado (columna del avatar) muestra solo una flecha de orden.
- Importes alineados a la derecha (bien), pero sin separador visual entre "Saldo de aportes" y "Saldo crédito"; el crédito en $0 se ve igual que uno con deuda → mostrar `$0` en gris `gris-500` y los saldos con deuda en `rojo-700` o ámbar.

### 5.5 Datos
![Datos](ui-diagnostico/data.png)

Problemas:
- Es un tablero, pero **todas las tarjetas pesan lo mismo**; 4 tarjetas arriba + 1 de salarios en rojo + 4 más abajo + gráfico, sin jerarquía.
- Las **barras de color** de la izquierda tienen esquinas rotas (se ve cortada) y el color no tiene significado estable (ver §4.4).
- Valores de $0 en verde: el verde debe significar "positivo", no "cero".
- Texto auxiliar muy claro (C2).
- "Salarios pagados" en **rojo grande** parece una alerta, pero es un gasto normal. Rojo solo para problemas.
- El botón "Calcular Utilidades" (ámbar) es la acción más importante de la página y la de peor contraste (C3).
- Los dos grupos ("acumulado" y "año 2027") no se distinguen: faltan encabezados de sección con más peso.

Propuesta: 3 cifras héroe arriba (Saldo en caja, Aportes, Cartera), en tarjeta blanca con número de 28 px; resto en una segunda fila más pequeña; barra lateral reemplazada por un **icono pequeño** o nada; colores solo para variación (verde sube / rojo baja).

### 5.6 Cierre
![Cierre](ui-diagnostico/cierre.png)

Problemas:
- Título "**Cierre de año 2026**" con selector de año en **2027**: no queda claro de qué año se está hablando.
- Menú lateral de 5 pasos sin ícono de estado (hecho / pendiente / actual), solo el fondo azul claro del actual; el texto de los demás es negro puro sobre blanco (sin jerarquía) y sin números destacados.
- Las tarjetas verdes del resumen están bien pensadas ("todo en verde"), pero los botones "Ir al paso" son **botones nativos del sistema** (borde gris fino) que no combinan con el resto.
- Mensaje final "Todo en verde…" en negrita negra sin contenedor.
- Hay un hueco para un ícono de estado (check) que queda vacío a la izquierda de cada tarjeta.

Propuesta: stepper vertical con ✓ en pasos hechos, círculo azul en el actual y gris en los pendientes; el botón primario del paso actual siempre al pie; estados "Pendiente" en `ambar-100` y "Aplicado" en `verde-100` con ícono.

### 5.7 Formularios y diálogos
Problemas observados en los formularios de Inicio:
- Etiquetas negras sobre blanco sin separación entre grupos ("Recibí de:", "Aportes a registrar:").
- Los selectores de socio tienen un **triángulo desplegable** que se pega al borde derecho y un recuadro oscuro (scrollbar) a su lado.
- "Agregar aporte"/"Agregar pago de socio" son enlaces azules sin forma de botón.
- Los campos numéricos de "Nuevo Crédito" (Capital, Cuotas, Tasa) se muestran **deshabilitados/gris** antes de elegir socio, sin decir por qué.
- Falta un **resumen fijo** del total a pagar y un botón primario único "Registrar" siempre visible (con verde).

Propuesta: formulario con grupos en tarjetas, resumen del total al pie y botón verde `verde-700` "Registrar aporte" (acción confirmatoria = verde, destructiva = rojo, navegar = azul).

---

## 6. Principios aplicados (y dónde se incumplen)

1. **Jerarquía visual** — una sola acción primaria por pantalla. Hoy hay 3–4 botones del mismo peso en Auxiliar y en Inicio.
2. **Contraste y legibilidad** (WCAG AA) — el público incluye adultos mayores (la propia app sube la letra base a 11 pt); el texto auxiliar claro es el mayor riesgo.
3. **Consistencia** — mismo componente, mismo aspecto: tablas, botones y tarjetas deben salir de un solo estilo.
4. **Color con significado** — azul = marca/navegación, verde = confirmar/éxito, ámbar = pendiente/aviso, rojo = destructivo/error, gris = secundario. Hoy el rojo y el verde se usan para decorar.
5. **Prevención de errores** (dinero real) — acciones destructivas apartadas y con confirmación; modo simulación con aviso permanente.
6. **Estados vacíos y de carga** — pantalla en blanco sin explicación en Auxiliar y en Inicio sin operación elegida.
7. **Proximidad y espacio** — agrupar por tarea; hoy se desperdicia espacio arriba y falta abajo.
8. **Feedback** — el overlay "Cargando…" existe, bien; falta el equivalente para éxito ("Recibo 5 registrado") con color verde.

---

## 7. Plan de trabajo sugerido (en orden)

| Fase | Entrega | Riesgo | Esfuerzo |
|---|---|---|---|
| **1. Tokens** | `styles/tokens.py` (o `.qss` con variables) con la paleta §2; sustituir los 123 hex por los tokens | Bajo, solo estilos | Medio |
| **2. Contraste** | Corregir C1–C9; fondo de página `gris-100` y tarjetas blancas | Bajo | Bajo |
| **3. Componentes** | Un solo estilo de botón primario/secundario/peligro, tabla, tarjeta, input, píldora | Medio (tocar `shared.qss` y 84 `setStyleSheet`) | Medio |
| **4. Inicio** | Rehacer disposición: márgenes, fila única de operaciones, columna derecha ordenada, estado vacío | Medio | Medio |
| **5. Auxiliar y Socios** | Barra de filtros clara, anchos de tabla, acciones por fila, estados vacíos | Bajo | Bajo |
| **6. Datos y Cierre** | Jerarquía de tarjetas, stepper de Cierre | Bajo | Medio |
| **7. Revisión en Windows** | Probar en el equipo del cliente (DPI/escala 125–150 %) | — | Bajo |

Todo es solo capa visual: no toca servicios, base de datos ni lógica de recibos.

## 8. Cosas que no se cambiarían
- Tipografía Inter y la letra base 11 pt (buena decisión por el público).
- Barra superior azul con píldora activa y el logo.
- Pantalla de Socios como referencia de estilo para las demás.
- La lógica de "todo en verde" del Cierre.

## 9. Decisiones que necesito del usuario
1. ¿Aprobamos la paleta de §2 (azul `#1a365d` + verde `#15803d`)? ¿Prefiere otro verde (más esmeralda/menta/oscuro)?
2. ¿Fondo de página gris suave (`#f3f4f6`) o prefiere mantener blanco con más bordes?
3. ¿Se mantiene "Cierre" en la barra principal o pasa a un menú de administración?
4. ¿Se puede probar con una captura/foto en el equipo del cliente (Windows, escala real)?
