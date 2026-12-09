---
name: Radar Canasta
version: 2.0.0
colors:
  uao: "#ED1C24"            # rojo de la Universidad Autónoma de Occidente: marca, botón principal, alzas
  uao_dark: "#B5121B"
  uao_soft: "#FDECEC"
  dane: "#E30079"           # magenta del DANE: fuente de los datos, pronóstico, acentos secundarios
  dane_soft: "#FCE6F2"
  ink: "#1D1D1B"            # negro de los logos: texto principal, precio real en la gráfica
  text_muted: "#5F6368"
  background: "#FAF7F4"     # crema cálido de plaza de mercado
  surface: "#FFFFFF"
  border: "#ECE6E0"
  up: "#D7191F"             # más caro de lo esperado / subió
  up_soft: "#FDECEC"
  down: "#1E8A5A"           # más barato de lo esperado / bajó
  down_soft: "#E7F5EE"
  neutral: "#6B7280"        # dentro de lo normal
  neutral_soft: "#F1F2F4"
typography:
  font_display: "Poppins, Inter, system-ui, sans-serif"
  font_body: "Inter, system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"
  scale:
    hero: "clamp(46px, 7vw, 84px)/0.98, 800"
    h2: "28-32px/1.2, 700"
    h3: "17-18px/1.3, 700"
    body: "15px/1.5"
    caption: "12-13px/1.4"
rounded:
  sm: 6px
  md: 10px
  lg: 16px
  xl: 20px
  full: 9999px
spacing:
  xs: 4px
  sm: 8px
  md: 16px
  lg: 24px
components:
  button_primary: { background: "{colors.uao}", color: "#FFFFFF", radius: "{rounded.full}", min_height: 44px }
  button_dane: { background: "{colors.dane}", color: "#FFFFFF", radius: "{rounded.full}" }
  kpi_card: { background: "{colors.surface}", border_top: "4px solid (up | down | neutral | dane)", radius: "{rounded.lg}" }
  state_chip: { radius: "{rounded.full}", variants: "alza: up/up_soft · baja: down/down_soft · normal: neutral/neutral_soft · sin pronóstico: borde punteado" }
  tag_iva: { background: "{colors.dane_soft}", color: "{colors.dane}", radius: "{rounded.sm}" }
  tag_alerta: { background: "{colors.ink}", color: "#FFFFFF", radius: "{rounded.sm}" }
  dashboard_header: { background: "#FFFFFF", title: "{colors.uao} 44px bold", stripe: "{colors.uao} | {colors.dane}" }
---

# Diseño visual — Radar Canasta

## Visión general

Dos superficies con un mismo lenguaje visual. La **página web** es para la consulta diaria de hogares, tenderos, supermercados y restaurantes: responde en pesos y en dos toques «¿qué está caro hoy en mi ciudad?». El **tablero de Looker Studio** es para analistas: 14 años de precios, la comparación de la propuesta de IVA frente al grupo de control y el detalle de alertas por mercado. Ambas dejan claro que **los datos son del DANE** y que **el trabajo es de estudiantes de la UAO**: logos de las dos entidades en la cabecera y sus dos colores como identidad. Todo en español de Colombia.

## Colores

- **Rojo UAO** (`uao`): la marca «Radar **Canasta**», el botón principal y la franja superior. También es el color de **subida** de precio, porque para quien compra una subida es una mala noticia.
- **Magenta DANE** (`dane`): todo lo que viene de la fuente o del modelo: el pronóstico en la gráfica, la etiqueta «IVA», el botón al tablero y la mitad derecha de la franja.
- **Verde** (`down`): bajadas y precios más baratos de lo esperado (oportunidad de compra).
- **Gris** (`neutral`): dentro de lo normal.
- Fondo crema cálido (`background`) con tarjetas blancas de borde fino. Contraste WCAG AA en todo el texto. El significado nunca depende solo del color: los estados llevan símbolo (▲ ▼ ●) y texto.

## Tipografía

Poppins para títulos y cifras grandes (KPI, precios del pronóstico); Inter para el cuerpo. Los números usan cifras tabulares para que las columnas de precios queden alineadas. Formato colombiano: `$13.000`, `−$517`, `+14 %`, `≈0 %`.

## Distribución

**Página web** — columna central de máximo 1180 px.

