# 03 · Despliegue — Serie de entrenamiento, evaluación, modelo final y pronósticos

**Resultado:** 873 modelos ARIMA_PLUS entrenados en BigQuery ML, su error medido contra dos líneas base, el intervalo calibrado y los pronósticos de los próximos 3 meses en `radar_oro.pronosticos`.
**Duración:** 30–40 minutos. **Costo:** USD 0 (0,18 GiB de 10 GiB gratuitos de creación de modelos).

**Resultados de aprendizaje:**
- Entrenar series de tiempo múltiples con una sola sentencia SQL.
- Evaluar un modelo con partición temporal y líneas base, no solo con su propia métrica.
- Calibrar un intervalo de predicción midiendo su cobertura real.

---

## Paso 0. Variables

```bash
source ~/radar-canasta/env.sh
bq query --use_legacy_sql=false 'SELECT COUNT(DISTINCT producto) AS productos FROM radar_oro.v_serie_mensual'   # 36
```

## Paso 1. Serie de entrenamiento

```bash
bq query --use_legacy_sql=false < sql/10_serie_entrenamiento.sql

bq query --use_legacy_sql=false \
  'SELECT COUNT(*) AS filas, COUNT(DISTINCT FORMAT("%s|%s", producto, mercado)) AS series
   FROM radar_oro.serie_entrenamiento'
```

**Debes ver:** `filas = 139740` y `series = 873`.

## Paso 2. Modelo de evaluación (entrena hasta octubre de 2025)

```bash
time bq query --use_legacy_sql=false < sql/20_modelo_evaluacion.sql
```

Tarda menos de un minuto. En la consola: **BigQuery → radar_oro → arima_evaluacion → Evaluación** muestra los parámetros elegidos por `auto_arima` para cada serie.

## Paso 3. Medir el error contra las líneas base

```bash
bq query --use_legacy_sql=false < sql/30_evaluacion.sql
```

El script crea `radar_oro.evaluacion_modelo` (una fila por producto, mercado y mes de prueba con el precio real, el de ARIMA, el ingenuo y el estacional) y al final imprime el resumen por horizonte: `n`, `mape_arima`, `mape_ingenuo`, `mape_estacional` y la cobertura del intervalo del 90 %.

**Debes ver** que `mape_arima` es el menor en todos los horizontes (15,0 % a un mes frente a 19,9 % del ingenuo) y que `cobertura_intervalo_90` ronda solo el 72 %: el intervalo «del 90 %» se queda corto (se corrige en el Paso 5).

Para el error típico (mediana) hasta 3 meses:

```bash
bq query --use_legacy_sql=false \
  'SELECT ROUND(100 * APPROX_QUANTILES(ABS(arima - real) / real, 2)[OFFSET(1)], 1) AS mediana_arima,
          ROUND(100 * APPROX_QUANTILES(ABS(ingenuo - real) / real, 2)[OFFSET(1)], 1) AS mediana_ingenuo,
          ROUND(100 * AVG(IF(ABS(arima - real) < ABS(ingenuo - real), 1, 0)), 1) AS pct_arima_mejor
   FROM radar_oro.evaluacion_modelo WHERE horizonte_meses <= 3'
```

**Debes ver** una mediana cercana a 11,7 % (ARIMA) frente a 15,2 % (ingenuo) y ARIMA mejor en ~59 % de los casos.

## Paso 4. Modelo final y pronósticos de 3 meses

```bash
time bq query --use_legacy_sql=false < sql/40_modelo_final.sql     # ~23 s
bq query --use_legacy_sql=false < sql/50_pronosticos.sql

bq query --use_legacy_sql=false \
  'SELECT producto, ciudad, mes, precio_esperado, minimo_esperado, maximo_esperado
   FROM radar_oro.pronosticos WHERE producto = "Tomate" AND ciudad = "Cali" ORDER BY mes'
```

**Debes ver** tres meses (noviembre 2026 a enero 2027) con precio esperado y rango.

## Paso 5. Verificar la calibración

Compara cuántos precios reales del periodo de prueba cayeron dentro del rango con nivel 0,99:

```bash
bq query --use_legacy_sql=false \
  'SELECT f.horizonte, ROUND(100 * AVG(IF(r.precio_kg BETWEEN f.bajo AND f.alto, 1, 0)), 1) AS cobertura_pct
   FROM (
     SELECT producto, mercado, DATE(forecast_timestamp) AS fecha,
            DATE_DIFF(DATE(forecast_timestamp), DATE "2025-10-01", MONTH) AS horizonte,
            prediction_interval_lower_bound AS bajo, prediction_interval_upper_bound AS alto
     FROM ML.FORECAST(MODEL radar_oro.arima_evaluacion, STRUCT(3 AS horizon, 0.99 AS confidence_level))) f
   JOIN radar_oro.serie_entrenamiento r USING (producto, mercado, fecha)
   GROUP BY horizonte ORDER BY horizonte'
```

**Debes ver** una cobertura cercana al 90 % (89,5 % en promedio). Repite con `0.9` para ver por qué se descartó (~72 %).

## Paso 6. Reentrenamiento mensual (lo crea Terraform)

La consulta programada `reentrenamiento-mensual` se crea en el Despliegue 05 con `infra/tablero.tf`. Para verla:

```bash
bq ls --transfer_config --transfer_location=$REGION
```

**Debes ver** `reentrenamiento-mensual` con la programación «2 of month 12:00». No la ejecutes a mano antes de la entrega: cambiaría los pronósticos y las alertas.

## Problemas frecuentes

| Síntoma | Causa y solución |
| --- | --- |
| `Not found: Table radar_oro.v_serie_mensual` | Falta el Despliegue 02 (equivalencias) o el `terraform apply` del Despliegue 01. |
| `Not enough data points` en algunas series | Normal: el filtro de ≥ 120 meses del Paso 1 las excluye; si ves el error, revisa que corriste `10_serie_entrenamiento.sql` primero. |
| La consulta se demora más de 2 minutos | La primera vez BigQuery reserva capacidad. Espera; no la canceles. |

## Evidencias para el documento

1. La tabla de MAPE por horizonte del Paso 3.
2. La cobertura por nivel de confianza del Paso 5.
3. **BigQuery → radar_oro → arima_precios → Detalles** (873 series, tiempo de entrenamiento).

## Limpieza

Los modelos y tablas ocupan pocos MB. Para borrar el modelo de evaluación cuando ya no se necesite: `bq rm -f -m radar_oro.arima_evaluacion`.

## Conclusión

Un modelo sencillo bien evaluado y calibrado es más útil que uno sofisticado sin medir: la evaluación mostró dónde ARIMA aporta (productos volátiles) y la calibración evitó una lluvia de alertas falsas.
