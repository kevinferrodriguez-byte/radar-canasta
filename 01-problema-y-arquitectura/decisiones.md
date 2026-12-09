# 01 · Decisiones — Problema y arquitectura

> **Objetivo del módulo:** entender qué problema resuelve Radar Canasta, qué metas se fijaron y por qué la arquitectura es serverless y orientada a eventos. Cada decisión está registrada como un ADR con sus alternativas y su criterio de costo.

## 1. El problema

Comprar comida es la decisión económica más frecuente de una familia colombiana, y hoy se toma a ciegas. Cuatro hechos lo hacen urgente:

1. **Los alimentos empujan la inflación.** En septiembre de 2026 la inflación anual llegó a 6,29 %; los alimentos subieron 6,74 % anual y 0,78 % en el mes. El tomate subió 10,47 % en un mes y la papa acumula 78,24 % en doce meses.
2. **Un posible IVA a los productos de la plaza.** La Ley de Rescate Económico (radicada el 4 de noviembre de 2026) propone gravar al 19 % productos como tomate, cebolla, pepino, hortalizas, coco, banano y cítricos. Diez de los 36 productos del boletín diario están en la lista; papa negra, papa criolla y yuca quedan por fuera y sirven como **grupo de control**.
3. **El clima añade volatilidad.** El 8 de octubre de 2026 el Ideam declaró El Niño, con 83 % de probabilidad de intensidad fuerte hasta marzo de 2027.
4. **La información oficial existe, pero no llega a tiempo ni en un formato útil.** El SIPSA del DANE publica cada día hábil precios mayoristas de 36 productos en 11 a 16 centrales de abastos, pero:
   - el servicio web es **SOAP 1.2 sobre Java 1.6 y WebLogic 11**, y algunos métodos solo devuelven registros no consultados (no se puede reprocesar);
   - el anexo en Excel pone cada mercado en dos columnas, mezcla filas de grupo con filas de producto y marca variedades con asteriscos;
   - el 26 % de los precios llega como «n.d.» y un boletín llegó con la fecha mal escrita («11 denoviembre de 2026»);
   - no hay historia consolidada, ni pronóstico, ni aviso.

## 2. La solución

Una **arquitectura serverless orientada a eventos con API Gateway como único punto de entrada**. La carga llega en una ráfaga diaria y las consultas son esporádicas: con servicios que escalan a cero, el sistema solo consume recursos cuando trabaja. Combina cinco patrones:

| Patrón | Cómo se aplica |
| --- | --- |
| **Capa anticorrupción** | Un único Job habla con el DANE: descarga el anexo, lo guarda crudo y publica un evento JSON interno. El resto del sistema nunca ve el formato del DANE. |
| **Orientada a eventos** | Cada etapa publica en Pub/Sub y la siguiente reacciona, con reintentos y dead-letter. Ningún servicio espera a otro. |
| **Lakehouse por capas** | Bronce (archivos crudos en Cloud Storage), plata (precios limpios en BigQuery) y oro (series, modelo, pronósticos y vistas). |
| **Inferencia por lotes** | Los pronósticos se calculan con BigQuery ML y se guardan; una consulta programada los regenera cada mes. |
| **Capa de servicio con caché** | La API responde desde Firestore y solo consulta BigQuery si el dato no está o venció. |

## 3. Objetivos y metas

**Objetivo general:** diseñar e implementar Radar Canasta, una arquitectura serverless orientada a eventos en Google Cloud que integre de forma automática los precios mayoristas diarios del SIPSA para 36 productos, los compare con un pronóstico a uno, dos y tres meses y envíe alertas, con un costo dentro de la capa gratuita.

| Objetivo específico | Meta | Resultado |
| --- | --- | --- |
| Presentación e interacción (web, API, tablero) | p95 < 500 ms; alerta < 5 min tras la carga | 400 ms (30 concurrentes); 80 s |
| Lógica de negocio (4 componentes desacoplados) | ≥ 95 % de ejecuciones exitosas; datos en < 30 min; ningún lote perdido | Datos en BigQuery 12 s después de la descarga; reintentos y dead-letter activos |
| Persistencia (bronce, plata, oro y Firestore) | Cero duplicados; 100 % validado | 576 filas tras dos cargas del mismo boletín |
| Modelado e IA (ARIMA_PLUS) | Error mediano < 15 %; mejor que el ingenuo en ≥ 70 % | 11,7 %; mejor en 59 % de los casos (parcial) |
| Gobernanza (costo, seguridad, IaC) | < USD 5/mes; una cuenta por componente; Terraform | COP 0 facturado; 6 cuentas sin llaves; Terraform salvo 4 pasos manuales |

