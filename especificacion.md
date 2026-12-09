# Especificación: Radar Canasta

Contrato del sistema: qué problema resuelve, para quién, con qué restricciones y cómo se comprueba que funciona. La arquitectura no se cambia sin actualizar antes esta especificación. Los valores `${...}` (proyecto, región, URL de la API) los define `env.sh` (Despliegue 01) y las salidas de Terraform.

## 1. Problema y usuarios

Comprar comida es la decisión económica más frecuente de una familia colombiana y hoy se toma a ciegas. En septiembre de 2026 la inflación de alimentos fue 6,74 % anual (papa +78 % en doce meses); el 8 de octubre el Ideam declaró El Niño; y la Ley de Rescate Económico (4 de noviembre de 2026) propone gravar con IVA del 19 % productos de la plaza como tomate, cebolla, banano y cítricos. El DANE publica cada día hábil el boletín de precios mayoristas del SIPSA (36 productos en 11 a 16 centrales de abastos), pero en un Excel no analítico, con 26 % de precios «n.d.», sin historia consolidada, sin pronóstico y sin aviso.

Se necesita un sistema que lea el boletín en cuanto se publica, lo compare con lo esperado y avise a quien compra o vende alimentos, con el precio en pesos.

| Usuario | Qué necesita |
| --- | --- |
| Hogar | Saber qué está caro hoy en su ciudad y qué conviene reemplazar en el mercado de la semana |
| Tendero o fruver | Saber qué subió desde el último boletín y cuánto en pesos, para decidir cuánto surtir y a qué precio vender |
| Supermercado o comerciante | Saber qué productos llevan varios boletines fuera de lo normal, para negociar y planear promociones |
| Restaurante o comedor | Saber cuánto costará el kilo en los próximos meses, para costear el menú |
| Analista, periodista o entidad pública | Comparar en 14 años los productos de la propuesta de IVA frente a un grupo de control |
| Equipo del proyecto (operación) | Que todo corra solo, que avise si algo falla y que no haya sorpresas en la factura |

## 2. Historias de usuario y criterios de aceptación

**HU-01. Recibir la alerta del día.** Como tendero, quiero recibir en el celular un resumen de los productos que están fuera de lo normal, para decidir mis compras antes de ir a la central.

- **CA-01:** Dado que el DANE publica el boletín, cuando corre la ingesta programada (lun–vie 3:30 y 6:30 p. m., hora de Bogotá), entonces el grupo de Telegram recibe un resumen en menos de 5 minutos, agrupado por producto, con la desviación en % y las ciudades.
- **CA-02:** Dado que la ingesta corre dos veces el mismo día, entonces el resumen se envía una sola vez (deduplicación en Firestore).

**HU-02. Consultar los precios de hoy en pesos.** Como hogar, quiero ver el precio de hoy en mi ciudad por kilo o por libra, para comparar y escoger qué comprar.

- **CA-03:** Dado que inicié sesión, cuando elijo «Cali» y «$/libra», entonces veo cuántos productos están más caros, más baratos o normales, lo que más subió y bajó en pesos desde el boletín anterior y la tabla de productos con el precio esperado del mes. La elección se recuerda en la siguiente visita.
- **CA-04:** Cuando toco un producto, entonces veo su precio en cada central de abastos de la ciudad, el precio anterior y el rango esperado.

**HU-03. Ver el pronóstico.** Como restaurante, quiero el precio esperado de los próximos tres meses con su rango, para costear el menú.

- **CA-05:** Cuando elijo producto y ciudad, entonces veo 24 meses de historia, 3 meses de pronóstico con su rango y tarjetas con el precio esperado de cada mes.
- **CA-06:** Cuando la combinación no tiene historia suficiente, entonces la API responde HTTP 404 con un mensaje claro.

**HU-04. Analizar la propuesta de IVA.** Como analista, quiero comparar la evolución de los productos de la propuesta frente al grupo de control (papas y yuca), para estimar su efecto.

- **CA-07:** Cuando abro el tablero de Looker Studio, entonces veo el índice de precios por grupo (2013 = 100), la variación anual, los precios de hoy por mercado y el detalle de las alertas sostenidas, actualizado sin intervención.

**HU-05. Operar sin sorpresas.** Como equipo, quiero que el sistema avise si algo falla y que el costo quede dentro de la capa gratuita.

- **CA-08:** Cuando un mensaje agota sus reintentos, hay más de 3 errores 5xx en 5 minutos o falla la ingesta, entonces llega un correo de Cloud Monitoring.
- **CA-09:** Cuando consulto `GET /salud`, entonces recibo HTTP 200; y `GET /v1/alertas` sin token responde HTTP 401.
- **CA-10:** Dado cualquier boletín, entonces cada componente deja un registro JSON en Cloud Logging con su nombre, la fecha y las filas o alertas procesadas.

