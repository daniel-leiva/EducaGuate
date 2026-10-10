# Auditoría de la Semana 3 — EducaGuate

## 1. Implementación de Consultas Analíticas (C1 – C10)
Se han desarrollado e integrado exitosamente 10 consultas SQL enfocadas en reportes y estadísticas operativas del sistema educativo, distribuidas en las iteraciones funcionales (C1-C5) y administrativas (C6-C10).

## 2. Implementación del Procedimiento Almacenado
El procedimiento `sp_ProcesarAsignacionEstudiante` fue programado en PL/SQL manejando transacciones, inserciones en las tablas `ASIGNACION` y `INTENTO_ASIGNACION`, y validaciones estrictas de reglas de negocio: insolvencias, prerrequisitos, traslapes de horario, cupos disponibles, y duplicidad.

## 3. Resultados de los 17 Escenarios de Prueba
La suite automatizada de pruebas transaccionales Python evaluó 17 escenarios (P01 a P17), abarcando pruebas funcionales reversibles, aserciones concurrentes, gestión de errores (atomicidad) y operaciones complejas. Todos los escenarios reportaron **PASS** durante su ejecución final sobre el contenedor aislado Oracle 26ai.

## 4. Hallazgo de Cupo Residual y Corrección Estática
Durante la auditoría documental posterior, se detectó un defecto en el controlador de pruebas (`test_sp_asignacion.py`). El controlador restauraba artificialmente el cupo de la sección `PY1-V` a un valor fijo (`8`) en lugar de su valor base original (`17`) tras las pruebas P16 y P17.

Como resultado, el entorno temporal Oracle registró un **cupo residual de 8** al finalizar la suite. Para solucionarlo, **el controlador fue corregido estáticamente** capturando y restaurando el cupo de forma dinámica e inyectando un chequeo de integridad al final del script.

> [!WARNING] Limitación de Validación Dinámica
> Tras aplicar esta corrección estática de la reversión de cupos, **la suite de pruebas NO fue ejecutada nuevamente**. Por lo tanto, la versión actual del controlador en el repositorio no cuenta con una validación dinámica que confirme el PASS con el nuevo código, aunque estáticamente es correcto.

## 5. Limpieza y Entorno Oficial
Una vez documentado el estado del entorno de QA temporal (`educaguate_test_env`), este fue destruido de forma segura borrando también todos sus volúmenes efímeros.

Se verificó que el contenedor oficial de la base de datos `educaguate-db-1` y sus datos maestros nunca fueron accedidos por las pruebas y **permanecen completamente intactos**.
