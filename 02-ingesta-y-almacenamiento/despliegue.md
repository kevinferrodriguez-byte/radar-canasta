# 02 · Despliegue — Catálogo, boletín diario sin duplicados e histórico 2013–2026

**Resultado:** el catálogo de 36 productos, un boletín real cargado dos veces sin duplicar y el histórico mensual del DANE (767.541 precios) en BigQuery, con las equivalencias que unen ambos.
**Duración:** 40–60 minutos. **Costo:** USD 0 (cargas por lotes gratuitas; pocos MB almacenados).

**Resultados de aprendizaje:**
- Cargar datos a BigQuery desde CSV, desde un lector en Python y desde Cloud Storage.
- Demostrar la idempotencia de una carga con MERGE.
- Diagnosticar y corregir problemas de calidad en datos públicos reales.

---

## Paso 0. Variables

```bash
source ~/radar-canasta/env.sh && source .venv/bin/activate
echo $PROJECT_ID
```

## Paso 1. Cargar el catálogo de productos

```bash
bq load --replace --source_format=CSV --skip_leading_rows=1 \
  $PROJECT_ID:radar_plata.catalogo_productos data/catalogo_productos.csv

bq query --use_legacy_sql=false \
  'SELECT grupo_iva, COUNT(*) AS productos FROM radar_plata.catalogo_productos GROUP BY grupo_iva'
```

**Debes ver:** `propuesta 10`, `control 3`, `otro 23`.

## Paso 2. Cargar un boletín real y comprobar que no se duplica

```bash
python scripts/cargar_boletin.py --proyecto $PROJECT_ID tests/fixtures/anex-SIPSADiario-30oct2026.xlsx
```

**Debes ver** el resumen del boletín (36 productos, 16 mercados), la copia cruda en `gs://<proyecto>-bronce/sipsa/diario/2026/2026-10-30.xlsx` y `Filas insertadas o actualizadas: 576`.

Ejecuta **el mismo comando una segunda vez** y cuenta:

```bash
bq query --use_legacy_sql=false \
  'SELECT COUNT(*) AS filas, COUNTIF(precio_kg IS NULL) AS no_disponibles
   FROM radar_plata.precios_diarios WHERE fecha = "2026-10-30"'
```

**Debes ver:** `filas = 576` y `no_disponibles = 150`. Esa es la evidencia de **cero duplicados** (objetivo de Persistencia).

## Paso 3. Guardar el histórico en la zona bronce

Cloud Shell tiene acceso al sitio del DANE:

```bash
BRONCE=gs://$PROJECT_ID-bronce/sipsa/historico
for URL in \
  https://www.dane.gov.co/files/investigaciones/agropecuario/sipsa/series-historicas/series-historicas-precios-mayoristas.xlsx \
  https://www.dane.gov.co/files/investigaciones/agropecuario/sipsa/series-historicas/series-historicas-precios-mayoristas-2018.xlsx \
  https://www.dane.gov.co/files/investigaciones/agropecuario/sipsa/series-historicas/series-historicas-precios-mayoristas-2019.xlsx \
  https://www.dane.gov.co/files/investigaciones/agropecuario/sipsa/series-historicas/series-historicas-precios-mayoristas-2020.xlsx \
  https://www.dane.gov.co/files/investigaciones/agropecuario/sipsa/series-historicas/series-historicas-precios-mayoristas-2021.xlsx \
  https://www.dane.gov.co/files/investigaciones/agropecuario/sipsa/series-historicas/series-historicas-precios-mayoristas-2022.xlsx \
  https://www.dane.gov.co/files/operaciones/SIPSA/anex-SIPSA-SerieHistoricaMayorista-Dic2023.xlsx \
  https://www.dane.gov.co/files/operaciones/SIPSA/anex-SIPSA-SerieHistoricaMayorista-2024.xlsx \
  https://www.dane.gov.co/files/operaciones/SIPSA/anex-SIPSA-SerieHistoricaMayorista-2025.xlsx \
  https://www.dane.gov.co/files/operaciones/SIPSA/anex-SIPSA-SerieHistoricaMayorista-2026.xlsx
do
  ARCHIVO=$(basename "$URL")
  curl -fsSL -o "/tmp/$ARCHIVO" "$URL" && gcloud storage cp "/tmp/$ARCHIVO" "$BRONCE/$ARCHIVO" \
    && echo "OK  $ARCHIVO" || echo "FALLÓ  $ARCHIVO"
done
gcloud storage ls -l $BRONCE
```

**Debes ver** 10 líneas `OK` y los 10 archivos en el bucket.

## Paso 4. Cargar el histórico a BigQuery

```bash
python scripts/cargar_historico.py --proyecto $PROJECT_ID --solo-validar   # primero solo revisa
python scripts/cargar_historico.py --proyecto $PROJECT_ID                  # luego carga

bq query --use_legacy_sql=false \
  'SELECT EXTRACT(YEAR FROM fecha) AS anio, COUNT(*) AS filas,
          COUNT(DISTINCT producto) AS productos, COUNT(DISTINCT mercado) AS mercados
   FROM radar_plata.precios_mensuales GROUP BY anio ORDER BY anio'
```

**Debes ver** 14 años (2013–2026), ~350 productos y ~80 mercados por año, y en total **767.541 filas**. La validación reporta 0 precios rechazados y 8 duplicados depurados.

## Paso 5. Cargar las equivalencias y comprobar la serie de los 36 productos

```bash
for T in equivalencias_productos equivalencias_mercados; do
  bq load --replace --source_format=CSV --skip_leading_rows=1 \
    $PROJECT_ID:radar_plata.$T data/$T.csv
done

bq query --use_legacy_sql=false \
  'SELECT COUNT(DISTINCT producto) AS productos, COUNT(DISTINCT fecha) AS meses
   FROM radar_oro.v_serie_mensual'
```

**Debes ver:** `productos = 36` y `meses = 166`. Sin las equivalencias, 13 productos quedarían sin historia.

## Problemas frecuentes

| Síntoma | Causa y solución |
| --- | --- |
| `FALLÓ` en la descarga de un archivo | El sitio del DANE a veces corta conexiones. Vuelve a ejecutar el bloque: los archivos existentes se sobrescriben sin duplicar. |
| `Not found: Table radar_plata.equivalencias_*` | Falta aplicar Terraform del Despliegue 01, o la tabla se creó con otro esquema. Repite `terraform apply`. |
| Columna «Fuente» no reconocida | Versión anterior del lector. Actualiza el repositorio (`git pull`). |
| `Access Denied` al cargar | La cuenta con la que trabajas en Cloud Shell debe tener permisos de BigQuery en el proyecto (Propietario). |

## Evidencias para el documento

1. La consulta del Paso 2 con `576` filas tras dos cargas.
2. **BigQuery → radar_plata.precios_diarios → Detalles**, con la partición por `fecha` y el agrupamiento por `producto` y `mercado`.
3. El resumen por año del Paso 4.

## Limpieza

No hay recursos encendidos. Los archivos de bronce pasan solos a clases más baratas por el ciclo de vida.

## Conclusión

Guardar el crudo antes de procesar y cargar con MERGE hace que cualquier paso se pueda repetir sin miedo: esa propiedad es la que después permite que Pub/Sub reintente mensajes sin duplicar datos.