## 3. Restricciones (no negociables)

| ID | Restricción |
| --- | --- |
| R-01 | **Nube y ubicación:** Google Cloud, proyecto `${PROJECT_ID}`, todo en `us-central1` (capa gratuita de Cloud Storage). |
| R-02 | **Presupuesto:** menos de USD 5 al mes, con presupuesto de USD 10 y alertas al 1, 50, 90 y 100 %. |
| R-03 | **Operación:** cero servidores que administrar; todo escala a cero. |
| R-04 | **Fuente:** el anexo diario en Excel del DANE desde su URL pública (`anex-SIPSADiario-{DD}{mes}{AAAA}.xlsx`) y las series históricas mensuales; un único componente habla con el DANE (capa anticorrupción). |
| R-05 | **Modelo:** BigQuery ML ARIMA_PLUS en SQL, inferencia por lotes; sin endpoints de predicción encendidos. |
| R-06 | **Stack:** Python 3.12, Flask y Gunicorn en una sola imagen de contenedor; página web en HTML, CSS y JavaScript sin frameworks ni paso de compilación (Chart.js y Firebase JS desde CDN). |
| R-07 | **Infraestructura como código:** Terraform con estado remoto en Cloud Storage; solo cuatro pasos manuales (Firebase, presupuesto, valor del token y tablero de Looker). |
| R-08 | **Identidad:** una cuenta de servicio por componente con roles mínimos y sin llaves descargadas; servicios de Cloud Run no públicos; el token del bot solo en Secret Manager. |
| R-09 | **Privacidad:** sin datos personales; los correos de alertas y el chat de Telegram viven en `terraform.tfvars`, que no se sube al repositorio. |

## 4. Atributos de calidad (escenarios medibles)

| ID | Atributo | Escenario: estímulo → respuesta esperada | Cómo lo logra la arquitectura |
| --- | --- | --- | --- |
| AQ-1 | Latencia | 30 usuarios consultan a la vez → p95 menor a 500 ms. **Medido: 400 ms.** | Caché en Firestore (cache-aside, 6 h) delante de BigQuery. |
| AQ-2 | Oportunidad | El DANE publica → la alerta llega en menos de 5 min. **Medido: 80 s.** | Cadena por eventos: Job → Pub/Sub → procesamiento → Pub/Sub → alertas. |
| AQ-3 | Confiabilidad | Un servicio falla → ningún lote se pierde. | Reintentos de 10 s a 10 min, dead-letter tras 5 intentos y consumidores idempotentes (MERGE). |
| AQ-4 | Exactitud del dato | El mismo boletín se carga dos veces → cero duplicados. **Medido: 576 filas.** | MERGE por fecha, producto y mercado; «n.d.» → nulo; validación de rangos. |
| AQ-5 | Exactitud del modelo | Error mediano a 1–3 meses menor a 15 % y mejor que el método ingenuo. **Medido: 11,7 %.** | ARIMA_PLUS por serie producto–mercado con ≥ 120 meses e intervalo calibrado (0,99 → 89,5 % de cobertura real). |
| AQ-6 | Seguridad | Petición sin token → 401; ningún servicio responde a internet sin pasar por API Gateway. | JWT de Firebase validado en API Gateway; Cloud Run privado; mínimo privilegio. |
| AQ-7 | Despliegue seguro | Una versión nueva falla la prueba de humo → los usuarios nunca la reciben. | Cloud Build: revisión con 0 % de tráfico, humo, 10 %, humo, 100 %. |
| AQ-8 | Costo | Uso normal durante un mes → dentro de la capa gratuita. **Medido: COP 0.** | Escala a cero, topes de bytes por consulta, máximo de instancias, ciclo de vida y limpieza de imágenes. |
| AQ-9 | Usabilidad | Un usuario abre la web en un celular de 375 px → encuentra el precio de su ciudad en pesos en dos toques. | `diseno-visual.md`: portada por perfiles, pestañas, ciudad y unidad recordadas. |

## 5. Arquitectura decidida

### 5.1. Componentes

