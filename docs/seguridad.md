# Informe de hallazgos y correcciones

## Principios de seguridad y evidencias

| Principio | Aplicación y verificación |
| --- | --- |
| Zero Trust | Cada operación protegida de Órdenes obtiene del servicio de Usuarios la identidad y los roles vigentes. Las consultas de CLIENTE filtran por propietario en SQL. Los clientes HTTP de Órdenes comprueban TLS y el contrato de las respuestas de Usuarios y Productos. Las pruebas rechazan JWT manipulados, roles retirados, UUID ajenos y respuestas inválidas. [Contratos](api.md) · [Modelo y resultados](trazabilidad-stride-cwe.md) |
| Shift Left | Las validaciones de autorización, precisión decimal y límites tienen pruebas automatizadas en el repositorio. Antes de integrar cambios en Órdenes se ejecutan las unitarias del servicio y la regresión aislada de API, PostgreSQL y Compose. El ensayo SQL fuerza una falla y verifica el rollback dentro del ciclo de desarrollo. [Comandos y evidencias](pruebas.md#regresión-de-integridad-para-la-rúbrica) |
| Mínimo privilegio | Las rutas declaran sus roles, los permisos técnicos distinguen lectura, reserva, confirmación y liberación, y `orders_app` ejecuta con permisos de datos acotados. Las pruebas Docker comprueban la denegación por alcance y la ausencia de DDL y de accesos cruzados. [Identidades y redes](arquitectura.md) · [Ensayos de privilegios](pruebas.md#compra-procedimientos-y-persistencia) |
| Defensa en profundidad | Nginx limita tasa y tamaño. Las aplicaciones validan credenciales, permisos y datos. PostgreSQL aplica restricciones, transacciones y auditoría con actor y request ID. La suite comprueba tanto los rechazos HTTP como el SQL directo y la correlación sin JWT en los logs. [Regresión de integridad](pruebas.md#regresión-de-integridad-para-la-rúbrica) |

| Hallazgo inicial o riesgo de integración | Corrección |
| --- | --- |
| Sincronización de TypeORM y `create_all` en el arranque | Migraciones versionadas explícitas, cuentas DDL separadas y arranque condicionado a su finalización |
| Contraseña embebida en el Compose anterior de Productos, ejemplos de secretos y contraseñas de la semilla | Variables obligatorias, generador de valores independientes, ejemplos vacíos y semilla administrativa bajo demanda |
| Nueva cuenta con contraseña derivada de la cédula | Contraseña inicial administrada o valor aleatorio descartado. El reset administrativo invalida JWT anteriores |
| Pruebas de Usuarios referían al antiguo endpoint raíz | Pruebas ajustadas a la ruta de salud y a los contratos REST actuales |
| Validar el JWT solo en emisión dejaría sesiones y roles obsoletos | Firma HS256, expiración obligatoria, issuer, audience, tipo `access`, tokenVersion y estado del usuario comprobados en Usuarios; roles consultados en PostgreSQL |
| Una actualización administrativa podía guardar una versión de sesión obsoleta en concurrencia con logout o reset | La actualización escribe únicamente los campos del DTO. El cambio de tokenVersion queda en las operaciones de revocación |
| Exposición de errores, entradas no declaradas y órdenes de otros usuarios | Errores sanitizados, DTO cerrados, RBAC en cada ruta y propiedad filtrada en SQL. Una orden ajena responde 404 |
| Inyección SQL y consumo amplio de recursos | Consultas de repositorio y expresiones parametrizadas, UUID y cantidades validados, paginación y ordenamientos fijos, límites de tamaño y tasa |
| Suplantación técnica y exposición de rutas internas | Credenciales distintas por alcance, listas cerradas de cabeceras reenviadas, rutas internas excluidas del Gateway y aislamiento de bases |
| Sobreventa, manipulación de precio, duplicación y respuestas remotas ambiguas | Bloqueos deterministas, contador reservado, idempotencia durable, importes Decimal y reconciliación de estados |
| Swagger disponible sin activación expresa | Documentación habilitable solo en desarrollo, fuera de la configuración pública del Gateway |
| Faltaban procedimientos en los caminos de ejecución | `sp_validar_usuario`, `sp_validar_producto`, `sp_reservar_stock` y `sp_crear_orden` se integran con TypeORM y SQLAlchemy. Tienen parámetros tipados, privilegios del invocador y permisos explícitos de ejecución |
| El arranque limpio requería preparar `.env` y el administrador por separado | Inicialización de credenciales por volumen, modo demo restringido a loopback y carga idempotente de usuarios y catálogo |
| La atribución de peticiones protegidas se limitaba al identificador de solicitud | Registros correlacionados con actor y fecha UTC. Se usan rutas de operación y se omiten los cuerpos y cabeceras de autorización |
| Los límites de solicitudes carecían de una cuota explícita de conexiones concurrentes | Nginx limita por dirección de cliente y responde 429 |

La revisión cubre aspectos de control de acceso, autenticación, inyección, configuración y manejo de errores de OWASP Top 10, y varios riesgos de OWASP API Security Top 10, entre ellos API1, API2, API3, API4, API5, API8 y API10. La verificación de estos controles sigue el alcance registrado en el reporte de pruebas. [OWASP Top 10](https://owasp.org/Top10/) · [OWASP API Security Top 10 2023](https://api-security.owasp.org/editions/2023/en/0x11-t10/)

## Rotación antes de reutilizar entornos anteriores

1. Identifica las cuentas, secretos JWT y contraseñas de ejemplo utilizados anteriormente. Considera expuesto cualquier valor que haya aparecido en material versionado o distribuido.
2. Con el entorno aislado, rota credenciales de administrador, migración y ejecución con `ALTER ROLE` o el mecanismo de secretos de la plataforma. Actualiza los volúmenes de credenciales de los consumidores y recrea los procesos que las cargan al inicio. `credentials-init` detecta si un valor del entorno difiere de su archivo persistido.
3. Rota `JWT_SECRET` y reinicia Usuarios coordinadamente. Los tokens firmados con la clave anterior dejan de ser válidos. Restablece las contraseñas de cuentas de demostración o inicializadas con cédula y comprueba qué roles siguen asignados.
4. Rota cada credencial técnica en Productos y Órdenes de forma coordinada dentro de una ventana de mantenimiento. Las órdenes ya aceptadas quedan pendientes hasta recuperar la comunicación dentro de las políticas de reintento.
5. Protege los volúmenes de credenciales y los archivos locales opcionales con permisos del usuario de despliegue o un almacén de secretos. Revisa el historial de origen y los artefactos que pudieran conservar valores.

## Alcance de la evidencia

La auditoría de SQL confirmó consultas TypeORM enlazadas para identidad, usuarios y roles, y consultas SQLAlchemy enlazadas para catálogo, reservas, pedidos, filtros y paginación. Los ordenamientos son columnas fijas. El código SQL de los procedimientos usa operadores y relaciones estáticos, sin SQL dinámico. [Procedimientos](procedimientos-almacenados.md) · [MITRE CWE-89](https://cwe.mitre.org/data/definitions/89.html)

Los eventos de pedidos y las actualizaciones de catálogo se persisten con UTC y UUID del actor. Las cuentas runtime carecen de permisos para alterarlos o borrarlos. La retención, exportación y protección contra administradores del host dependen de la operación del despliegue. La CA demo tiene clave privada separada, y la configuración principal exige TLS también para HTTP interno y PostgreSQL. [Trazabilidad STRIDE–CWE](trazabilidad-stride-cwe.md)

La validación integral confirmó el bloqueo de seis accesos cruzados a PostgreSQL, restricciones de scope técnico, trazabilidad del pedido en los cuatro procesos y ausencia del JWT de prueba en sus registros. Se verificaron el aislamiento de red y los permisos de base de datos por separado. [Reporte y evidencia](pruebas.md)

El caso D3 comprobó el tope y la recuperación de cada pool en instancias independientes. Quedan fuera de esa evidencia el agotamiento de `statement_timeout` y `lock_timeout`, la saturación del proceso principal a través del Gateway y el abuso distribuido. La revisión de TLS comprobó CA y nombre del Gateway, con alcance de revocación limitado en Schannel. El cierre probó además la verificación de nombre, el rechazo de HTTP en configuración y las redirecciones desactivadas en los clientes HTTPX internos. [Resultado D3](pruebas.md#d3-y-verificaciones-manuales-adicionales) · [Cierre STRIDE](pruebas.md#cierre-de-las-verificaciones-stride)

E6 conserva HTTP 401 para una credencial técnica sin JWT de usuario y HTTP 403 cuando el llamante también presenta un JWT CLIENTE. Se observaron ambos resultados al intentar editar un precio y asignar un rol. La denegación confirma el objetivo de mínimo privilegio. El 401 del primer caso constituye la desviación documentada frente al 403 literal del Word. Una identidad técnica comprometida aún puede ejecutar los scopes que le fueron concedidos. [Decisión E6](trazabilidad-stride-cwe.md#desviación-documentada-de-e6)

La cabecera temprana `PENDIENTE` conserva un identificador durable para idempotencia y reconciliación. Entre los commits de inventario y orden puede verse una discrepancia transitoria. La convergencia requiere recuperar los servicios y sus datos. Restauraciones desalineadas requieren conciliación operativa. [Decisiones de entrega](entrega.md#decisiones-arquitectónicas-y-riesgos-residuales)
