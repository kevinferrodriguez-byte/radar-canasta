# 06 · Decisiones — CI/CD con canario, observabilidad, desempeño y costos

> **Objetivo del módulo:** operar la solución como un producto: desplegar versiones nuevas sin riesgo, enterarse de los fallos antes que los usuarios, medir el desempeño bajo carga y demostrar con datos reales que el costo es cero.

## 1. Despliegue continuo con canario (ADR-09)

`cloudbuild.yaml` define un despliegue progresivo para los tres servicios (`api`, `alertas`, `procesamiento`) y actualiza el Job `ingesta`:

```mermaid
flowchart LR
  A[pytest<br/>32 pruebas] --> B[docker build]
  B --> C[push a<br/>Artifact Registry]
  C --> D[revisión nueva<br/>sin tráfico<br/>etiqueta canario]
  D --> E{humo /salud<br/>en el canario}
  E -- 200 --> F[10 % del tráfico]
  F --> G{humo en la<br/>URL principal}
  G -- 200 --> H[100 % a la<br/>revisión nueva]
  E -- falla --> X[build en error<br/>tráfico intacto]
  G -- falla --> Y[canario vuelve a 0 %<br/>build en error]
```

- Si las **pruebas** fallan, no se construye la imagen.
- La revisión nueva entra con `--no-traffic --tag canario`: tiene su propia URL (`https://canario---…`) y se prueba sin afectar a nadie.
- La prueba de humo usa un token OIDC de `rc-scheduler` (Cloud Build lo obtiene con `serviceAccountTokenCreator`), porque los servicios **no son públicos**.
- Si la prueba con 10 % falla, el script devuelve el tráfico al 0 % y termina en error (**reversión automática**).

La cuenta de Cloud Build recibe solo los roles necesarios (`infra/cloudbuild.tf`): `run.developer`, `run.invoker`, `artifactregistry.writer`, `logging.logWriter`, `iam.serviceAccountUser` sobre las cuentas de ejecución y `iam.serviceAccountTokenCreator` sobre `rc-scheduler`.

![Salida del despliegue canario](../docs/img/canario.png)

## 2. Observabilidad

| Señal | Implementación |
| --- | --- |
| **Registros** | JSON estructurado en cada componente: `componente`, `fecha` del boletín, filas o alertas procesadas, duración. Permiten seguir un boletín de punta a punta. |
| **Métricas** | Tablero «Radar Canasta - operación»: solicitudes, latencia p95, instancias activas y mensajes en dead-letter. |
| **Alertas** | Tres políticas con notificación por correo (`correo_alertas`): |

| Política | Condición |
| --- | --- |
| Radar Canasta - mensajes en dead-letter | Hay mensajes sin entregar en `dead-letter-revision` |
| Radar Canasta - errores 5xx en Cloud Run | Más de 3 respuestas 5xx en 5 minutos |
| Radar Canasta - ingesta diaria fallida | Una ejecución del Job `ingesta` termina en error |

Además, `tools/verificar_despliegue.sh` audita el estado completo del despliegue en modo solo lectura (servicios, Job, programador, dead-letter, secreto, BigQuery, reentrenamiento, gateway y monitoreo).

## 3. Desempeño

Prueba con `scripts/prueba_carga.py` contra API Gateway, con un usuario autenticado y una mezcla de las tres rutas:

| Escenario | Solicitudes/s | Éxito | p50 | p95 | p99 | Origen de los datos |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 600 solicitudes, 30 concurrentes | 111,5 | 100 % | 153 ms | **400 ms** | 915 ms | 500 caché, 100 Firestore |
| 1.500 solicitudes, 60 concurrentes | 172,0 | 100 % | 232 ms | 751 ms | 2.311 ms | 1.250 caché, 250 Firestore |

- Con 30 usuarios simultáneos se cumple la meta de **p95 < 500 ms**.
- Con 60 se responde el 100 %, pero la latencia sube mientras Cloud Run arranca instancias nuevas (arranque en frío).
- **Ninguna de las 2.100 solicitudes llegó a BigQuery**: la caché absorbió toda la carga.

![Salida de la prueba de carga](../docs/img/carga.png)

## 4. Costos (FinOps)

Consumo medido en el proyecto del 1 de noviembre al 8 de diciembre de 2026 (incluye la carga del histórico de 14 años, el entrenamiento de 873 modelos y las pruebas de carga):

| Servicio | Consumo medido | Capa gratuita mensual | Costo |
| --- | --- | --- | --- |
| BigQuery: consultas | 139 consultas y MERGE; 3,19 GiB facturados | 1 TiB | USD 0 |
| BigQuery ML (ARIMA_PLUS) | 2 entrenamientos; 0,18 GiB | 10 GiB de creación de modelos | USD 0 |
| BigQuery: cargas | 40 cargas | Las cargas por lotes no se cobran | USD 0 |
| Cloud Build | 7 builds; 14,6 minutos | 2.500 minutos | USD 0 |
| Artifact Registry | 198 MB | 0,5 GB | USD 0 |
| Cloud Storage | ~34 MiB | 5 GB | USD 0 |
| Cloud Run, Pub/Sub, Firestore, Scheduler, Secret Manager, API Gateway | Ejecuciones diarias, ~25 boletines, 2.100 solicitudes de prueba | Cuotas gratuitas de cada servicio | USD 0 |
| **Total** | | | **COP 0 (informe de facturación)** |

El informe de facturación de la cuenta vinculada registra **COP 0** del 1 al 8 de diciembre de 2026 y un previsto de COP 0 para el mes.

![Informe de facturación: COP 0](../docs/img/costos.png)

**Medidas de control:**
- Presupuesto de USD 10 con alertas al 1 %, 50 %, 90 % y 100 %.
- Limpieza automática de Artifact Registry: conserva 3 imágenes y borra las de más de 14 días.
- Ciclo de vida en Cloud Storage.
- Tope de bytes facturados en cada consulta de la API y de alertas.
- Máximo de instancias por servicio y escalado a cero.

Sin la capa gratuita, a precio de lista, todo el período costaría menos de **USD 0,10**.

## Referencias

- Google Cloud. *Rollouts graduales y etiquetas de revisión en Cloud Run.* https://cloud.google.com/run/docs/rollouts-rollbacks-traffic-migration
- Google Cloud. *Cloud Build: compilación y despliegue en Cloud Run.* https://cloud.google.com/build/docs/deploying-builds/deploy-cloud-run
- Google Cloud. *Cloud Monitoring: políticas de alertas.* https://cloud.google.com/monitoring/alerts
- Google Cloud. *INFORMATION_SCHEMA.JOBS.* https://cloud.google.com/bigquery/docs/information-schema-jobs
- Google Cloud. *Capa gratuita de Google Cloud.* https://cloud.google.com/free
