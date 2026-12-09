# 05 · Despliegue — API Gateway, página web y tablero de Looker Studio

**Resultado:** la API detrás de API Gateway con inicio de sesión de Firebase, la página web publicada en `/`, la caché de Firestore funcionando y el tablero «Radar Canasta» de tres páginas en Looker Studio.
**Duración:** 60–90 minutos. **Costo:** USD 0 (API Gateway, Firestore, Firebase Authentication y Looker Studio dentro de su capa gratuita).

**Resultados de aprendizaje:**
- Proteger una API con JWT en el borde (API Gateway) en lugar de hacerlo en el código.
- Medir el efecto de una caché con el encabezado `X-Origen-Datos`.
- Construir un tablero conectado directamente a vistas de BigQuery.

---

## Paso 0. Variables

```bash
source ~/radar-canasta/env.sh
```

## Paso 1. Activar Firebase Authentication y crear un usuario de prueba

1. Abre https://console.firebase.google.com → **Agregar proyecto** → elige el proyecto existente `$PROJECT_ID` (no crees uno nuevo). Desactiva Google Analytics.
2. **Authentication → Comenzar → Método de acceso → Correo electrónico/contraseña → Habilitar**.
3. **Authentication → Usuarios → Agregar usuario**: un correo y una contraseña de prueba. La contraseña la escribes tú; no la guardes en ningún archivo del repositorio.
4. **Configuración del proyecto (engranaje) → General → Agregar app → Web** (`</>`), con el nombre `radar-canasta-web`. Copia el valor `apiKey`: es la **clave web**, pública por diseño.

## Paso 2. Desplegar la API, el gateway y la vista del tablero

Agrega la clave web a `infra/terraform.tfvars` (este archivo **nunca** se sube a GitHub):

```hcl
firebase_api_key = "AIza...tu_clave_web"
```

```bash
cd ~/radar-canasta/infra
terraform plan -out plan.tfplan     # crea api, API Gateway (api, config y gateway) y la vista v_tablero_hoy
terraform apply plan.tfplan
cd ..
```

> [!NOTE]
> La primera creación del gateway tarda entre 5 y 10 minutos. Si `terraform apply` falla por `PERMISSION_DENIED` en la cuenta `rc-gateway`, espera dos minutos (propagación de IAM) y repítelo.

Guarda la URL del gateway:

```bash
export GW="https://$(gcloud api-gateway gateways describe radar-canasta --location $REGION --format='value(defaultHostname)')"
echo $GW
```

## Paso 3. Probar la seguridad

```bash
curl -s -o /dev/null -w "/salud            → %{http_code}\n" $GW/salud          # 200: pública
curl -s -o /dev/null -w "/v1/alertas sin JWT → %{http_code}\n" $GW/v1/alertas   # 401: la rechaza el gateway
```

**Debes ver** `200` y `401`. El 401 lo responde API Gateway: la petición nunca llega a Cloud Run.

Ahora con token. El script pide el correo y la contraseña del usuario de prueba **sin mostrarla**:

```bash
export TOKEN=$(python scripts/token_firebase.py --api-key TU_CLAVE_WEB)
curl -s -D - -o /tmp/r.json -H "Authorization: Bearer $TOKEN" $GW/v1/alertas | grep -i x-origen
python -c "import json; d=json.load(open('/tmp/r.json')); print(d['fecha'], len(d['alertas']), 'alertas,', len(d['precios']), 'precios')"
```

## Paso 4. Ver la caché en acción

Repite la misma consulta tres veces y observa el origen:

```bash
for i in 1 2 3; do
  curl -s -o /dev/null -D - -H "Authorization: Bearer $TOKEN" "$GW/v1/pronosticos?producto=Tomate&ciudad=Cali" | grep -i x-origen
done
```

**Debes ver** `bigquery` la primera vez (o `firestore` si otra instancia ya lo había guardado) y luego `cache` o `firestore`. Verifica la colección en **Firestore → cache_api**: cada documento tiene `datos` y `vence`.

> [!TIP]
> Con `CACHE_HORAS = 6` y la clave de precios que incluye la fecha del boletín, un boletín nuevo nunca se sirve con precios del anterior.

## Paso 5. Recorrer la página web

Abre `$GW` en el navegador:

