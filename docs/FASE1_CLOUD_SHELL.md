# Fase 1 — Base del proyecto en Cloud Shell

**Resultado:** al terminar tendrán creada toda la infraestructura base con Terraform y un boletín real del SIPSA cargado en BigQuery, sin duplicados. **Tiempo estimado:** 1 a 1,5 horas.

**Requisitos:** un proyecto de Google Cloud con facturación activa (créditos del curso o prueba gratuita) en el que tengan el rol de Propietario (Owner).

---

## 1. Abrir Cloud Shell y subir el código

1. Entren a [console.cloud.google.com](https://console.cloud.google.com) y seleccionen su proyecto en la parte superior.
2. Abran Cloud Shell con el ícono `>_` (arriba a la derecha).
3. En la barra de Cloud Shell: menú **⋮ → Subir** y elijan `radar-canasta.zip`.
4. Descompriman y entren a la carpeta:

```bash
unzip -o radar-canasta.zip && cd radar-canasta
export PROJECT_ID=$(gcloud config get-value project)
echo $PROJECT_ID   # debe mostrar el ID de su proyecto
```

> Si `echo` sale vacío, ejecuten `gcloud projects list` y luego `export PROJECT_ID=su-id`.

## 2. Probar el código antes de desplegar

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -q -r requirements.txt
python -m pytest -q
```

**Deben ver:** `12 passed`. Estas pruebas leen un boletín real del DANE y comprueban 36 productos, 16 mercados, 576 registros y 150 precios «n.d.» convertidos en nulos.

## 3. Preparar el proyecto para Terraform

```bash
bash scripts/00_preparar_proyecto.sh $PROJECT_ID
```

Este script verifica que haya facturación, activa las APIs mínimas, crea el bucket donde Terraform guarda su estado (`<proyecto>-tfstate`) y genera `infra/backend.hcl` e `infra/terraform.tfvars`.

## 4. Crear la infraestructura con Terraform

Cloud Shell ya no trae Terraform instalado. Si `terraform version` responde con instrucciones de instalación, instálenlo una sola vez en la carpeta personal (así sobrevive entre sesiones):

```bash
TF_VERSION=1.9.8
mkdir -p ~/bin
curl -fsSLo /tmp/terraform.zip https://releases.hashicorp.com/terraform/${TF_VERSION}/terraform_${TF_VERSION}_linux_amd64.zip
unzip -o /tmp/terraform.zip terraform -d ~/bin && rm /tmp/terraform.zip
grep -q 'HOME/bin' ~/.bashrc || echo 'export PATH="$HOME/bin:$PATH"' >> ~/.bashrc
export PATH="$HOME/bin:$PATH" && hash -r
terraform version
```

```bash
cd infra
terraform version                       # debe ser 1.5 o superior
terraform init -backend-config=backend.hcl
terraform validate                      # debe decir: Success! The configuration is valid.
terraform plan -out tfplan              # revisen el resumen: "Plan: N to add, 0 to change, 0 to destroy"
terraform apply tfplan
cd ..
```

**Qué se crea:**

| Recurso | Para qué sirve |
| --- | --- |
| 20 APIs activadas | Cloud Run, Pub/Sub, BigQuery, Firestore, API Gateway, etc. |
| 5 cuentas de servicio (`rc-ingesta`, `rc-procesamiento`, `rc-alertas`, `rc-api`, `rc-scheduler`) | Una por componente, con permisos mínimos (ADR-11) |
| Bucket `<proyecto>-bronce` | Zona bronce: archivos crudos, con ciclo de vida a Nearline (30 días) y Coldline (90 días) |
| Datasets `radar_plata` y `radar_oro` | Tabla `precios_diarios` (particionada por fecha), catálogo y vistas semanal y «Canasta IVA» |
| Tópicos `precios-crudos`, `pronosticos` y `dead-letter` | Mensajería entre componentes |
| Repositorio `radar` en Artifact Registry | Imágenes de los componentes, con limpieza automática |
| Firestore `(default)` | Capa de servicio y caché |

**Si algo falla:**

- *"API ... has not been used in project ... or it is disabled"*: las APIs recién activadas tardan unos minutos en propagarse. Esperen 2 minutos y repitan `terraform plan -out tfplan && terraform apply tfplan`.
- *Firestore ya existe en el proyecto*: impórtenlo y repitan el apply:
  `terraform import google_firestore_database.default "projects/$PROJECT_ID/databases/(default)"`
- Cualquier otro error: copien el mensaje completo y me lo envían.

## 5. Cargar el catálogo de productos

```bash
bq load --replace --source_format=CSV --skip_leading_rows=1 \
  $PROJECT_ID:radar_plata.catalogo_productos data/catalogo_productos.csv
```

El catálogo clasifica los 36 productos del boletín en tres grupos frente a la propuesta de IVA: `propuesta` (10), `control` (3) y `otro` (23).

## 6. Cargar un boletín real y probar que no se duplica

```bash
python scripts/cargar_boletin.py --proyecto $PROJECT_ID tests/fixtures/anex-SIPSADiario-30oct2026.xlsx
```

**Deben ver** el resumen del boletín, la ruta de la copia cruda en `gs://<proyecto>-bronce/sipsa/diario/2026/2026-10-30.xlsx` y `Filas insertadas o actualizadas ...: 576`.

Ejecuten **el mismo comando una segunda vez** y luego cuenten las filas:

```bash
bq query --use_legacy_sql=false \
  "SELECT COUNT(*) AS filas, COUNTIF(precio_kg IS NULL) AS no_disponibles FROM radar_plata.precios_diarios"
```

**Deben ver** `filas = 576` y `no_disponibles = 150`. Esto demuestra la carga idempotente del objetivo de *Persistencia y Datos*: el MERGE actualiza en lugar de duplicar.

## 7. Guardar el histórico en la zona bronce

Cloud Shell sí tiene acceso al sitio del DANE. Este bloque descarga las series históricas de precios mayoristas (2013–2026) y las guarda en el bucket:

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

**Cargar el histórico a BigQuery.** Los archivos traen precios promedio **mensuales** (fecha = día 1 de cada mes), en dos formatos: una hoja por mes hasta 2022 y una hoja por año desde 2023. El parser reconoce ambos por el nombre de las columnas.

```bash
cd infra && terraform plan -out tfplan && terraform apply tfplan && cd ..   # crea radar_plata.precios_mensuales
python scripts/cargar_historico.py --proyecto $PROJECT_ID --solo-validar    # primero solo revisa
python scripts/cargar_historico.py --proyecto $PROJECT_ID                   # luego carga
bq query --use_legacy_sql=false \
  "SELECT EXTRACT(YEAR FROM fecha) AS anio, COUNT(*) AS filas, COUNT(DISTINCT producto) AS productos, COUNT(DISTINCT mercado) AS mercados FROM radar_plata.precios_mensuales GROUP BY anio ORDER BY anio"
```

## 8. Presupuesto con alerta desde el primer centavo

Si no administran la cuenta de facturación (es lo normal con créditos educativos), créenlo desde la consola:

1. **Facturación → Presupuestos y alertas → Crear presupuesto.**
2. Alcance: solo este proyecto. Monto: USD 10 al mes.
3. Umbrales de alerta: **1 %, 50 %, 90 % y 100 %** del monto real.
4. Guardar. Las alertas llegan al correo de los administradores de facturación.

> Si sí la administran, pueden hacerlo con Terraform: en `infra/terraform.tfvars` pongan `crear_presupuesto = true` y el `billing_account_id` (lo ven con `gcloud billing accounts list`), y repitan el plan y el apply.

## 9. Evidencias para el documento

Tomen capturas de:

1. La salida de `terraform apply` con el resumen de recursos creados.
2. **IAM → Cuentas de servicio** mostrando las 5 cuentas `rc-*`.
3. **BigQuery → radar_plata.precios_diarios → Detalles**, donde se ve la partición por `fecha` y el agrupamiento por `producto` y `mercado`.
4. La consulta del paso 6 con `576` filas tras dos cargas.
5. **Cloud Storage → bucket bronce → Ciclo de vida**.
6. El presupuesto creado.

## ¿Esto genera costos?

No de forma significativa. En esta fase no queda nada encendido: los buckets y tablas pesan unos pocos megabytes y las consultas de prueba escanean kilobytes, todo dentro de la capa gratuita. Lo único con costo mínimo es el paso a Nearline y Coldline de archivos de más de 30 días, del orden de centavos al año.
