# 05 · Decisiones — API, página web y tablero

> **Objetivo del módulo:** llevar los datos a las personas: una API segura detrás de API Gateway, una página web pensada para la consulta diaria en pesos y un tablero analítico en Looker Studio, todo sin servidores encendidos y con la consulta resuelta desde caché.

## 1. Dos canales, dos preguntas

Los dos leen la misma zona oro de BigQuery, pero responden preguntas distintas:

| | Página web (API Gateway) | Tablero (Looker Studio) |
| --- | --- | --- |
| **Para quién** | Hogares, tenderos y fruvers, supermercados, restaurantes | Analistas, periodistas, entidades públicas y el docente |
| **Pregunta** | «¿Qué está caro hoy en mi ciudad y cuánto en pesos?» | «¿Cómo se comportan los productos de la propuesta de IVA en 14 años?» |
| **Cómo llega a los datos** | API Gateway → `api` en Cloud Run → caché en Firestore → BigQuery | Conector nativo de Looker Studio a las vistas de BigQuery |
| **Horizonte** | Hoy y los próximos 3 meses | 2013–2026, precios de hoy por mercado y alertas |
| **Acceso** | Inicio de sesión con Firebase | Enlace compartido |

## 2. API Gateway con Firebase Authentication (ADR-07)

```mermaid
sequenceDiagram
  participant N as Navegador
  participant F as Firebase Auth
  participant G as API Gateway
  participant A as Cloud Run api
  participant C as Firestore (caché)
  participant B as BigQuery
  N->>F: correo y contraseña
  F-->>N: ID token (JWT, 1 h)
  N->>G: GET /v1/alertas (Authorization: Bearer JWT)
  G->>G: valida firma, emisor y audiencia del JWT
  G->>A: llamada con token OIDC de rc-gateway
  A->>C: ¿clave en caché y vigente?
  alt acierto
    C-->>A: datos
  else fallo o vencida
    A->>B: consulta parametrizada (tope 200 MiB)
    A->>C: guarda con vigencia de 6 h
  end
  A-->>N: JSON + encabezado X-Origen-Datos
```

- La **especificación OpenAPI** (`infra/openapi.yaml.tftpl`) declara las rutas y el proveedor `firebase` (emisor `securetoken.google.com/<proyecto>`). `/` y `/salud` son públicas; las rutas `/v1/*` exigen JWT.
- El servicio `api` **no es público**: solo `rc-gateway` lo puede invocar. Una petición sin token recibe **401** del gateway y nunca llega a Cloud Run.
- La clave web de Firebase es **pública por diseño** (identifica el proyecto en el navegador); la seguridad la da la validación del JWT.

## 3. Caché en Firestore (ADR-05)

Patrón **cache-aside** con vigencia de 6 horas (`CACHE_HORAS`). La clave de los precios del día incluye la **fecha del boletín**, así que un boletín nuevo nunca se sirve con precios del anterior. Cada respuesta dice de dónde salió (`X-Origen-Datos: cache | firestore | bigquery`).

**Resultado:** en la prueba de carga (Decisiones 06), **ninguna de las 2.100 solicitudes llegó a BigQuery**.

## 4. Rutas de la API

| Ruta | Devuelve |
| --- | --- |
| `GET /v1/productos` | Los 36 productos con su grupo frente al IVA y las ciudades con pronóstico |
| `GET /v1/pronosticos?producto=&ciudad=` | 24 meses reales y 3 de pronóstico con mínimo y máximo (404 si no hay serie) |
| `GET /v1/alertas` | Alertas sostenidas del último boletín y `precios`: por producto y mercado, precio de hoy, último precio anterior del mismo mercado, cambio en $ y %, precio esperado del mes, diferencia en $ y %, estado y alerta sostenida |
| `GET /salud` | `{"estado": "ok"}` |
| `GET /` | La página web |

Los precios en pesos salen de la vista **`radar_oro.v_tablero_hoy`**, que también alimenta la página «Precios de hoy» del tablero. Se sirven dentro de `/v1/alertas` para no agregar rutas al gateway (cada cambio de rutas exige una nueva configuración de API Gateway).

