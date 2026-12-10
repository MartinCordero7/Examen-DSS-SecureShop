# Evidencia de verificacion de integridad

## Responsable

Martin Cordero - MartinCordero7

## Fecha

10/12/2026

## Version evaluada

253ac813fe258c2af183049d09e2daa364640c5c

## Entorno

- PowerShell 5.1
- pytest 9.0.2
- Docker Compose
- Proyecto aislado: secureshop-test-examen-9ae58215
- Puerto: 18109

## Alcance de verificacion

- Persistencia atomica de ordenes.
- Restricciones de integridad PostgreSQL.
- Rollback de transacciones.
- Concurrencia de inventario.
- Idempotencia y reconciliacion.
- Configuracion de Docker Compose.

## Resultados

- 35 pruebas aprobadas.
- 0 pruebas fallidas.
- 0 pruebas omitidas.
- Tiempo de ejecucion: 47.57 segundos.
- Tres microservicios saludables.
- Tres bases de datos saludables.
- Gateway Nginx saludable.
- Orden de ejemplo confirmada por 17.83.
- Segunda ejecucion de la semilla reutilizo la misma orden.
- Limpieza del entorno temporal completada.

## Conclusion

La bateria de integridad fue aprobada en su totalidad.
La ejecucion utilizo recursos Docker aislados y reutilizo
la cache de construccion disponible.