- **Ingesta** (Cloud Run Job `ingesta`, cuenta `rc-ingesta`): revisa los últimos 4 días hábiles, descarga los boletines nuevos a `gs://${PROJECT_ID}-bronce/sipsa/diario/AAAA/fecha.xlsx` y publica en `precios-crudos`.
- **Procesamiento** (servicio `procesamiento`, `rc-procesamiento`): convierte el anexo a formato largo, valida y hace MERGE en `radar_plata.precios_diarios`; publica en `pronosticos`.
- **Alertas** (servicio `alertas`, `rc-alertas`): consulta `radar_oro.v_alertas_persistentes`, agrupa por producto (≥ 2 mercados), envía el resumen a Telegram y lo guarda en Firestore.
- **API** (servicio `api`, `rc-api`): `/v1/productos`, `/v1/pronosticos`, `/v1/alertas` (incluye los precios del día de `radar_oro.v_tablero_hoy`), `/salud` y la página web en `/`.
- **Datos:** bronce (Cloud Storage), plata (`precios_diarios`, `precios_mensuales`, catálogo y equivalencias), oro (serie de entrenamiento, modelo `arima_precios`, `pronosticos` y vistas `v_alertas`, `v_alertas_persistentes`, `v_tablero_*`).
- **Orquestación:** Cloud Scheduler `ingesta-diaria` (`30 15,18 * * 1-5`, America/Bogota) y consulta programada `reentrenamiento-mensual` (día 2 de cada mes).

### 5.2. Flujo diario

```mermaid
flowchart LR
  S[Cloud Scheduler<br/>lun–vie 3:30 y 6:30 p. m.] --> J[Cloud Run Job<br/>ingesta]
  J -->|anexo .xlsx| B[(Cloud Storage<br/>bronce)]
  J -->|evento| T1{{Pub/Sub<br/>precios-crudos}}
  T1 -->|push OIDC| P[Cloud Run<br/>procesamiento]
  P -->|MERGE| BQ[(BigQuery<br/>plata y oro)]
  P -->|evento| T2{{Pub/Sub<br/>pronosticos}}
  T2 -->|push OIDC| A[Cloud Run<br/>alertas]
  A --> TG[Telegram]
  A --> FS[(Firestore)]
  T1 -. 5 intentos .-> DL{{dead-letter}}
  T2 -. 5 intentos .-> DL
```

### 5.3. Contrato de la API (detrás de API Gateway)

| Ruta | Seguridad | Entrada | Salida |
| --- | --- | --- | --- |
| `GET /` | Pública | — | Página web (HTML con imágenes incrustadas) |
| `GET /salud` | Pública | — | `{"estado": "ok"}` |
| `GET /v1/productos` | JWT de Firebase | — | Catálogo con grupo frente al IVA y ciudades con pronóstico |
| `GET /v1/pronosticos` | JWT de Firebase | `producto` (obligatorio), `ciudad` (opcional) | Serie de 24 meses reales y 3 de pronóstico con mínimo y máximo. 400 sin producto; 404 sin datos |
| `GET /v1/alertas` | JWT de Firebase | — | Fecha del boletín, alertas sostenidas, texto del resumen y `precios` del día por producto y mercado (precio, anterior, esperado, diferencias en $ y %, estado) |

Todas las respuestas llevan el encabezado `X-Origen-Datos: cache | firestore | bigquery`.

## 6. Estructura del proyecto

Ver el árbol del [README](README.md#estructura-del-repositorio). Cada carpeta tiene una sola responsabilidad: `radar_canasta/` (lectores y carga), `servicios/` (componentes), `sql/` (modelo), `infra/` (Terraform), `scripts/` (operación manual), `tests/` (pruebas) y un módulo `NN-*/` por fase con sus decisiones y su guía de despliegue.

## 7. Fuera de alcance

Precios al detal (el SIPSA es mayorista), suscripciones personales por producto y ciudad, alertas por correo o SMS a usuarios finales, otros países e idiomas, y predicción diaria (el histórico del DANE es mensual).

## 8. Definición de terminado

El trabajo termina cuando cada criterio se verifica con evidencia contra el sistema desplegado:

| Criterios | Cómo se verifica |
| --- | --- |
| CA-01, CA-02, CA-10 | Ejecutar el Job y leer los registros con `gcloud logging read` (Despliegue 04); captura del mensaje en Telegram |
| CA-03, CA-04, CA-05 | Navegador a 375 y 1280 px con una cuenta de prueba de Firebase (Despliegue 05) |
| CA-06, CA-09 | `curl` a la API con y sin token (Despliegue 05) y `bash tools/verificar_despliegue.sh` |
| CA-07 | Tablero de Looker Studio en modo presentación (Despliegue 05) |
| CA-08 | Políticas de alerta en Cloud Monitoring (Despliegue 06) |
| AQ-1 | `python scripts/prueba_carga.py` con 600 solicitudes y 30 concurrentes (Despliegue 06) |
| AQ-5 | Tabla `radar_oro.evaluacion_modelo` (Despliegue 03) |
| AQ-7 | Historial del build canario en Cloud Build (Despliegue 06) |
| AQ-8 | Consumo medido e informe de facturación (Despliegue 06) |
| Calidad del código | `python -m pytest -q`: 32 pruebas en verde |
