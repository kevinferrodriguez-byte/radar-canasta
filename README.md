# Radar Canasta — Alertas tempranas de precios de alimentos en Google Cloud

Repositorio del proyecto final del curso **Computación en la Nube** (Maestría en Inteligencia Artificial y Ciencia de Datos, Universidad Autónoma de Occidente). **Grupo 2:** Angie Tatiana Rodríguez Duque y Kevin Fernando Rodríguez Duque. **Docente:** Juan Guillermo Gómez Torres.

Radar Canasta le dice a un hogar o a un tendero, antes de ir a la plaza, qué alimentos están subiendo o bajando de precio más de lo normal, cuánto cuestan hoy en pesos y cuánto se espera que cuesten en los próximos tres meses. Usa los datos oficiales del **DANE (SIPSA)** y una arquitectura **serverless orientada a eventos** que está desplegada y funcionando en Google Cloud: cada día hábil descarga el boletín, lo carga en BigQuery, lo compara con un pronóstico de BigQuery ML y envía las alertas a Telegram sin intervención humana.

El proyecto está organizado en **6 módulos**, cada uno con un documento de **decisiones** (`decisiones.md`), que explica por qué se construyó así, y una **guía de despliegue** (`despliegue.md`) para reproducirlo paso a paso desde **Google Cloud Shell**, sin instalar nada en el computador. La especificación del sistema está en [`especificacion.md`](especificacion.md) y el diseño de la interfaz en [`diseno-visual.md`](diseno-visual.md).

| Enlace | Dirección |
| --- | --- |
| Página web y API | https://radar-canasta-4f3cgc7y.uc.gateway.dev |
| Tablero analítico (Looker Studio) | https://lookerstudio.google.com/reporting/e48174c9-ae31-4f7a-a8db-a0dbe240e63b |
| Alertas | Grupo de Telegram «Radar Canasta» (bot `@radar_canasta_uao_bot`) |
| Documento final | [`docs/Radar_Canasta_Proyecto_Final.pdf`](docs/Radar_Canasta_Proyecto_Final.pdf) |

![Arquitectura de Radar Canasta](docs/img/arquitectura.png)

## Estructura del Repositorio

```
radar-canasta/
├── README.md                         # Guía general, mapa del proyecto y reglas de control de costos
├── especificacion.md                 # Especificación: problema, usuarios, historias, restricciones, calidad y arquitectura
├── diseno-visual.md                  # Diseño de la página web y del tablero (tokens UAO/DANE + componentes y estados)
├── 01-problema-y-arquitectura/
│   ├── decisiones.md                 # Decisiones 01: problema, objetivos, 15 ADRs, stack y diagrama de la solución
│   └── despliegue.md                 # Despliegue 01: proyecto, Terraform con estado remoto y presupuesto con alertas
├── 02-ingesta-y-almacenamiento/
│   ├── decisiones.md                 # Decisiones 02: fuente SIPSA, lakehouse bronce/plata/oro, carga idempotente y calidad
│   └── despliegue.md                 # Despliegue 02: catálogo, boletín diario sin duplicados e histórico 2013–2026
├── 03-modelo-pronostico-bigquery-ml/
│   ├── decisiones.md                 # Decisiones 03: ARIMA_PLUS, evaluación contra líneas base y calibración del rango
│   └── despliegue.md                 # Despliegue 03: serie de entrenamiento, evaluación, modelo final y pronósticos
├── 04-automatizacion-eventos-y-alertas/
│   ├── decisiones.md                 # Decisiones 04: Scheduler, Pub/Sub con dead-letter, alerta sostenida y Telegram
│   └── despliegue.md                 # Despliegue 04: secreto del bot, imagen, servicios en Cloud Run y cadena de punta a punta
├── 05-api-web-y-tablero/
│   ├── decisiones.md                 # Decisiones 05: API Gateway + Firebase, caché en Firestore, web y Looker Studio
│   └── despliegue.md                 # Despliegue 05: Firebase Auth, API, página web, vista en pesos y tablero de 3 páginas
├── 06-cicd-observabilidad-y-costos/
│   ├── decisiones.md                 # Decisiones 06: canario con Cloud Build, monitoreo, prueba de carga y FinOps
│   └── despliegue.md                 # Despliegue 06: despliegue canario, alertas de monitoreo, carga, costos y limpieza
├── radar_canasta/                    # Código compartido: lectores del boletín diario e histórico y carga a BigQuery
├── servicios/                        # Componentes desplegados en Cloud Run
│   ├── ingesta.py                    # Cloud Run Job: descarga el boletín del DANE a la zona bronce
│   ├── procesamiento.py              # Servicio: valida y carga en BigQuery con MERGE (idempotente)
│   ├── alertas.py                    # Servicio: alertas sostenidas → Telegram y Firestore
│   ├── api.py                        # Servicio: API REST con caché y la página web
│   └── web/                          # Página web (HTML, CSS y JS en un solo archivo) e imágenes
├── sql/                              # BigQuery ML: 10 serie → 20/30 evaluación → 40 modelo → 50 pronósticos → 60 mensual
├── infra/                            # Terraform: APIs, IAM, almacenamiento, eventos, Cloud Run, API Gateway, monitoreo
├── scripts/                          # Preparación del proyecto, cargas manuales, token de Firebase y prueba de carga
├── data/                             # Catálogo de 36 productos (grupo frente al IVA) y tablas de equivalencias
├── tests/                            # 32 pruebas con pytest (incluye un boletín real del DANE como fixture)
├── docs/                             # Documento final (PDF) e imágenes de evidencia
├── tools/
│   └── verificar_despliegue.sh       # Auditoría de solo lectura del despliegue (no crea ni modifica recursos)
├── Dockerfile                        # Una sola imagen para los cuatro componentes (ADR-15)
├── cloudbuild.yaml                   # CI/CD: pruebas → imagen → canario 0 % → humo → 10 % → 100 %
└── requirements.txt                  # Dependencias para las pruebas locales
```

