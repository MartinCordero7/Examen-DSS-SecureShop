# SecureShop Backend

SecureShop expone una API REST por Nginx. Usuarios autentica y entrega los roles vigentes, Productos administra el catálogo e inventario y Órdenes coordina las reservas y conserva los precios históricos. Cada servicio usa su propia instancia PostgreSQL con cuentas independientes de administración, migración y ejecución.

## Arranque desde Git

Requiere Git, Docker Engine con contenedores Linux y el complemento Docker Compose v2.24 o superior. Las imágenes descargan sus dependencias durante la construcción. Usa la URL del repositorio que contenga este directorio de entrega.

```bash
git clone <URL_DEL_REPOSITORIO>
cd <DIRECTORIO_DEL_PROYECTO>
docker compose config --quiet
docker compose up --build -d
docker compose ps -a
```

La configuración principal arranca en modo demostración. Genera credenciales aleatorias, una CA de demostración y certificados individuales en volúmenes Docker. Ejecuta las migraciones, instala los procedimientos y carga un catálogo, un administrador y un operador ficticios. El Gateway publica HTTPS en `127.0.0.1:8080`. Los puertos 3001, 8000 y 8001 de las aplicaciones y los tres puertos 5432 de PostgreSQL se usan dentro de Docker. Los servicios de inicialización, migración y carga demo terminan con código 0.

```bash
docker compose exec -T gateway cat /run/secureshop/ca/ca.crt > .secureshop-ca.crt
curl --cacert .secureshop-ca.crt --fail --silent https://127.0.0.1:8080/health
curl --cacert .secureshop-ca.crt --fail --silent https://127.0.0.1:8080/health/users
curl --cacert .secureshop-ca.crt --fail --silent https://127.0.0.1:8080/health/products
curl --cacert .secureshop-ca.crt --fail --silent https://127.0.0.1:8080/health/orders
docker compose exec -T gateway nginx -t
```

## Demostración y credenciales

```bash
docker compose run --rm demo-verifier
```

El verificador se ejecuta dentro de Docker y usa el Gateway para iniciar sesión, crear un cliente, comprar al menos dos productos y comprobar permisos, importes, idempotencia y stock. Termina con código distinto de cero si una comprobación falla. Cada ejecución crea usuarios y órdenes de prueba y consume stock de demostración.

Para usar Postman, importa la [colección](docs/secureshop.postman_collection.json) y el [entorno](docs/secureshop.postman_environment.json). Agrega `.secureshop-ca.crt` como CA del proyecto en Postman y mantén habilitada la validación SSL. Obtén las credenciales mediante el siguiente comando en una terminal privada, rellena los valores locales del entorno y ejecuta la colección con Collection Runner. En Windows PowerShell, exporta el certificado con `docker compose exec -T gateway cat /run/secureshop/ca/ca.crt | Set-Content -Encoding ascii .secureshop-ca.crt` y usa `curl.exe`.

```bash
docker compose run --rm demo-verifier --credentials
```

El modo demo se restringe a loopback. Para producción provisiona un proyecto diferente con `SECURESHOP_DEMO=0`, credenciales únicas según `.env.example` y certificados gestionados externamente en los volúmenes TLS. Este modo exige los secretos y certificados al inicializar y omite la semilla demo. Crea el administrador inicial mediante la semilla manual con variables `BOOTSTRAP_ADMIN_*`. [Arquitectura y TLS](docs/arquitectura.md) · [Migraciones y datos existentes](docs/migraciones.md)

```bash
docker compose run --rm --env-from-file .env.bootstrap users node dist/database/seed.js
```

El alta de usuarios admite una contraseña inicial opcional. Si se omite, ADMIN puede configurarla con `PATCH /api/v1/users/{id}/password` antes del primer inicio de sesión.

## Pruebas y solución de problemas

- Si aparece un error de conexión con el motor, comprueba que Docker Desktop o Docker Engine esté iniciado y ejecute contenedores Linux. Usa `docker version` y `docker compose version`.
- Si 8080 está ocupado, configura `GATEWAY_PORT` en el entorno o en un `.env` local. La IP de demostración debe ser `127.0.0.1`.
- Si la inicialización falla al reutilizar volúmenes de una instalación previa, comprueba que los secretos coincidan con los originales. Conserva los volúmenes y sigue la guía de adopción. Puedes consultar el estado con `docker compose ps -a` y el resultado de los trabajos con `docker compose logs credentials-init users-migrate products-migrate orders-migrate`. Usa `docker compose config --quiet` para validar configuraciones que reciben secretos.
- Ejecuta `docker compose stop` para detener el proyecto y conservar los volúmenes.

Swagger se habilita explícitamente en ejecución individual de desarrollo y queda fuera de las rutas públicas del Gateway. En Usuarios usa `NODE_ENV=development` y `ENABLE_DOCS=true`. En Productos y Órdenes usa `APP_ENV=development` y `ENABLE_DOCS=true`.

- [Contratos REST y permisos implementados](docs/api.md)
- [Procedimientos PostgreSQL](docs/procedimientos-almacenados.md)
- [Diagramas editables](docs/secureshop.drawio)
- [Hallazgos de seguridad](docs/seguridad.md)
- [Trazabilidad de las 36 amenazas STRIDE–CWE](docs/trazabilidad-stride-cwe.md)
- [Pruebas y evidencia de ejecución](docs/pruebas.md)
- [Ejemplos de solicitudes cURL](docs/ejemplos-curl.md)
