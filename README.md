# SecureShop Backend

SecureShop expone una API REST por Nginx. Usuarios autentica y entrega los roles vigentes, Productos administra el catálogo e inventario y Órdenes coordina las reservas y conserva los precios históricos. Cada servicio usa su propia instancia PostgreSQL con cuentas independientes de administración, migración y ejecución.

## Integrantes del equipo

- [Martin Cordero](https://github.com/MartinCordero7).
- [Anabel Davila](https://github.com/JuDav-093).

**Institución:** Universidad de las Fuerzas Armadas ESPE.

**Asignatura:** Desarrollo de Software Seguro.

| Integrante | Aportes individuales |
| --- | --- |
| Martin Cordero | Desarrollo y consolidacion del backend, integridad de ordenes, atomicidad, restricciones PostgreSQL, rollback, concurrencia, idempotencia, automatizacion de verificaciones y documentacion final. 35 pruebas de integridad aprobadas. [Evidencia](docs/evidencias/entrega-definitiva/martin-integridad.md) |
| Anabel Davila | Verificacion de autenticacion, autorizacion, TLS, permisos y auditoria. Diagnostico y solucion de OpenSSL en Windows, correccion de interferencia entre pruebas de autenticacion y saturacion, y documentacion de resultados. 25 pruebas aprobadas y 1 omitida. [Evidencia](docs/evidencias/entrega-definitiva/anabel-seguridad.md) |

## Arranque desde Git

Requiere Git, Docker Engine o Docker Desktop con contenedores Linux, Docker Compose v2.24 o superior, acceso a los registros de imágenes y dependencias durante la primera construcción, y el puerto del Gateway disponible. El arranque demo genera la configuración necesaria dentro de Docker y funciona sin `.env`, Node.js, Python, PostgreSQL ni Nginx instalados en el host.

```bash
git clone https://github.com/MartinCordero7/Examen-DSS-SecureShop.git
cd Examen-DSS-SecureShop
docker compose up --build -d --wait
docker compose ps -a
docker compose run --rm --no-deps demo-verifier --seed-orders
```

La configuración principal arranca en modo demostración. Genera credenciales aleatorias, una CA de demostración y certificados individuales en volúmenes Docker. Ejecuta las migraciones, instala los procedimientos y carga un catálogo, un administrador y un operador ficticios. El Gateway publica HTTPS en `127.0.0.1:8080`. Los puertos 3001, 8000 y 8001 de las aplicaciones y los tres puertos 5432 de PostgreSQL se usan dentro de Docker. Los servicios de inicialización, migración y carga demo terminan con código 0.

Desde volúmenes vacíos, el arranque ejecuta las migraciones, luego `users-demo` carga usuarios y roles y `products-demo` carga el catálogo. Al estar saludable el Gateway, `--seed-orders` inicia sesión como `demo.operador` y compra una unidad de `SS-DEMO-KIT` y dos de `SS-DEMO-CUA` mediante la API. El total inicial esperado es `17.83`. Volver a ejecutar el comando reutiliza la orden y el descuento de inventario mediante la misma clave de idempotencia.

La validación integral se hizo desde un clon Git local limpio con `GATEWAY_PORT=18095` y un nombre de proyecto Compose aislado. Usa el mismo puerto en las URLs y en el entorno Postman si lo cambias. [Resultado de replicabilidad](docs/pruebas.md#replicabilidad-y-despliegue)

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

Importa la colección y el entorno en Postman. Agrega `.secureshop-ca.crt` como CA del proyecto y mantén habilitada la validación SSL. Obtén las credenciales con el siguiente comando en una terminal privada, rellena solo los valores locales de Postman y ejecuta la colección con Collection Runner. [Colección](docs/secureshop.postman_collection.json) · [Entorno de demostración](docs/secureshop.postman_environment.json)

```bash
docker compose run --rm demo-verifier --credentials
```

El modo demo se restringe a loopback. Para producción provisiona un proyecto diferente con `SECURESHOP_DEMO=0`, credenciales únicas según `.env.example` y certificados gestionados externamente en los volúmenes TLS. Este modo exige los secretos y certificados al inicializar y omite la semilla demo. Crea el administrador inicial mediante la semilla manual con variables `BOOTSTRAP_ADMIN_*`. [Arquitectura y TLS](docs/arquitectura.md) · [Migraciones y datos existentes](docs/migraciones.md)

```bash
docker compose run --rm --env-from-file .env.bootstrap users node dist/database/seed.js
```

El alta de usuarios admite una contraseña inicial opcional. Si se omite, ADMIN puede configurarla con `PATCH /api/v1/users/{id}/password` antes del primer inicio de sesión. Las comprobaciones académicas se ejecutaron en modo demo. Un despliegue de producción requiere aprovisionar y operar sus propios certificados, secretos y controles de infraestructura.

## Pruebas y solución de problemas

- Comprueba el acceso al motor con `docker version`, `docker compose version` y `docker info`. En Windows, ejecuta los comandos desde una sesión autorizada para acceder al named pipe de Docker Desktop.
- Si 8080 está ocupado, configura `GATEWAY_PORT` en el entorno o en un `.env` local. La IP de demostración debe ser `127.0.0.1`.
- En PowerShell, exporta la CA con `docker compose exec -T gateway cat /run/secureshop/ca/ca.crt | Set-Content -Encoding ascii .secureshop-ca.crt` y llama a la URL con `curl.exe --cacert .secureshop-ca.crt`. Si Schannel falla porque la CA local carece de información accesible de revocación, la comprobación demo admite `--ssl-revoke-best-effort` y conserva la verificación de CA y nombre. El resultado tiene alcance de revocación limitado.
- Si la inicialización falla al reutilizar volúmenes de una instalación previa, comprueba que los secretos coincidan con los originales. Conserva los volúmenes y sigue la guía de adopción. Puedes consultar el estado con `docker compose ps -a` y el resultado de los trabajos con `docker compose logs credentials-init users-migrate products-migrate orders-migrate`. Usa `docker compose config --quiet` para validar configuraciones que reciben secretos.
- Ejecuta la suite integral con `python -m pytest -q tests` desde la raíz y configura el proyecto aislado, la CA y las credenciales de prueba según el reporte. Solo el ejecutor de pruebas requiere Python en el host. [Reproducción integral](docs/pruebas.md#reproducción-integral)
- Ejecuta `docker compose stop` para detener el proyecto y conservar los volúmenes.

Swagger se habilita explícitamente en ejecución individual de desarrollo y queda fuera de las rutas públicas del Gateway. En Usuarios usa `NODE_ENV=development` y `ENABLE_DOCS=true`. En Productos y Órdenes usa `APP_ENV=development` y `ENABLE_DOCS=true`.

## Cierre de validación

La entrega registra **36/36 controles implementados**, **36/36 objetivos de seguridad verificados** y **35/36 escenarios literales verificados**. E6 conserva 401 si falta el JWT de usuario y 403 si el JWT identifica a un CLIENTE sin permisos. El cierre aporta nueve resultados adicionales para ocho controles y conserva por separado los 92 casos automatizados únicos. [Evidencia de cierre](docs/evidencias/validacion-integral/stride-pendientes.txt) · [Reproducción del verificador](docs/verificacion-stride-pendiente.md)

- [Contratos REST y permisos implementados](docs/api.md)
- [Procedimientos PostgreSQL](docs/procedimientos-almacenados.md)
- [Hallazgos de seguridad](docs/seguridad.md)
- [Modelado escrito y matriz de las 36 amenazas STRIDE–CWE](docs/trazabilidad-stride-cwe.md)
- [Pruebas y evidencia de ejecución](docs/pruebas.md)
- [Cierre académico y alcance de la entrega](docs/entrega.md)
- [Ejemplos de solicitudes cURL](docs/ejemplos-curl.md)