Cada carpeta de módulo contiene dos archivos:

- **`decisiones.md`:** el porqué. Explica el problema que resuelve el módulo, las decisiones de arquitectura (ADR) que lo sostienen, las alternativas descartadas, diagramas en Mermaid, resultados medidos y su efecto en costos.
- **`despliegue.md`:** el cómo. Guía paso a paso en Cloud Shell (`gcloud`, `bq`, `terraform`) con lo que se debe ver en cada paso, las evidencias para el documento, problemas frecuentes y su solución, y el costo del módulo.

## Mapa del Proyecto

| Módulo | Tema | Enfoque principal | Estado |
| --- | --- | --- | --- |
| 01 | Problema y arquitectura | Problema del SIPSA, objetivos y metas, 15 ADRs, stack por capas, Terraform con estado remoto y presupuesto | ✅ Desplegado ([Decisiones](01-problema-y-arquitectura/decisiones.md) \| [Despliegue](01-problema-y-arquitectura/despliegue.md)) |
| 02 | Ingesta y almacenamiento | Anexo diario y series históricas del DANE, zona bronce con ciclo de vida, BigQuery particionado, MERGE idempotente, equivalencias | ✅ Desplegado ([Decisiones](02-ingesta-y-almacenamiento/decisiones.md) \| [Despliegue](02-ingesta-y-almacenamiento/despliegue.md)) |
| 03 | Modelo de pronóstico | BigQuery ML ARIMA_PLUS (873 series), evaluación contra líneas base, calibración del intervalo y reentrenamiento mensual | ✅ Desplegado ([Decisiones](03-modelo-pronostico-bigquery-ml/decisiones.md) \| [Despliegue](03-modelo-pronostico-bigquery-ml/despliegue.md)) |
| 04 | Automatización y alertas | Cloud Scheduler, Cloud Run Job y servicios, Pub/Sub con dead-letter, alerta sostenida, Telegram y Secret Manager | ✅ Desplegado ([Decisiones](04-automatizacion-eventos-y-alertas/decisiones.md) \| [Despliegue](04-automatizacion-eventos-y-alertas/despliegue.md)) |
| 05 | API, web y tablero | API Gateway con JWT de Firebase, caché en Firestore, página web por perfiles de usuario, precios en pesos y Looker Studio | ✅ Desplegado ([Decisiones](05-api-web-y-tablero/decisiones.md) \| [Despliegue](05-api-web-y-tablero/despliegue.md)) |
| 06 | CI/CD, observabilidad y costos | Despliegue canario con Cloud Build, Cloud Monitoring, prueba de carga, consumo medido y limpieza | ✅ Desplegado ([Decisiones](06-cicd-observabilidad-y-costos/decisiones.md) \| [Despliegue](06-cicd-observabilidad-y-costos/despliegue.md)) |

### Resultados principales

| Meta | Resultado |
| --- | --- |
| Alerta en menos de 5 minutos tras la carga del boletín | **80 s** de la descarga al mensaje en Telegram |
| Latencia p95 de la API menor a 500 ms | **400 ms** con 30 usuarios simultáneos (100 % de éxito) |
| Cero duplicados | 576 filas tras cargar dos veces el mismo boletín |
| Error mediano del pronóstico menor a 15 % | **11,7 %** (horizonte de 1 a 3 meses) |
| Mejor que el método ingenuo | En los 12 horizontes en promedio; en el 59 % de los casos y en 22 de 36 productos |
| Costo mensual menor a USD 5 | **COP 0** facturado (todo dentro de la capa gratuita) |

## Requisitos Previos

Todo se ejecuta desde el navegador:

