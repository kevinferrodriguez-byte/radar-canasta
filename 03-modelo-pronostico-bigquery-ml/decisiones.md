# 03 · Decisiones — Modelo de pronóstico con BigQuery ML

> **Objetivo del módulo:** pronosticar el precio mayorista de los próximos 1 a 3 meses para cada producto y mercado, medir su error de forma honesta contra líneas base y calibrar el rango «esperado» que usan las alertas.

## 1. Por qué ARIMA_PLUS en BigQuery ML

| Opción | A favor | En contra | Decisión |
| --- | --- | --- | --- |
| **BigQuery ML ARIMA_PLUS** | SQL donde ya están los datos; una serie por producto y mercado en una sola sentencia; descomposición de tendencia y estacionalidad; intervalos de predicción; sin infraestructura | Modelo univariado (no usa clima ni IVA) | ✅ Elegido (ADR-06) |
| Vertex AI AutoML Forecasting | Multivariado | Entrenamiento y endpoint con costo por hora; exporta datos fuera de BigQuery | Descartado para este volumen |
| TimesFM / modelos fundacionales | Sin entrenamiento | Menos control del intervalo; más difícil de explicar y evaluar en el curso | Trabajo futuro |

**Frecuencia mensual.** El histórico del DANE es mensual (166 meses, 2013–oct 2026). Un modelo semanal no tendría historia; por eso el horizonte es de 1 a 3 meses. Las alertas siguen siendo diarias: comparan cada precio del boletín con el rango esperado **del mes**.

## 2. Serie de entrenamiento

`sql/10_serie_entrenamiento.sql` crea `radar_oro.serie_entrenamiento` a partir de `v_serie_mensual` (los 36 productos con sus equivalencias) y conserva solo las combinaciones producto–mercado con **≥ 120 meses** de historia y datos recientes:

- **873 series**, 139.740 filas.
- El **18 %** de las combinaciones del boletín diario no alcanza ese umbral y queda «sin pronóstico» (la web lo muestra con un chip punteado).

## 3. Evaluación honesta: entrenar en el pasado, medir en el futuro conocido

```mermaid
timeline
  title Partición temporal de la evaluación
  ene 2013 – oct 2025 : Entrenamiento (arima_evaluacion)
  nov 2025 – oct 2026 : Prueba (12 meses ya conocidos)
```

`sql/20_modelo_evaluacion.sql` entrena con datos hasta octubre de 2025 y `sql/30_evaluacion.sql` compara el pronóstico de los 12 meses siguientes con lo que realmente pasó, frente a dos líneas base:

- **Ingenuo:** repetir el último precio conocido (octubre de 2025).
- **Estacional:** repetir el precio del mismo mes del año anterior.

| Horizonte | ARIMA_PLUS | Ingenuo | Estacional |
| --- | --- | --- | --- |
| 1 mes | **15,0 %** | 19,9 % | 20,8 % |
| 2 meses | **17,9 %** | 29,3 % | 19,9 % |
| 3 meses | **20,3 %** | 29,9 % | 22,6 % |
| 6 meses | **20,3 %** | 26,1 % | 24,0 % |
| 12 meses | **23,7 %** | 25,6 % | 25,6 % |

*MAPE medio, unas 855 comparaciones por horizonte.*

- ARIMA_PLUS gana en los **12 horizontes**; a un mes el error baja 25 % frente al ingenuo.
- **Error típico (mediana) hasta 3 meses: 11,7 %** frente a 15,2 % del ingenuo (meta < 15 %: ✅).
- ARIMA acierta más en el **59 %** de los casos (meta ≥ 70 %: parcial). Por producto gana en **22 de 36**, empata en banano y pierde en 13, casi siempre por poco y en productos estables (lulo, mora, granadilla).
- Las mayores ganancias están en los más volátiles: limón Tahití (31 % vs. 110 %), mango Tommy (21 % vs. 96 %), papa criolla (25 % vs. 54 %).
- Los mayores errores están en zanahoria y cebolla cabezona: entre oct 2025 y ene 2026 cayeron más de 50 % en todo el país. Un choque así no se anticipa con historia; **es justo lo que el Radar debe detectar como alerta**.

## 4. Calibración del rango esperado

Un intervalo «del 90 %» debería contener al 90 % de los precios reales. Se midió:

| Nivel de confianza pedido | Cobertura real (horizonte ≤ 3) |
| --- | --- |
| 0,90 | 71,7 % |
| 0,95 | 79,3 % |
| **0,99 (elegido)** | **89,5 %** |

Con 0,90 los rangos eran demasiado estrechos y habrían disparado alertas falsas. Con **0,99** la cobertura real llega al ~90 % buscado. Medir la cobertura fue tan importante como medir el error.

## 5. Modelo final y pronósticos

- `sql/40_modelo_final.sql`: `radar_oro.arima_precios` entrenado con toda la historia (2013 – oct 2026), `horizon = 3`, `auto_arima = TRUE`. Entrena 873 series en ~23 s.
- `sql/50_pronosticos.sql`: `radar_oro.pronosticos` con `ML.FORECAST(..., STRUCT(3 AS horizon, 0.99 AS confidence_level))`: precio esperado, mínimo y máximo por producto, mercado y mes. Es **inferencia por lotes**: no hay endpoint encendido.

## 6. Reentrenamiento mensual

El histórico del DANE llega a octubre de 2026, así que el pronóstico vigente cubre **noviembre 2026 – enero 2027**. La consulta programada `reentrenamiento-mensual` (`sql/60_reentrenamiento_mensual.sql`, día 2 de cada mes, creada con Terraform):

1. extiende la serie con los **meses completos** posteriores al histórico, usando el promedio de los boletines diarios;
2. reentrena `arima_precios`;
3. regenera `pronosticos` para los 3 meses siguientes.

La primera ejecución automática es el **2 de enero de 2027**: incorporará noviembre y diciembre y moverá el horizonte a enero–marzo de 2027.

## 7. Costos

El entrenamiento procesó 0,18 GiB, dentro de los **10 GiB mensuales gratuitos de creación de modelos** de BigQuery ML; las consultas de evaluación y pronóstico, dentro del 1 TiB gratuito. Sin capa gratuita, todo el trabajo del modelo costaría menos de USD 0,10.

## Limitaciones y trabajo futuro

- Elegir por producto entre ARIMA_PLUS y el ingenuo según su error reciente.
- Usar el pronóstico de la ciudad o del país como respaldo para las combinaciones sin historia.
- Variables externas (El Niño, IVA) con `ARIMA_PLUS_XREG` cuando haya series confiables.

## Referencias

- Google Cloud. *The CREATE MODEL statement for ARIMA_PLUS.* https://cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-create-time-series
- Google Cloud. *ML.FORECAST.* https://cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-forecast
- R. Hyndman y G. Athanasopoulos. *Forecasting: Principles and Practice*, 3.ª ed. (métricas y líneas base).
