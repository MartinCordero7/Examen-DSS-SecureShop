# Cierre de la entrega académica

La implementación del backend está preparada para entrega. Finalizaron la validación integral desde un clon Git local, la compra de demostración y los ensayos de cierre. Se verificaron **36/36 controles implementados (100 %)**, **36/36 objetivos de seguridad (100 %)** y **35/36 escenarios literales (97,2 %)**. E6 cumple el objetivo y conserva una desviación literal de estado HTTP. [Matriz y evidencia por control](trazabilidad-stride-cwe.md)

## Requisitos comprobados

| Requisito | Evidencia y alcance |
| --- | --- |
| Tres microservicios, tres PostgreSQL independientes y Gateway Nginx | Siete componentes saludables. Solo Gateway publicado, en `127.0.0.1:18095` durante la prueba. Tres conexiones propias a PostgreSQL permitidas y seis cruzadas bloqueadas. |
| Consultas parametrizadas y procedimientos activos | Se revisaron los binds de TypeORM y SQLAlchemy, se ejecutaron las cuatro firmas SQL versionadas bajo los roles runtime y el cierre de T1 comprobó filtros y login por HTTP. |
| Existencia y rol vigente del usuario | Los caminos de autenticación usan `sp_validar_usuario` en `users_db`. Los casos HTTP rechazaron usuarios desconocidos e inactivos. El checkout de dos productos rechazó al cliente cuyo rol se retiró y funcionó después de restaurarlo. |
| Validación de cada producto y reserva | El lote con un UUID inválido se rechazó sin consumo parcial. Casos independientes rechazaron productos inexistentes, inactivos, eliminados o sin stock. Dos pedidos concurrentes por la última unidad obtuvieron 201 y 409. |
| Roles, alta y permisos | ADMIN creó un nuevo usuario y el servidor aplicó CLIENTE. OPERADOR preparó el catálogo. CLIENTE listó productos activos y solo accedió a órdenes propias. Los casos de roles y scopes comprobaron 401, 403 y 404 según el punto de rechazo. |
| Mínimo privilegio entre servicios | Se exigió identidad técnica en rutas internas, se rechazaron scopes incorrectos y se verificaron privilegios PostgreSQL y conectividad por red. E3 obtuvo 401 en el acceso directo sin JWT. E6 verificó la denegación de edición de precio y asignación de rol. |
| Compra completa y persistencia | Orden `1c7be771-9641-49df-9d1a-6ecd0c3d1732`, dos detalles, total `13.83`, estado `CONFIRMADA`. La cuenta de aplicación obtuvo la misma fila con TLS antes y después del reinicio de `orders_db`. |
| Inicialización y replicabilidad | Un clon Git local limpio de `a022a44467c1fb0ed9df5c418a4d3c7f68f3a9dd` arrancó con volúmenes nuevos y sin `.env`. Los siete servicios auxiliares terminaron con código 0. |
| Pruebas y trazabilidad | 92 casos automatizados únicos aprobados entre las ejecuciones documentadas. La suite Docker ejecutó 54 y omitió solo el de identidad directa de Usuarios, respaldado por la ejecución nativa. Por separado, los cuatro ensayos D3 y las nueve verificaciones de cierre dieron PASS. |

Evidencia de ejecución y alcance por caso. [Contenedores](evidencias/validacion-integral/contenedores.txt) · [Pruebas](pruebas.md) · [Compra](evidencias/validacion-integral/demostracion.txt) · [Persistencia](evidencias/validacion-integral/persistencia.txt)

## Decisiones arquitectónicas y riesgos residuales

- **Persistencia de Órdenes.** `order_intents` registra la solicitud y su UUID de reconciliación. `orders` y `order_items` se escriben en una sola transacción después de validar el inventario. Si Productos confirma antes de que Órdenes registre el estado final, el reconciliador consulta la reserva con el mismo UUID. [Flujo y procedimientos](procedimientos-almacenados.md) · [Regresión de integridad](pruebas.md#regresión-de-integridad-para-la-rúbrica)
- **E6.** Se conserva 401 ante una credencial técnica sin JWT de usuario y 403 cuando el JWT pertenece a un CLIENTE sin privilegios. El verificador observó ambos estados al editar precio y al asignar rol. La denegación satisface el objetivo de seguridad. El 401 del primer caso difiere del 403 literal y se registra como una desviación del contrato planificado. [Contratos HTTP](api.md) · [E6 en la matriz](trazabilidad-stride-cwe.md#desviación-documentada-de-e6)
- La validación cubre la configuración académica local. La administración del host, la rotación de secretos, la revocación de certificados, la integridad del reloj y el abuso distribuido conservan riesgos operativos. La prueba D3 verificó el límite y la recuperación por instancia. [Informe de seguridad](seguridad.md)

El SHA-256 del Word coincide con la copia validada. Su valor es `BD9B372183239A3BAAE07CB4226366A9D2B21FDB7ABFB9A8907AAEA2C09E721E`. [Planificación original](SecureShop_Matriz_STRIDE_VFinal.docx)

## Repositorio público

Se verificó sin autenticación que el repositorio de GitHub tiene visibilidad pública y `main` como rama predeterminada. Los resultados anteriores corresponden a la instantánea validada indicada en cada evidencia. [SecureShop en GitHub](https://github.com/MartinCordero7/Secure-Shop)

## Entrega definitiva y contribuciones individuales

Repositorio definitivo:
https://github.com/MartinCordero7/Examen-DSS-SecureShop

Repositorio de procedencia:
https://github.com/MartinCordero7/Secure-Shop

### Martin Cordero

- Verificacion de integridad de ordenes.
- Atomicidad, rollback, concurrencia e idempotencia.
- Automatizacion de pruebas mediante PowerShell.
- 35 pruebas aprobadas en 47.57 segundos.
- Documentacion y cierre de la entrega.
- Commit de verificacion: c39a291.

### Anabel Davila

- Verificacion de autenticacion, autorizacion y auditoria.
- Diagnostico y solucion de OpenSSL en Windows.
- Correccion de interferencia entre pruebas de seguridad.
- 25 pruebas aprobadas y 1 omitida en 18.82 segundos.
- Documentacion de evidencias.
- Commits: 400ab6e y 3e6c86f.

### Evidencias individuales

- [Integridad](evidencias/entrega-definitiva/martin-integridad.md)
- [Seguridad](evidencias/entrega-definitiva/anabel-seguridad.md)

La validacion integral de la version definitiva se
realizara desde la rama main del nuevo repositorio.
