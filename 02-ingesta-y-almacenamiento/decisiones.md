# 02 · Decisiones — Ingesta y almacenamiento

> **Objetivo del módulo:** convertir los archivos del DANE en datos confiables y consultables: un lakehouse por capas (bronce, plata y oro), carga idempotente sin duplicados y reglas de calidad para un formato pensado para leerse, no para analizarse.

## 1. Las dos fuentes del SIPSA

| Fuente | Frecuencia | Contenido | Uso en el proyecto |
| --- | --- | --- | --- |
| **Anexo diario** `anex-SIPSADiario-{DD}{mes}{AAAA}.xlsx` | Cada día hábil (sin festivos) | 36 productos en 3 grupos (verduras y hortalizas; frutas; tubérculos, raíces y plátanos) en 11 a 16 centrales de abastos, precio $/kg y variación | Alertas del día y precios en pesos |
| **Series históricas mayoristas** (10 archivos) | Mensual, ene 2013 – oct 2026 | ~350 productos y ~80 mercados; precio promedio mensual | Entrenar y evaluar el modelo |

La URL del anexo diario es predecible (`https://www.dane.gov.co/files/operaciones/SIPSA/anex-SIPSADiario-07dic2026.xlsx`), lo que permite descargarlo sin el servicio SOAP legado (ADR-03).

## 2. Lakehouse por capas

```mermaid
flowchart LR
  D[(DANE)] -->|.xlsx crudo| B[Bronce<br/>Cloud Storage]
  B -->|lectura y validación| P[Plata<br/>BigQuery radar_plata]
  P -->|SQL| O[Oro<br/>BigQuery radar_oro]
  O --> M[Modelo, pronósticos,<br/>alertas y tableros]
```

| Capa | Dónde | Qué guarda | Por qué |
| --- | --- | --- | --- |
| **Bronce** | `gs://<proyecto>-bronce/sipsa/diario/AAAA/fecha.xlsx` y `sipsa/historico/` | El archivo tal como lo publicó el DANE | Permite reprocesar si cambia el lector. Versionado; pasa a Nearline a los 30 días y a Coldline a los 90 (centavos al año). |
| **Plata** | `radar_plata` | `precios_diarios` (particionada por `fecha`, agrupada por `producto` y `mercado`), `precios_mensuales`, `catalogo_productos`, `equivalencias_productos`, `equivalencias_mercados` | Una fila por fecha, producto y mercado; tipos correctos; nulos explícitos. |
| **Oro** | `radar_oro` | Serie de entrenamiento, modelos, pronósticos y vistas (`v_serie_mensual`, `v_alertas`, `v_alertas_persistentes`, `v_tablero_*`) | Lo que consumen el modelo, las alertas, la API y Looker Studio. |

**Particionado y agrupamiento.** Las consultas del sistema siempre filtran por fecha reciente y por producto o mercado. Particionar por `fecha` y agrupar por `producto, mercado` hace que BigQuery lea solo las particiones y bloques necesarios: las consultas de la API y de las alertas escanean kilobytes y además llevan un **tope de bytes facturados** (200 MiB en la API y 500 MiB en alertas).

## 3. Del Excel al formato largo

El anexo diario pone cada mercado en **dos columnas** (precio y variación), mezcla filas de grupo con filas de producto y marca variedades con asteriscos. El lector (`radar_canasta/sipsa_diario.py`):

1. ubica la fila de encabezados y la fecha del boletín (tolera errores como «11 **denoviembre** de 2026»);
2. recorre cada producto y cada par de columnas de mercado;
3. normaliza nombres (espacios, asteriscos, mayúsculas) y deriva la ciudad del mercado;
4. convierte «n.d.» en **nulo** y valida el rango de precio ($50 a $200.000/kg en el diario; hasta $1.000.000/kg en el histórico, porque el café instantáneo supera los $260.000/kg);
5. devuelve filas `(fecha, grupo, producto, variedad_predominante, mercado, ciudad, precio_kg, var_pct)`.

Para el boletín del 30 de octubre: **36 productos × 16 mercados = 576 filas**, de las cuales **150 (26 %)** son «n.d.».

## 4. Carga idempotente con MERGE

Pub/Sub entrega **al menos una vez** y la ingesta corre dos veces al día, así que la misma carga puede llegar repetida. En lugar de `INSERT`, la carga hace:

```sql
MERGE `radar_plata.precios_diarios` AS t
USING `radar_plata._staging_<lote>` AS s            -- tabla temporal con el boletín recién leído
ON t.fecha = s.fecha AND t.producto = s.producto AND t.mercado = s.mercado
   AND t.fecha IN UNNEST(@fechas)                    -- poda de particiones: solo las fechas del lote
WHEN MATCHED THEN UPDATE SET
  precio_kg = s.precio_kg, var_pct = s.var_pct, archivo = s.archivo, lote_id = s.lote_id, cargado_en = s.cargado_en  -- (resumido)
WHEN NOT MATCHED THEN INSERT ROW
```

**Prueba:** cargar dos veces el mismo boletín deja **576 filas y 150 nulos**, no 1.152. El histórico usa la misma técnica con `ROW_NUMBER()` para depurar 8 filas duplicadas que venían en los archivos del DANE (767.549 leídas, 767.541 cargadas).

## 5. Calidad de datos: lo que se encontró

| Hallazgo | Solución |
| --- | --- |
| Los archivos 2013–2019 llaman «Fuente» a la columna que desde 2020 es «Mercado» | El lector del histórico reconoce ambos nombres por encabezado |
| Dos formatos de histórico: una hoja por mes hasta 2022 y una por año desde 2023 | Detección por nombre de columnas, no por posición |
| 13 productos del boletín aparecen en el histórico con el nombre de su variedad (Tomate → Tomate chonto, Papa negra → Papa parda pastusa) | Tabla `equivalencias_productos` |
| 8 mercados usan nombre corto en el boletín («Medellín, CMA» → «Medellín, Central Mayorista de Antioquia») | Tabla `equivalencias_mercados` |
| Boletín con fecha mal escrita («11 denoviembre de 2026») | Expresión regular que tolera la falta de espacio |
| Choque real de precios oct 2025 – ene 2026 (zanahoria de ~$3.000 a ~$1.200/kg) | No es un error: se conserva y es justo lo que el Radar debe detectar |

Con las equivalencias, **los 36 productos del boletín** quedan con historia completa (166 meses) en `radar_oro.v_serie_mensual`.

## 6. Catálogo frente a la propuesta de IVA

`data/catalogo_productos.csv` clasifica los 36 productos en tres grupos: **propuesta** (10, incluidos en la lista de la Ley de Rescate Económico), **control** (3: papa negra, papa criolla y yuca, que quedarían excluidos) y **otro** (23). Este campo `grupo_iva` acompaña a cada precio hasta el tablero «Canasta IVA».

## 7. Costos

Los buckets y tablas pesan unos pocos megabytes (34 MiB en Cloud Storage en total) y las cargas por lotes a BigQuery no se cobran. Todo queda dentro de la capa gratuita.

## Referencias

- Google Cloud. *BigQuery: tablas particionadas y agrupadas.* https://cloud.google.com/bigquery/docs/partitioned-tables
- Google Cloud. *Sentencia MERGE.* https://cloud.google.com/bigquery/docs/reference/standard-sql/dml-syntax#merge_statement
- Google Cloud. *Object Lifecycle Management.* https://cloud.google.com/storage/docs/lifecycle
- Databricks. *Medallion architecture* (bronce, plata y oro).
