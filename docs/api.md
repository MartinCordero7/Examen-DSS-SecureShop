# Contratos REST y permisos

Todas las rutas públicas de negocio empiezan por `/api/v1`. Presenta `Authorization: Bearer <JWT>` salvo en el inicio de sesión y los endpoints de salud. Las respuestas incluyen `X-Request-Id`. Los endpoints solo procesan los métodos definidos por el servicio.

Las tablas reflejan el contraste con la sección 7 de la planificación. [Trazabilidad STRIDE–CWE](trazabilidad-stride-cwe.md)

## Usuarios

| Métodos y rutas bajo /api/v1 | ADMIN | OPERADOR | CLIENTE |
| --- | --- | --- | --- |
| POST /auth/login | Público | Público | Público |
| GET /auth/me, POST /auth/logout | Sesión propia | Sesión propia | Sesión propia |
| GET, PATCH /users/me | Perfil propio | Perfil propio | Perfil propio |
| POST /users, /users/username-preview | Sí | — | — |
| GET /users, /users/{id}, /users/cedula/{cedula}, /users/{id}/avatar | Sí | Sí | — |
| PATCH /users/{id}, /users/{id}/password; DELETE /users/{id} | Sí | — | — |
| GET /roles, /roles/{id}, /user-roles/user/{userId} | Sí | — | — |
| POST /roles, /user-roles; PATCH o DELETE /roles/{id}; DELETE /user-roles/{userId}/{roleId} | Sí | — | — |
| GET /modulos, /modulos/{id}, /modulos/{id}/menus, /modulos/{id}/menus/{menuId}, /roles/{id}/modulos | Sí | — | — |
| POST /modulos, /modulos/{id}/menus, /roles/{id}/modulos; PATCH o DELETE /modulos/{id} y /modulos/{id}/menus/{menuId}; DELETE /roles/{id}/modulos/{moduloId} | Sí | — | — |
| GET /menus/mis-roles | Asignaciones propias | — | — |

Los listados paginados de Usuarios usan `page` y `limit`, con máximos de 1000 y 100. El alta asigna CLIENTE por defecto y solo acepta `roleId` si coincide con CLIENTE. Los cambios de rol pasan por la ruta administrativa separada. `GET /auth/me` devuelve `userId`, `username`, `email` y `roles`. La ruta privada `GET /auth/internal/me` exige el JWT y `X-Service-Credential`. Un logout exitoso devuelve 204 y revoca los JWT anteriores para ese usuario.

## Productos

| Métodos y rutas bajo /api/v1 | ADMIN | OPERADOR | CLIENTE |
| --- | --- | --- | --- |
| GET /products, /products/{id} | Sí | Sí | Solo activos |
| POST /products; PATCH /products/{id} | Sí | Sí, con ajuste de stock existente reservado a ADMIN | — |
| DELETE /products/{id} | Sí | — | — |
| GET /categories, /categories/{id}; POST /categories; PATCH o DELETE /categories/{id} | Sí | — | — |
| GET /product-categories, /product-categories/{id}, /product-categories/by-product/{id}, /product-categories/by-category/{id} | Sí | — | — |
| POST /product-categories; PATCH o DELETE /product-categories/{id} | Sí | — | — |

Se conservan las eliminaciones lógicas de productos y categorías y las relaciones existentes. Los listados usan `page` y `limit`, con máximos de 1000 y 100. El campo público `stock` se interpreta como stock físico. `stock_disponible` descuenta las reservas vigentes y vale cero cuando el producto está inactivo. Una modificación que dejaría el stock por debajo de la cantidad reservada devuelve 409. Las órdenes en curso conservan el precio y el nombre leídos por `sp_reservar_stock` en la reserva atómica.

## Órdenes

| Método y ruta bajo /api/v1 | ADMIN | OPERADOR | CLIENTE |
| --- | --- | --- | --- |
| POST /orders | Crear propia | Crear propia | Crear propia |
| GET /orders | Todas | Todas | Propias |
| GET /orders/me | Propias | Propias | Propias |
| GET /orders/{order_id} | Cualquiera | Cualquiera | Propia |

`POST /orders` exige `Idempotency-Key` de 1 a 128 caracteres de `A–Z a–z 0–9 . _ : -`. Acepta `items` con 1 a 50 productos distintos. Cada elemento exige `product_id` UUID y `cantidad` entera de 1 a 1000. Para una misma identidad y clave, el orden de los artículos es indiferente. El servidor devuelve el mismo UUID para una repetición con el mismo contenido y 409 cuando cambia el contenido. Una compra nueva tras una falla terminal requiere una clave nueva.

```json
{"items":[{"product_id":"7ee86c1a-557c-4714-aa04-8f198513c16a","cantidad":2}]}
```

`GET /orders` permite `estado`, `desde` inclusivo y `hasta` exclusivo en ISO 8601 con zona horaria, `limit` de 1 a 100, `offset` de 0 a 100000 y `user_id` UUID. ADMIN y OPERADOR pueden filtrar cualquier usuario. CLIENTE queda limitado a su propio UUID y recibe 403 si solicita otro. `GET /orders/me` fija siempre el propietario. El orden de resultados es fecha de creación descendente y UUID descendente.

| Código | Significado |
| --- | --- |
| 200 | Lectura correcta |
| 201 | Orden confirmada. `Location` indica su URL |
| 202 | Orden aceptada y pendiente. Incluye `Location` y `Retry-After` |
| 400 | Petición inválida en Usuarios o clave repetida como encabezado en Órdenes |
| 401 / 403 | Identidad inválida o permiso insuficiente |
| 404 | Recurso inexistente o fuera del alcance de lectura individual |
| 409 | Conflicto de stock, de idempotencia o de datos |
| 413 / 422 | Cuerpo demasiado grande o incumplimiento del esquema |
| 429 | Límite de solicitudes |
| 502 | Contrato de una dependencia inválido cuando la petición aún no ha sido aceptada |
| 503 | Dependencia temporalmente indisponible o falla terminal de persistencia/dependencia en POST |

Las respuestas de órdenes usan cadenas decimales para `total`, `precio_unitario` y `subtotal`. `Location` permite consultar la solicitud pendiente o fallida con el mismo UUID de la operación. Antes de validar el inventario, la API devuelve la solicitud con `items: []` y `total: "0.00"`. La cabecera y los ítems se persisten juntos después de validar el lote.

## Salud

`GET /health` comprueba la respuesta del Gateway. `GET /health/users`, `/health/products` y `/health/orders` consultan la disponibilidad de la base propia de cada servicio. `GET /api/v1/health` conserva la ruta original de Usuarios. Productos y Órdenes mantienen internamente `GET /health`.

## Alcance de la validación

La demostración integral por el Gateway comprobó el alta de un cliente por ADMIN, su rol CLIENTE, la consulta de catálogo y la creación y consulta de un pedido de dos productos. Las pruebas de permisos de catálogo y órdenes verificaron 403 para operaciones administrativas ajenas al rol y 404 en el acceso de un cliente a una orden ajena. Las rutas internas quedan fuera del Gateway y respondieron 404 incluso con una cabecera técnica. Un token técnico solo carece de la identidad de usuario que exigen las rutas públicas protegidas y se rechaza con 401. Un scope técnico incorrecto en una ruta interna de Productos se rechaza con 403. [Resultados y límites de la evidencia](pruebas.md) · [Matriz STRIDE–CWE](trazabilidad-stride-cwe.md)