- **Navegador web moderno:** Chrome, Edge, Firefox o Safari.
- **Proyecto de Google Cloud** con facturación activa (créditos educativos o prueba gratuita) y rol de Propietario. Si la cuenta de facturación la administra otra persona, el presupuesto se crea desde la consola (Despliegue 01).
- **Google Cloud Shell:** trae `gcloud`, `bq`, `git`, `docker` y Python 3. Terraform se instala una sola vez en `~/bin` (Despliegue 01, paso 4).
- **Cuenta de Telegram** para crear el bot de alertas (Despliegue 04) y **un proyecto de Firebase** sobre el mismo proyecto de Google Cloud para el inicio de sesión de la web (Despliegue 05).

> [!IMPORTANT]
> Los módulos se hacen en orden: cada uno usa lo que creó el anterior. Todo el código y la infraestructura viven en este repositorio; solo cuatro pasos son manuales (activar Firebase, crear el presupuesto, guardar el token del bot y armar el tablero de Looker Studio).

## Cómo Trabajar en Cloud Shell

| Límite de Cloud Shell | Cómo lo maneja el proyecto |
| --- | --- |
| La sesión termina tras 40 minutos de inactividad y se pierden las variables | Cada guía de despliegue empieza con `source env.sh`, que vuelve a definir `PROJECT_ID`, `REGION` y las rutas. El archivo se crea en el Despliegue 01 y no contiene secretos. |
| Cloud Shell ya no trae Terraform: el comando `terraform` solo imprime instrucciones y termina sin error | El Despliegue 01 instala Terraform 1.9.8 en `~/bin` y agrega una función en `~/.bashrc` para que sobreviva entre sesiones. |
| Fallas de red ocasionales (`connection refused`, `cannot assign requested address`) | Se reintenta el comando; si persiste, menú ⋮ → **Reiniciar**. Terraform y las cargas son idempotentes: repetirlos no duplica nada. |
| `docker push` desde Cloud Shell falla con frecuencia | La imagen se construye con Cloud Build (`gcloud builds submit`), nunca desde la máquina de Cloud Shell. |
| Pegar bloques largos puede mezclar líneas | Los comandos que piden un secreto (`read -s`) se pegan solos, en una línea aparte. |

## Reglas de Oro para el Control de Costos (FinOps)

1. **Presupuesto con alertas desde el día 1:** USD 10 al mes con alertas al 1 %, 50 %, 90 % y 100 % (Despliegue 01).
2. **Nada encendido sin trabajo:** Cloud Run escala a cero, la ingesta es un Job que corre y termina, los pronósticos se calculan por lotes y la API responde desde la caché de Firestore.
3. **Topes explícitos:** máximo de instancias por servicio, tope de bytes facturados en cada consulta de la API y de alertas, ciclo de vida en Cloud Storage (Nearline a 30 días, Coldline a 90) y limpieza automática de imágenes en Artifact Registry (conserva las 3 más recientes).
4. **Medir, no suponer:** el Despliegue 06 mide el consumo real con `INFORMATION_SCHEMA.JOBS`, el historial de Cloud Build y el tamaño de los repositorios, y lo compara con la capa gratuita.
5. **Limpiar al terminar:** si el proyecto ya no se va a usar, el Despliegue 06 explica cómo destruir todo con `terraform destroy`.

> [!CAUTION]
> Un presupuesto de Cloud Billing solo envía alertas: no detiene el gasto. Además, cuando terminan los créditos de prueba, Google pausa el proyecto si la cuenta no se pasa a pago; en ese caso el bot y la API dejan de funcionar.

## Mantenimiento: Pruebas y Verificación del Despliegue

```bash
# Pruebas unitarias (las mismas que ejecuta Cloud Build antes de cada despliegue)
python3 -m venv .venv && source .venv/bin/activate
pip install -q -r requirements.txt flask==3.1.0 requests==2.32.3
python -m pytest -q                       # 32 passed

# Auditoría del despliegue (solo lectura: no crea ni modifica recursos)
bash tools/verificar_despliegue.sh
```

`tools/verificar_despliegue.sh` revisa que existan los cuatro componentes de Cloud Run con el 100 % del tráfico en una revisión lista, el programador activo, las suscripciones con dead-letter, el secreto del bot, la consulta programada mensual, las tablas de BigQuery con datos recientes, la respuesta de la API (`/salud`) y las políticas de monitoreo.

**Operación automática después de la entrega:** el bot sigue enviando alertas cada día hábil (3:30 y 6:30 p. m., hora de Bogotá), el tablero de Looker se actualiza solo al consultar las vistas de BigQuery, y el día 2 de cada mes la consulta programada `reentrenamiento-mensual` agrega el mes que terminó a la serie, reentrena el modelo y regenera los pronósticos.

Última revisión completa: 8 de diciembre de 2026 (Terraform 1.9.8, proveedores `hashicorp/google` y `google-beta` 6.x, Python 3.12).
