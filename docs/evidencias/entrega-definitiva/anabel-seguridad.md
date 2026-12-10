# Evidencia de verificacion de seguridad

## Responsable

Anabel Davila - JuDav-093

## Fecha

10/12/2026

## Version base evaluada

253ac813fe258c2af183049d09e2daa364640c5c

## Entorno

- Windows y PowerShell 5.1.
- Python 3.12.10.
- pytest 9.0.2.
- Docker Compose.
- OpenSSL 3.2.1 de Git.
- Proyecto aislado: secureshop-test-examen-07b272fc.
- Puerto: 18110.

## Hallazgos y correcciones

1. Configuracion incorrecta de OpenSSL:
   Se identifico una referencia a un archivo openssl.cnf
   inexistente. Se corrigieron las variables de entorno
   utilizando la configuracion disponible de Git.

2. Interferencia entre pruebas de autenticacion:
   Las pruebas de saturacion agotaban la cuota de login.
   Se modifico tests/conftest.py para ejecutar estas
   pruebas al final de la bateria.

3. Se conservaron los limites de seguridad de Nginx
   y NestJS, sin modificar las respuestas esperadas.

## Resultados finales

- 25 pruebas aprobadas.
- 0 pruebas fallidas.
- 0 errores.
- 1 prueba omitida.
- Tiempo de ejecucion: 18.82 segundos.
- Dos pruebas TLS aprobadas.
- Entorno Docker temporal eliminado correctamente.

## Limitaciones

La prueba omitida requiere acceso directo al
microservicio Usuarios en el entorno temporal.

## Conclusion

La bateria de seguridad ejecutable fue aprobada.
Se mejoro la reproducibilidad de las pruebas en Windows
y se corrigio la interferencia entre escenarios de
autenticacion y saturacion.