## 5. Página web: diseñada por perfiles de usuario

La página es un solo archivo (`servicios/web/index.html`, sin frameworks ni compilación) que la API sirve en `/`. Las imágenes (logos de la UAO y del DANE, canasta y campus) se incrustan como *data URI* al servirla, así que no necesita rutas adicionales. Su diseño está en [`diseno-visual.md`](../diseno-visual.md).

| Perfil | Pregunta diaria | Dónde la responde |
| --- | --- | --- |
| Hogares | ¿Qué está caro hoy en mi ciudad y qué conviene reemplazar? | **Precios de hoy** con «Mi ciudad», en $/kilo o $/libra |
| Tenderos y fruvers | ¿Qué subió desde el último boletín y cuánto en pesos? | **Subieron / Bajaron** y la tabla con el cambio en pesos; Telegram |
| Supermercados y comerciantes | ¿Qué lleva varios boletines fuera de lo normal? | **Alertas**, con precio de hoy, esperado, diferencia en pesos y un consejo |
| Restaurantes y comedores | ¿Cuánto costará el kilo el próximo mes? | **Pronóstico**, con el precio esperado y su rango |
| Analistas | ¿Cómo se comporta la propuesta de IVA frente al control? | Botón al **tablero** de Looker Studio |

Recorrido: **portada** (qué hace, para qué sirve, para quién, cómo funciona) → inicio de sesión → **Precios de hoy** (KPI de más caros, más baratos y normales; subieron y bajaron en pesos; tabla con buscador, filtros y detalle por central de abastos) → **Alertas** → **Pronóstico**. La ciudad, la unidad y la pestaña se recuerdan entre visitas. La página aclara siempre que son **precios mayoristas**: en la tienda el precio final incluye transporte y margen.

![Portada de la página web](../docs/img/web_portada.png)

![Precios de hoy en la página web](../docs/img/web.png)

## 6. Tablero de Looker Studio

Tres páginas con la misma cabecera (título «Radar Canasta» en rojo UAO, logos de la UAO y del DANE y franja roja | magenta):

| Página | Fuente | Contenido |
| --- | --- | --- |
| **Canasta IVA** | `v_tablero_canasta_iva`, `v_tablero_precios`, `v_alertas_persistentes` | KPI (99 alertas sostenidas, 22 productos, 20 mercados, mayor alza 79,1 %), qué es / para qué / para quién, índice de precios 2013 = 100 y variación anual por grupo |
| **Precios de hoy** | `v_tablero_hoy` | Filtros de ciudad y producto; barras de lo que más subió y bajó en $/kg; tabla por central de abastos coloreada por estado |
| **Alertas sostenidas** | `v_alertas_persistentes` | Barras apiladas alza/baja por producto y detalle por mercado |

**Hallazgo:** a octubre de 2026 el índice del grupo de control (papas y yuca) ronda 400 (el precio se multiplicó por cuatro desde 2013), frente a ~300 en los productos de la propuesta y ~290 en el resto; la variación anual del control volvió a superar el 80 % en el segundo semestre de 2026.

![Página «Canasta IVA» del tablero](../docs/img/looker.png)

![Página «Precios de hoy» del tablero](../docs/img/looker_hoy.png)

Looker Studio consulta las vistas al abrir el tablero (con su propia caché de hasta 12 horas): **se actualiza solo**, sin procesos adicionales.

## 7. Costos

API Gateway regala 2 millones de llamadas al mes; Firestore, 50.000 lecturas diarias; Firebase Authentication con correo y contraseña es gratuito; Looker Studio no tiene costo y sus consultas a BigQuery escanean kilobytes gracias al particionado.

## Referencias

- Google Cloud. *API Gateway: autenticación con Firebase.* https://cloud.google.com/api-gateway/docs/authenticating-users-firebase
- Google Cloud. *Caching strategies (cache-aside).* https://cloud.google.com/architecture
- Firebase. *Authentication: password-based accounts.* https://firebase.google.com/docs/auth/web/password-auth
- Google. *Looker Studio: conector de BigQuery.* https://support.google.com/looker-studio