> [!NOTE]
> La primera entrega planteaba un pronóstico **semanal** a cuatro semanas. Al cargar el histórico se comprobó que el DANE lo publica **mensual** (166 meses, 2013–2026), así que el modelo se entrenó por meses con horizonte de 1 a 3 meses. Las alertas siguen siendo diarias (ADR-06).

## 4. Registro de decisiones de arquitectura (ADR)

El criterio dominante es **pagar solo por uso**. ADR-14 y ADR-15 surgieron durante la implementación.

| ID | Decisión | Alternativas | Justificación técnica y FinOps | Estado |
| --- | --- | --- | --- | --- |
| ADR-01 | Cloud Run: servicios para lo que reacciona a eventos y un **Cloud Run Job** para la ingesta | Compute Engine (MIG); GKE Autopilot | Una VM cobra encendida sin trabajo; GKE agrega clúster y manifiestos para 4 componentes pequeños. Cloud Run escala a cero y regala 2 millones de solicitudes al mes. | Implementado |
| ADR-02 | **Pub/Sub** con suscripciones push autenticadas y tópico **dead-letter** | HTTP encadenado; Cloud Tasks | Desacopla etapas con ritmos distintos. Reintentos de 10 s a 10 min; tras 5 intentos el mensaje va a dead-letter sin perder el lote. | Implementado |
| ADR-03 | Ingesta del **anexo en Excel** desde su URL pública; el crudo se guarda antes de procesar | SOAP del DANE; descarga manual | URL predecible (`anex-SIPSADiario-DDmesAAAA.xlsx`). El SOAP es legado y no permite reprocesar. | Implementado (ajustado) |
| ADR-04 | **BigQuery** (plata y oro), particionado por fecha y agrupado por producto y mercado | Cloud SQL; Bigtable | Consultas analíticas. Cloud SQL cobra 24 h; Bigtable tiene nodos fijos. BigQuery regala 10 GiB y 1 TiB de consultas al mes. | Implementado |
| ADR-05 | **Firestore** como capa de servicio y caché (cache-aside, 6 h) | Memorystore; BigQuery directo | BigQuery tarda segundos; Memorystore cobra capacidad reservada. En la prueba de carga el 100 % salió de la caché. | Implementado |
| ADR-06 | **BigQuery ML ARIMA_PLUS** mensual por producto y mercado, horizonte 1–3 meses, intervalo calibrado | Serie semanal; Vertex AI AutoML; TimesFM | El histórico es mensual. ARIMA_PLUS entrena en SQL donde están los datos (873 series en 23 s). Nivel 0,99 → 89,5 % de cobertura real. | Implementado (ajustado) |
| ADR-07 | **API Gateway** con OpenAPI y JWT de **Firebase Authentication** | Cloud Run público; Apigee | Punto de entrada único que valida tokens y oculta el backend. 2 millones de llamadas gratis. | Implementado |
| ADR-08 | Orquestación ligera: **Cloud Scheduler**, eventos y **consulta programada** mensual | Cloud Composer; Dataflow | Composer tiene costo fijo para un flujo diario; Dataflow es para grandes volúmenes. | Implementado |
| ADR-09 | **Terraform** con estado remoto en Cloud Storage | Consola y `gcloud` manual | Infraestructura versionada y recreable. Solo 4 pasos manuales. | Implementado |
| ADR-10 | **Cloud Build** con canario: pruebas → imagen → 0 % → humo → 10 % → 100 % | GitHub Actions; despliegue manual | Sin llaves exportadas. Si el humo falla, el canario vuelve a 0 % (ocurrió dos veces en pruebas). | Implementado |
| ADR-11 | **Una cuenta de servicio por componente**, roles mínimos, sin llaves; secretos en **Secret Manager** | Rol Editor; cuenta por defecto | La ingesta solo escribe en su bucket y publica en su tópico. Solo `rc-scheduler` y `rc-gateway` invocan servicios. | Implementado |
| ADR-12 | Todo en **us-central1** con presupuesto y alertas | southamerica-east1 | Capa gratuita de Cloud Storage en us-central1. La latencia extra no afecta un proceso diario. | Implementado |
| ADR-13 | Alertas por **Telegram Bot API** a un grupo | Correo SMTP; SMS | Gratis, llega al celular y se integra por HTTPS. | Implementado |
| ADR-14 | **Alerta sostenida:** fuera de rango en ≥ 3 de los últimos 5 boletines y en ≥ 2 mercados, agrupada por producto | Alertar cada precio fuera de rango | El 23 % de los precios diarios quedaba fuera del rango mensual. Exigir persistencia convierte cientos de avisos en un resumen de 10 a 15 productos. | Implementado (nuevo) |
| ADR-15 | **Una sola imagen** para los cuatro componentes; cada uno cambia el comando | Una imagen por servicio | Un build, un escaneo, una versión a la vez; simplifica el canario. | Implementado (nuevo) |