1. **Portada:** título, qué hace, para qué sirve, los perfiles de usuario y «cómo funciona».
2. **Ingresar** con el usuario de prueba.
3. **Precios de hoy:** elige «Mi ciudad» (por ejemplo Cali) y cambia entre $/kilo y $/libra. Revisa «Subieron» y «Bajaron» y abre el detalle por central de abastos de un producto.
4. **Alertas:** cada tarjeta muestra el precio de hoy, el esperado, la diferencia en pesos y un consejo.
5. **Pronóstico:** elige producto y ciudad; el mes en curso aparece como «pronóstico» hasta que cierra (la serie del DANE es mensual).
6. Recarga la página: la ciudad, la unidad y la pestaña se recuerdan.

## Paso 6. Construir el tablero en Looker Studio

1. Abre https://lookerstudio.google.com → **Crear → Informe → BigQuery** → proyecto `$PROJECT_ID` → dataset `radar_oro`.
2. Agrega estas fuentes de datos: `v_tablero_canasta_iva`, `v_tablero_precios`, `v_tablero_hoy` y `v_alertas_persistentes`.
3. **Tema y diseño:** fondo `#FAF7F4`, texto `#1D1D1B`, colores de serie `#ED1C24` (UAO) y `#E30079` (DANE). Usa los tokens de [`diseno-visual.md`](../diseno-visual.md).
4. **Cabecera común** (Organizar → «Mostrar en todas las páginas»): título «Radar Canasta» en rojo, logos de la UAO y del DANE (`servicios/web/img/`) y una franja roja | magenta.

| Página | Elementos |
| --- | --- |
| **1. Canasta IVA** | 4 cuadros de resultados (alertas sostenidas, productos, mercados, mayor alza %); texto «qué es / para qué / para quién»; serie temporal del índice 2013 = 100 por `grupo_iva`; serie de la variación anual por grupo |
| **2. Precios de hoy** | Controles de lista para `ciudad` y `producto`; barras de `cambio_pesos` (las 10 mayores alzas y bajas); tabla por mercado con `precio_kg`, `precio_anterior`, `cambio_pesos`, `precio_esperado`, `diferencia_pesos` y `estado`, con formato condicional (alto en rojo, bajo en verde) |
| **3. Alertas sostenidas** | Barras apiladas de alertas por producto y dirección (alza / baja); tabla de detalle por mercado |

5. Formato de moneda: en cada campo en pesos elige **Moneda → Peso colombiano (COP)** sin decimales.
6. **Compartir → Cualquier persona con el enlace puede ver**. Las credenciales de la fuente quedan como «del propietario», así que el lector no necesita acceso a BigQuery.

> [!IMPORTANT]
> Al hacer clic en una barra, Looker aplica un filtro cruzado a toda la página. Si no lo quieres, desactiva **Configuración → Filtro cruzado** en ese gráfico. Usa **Restablecer** para quitar un filtro aplicado por error.

## Problemas frecuentes

| Síntoma | Causa y solución |
| --- | --- |
| 401 incluso con token | El token venció (dura 1 hora). Vuelve a ejecutar `token_firebase.py`. Si persiste, revisa que `firebase_api_key` sea del mismo proyecto. |
| 403 del gateway | `rc-gateway` aún no tiene `run.invoker` en `api`; espera dos minutos o repite `terraform apply`. |
| `INVALID_LOGIN_CREDENTIALS` | El correo o la contraseña no coinciden con el usuario del Paso 1, o el método correo/contraseña no está habilitado. |
| La página carga sin datos | Abre la consola del navegador: si `/v1/alertas` responde 401, la sesión expiró; vuelve a ingresar. |
| Looker muestra «Error de configuración de datos» | La vista cambió de columnas. **Recurso → Administrar fuentes de datos → Editar → Volver a conectar**. |

## Evidencias para el documento

1. La salida del Paso 3 (`200` y `401`).
2. La salida del Paso 4 con `X-Origen-Datos`.
3. Capturas de la portada y de «Precios de hoy» de la página web.
4. Capturas de las tres páginas del tablero.

## Limpieza

Nada que apagar: API Gateway, `api` y Firestore cobran solo por uso. Para quitar el acceso público al tablero: **Compartir → Restringido**.

## Conclusión

La misma zona oro alimenta dos experiencias distintas: una web operativa, en pesos y por ciudad, y un tablero analítico de largo plazo. La caché y la seguridad en el borde hacen que ninguna de las dos toque BigQuery más de lo necesario.
