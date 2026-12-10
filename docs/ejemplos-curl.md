# Compra de ejemplo con cURL

Los comandos Bash usan `jq` para leer las respuestas y `openssl` para generar una clave de idempotencia. Completa los UUID y variables desde tu entorno de pruebas. El identificador de inicio de sesión admite nombre de usuario o correo.

```bash
docker compose exec -T gateway cat /run/secureshop/ca/ca.crt > .secureshop-ca.crt
export CURL_CA_BUNDLE="$PWD/.secureshop-ca.crt"
BASE=https://127.0.0.1:8080
read -r -p 'Identificador ADMIN u OPERADOR: ' STAFF
read -rs -p 'Contraseña: ' STAFF_PASSWORD; printf '\n'
STAFF_TOKEN=$(jq -nc --arg i "$STAFF" --arg p "$STAFF_PASSWORD" \
  '{identifier:$i,password:$p}' |
  curl --fail-with-body -sS "$BASE/api/v1/auth/login" \
    -H 'Content-Type: application/json' --data-binary @- | jq -er '.accessToken')
unset STAFF_PASSWORD

PRODUCT_ID=$(curl --fail-with-body -sS "$BASE/api/v1/products" \
  -H "Authorization: Bearer $STAFF_TOKEN" -H 'Content-Type: application/json' \
  --data '{"sku":"SHOP-DEMO-001","nombre":"Producto de prueba","precio_venta":"19.95","stock":10,"stock_minimo":1}' |
  jq -er '.id')
```

Para iniciar sesión como CLIENTE usa un usuario ya asignado al rol y su contraseña administrada. Si necesitas provisionarlo, un ADMIN puede obtener el UUID del rol en `GET /api/v1/roles` y crear el usuario con `POST /api/v1/users`, indicando `cedula`, `nombres`, `apellidos`, `fechaNacimiento`, `email`, `telefono`, `roleId` y, opcionalmente, `password`.

```bash
read -r -p 'Identificador CLIENTE: ' CUSTOMER
read -rs -p 'Contraseña: ' CUSTOMER_PASSWORD; printf '\n'
CUSTOMER_TOKEN=$(jq -nc --arg i "$CUSTOMER" --arg p "$CUSTOMER_PASSWORD" \
  '{identifier:$i,password:$p}' |
  curl --fail-with-body -sS "$BASE/api/v1/auth/login" \
    -H 'Content-Type: application/json' --data-binary @- | jq -er '.accessToken')
unset CUSTOMER_PASSWORD

KEY=$(openssl rand -hex 16)
BODY=$(jq -nc --arg id "$PRODUCT_ID" '{items:[{product_id:$id,cantidad:2}]}')
curl -i "$BASE/api/v1/orders" \
  -H "Authorization: Bearer $CUSTOMER_TOKEN" -H "Idempotency-Key: $KEY" \
  -H 'X-Request-Id: compra-ejemplo' -H 'Content-Type: application/json' \
  --data "$BODY"

curl --fail-with-body -sS "$BASE/api/v1/orders/me?estado=CONFIRMADA&limit=10" \
  -H "Authorization: Bearer $CUSTOMER_TOKEN"
```

Si POST devuelve 202, consulta la URL del encabezado `Location`. Para reproducir la idempotencia, repite el mismo POST con el mismo `KEY` y `BODY`.
