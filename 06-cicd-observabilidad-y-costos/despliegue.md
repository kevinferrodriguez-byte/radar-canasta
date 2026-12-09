# 06 · Despliegue — Canario, monitoreo, prueba de carga, costos y limpieza

**Resultado:** una versión nueva desplegada con canario y reversión automática, tres políticas de alerta por correo, la prueba de carga de la API con sus percentiles, el consumo real del proyecto medido frente a la capa gratuita y el procedimiento para destruir todo.
**Duración:** 60 minutos. **Costo:** USD 0 (Cloud Build dentro de los 2.500 minutos gratuitos; la prueba de carga se sirve desde la caché).

**Resultados de aprendizaje:**
- Desplegar sin interrupciones con revisiones etiquetadas y división de tráfico.
- Configurar alertas que avisen antes que los usuarios.
- Medir latencia y costo con datos, no con supuestos.

---

## Paso 0. Variables

```bash
source ~/radar-canasta/env.sh
export GW="https://$(gcloud api-gateway gateways describe radar-canasta --location $REGION --format='value(defaultHostname)')"
```

## Paso 1. Permisos de Cloud Build y canales de alerta

Agrega tu correo a `infra/terraform.tfvars` (puedes poner varios separados por coma):

```hcl
correo_alertas = "tu_correo@ejemplo.com"
```

```bash
cd ~/radar-canasta/infra
terraform plan -out plan.tfplan    # roles de Cloud Build, canal de correo, 3 políticas y el tablero de operación
terraform apply plan.tfplan
cd ..
```

Google envía un correo para **verificar el canal**; ábrelo y confirma.

```bash
gcloud alpha monitoring policies list --format="table(displayName, enabled)" --filter="displayName~'Radar Canasta'"
```

**Debes ver** las tres políticas habilitadas: dead-letter, errores 5xx e ingesta fallida.

## Paso 2. Desplegar una versión nueva con canario

Haz un cambio visible y pequeño (por ejemplo, un texto de la portada en `servicios/web/index.html`) y lanza el build:

```bash
gcloud builds submit --config cloudbuild.yaml .
```

**Debes ver**, para `api`, `alertas` y `procesamiento`:

```text
=== api: revisión nueva sin tráfico
Prueba de humo https://canario---api-...run.app (audiencia ...): HTTP 200
=== api: 10 % del tráfico al canario
Prueba de humo https://api-...run.app (audiencia ...): HTTP 200
=== api: 100 % del tráfico a la revisión nueva
...
Despliegue completo: us-central1-docker.pkg.dev/.../radar/app:<BUILD_ID>
```

Comprueba la distribución del tráfico:

```bash
gcloud run services describe api --region $REGION --format="yaml(status.traffic)"
```

> [!TIP]
> Para ver la reversión en acción, despliega a propósito una versión cuyo `/salud` responda 500: el build termina en error y el tráfico queda en la revisión anterior.

## Paso 3. Prueba de carga

Obtén un token (pide correo y contraseña del usuario de prueba sin mostrarla) y lanza los dos escenarios:

```bash
export TOKEN=$(python scripts/token_firebase.py --api-key TU_CLAVE_WEB)
python scripts/prueba_carga.py --url $GW --solicitudes 600  --concurrencia 30
python scripts/prueba_carga.py --url $GW --solicitudes 1500 --concurrencia 60
```

**Resultados obtenidos** (8 dic 2026):

| Escenario | Solicitudes/s | p95 | p99 | Éxito |
| --- | ---: | ---: | ---: | ---: |
| 600 / 30 concurrentes | 111,5 | 400 ms | 915 ms | 100 % |
| 1.500 / 60 concurrentes | 172,0 | 751 ms | 2.311 ms | 100 % |

Mientras corre, abre **Monitoring → Paneles → Radar Canasta - operación** y observa las instancias activas de `api`.

## Paso 4. Medir el consumo real

**BigQuery** (consultas, MERGE, cargas y entrenamientos desde el inicio del proyecto):

```bash
bq query --use_legacy_sql=false --location=us-central1 '
SELECT job_type, statement_type, COUNT(*) AS trabajos,
       ROUND(SUM(total_bytes_billed) / POW(1024, 3), 2) AS gib_facturados
FROM `region-us-central1`.INFORMATION_SCHEMA.JOBS_BY_PROJECT
WHERE creation_time >= "2026-11-01"
GROUP BY 1, 2 ORDER BY gib_facturados DESC'
```

**Cloud Build** (minutos de compilación):

```bash
gcloud builds list --region=global --limit=50 --format="value(id,createTime,startTime,finishTime,status)"
```

**Artifact Registry y Cloud Storage** (almacenamiento):

```bash
gcloud artifacts repositories describe radar --location $REGION --format="value(sizeBytes)"
gcloud storage ls   # lista los buckets del proyecto
gcloud storage du --summarize --readable-sizes gs://$PROJECT_ID-bronce
```

Compara cada valor con la capa gratuita (tabla del [Decisiones 06](./decisiones.md#4-costos-finops)). Por último, abre **Facturación → Informes**, filtra por el proyecto y agrupa por servicio.

## Paso 5. Auditar el despliegue completo

```bash
bash tools/verificar_despliegue.sh
```

El script solo lee: revisa servicios y tráfico, el Job y el programador, la dead-letter, el secreto, BigQuery y el reentrenamiento, la seguridad del gateway (200 / 401) y las políticas de monitoreo. Termina con «Todo en orden» o con el número de verificaciones que tienen problemas.

## Problemas frecuentes

| Síntoma | Causa y solución |
| --- | --- |
| `PERMISSION_DENIED: iam.serviceAccounts.actAs` en el build | Faltan los roles de `infra/cloudbuild.tf`. Ejecuta el Paso 1. Si tu proyecto usa otra cuenta de build, ponla en `cuenta_build`. |
| La prueba de humo responde 401/403 | La cuenta de build no puede firmar como `rc-scheduler` (`serviceAccountTokenCreator`); espera la propagación de IAM y repite. |
| El build se corta en `pruebas` | Una prueba falló: ejecuta `python -m pytest -q` en Cloud Shell y corrige antes de volver a lanzar. |
| No llegan correos de alerta | El canal no se verificó. Revisa **Monitoring → Alertas → Canales de notificación**. |
| p99 alto en la primera corrida | Arranque en frío de instancias nuevas. Repite la prueba: con instancias calientes baja. |

## Evidencias para el documento

1. La salida del build con las pruebas de humo y el paso a 100 %.
2. La lista de políticas de monitoreo.
3. La salida de `prueba_carga.py` en ambos escenarios.
4. La consulta de consumo y el informe de facturación (COP 0).
5. La salida de `tools/verificar_despliegue.sh`.

## Limpieza

Al terminar el curso, para no dejar recursos:

```bash
cd ~/radar-canasta/infra
terraform destroy          # borra servicios, Pub/Sub, BigQuery, gateway, secretos, cuentas y monitoreo
```

> [!CAUTION]
> `terraform destroy` borra los datasets con 14 años de historia y los modelos entrenados. El bucket del estado de Terraform y el proyecto no se borran: hazlo en **IAM y administración → Configuración → Cerrar** si ya no lo necesitas. El tablero de Looker Studio y la configuración de Firebase se eliminan desde sus propias consolas.

## Conclusión

Un despliegue canario, tres alertas bien elegidas y una caché delante del almacén analítico bastan para operar con confianza: la versión nueva se prueba antes de recibir usuarios, los fallos llegan al correo y la carga real cuesta cero.