## 5. Stack por capas

| Capa | Servicio / tecnología | Función |
| --- | --- | --- |
| 1. Frontend | Página web (HTML, Chart.js, Firebase JS) servida por la API; Looker Studio; Telegram | Consulta diaria por perfiles, tablero analítico y alertas en el celular |
| 2. API Gateway | API Gateway + Firebase Authentication | Valida el JWT y llama a Cloud Run con su propia cuenta de servicio |
| 3. Backend | Python 3.12, Flask y Gunicorn en Cloud Run (api, procesamiento, alertas) y Cloud Run Job (ingesta) | Ingesta, validación y carga, alertas, consultas REST con caché |
| 4. Persistencia | Cloud Storage (bronce), BigQuery (plata y oro), Firestore | Crudos con ciclo de vida, precios y modelo, caché y resúmenes |
| 5. Mensajería | Pub/Sub, Cloud Scheduler, consulta programada de BigQuery | Eventos con reintentos, disparo diario, reentrenamiento mensual |
| 6. DevOps | Terraform, Docker, Cloud Build, Artifact Registry | IaC, CI/CD con canario, limpieza de imágenes |
| 7. IA | BigQuery ML ARIMA_PLUS | 873 series, pronóstico a 1–3 meses con intervalo calibrado |
| 8. Seguridad | Cloud IAM, Secret Manager, Firebase Auth | 6 cuentas de servicio, servicios privados, cero llaves |
| 9. Observabilidad | Cloud Logging y Cloud Monitoring | Logs JSON por componente, 3 alertas por correo, tablero de operación |

## 6. Diagrama de la solución

![Arquitectura desplegada](../docs/img/arquitectura.png)

```mermaid
flowchart TB
  subgraph Clientes
    W[Página web] ; L[Looker Studio] ; T[Telegram]
  end
  W -->|HTTPS + JWT| GW[API Gateway]
  GW -->|OIDC rc-gateway| API[Cloud Run api]
  API --> FS[(Firestore caché)]
  API -.si no está en caché.-> BQ[(BigQuery plata/oro)]
  L --> BQ
  SCH[Cloud Scheduler] --> J[Cloud Run Job ingesta]
  J --> GCS[(Cloud Storage bronce)]
  J --> PS1{{precios-crudos}} --> PRO[Cloud Run procesamiento] --> BQ
  PRO --> PS2{{pronosticos}} --> AL[Cloud Run alertas]
  AL --> T
  AL --> FS
  DANE[(DANE SIPSA)] -.anexo .xlsx.-> J
  CS[Consulta programada mensual] --> BQ
```

El diagrama se lee en dos franjas: arriba el **consumo síncrono** (web → API Gateway → api → caché → BigQuery) y abajo la **cadena diaria por eventos** (Scheduler → ingesta → Pub/Sub → procesamiento → Pub/Sub → alertas). Los dos tópicos son los únicos puntos de acoplamiento.

## 7. Seguridad desde el diseño

- **Seis cuentas de servicio** (`rc-ingesta`, `rc-procesamiento`, `rc-alertas`, `rc-api`, `rc-scheduler`, `rc-gateway`), cada una con los roles mínimos de su tarea y **ninguna llave descargada**.
- **Servicios privados:** ningún servicio de Cloud Run acepta llamadas anónimas; solo `rc-scheduler` (Scheduler y Pub/Sub) y `rc-gateway` (API Gateway) pueden invocarlos.
- **Secretos fuera del código:** el token del bot vive en Secret Manager; los correos y el chat de Telegram, en `terraform.tfvars`, que no se sube a Git.

## 8. Costos

El patrón de uso decide la arquitectura: una ráfaga diaria de minutos y consultas esporádicas. Todo lo elegido escala a cero o se cobra por uso, por eso el proyecto completo (incluido el entrenamiento de 873 modelos) quedó en la capa gratuita: **COP 0 facturado** (ver Decisiones 06).

## Referencias

- DANE. *Sistema de Información de Precios y Abastecimiento del Sector Agropecuario (SIPSA).* https://www.dane.gov.co/index.php/estadisticas-por-tema/agropecuario/sistema-de-informacion-de-precios-sipsa
- Google Cloud. *Cloud Run: escalado a cero y Jobs.* https://cloud.google.com/run/docs
- Google Cloud. *Architecture Framework: cost optimization.* https://cloud.google.com/architecture/framework/cost-optimization
- M. Nygard. *Documenting Architecture Decisions* (formato ADR).