1. **Barra institucional fija:** logo UAO · «Radar Canasta» · a la derecha «Datos del DANE» con su logo (y «Cerrar sesión» con la sesión iniciada).
2. **Portada (sin sesión):** foto de la canasta familiar con degradado oscuro; título «Radar Canasta» en 46–84 px; tres claves (qué hace, para qué sirve, para quién) y la tarjeta de inicio de sesión. Debajo, **«¿Para quién es Radar Canasta?»**: cuatro tarjetas de perfil (Hogares, Tenderos y fruvers, Supermercados y comerciantes, Restaurantes y comedores), cada una con su ícono y la pregunta que se hace a diario, más una franja oscura para analistas con el botón al tablero. Luego **«Cómo funciona»** en tres pasos (el DANE publica → el Radar compara → usted decide).
3. **Aplicación (con sesión):** barra de controles fija con tres pestañas — **Precios de hoy**, **Alertas** (con contador) y **Pronóstico** — y a la derecha «📍 Mi ciudad» y el selector **$/kilo · $/libra** (libra = 500 g, la unidad de la plaza).
4. **Pie:** foto del campus de la UAO, logos de ambas entidades, créditos del grupo y aclaración de que no es un producto oficial del DANE.

**Tablero de Looker Studio** — lienzo de 1200 px con navegación por páginas: «Canasta IVA», «Precios de hoy» y «Alertas sostenidas». Las tres comparten la cabecera blanca con «Radar Canasta» en rojo UAO (44 px), subtítulo de la página, logos UAO y DANE a la derecha y franja roja | magenta debajo.

Sin scroll horizontal en 375, 768, 1280 y 1920 px. En pantallas < 640 px se ocultan las columnas «Vs. boletín anterior» y «Esperado» de la tabla, y las tarjetas pasan a una columna.

## Componentes

- **KPI cards** (Precios de hoy y tablero): «Más caros de lo esperado» (borde rojo), «Más baratos» (verde), «Dentro de lo normal» (gris) y «Productos con precio hoy» (magenta). Son botones: al tocarlos filtran la tabla.
- **Subieron / Bajaron desde el boletín anterior:** dos listas de 5 productos con emoji, precio de hoy y cambio en pesos y en %. Al tocar uno se abre su fila en la tabla.
- **Tabla de productos:** buscador, chips de filtro (Todos, Más caros, Más baratos, Propuesta IVA) y columnas Producto · Precio hoy (rango entre mercados) · Vs. boletín anterior · Esperado este mes (y diferencia) · Estado. Al tocar una fila se despliegan tarjetas por central de abastos (hoy, anterior con fecha, rango esperado) y el enlace al pronóstico.
- **Tarjeta de alerta:** borde izquierdo rojo o verde, producto con etiqueta «Propuesta IVA» si aplica, desviación en % («vs. esperado»), precio de hoy, esperado y diferencia en pesos, ciudades, y un **consejo práctico** por perfil.
- **Pronóstico:** tres tarjetas (precio esperado y rango de cada mes; «mes cerrado» si el mes ya terminó) y gráfica con el precio real en negro, el pronóstico punteado en magenta y la franja del rango esperado en magenta translúcido.
- **Aviso mayorista** (fondo `dane_soft`): «Son precios mayoristas de central de abastos; en la tienda el precio final incluye transporte y margen».
- **Tablero — Precios de hoy:** filtros desplegables de ciudad y producto, barras rojas «Subieron» y verdes «Bajaron» ($/kg) y tabla por central de abastos con filas rojas (alza atípica) o verdes (baja atípica).

**Estados:** cargando («Cargando el último boletín…»), vacío («No hay productos con ese filtro en Cali»), error (mensaje en español sin detalles técnicos), sin pronóstico (chip punteado) y sesión inválida («revise el correo y la contraseña»).

## Qué hacer y qué evitar

- **Do:** mostrar siempre el precio en pesos junto al porcentaje; aclarar que es precio mayorista; recordar ciudad, unidad y pestaña entre visitas (con `try/catch` sobre `localStorage`); construir el contenido dinámico escapando el texto; objetivos táctiles ≥ 44 px y foco visible.
- **Do:** citar la fuente (DANE-SIPSA) en la página y en el tablero.
- **Don't:** presentar el producto como oficial del DANE; usar solo el color para comunicar un estado; mostrar datos personales; guardar la contraseña (el inicio de sesión lo maneja Firebase Authentication).
