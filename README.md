# Sistema Académico y Campus Virtual — EducaGuate

Proyecto académico del **Grupo 3** para el curso **Bases de Datos I**. EducaGuate reúne gestión académica, programación de secciones, evaluación, finanzas y certificaciones en una aplicación web Flask con Oracle.

Este documento describe las capacidades presentes en el repositorio. La existencia de código, SQL o pruebas no acredita por sí sola una instalación ni una ejecución satisfactoria en Oracle. Las instrucciones siguientes son para preparar un entorno propio; no ejecutan automáticamente cambios en una base existente.

## 1. Alcance funcional actual

La aplicación registra siete blueprints: inicio, estudiantes, carreras, cursos, pensums, operaciones y financiero. Las rutas están en [app/routes/](app/routes/), los formularios en [app/forms/](app/forms/) y la lógica de negocio en [app/services/](app/services/).

| Módulo | Capacidades implementadas | Acceso principal |
|---|---|---|
| Estudiantes | Listado con filtros y paginación, expediente, alta con matrícula inicial, edición, retiro de matrícula y eliminación excepcional condicionada por dependencias | `/estudiantes/` |
| Carreras y programas | Listado, detalle, creación, edición, inactivación, reactivación y eliminación excepcional sin dependencias | `/carreras/` |
| Cursos | Listado, detalle, creación, edición y eliminación excepcional protegida por dependencias | `/cursos/` |
| Pensums | Listado, detalle, creación, edición de versión/vigencia, activación, desactivación y eliminación condicionada | `/pensums/` |
| Malla y prerrequisitos | Agregar, editar y retirar cursos; agregar, editar y eliminar requisitos entre cursos del pensum; validación de ciclos en el servicio | `/pensums/<id_pensum>/curriculum` |
| Docentes y aulas | Listado, creación, edición y eliminación condicionada por relaciones | `/operaciones/docentes`, `/operaciones/aulas` |
| Secciones | Listado, detalle, creación, edición y eliminación con controles de dependencias | `/operaciones/secciones` |
| Docentes de sección y horarios | Asociar docentes, cambiar roles y retirarlos; agregar, editar y eliminar bloques de horario | Detalle y listado de secciones |
| Asignación de estudiantes | Formulario que invoca el procedimiento Oracle y presenta su resultado | `/operaciones/asignaciones/nueva` |
| Actividades y notas | Crear, editar y eliminar actividades; registrar o actualizar puntos por actividad y consultar acumulados | Detalle de sección → Actividades / Notas |
| Sesiones y asistencia | Crear sesiones y registrar o actualizar asistencia individual; consultar resumen | Detalle de sección → Asistencia |
| Actas | Consultar, crear abierta, capturar detalles oficiales y cerrar definitivamente | Detalle de sección → Acta |
| Zona de riesgo | Reporte filtrable por período, carrera y sección; opción de mostrar solo riesgo | `/operaciones/reportes/riesgo` |
| Cuotas | Listado, detalle, alta, edición, anulación y eliminación bajo reglas del servicio | `/financiero/cuotas` |
| Pagos | Listado, detalle y registro de abonos parciales o completos; no hay rutas de edición o eliminación de pagos | `/financiero/pagos` |
| Solvencia | Listado y detalle por estudiante con cuotas, pagos, saldos y deuda vencida | `/financiero/solvencia` |
| Certificaciones | Emisión para estudiante solvente, listado, detalle, anulación, QR SVG, impresión y verificación por código/token | `/financiero/certificaciones` |

Los identificadores entre `<...>` son marcadores: deben reemplazarse por IDs obtenidos de los listados, no copiarse literalmente al navegador.

**Acceso por navegación:** la barra de navegación enlaza los catálogos, finanzas y reportes. Las pantallas de evaluación y actas se alcanzan desde el detalle de sección. El formulario de asignación existe, pero no tiene un enlace en las plantillas actuales: se accede escribiendo su URL. `/health/db` es un endpoint técnico, también por URL.

**Alcance parcial o ausente:** no hay autenticación, gestión de usuarios de acceso ni autorización por roles. TITULAR, CATEDRATICO e INSTRUCTOR son roles docentes de una sección, no permisos de acceso. No hay mantenimiento web de equivalencias o módulos temáticos, ni CRUD de períodos académicos; estos últimos se consultan para seleccionar períodos existentes. No se implementan entrega de archivos de tareas, participación en foros ni evaluación del desempeño docente: los tipos de actividad son registros de evaluación académica.

## 2. Tecnologías y versiones declaradas

| Componente | Evidencia del repositorio |
|---|---|
| Python | Imagen `python:3.12-slim` en [Dockerfile](Dockerfile); para ejecución nativa se recomienda utilizar la misma versión 3.12 |
| Flask | `3.1.3` |
| SQLAlchemy | `2.1.4`, uso directo; no Flask-SQLAlchemy |
| python-oracledb | Paquete `oracledb==26.0.1` |
| Formularios y CSRF | Flask-WTF `1.2.2`, WTForms `3.2.2` |
| Plantillas | Jinja2 `3.1.6`, HTML renderizado en servidor |
| QR | segno `1.6.6`, generación SVG en servidor |
| Configuración | python-dotenv `1.2.4` |
| Alembic | `1.20.0`; no es el mecanismo de instalación del esquema |
| Frontend | Tailwind CSS v4, CSS local y JavaScript propio; sin aplicación SPA |
| Compilación CSS | `tailwindcss` y `@tailwindcss/cli` declarados como `^4.3.3`; lockfile con Tailwind `4.3.3` |
| Node.js | Imagen `node:22-slim` en la etapa de compilación CSS |
| Oracle | DDL declarado para Oracle 12.2 o superior; Compose usa Oracle Database Free con etiqueta configurable |

Las dependencias Python completas y sus versiones están fijadas en [requirements.txt](requirements.txt). Las del frontend están en [package.json](package.json) y [package-lock.json](package-lock.json).

[compose.yaml](compose.yaml) utiliza por defecto `container-registry.oracle.com/database/free:latest`. Una etiqueta `latest` no fija una versión de servidor, por lo que no se afirma que toda instalación utilice exactamente Oracle 26ai. La versión del controlador tampoco determina la versión del servidor. No se ha certificado aquí compatibilidad ejecutada contra todas las versiones admitidas por el encabezado del DDL.

## 3. Arquitectura y gestión de datos

```text
Navegador
   ↓
Flask: Application Factory + Blueprints + formularios CSRF
   ↓
Servicios de negocio
   ├─ SQLAlchemy ORM y SQL parametrizado
   ├─ consultas oficiales para reportes
   └─ cursor python-oracledb → procedimiento de asignación
   ↓
Oracle: tablas + PK/FK/UNIQUE/CHECK + índices + triggers
```

### Database First

El [DDL oficial](database/ddl/05_DDL_Oracle_EducaGuate.sql) crea la estructura. La aplicación no crea tablas al arrancar ni carga los datos maestros. Los modelos ORM representan tablas existentes; no sustituyen el DDL ni sus triggers.

Hay **26 tablas y 24 modelos ORM**. MODULO_TEMATICO y EQUIVALENCIA existen en Oracle pero no tienen clase ORM propia en `app/models/`; EQUIVALENCIA se consulta desde el SQL del procedimiento.

Alembic está inicializado en [migrations/env.py](migrations/env.py), con un bloqueo explícito de `revision --autogenerate`. Ese bloqueo no equivale a bloquear técnicamente todos los demás comandos de Alembic. La política del proyecto es preparar el esquema con los SQL oficiales, sin `alembic upgrade`, `downgrade`, `stamp` ni `Base.metadata.create_all()` sobre Oracle. Algunas pruebas crean estructuras SQLite en memoria para sus fixtures; eso no es el procedimiento de instalación de EducaGuate.

### Conexión y sesiones

[app/config.py](app/config.py) carga variables de entorno y construye una URL `oracle+oracledb` con servicio Oracle. No se observa inicialización de Oracle Client Thick; la aplicación utiliza el controlador sin esa configuración adicional.

[app/database.py](app/database.py) crea el engine con `pool_pre_ping=True` y una fábrica `sessionmaker`, almacenados en las extensiones de Flask:

- `get_db_session()`: confirma al terminar correctamente, revierte ante excepción y siempre cierra.
- `get_db_read_session()`: no hace commit y cierra al terminar; no configura por sí mismo permisos Oracle de solo lectura.
- Otros servicios administran explícitamente sus sesiones y commits. Cuando reciben una sesión externa, el llamador controla su ciclo de vida según el servicio.

Si falta DB_PASSWORD fuera de producción, Config selecciona SQLite en memoria como apoyo para pruebas. **Eso no habilita una instalación funcional alternativa a Oracle:** no crea tablas y varias consultas y el procedimiento requieren Oracle.

## 4. Base de datos y diagramas

Conteos comprobados directamente en el DDL:

| Objeto | Cantidad |
|---|---:|
| Tablas / PK | 26 / 26 |
| FK | 33 |
| Restricciones UNIQUE / CHECK | 21 / 46 |
| Índices explícitos | 22: 21 ordinarios y 1 único condicional |
| Triggers | 8 |
| Procedimiento independiente | 1, en archivo separado |
| Consultas oficiales | 10 |

Los índices automáticos de soporte de PK/UNIQUE no se cuentan como índices explícitos.

| Dominio | Tablas |
|---|---|
| Académico | CARRERA_PROGRAMA, PENSUM, ESTUDIANTE, ESTUDIANTE_PENSUM, CURSO, PENSUM_CURSO, PRERREQUISITO, MODULO_TEMATICO, EQUIVALENCIA |
| Programación y asignación | PERIODO_ACADEMICO, DOCENTE, AULA, SECCION, SECCION_DOCENTE, HORARIO_SECCION, INTENTO_ASIGNACION, ASIGNACION |
| Evaluación y asistencia | ACTIVIDAD_EVALUATIVA, NOTA_ACTIVIDAD, SESION_CLASE, ASISTENCIA |
| Financiero y documental | CUOTA, PAGO, CERTIFICACION, ACTA_SECCION, DETALLE_ACTA |

Relaciones centrales:

```text
Programa → Pensum → Pensum_Curso ← Curso
              ↑
      Estudiante_Pensum ← Estudiante

Curso + Período → Sección
                    ├─ Docentes y horarios
                    ├─ Intentos → Asignaciones
                    ├─ Actividades → Notas por asignación
                    ├─ Sesiones → Asistencias por asignación
                    └─ Acta → Detalles oficiales por asignación

Estudiante → Cuotas → Pagos
Estudiante → Certificaciones
```

[database/diagrams/](database/diagrams/) contiene el diseño de Oracle SQL Developer Data Modeler [EducaGuate_Esquema_Relacional.dmd](database/diagrams/EducaGuate_Esquema_Relacional.dmd) y su carpeta acompañante. Deben mantenerse juntos. El diseño contiene un modelo completo con 26 definiciones de tabla y cuatro modelos por dominio: académico, programación/asignaciones, evaluación/actas y finanzas/certificaciones. Los diagramas apoyan la explicación; el SQL oficial determina las restricciones ejecutables.

### Reglas y límites de integridad

- Carné, DPI, correos y códigos relevantes tienen restricciones de unicidad.
- PRERREQUISITO referencia dos cursos del mismo pensum mediante FK compuestas.
- Una asignación debe corresponder a un intento aceptado del mismo alumno y sección.
- La nota de actividad es una cantidad de puntos: debe ser no negativa y no superar su ponderación.
- Las ponderaciones de una sección no pueden superar 100; al cerrar el acta deben sumar 100.
- El resultado oficial es APROBADO si `nota_final >= 61` **y** `porcentaje_asistencia >= 80`; en otro caso es REPROBADO.
- El acta cerrada no se puede modificar, reabrir ni eliminar. También se bloquean notas y detalles asociados. Esto no congela todas las tablas relacionadas, como sesiones y asistencias.
- No hay cascadas ON DELETE en el DDL: las referencias existentes pueden impedir eliminar padres.
- Solvencia, traslape del estudiante y admisión por cupo son reglas del procedimiento; una consulta de reporte no bloquea escrituras.

## 5. Diez consultas oficiales y cobertura web

Todos los archivos están en [database/queries/](database/queries/).

| # | Archivo | Comportamiento real | Pantalla web |
|---|---|---|---|
| 1 | [01_certificacion_estudios.sql](database/queries/01_certificacion_estudios.sql) | Historial por carné, aprobados y reprobados de actas cerradas | `/estudiantes/certificacion?carne=EG2025001` |
| 2 | [02_top10_promedio_carrera.sql](database/queries/02_top10_promedio_carrera.sql) | Promedio acumulado ponderado por créditos; ROW_NUMBER por programa activo, hasta 10 | `/operaciones/reportes/promedios` |
| 3 | [03_secciones_ocupacion_90.sql](database/queries/03_secciones_ocupacion_90.sql) | Ocupación >90% en períodos ACTIVO, calculada desde máximo menos disponible | `/operaciones/reportes/ocupacion` |
| 4 | [04_intentos_sin_prerrequisitos.sql](database/queries/04_intentos_sin_prerrequisitos.sql) | Intentos con motivo FALTA_PRERREQUISITO y reconstrucción de faltantes | Sin pantalla específica |
| 5 | [05_tasa_desercion_reprobacion.sql](database/queries/05_tasa_desercion_reprobacion.sql) | Tasas por curso, docente y rol; fecha final del período dentro de los últimos 12 meses | Sin pantalla específica |
| 6 | [06_traslapes_aulas.sql](database/queries/06_traslapes_aulas.sql) | Misma aula y día, horas superpuestas y períodos con fechas intersectadas | Sin pantalla específica |
| 7 | [07_promedio_alto_insolvencia.sql](database/queries/07_promedio_alto_insolvencia.sql) | Promedio ponderado >85 y deuda vencida positiva | `/operaciones/reportes/insolvencia` |
| 8 | [08_asistencia_virtual.sql](database/queries/08_asistencia_virtual.sql) | Promedio de asistencia de secciones VIRTUAL sobre sesiones hasta la fecha | Sin pantalla específica |
| 9 | [09_top5_asignaturas_reprobadas.sql](database/queries/09_top5_asignaturas_reprobadas.sql) | Cinco cursos con más resultados REPROBADO en actas cerradas | `/operaciones/reportes/reprobados` |
| 10 | [10_catedraticos_sin_notas.sql](database/queries/10_catedraticos_sin_notas.sql) | Titulares/catedráticos de secciones con alumnos y actividades pero cero notas, tras >60% del período ACTIVO | Sin pantalla específica |

Las pantallas 2, 3, 7 y 9 también tienen alias `/operaciones/reportes/consulta-2`, `consulta-3`, `consulta-7` y `consulta-9`. [report_service.py](app/services/report_service.py) lee esos cuatro archivos SQL en tiempo de ejecución. La consulta 1 está reproducida como SQL parametrizado en [student_service.py](app/services/student_service.py), en lugar de leer su archivo.

Precisiones para interpretar los reportes:

- Consulta 2: calcula el promedio global del alumno y lo atribuye a cada programa activo, sin limitar el historial a la malla de ese programa.
- Consulta 3: no cuenta ASIGNACION.
- Consulta 4: utiliza el pensum actualmente activo; no conserva una fotografía del currículo en la fecha del intento.
- Consulta 5: incluye INSTRUCTOR y una tasa combinada sin doble conteo; no exige acta cerrada ni excluye asignaciones anuladas.
- Consulta 8: PRESENTE, TARDE y JUSTIFICADA son favorables; faltantes no suman. Excluye ANULADA y conserva DESERTADA. La agrupación final no incluye período, por lo que puede mezclar códigos de sección repetidos entre períodos.
- Consulta 9: cuenta reprobaciones, no estudiantes distintos; desempata por código y devuelve como máximo cinco.
- Consulta 10: mide ausencia total de notas de la sección, no autoría docente; una sola nota excluye esa sección. No exige que las actividades estén vencidas.

El reporte de riesgo y las vistas de solvencia o certificación no agregan pantallas para las consultas oficiales que figuran como ausentes.

## 6. Procedimiento de asignación

Archivo: [01_sp_ProcesarAsignacionEstudiante.sql](database/procedures/01_sp_ProcesarAsignacionEstudiante.sql).

Recibe carné, código de sección, año y ciclo, y devuelve un texto en `p_resultado OUT VARCHAR2`. [operations_service.assign_student](app/services/operations_service.py) lo invoca realmente mediante `cursor.callproc()`, normalizando carné, sección y ciclo a mayúsculas.

Orden comprobado en el PL/SQL:

1. Buscar y bloquear estudiante con FOR UPDATE.
2. Buscar período y excluir CERRADO.
3. Buscar y bloquear sección del período; excluir CERRADA/CANCELADA.
4. Comprobar duplicidad estudiante–sección.
5. Comprobar deuda vencida.
6. Exigir exactamente un pensum ACTIVO y validar prerrequisitos por aprobado en acta cerrada o equivalencia con fecha válida.
7. Detectar traslapes con asignaciones ACTIVAS del mismo período.
8. Comprobar cupo.
9. Descontar cupo, crear intento ACEPTADO y ASIGNACION ACTIVA; devolver EXITO.

El traslape usa el mismo día y `inicio1 < fin2 AND fin1 > inicio2`: terminar exactamente cuando empieza la otra clase no es conflicto. Los bloqueos serializan solicitudes del mismo alumno y solicitudes por el cupo de la sección.

Los rechazos INSOLVENTE, FALTA_PRERREQUISITO, TRASLAPE_HORARIO y SIN_CUPO crean INTENTO_ASIGNACION. Las salidas por datos inexistentes, estado no elegible, duplicidad o pensum ausente/ambiguo no lo crean.

**Transacción:** el procedimiento no contiene COMMIT; usa SAVEPOINT y ROLLBACK TO ante errores técnicos, que vuelve a lanzar. La llamada web usa `get_db_session()`: confirma los retornos normales —incluidos intentos rechazados— y revierte ante excepción. Una sesión externa suministrada al servicio queda bajo control de su llamador.

**Límites:** admite período PLANIFICADO y sección PLANIFICADA; no comprueba explícitamente que el curso objetivo pertenezca al pensum activo. La duplicidad incluye asignaciones anuladas. Los intentos no son autónomos: un rollback del llamador los elimina. La presencia del archivo y del callproc no demuestra que esté instalado o que se haya ejecutado con éxito en una instancia concreta.

## 7. Actas, riesgo, solvencia y certificaciones

### Actas y resultados oficiales

La pantalla `/operaciones/secciones/<id_seccion>/acta` muestra acumulados calculados y detalles oficiales persistidos. Se capturan nota final y porcentaje de asistencia en DETALLE_ACTA; no se debe confundir esa captura con un cálculo automático obligatorio desde todas las actividades y asistencias.

El servicio excluye asignaciones anuladas al preparar el cierre y exige los detalles correspondientes; Oracle valida contexto, resultado 61/80, ponderaciones y cantidades al cerrar. Los reportes oficiales consultan actas CERRADA. No existe una tabla HISTORIAL_ACADEMICO: el historial se reconstruye mediante relaciones.

### Primera mitad y zona de riesgo

[risk_service.py](app/services/risk_service.py) define el corte como inicio más la mitad entera de los días del período, al inicio de ese día. Considera actividades cuya entrega y sesiones cuya fecha no superan el corte.

La zona es la suma de puntos de esas actividades: **riesgo si zona <31**; 31 no es riesgo. Cuenta AUSENTE como inasistencia registrada y PRESENTE/TARDE/JUSTIFICADA como asistencia favorable. Distingue ausencia de sesiones de un porcentaje real de cero. El reporte excluye asignaciones ANULADA y no sustituye el resultado oficial del acta.

### Cuotas, pagos y solvencia

No existe tabla SOLVENCIA. Se calcula saldo por cuota como monto menos pagos, excluyendo cuotas ANULADA y sumando los saldos positivos vencidos. Un estudiante sin cuotas tiene deuda vencida cero según esta lógica.

El servicio de pagos admite abonos hasta el saldo pendiente y cambia la cuota a PAGADA cuando queda saldada. Esas validaciones adicionales viven en Python; el DDL no contiene triggers financieros.

La web de solvencia utiliza CURRENT_DATE; el procedimiento y la consulta 7 usan SYSDATE. La primera depende de la zona de sesión y la segunda del reloj del servidor, por lo que pueden diferir en límites temporales. DATE incluye hora: el vencimiento no se interpreta necesariamente como final del día.

### Certificación verificable e impresión

La consulta de historial de estudiantes muestra aprobados y reprobados y no emite documentos. El módulo financiero sí crea CERTIFICACION y exige solvencia en [certification_service.py](app/services/certification_service.py); esa condición no es una constraint de CERTIFICACION en Oracle.

CERTIFICACION conserva estudiante, tipo, fecha, código, token y estado. El contenido de cursos aprobados se consulta desde actas cerradas al visualizar: no se guarda una copia inmutable del contenido emitido ni se incluyen equivalencias.

Rutas:

- `/financiero/certificaciones/<id_certificacion>`: detalle.
- `/financiero/certificaciones/<id_certificacion>/qr.svg`: QR SVG generado con segno, sin servicio externo.
- `/financiero/certificaciones/<id_certificacion>/imprimir`: HTML imprimible.
- `/financiero/verificar`: búsqueda por código o token.
- `/financiero/verificar/<token>`: válida, anulada o no encontrada.

La impresión utiliza `window.print()` en [certificacion_imprimir.html](app/templates/financial/certificacion_imprimir.html). El usuario puede guardar como PDF si su navegador lo permite; **no hay generación de PDF en servidor**.

El QR codifica una URL absoluta generada desde la petición. Si se abre la aplicación por 127.0.0.1, un teléfono no podrá usar esa dirección para acceder a la computadora. La configuración Compose publicada limita el acceso al equipo local. La verificación muestra información académica y omite DPI, correo, teléfono y dirección; eso no implica que las demás pantallas tengan control de acceso.

## 8. Estructura del repositorio

```text
educa_guate/
├── app/
│   ├── __init__.py          # Factory y registro de blueprints/CSRF
│   ├── config.py           # Variables y conexión
│   ├── database.py         # Engine y sesiones
│   ├── errors.py           # Respuestas y mensajes de error
│   ├── forms/              # Formularios Flask-WTF
│   ├── models/             # 24 clases ORM
│   ├── routes/             # 7 blueprints
│   ├── services/           # Reglas y operaciones
│   ├── static/             # CSS compilado y JavaScript
│   └── templates/          # Pantallas Jinja2
├── database/
│   ├── ddl/05_DDL_Oracle_EducaGuate.sql
│   ├── dml/07_Script_Maestro_INSERTS_EducaGuate.sql
│   ├── procedures/01_sp_ProcesarAsignacionEstudiante.sql
│   ├── queries/            # 10 consultas
│   └── diagrams/           # .dmd y archivos de Data Modeler
├── migrations/             # Infraestructura Alembic
├── src/input.css           # Fuente Tailwind
├── tests/                  # Pruebas aisladas e integración; revisar antes de usar
├── test_queries_it2.py      # Script de consulta Oracle
├── .env.example
├── .dockerignore
├── .gitignore
├── Dockerfile
├── compose.yaml
├── alembic.ini
├── package.json
├── package-lock.json
├── requirements.txt
├── run.py
└── README.md
```

No hay carpetas `scripts/` ni `docs/` en el estado inspeccionado, ni enunciado, plan de trabajo o informe técnico separado disponible para contrastar. Las referencias a requisitos en comentarios no acreditan funciones adicionales.

## 9. Requisitos y elección de modalidad

**Docker es opcional.** Cada integrante puede preparar su propia instancia y esquema Oracle con credenciales locales diferentes. No es necesario compartir instancia, usuario o contraseña con el grupo.

Hay dos modalidades documentadas:

| Modalidad | Requisitos |
|---|---|
| Aplicación nativa + Oracle propio | Git, Python 3.12 con venv/pip, Oracle Database disponible y cliente SQL; Node.js 22/npm para recompilar CSS |
| Compose: Oracle y web en contenedores | Git, Docker y Docker Compose V2; cliente SQL para preparar el esquema |

**Oracle Database es el motor servidor. SQL Developer, SQLcl y SQL*Plus son clientes. Instalar SQL Developer no instala Oracle Database.** Para la modalidad nativa, instalar o disponer del servidor y preparar la PDB son requisitos externos; este repositorio no incluye un instalador del motor.

El DDL declara Oracle 12.2+. Los valores FREEPDB1 y puerto 1521 corresponden a la configuración de ejemplo/Compose; una instalación propia puede tener otro servicio, host o puerto.

Las instrucciones de shell siguientes utilizan Bash, por ejemplo en Linux, macOS o WSL. Para activar un entorno virtual en PowerShell se usa `.venv\Scripts\Activate.ps1`. No se afirma validación de extremo a extremo en una computadora limpia ni en todos los sistemas operativos.

Obtener el repositorio usando la URL real proporcionada por el grupo:

```bash
git clone URL_REAL_DEL_REPOSITORIO educa_guate
cd educa_guate
cp .env.example .env
```

`URL_REAL_DEL_REPOSITORIO` es un marcador que debe sustituirse. Si ya se tiene el repositorio, basta con situarse en su raíz; no es necesario volver a clonarlo.

## 10. Configuración local

Editar `.env` localmente; no publicarlo ni copiar sus secretos en comandos compartidos.

| Variable | Uso |
|---|---|
| DB_HOST | Host de Oracle; nativo en el mismo equipo normalmente 127.0.0.1 |
| DB_PORT | Puerto de la conexión propia |
| DB_SERVICE | Nombre del servicio de la PDB, no el nombre de usuario |
| DB_USER | Esquema preparado para la aplicación |
| DB_PASSWORD | Contraseña de ese usuario |
| ORACLE_IMAGE | Imagen utilizada por el servicio db de Compose |
| ORACLE_ADMIN_PASSWORD | Contraseña administrativa al inicializar Oracle en Compose |
| ORACLE_VOLUME_NAME | Nombre del volumen; predeterminado educaguate-oracle-data |
| FLASK_DEBUG | Depuración local; 1 habilita modo de desarrollo |
| FLASK_ENV | Leído por Config; predeterminado development |
| FLASK_SECRET_KEY | Clave de firma/CSRF; requerida por Config en production/prod |
| WTF_CSRF_TIME_LIMIT | Vigencia del token CSRF en segundos; predeterminado 3600 |

Las tres últimas variables son reconocidas por el código aunque no figuran en `.env.example`. Config exige también DB_PASSWORD en production/prod. Para trabajo local, utilizar una clave propia en FLASK_SECRET_KEY evita depender de la clave de desarrollo incorporada.

**Diferencia de host:** `.env.example` trae DB_HOST=db. Para ejecutar Python en el host con Oracle local, cambiarlo a 127.0.0.1 o al host propio. Compose sobrescribe DB_HOST=db, DB_PORT=1521 y DB_SERVICE=FREEPDB1 para el servicio web, independientemente de esos valores en el archivo. El Compose actual no ofrece un cambio de modo automático para conectar web a un Oracle externo.

Cambiar ORACLE_ADMIN_PASSWORD en el archivo no es un procedimiento de cambio de contraseña de una base ya persistida. Las credenciales deben coincidir con las del servidor existente.

## 11. Preparar Oracle y el esquema

Esta sección describe una instalación nueva y **contiene pasos de escritura que debe realizar el responsable en su entorno de desarrollo**. No aplicar scripts a una base compartida o con información existente sin revisar su estado. No hay script de limpieza automática.

### 11.1. Disponer del motor

**Modalidad nativa:** iniciar o disponer de Oracle Database por los medios de su instalación y obtener host, puerto, servicio/PDB y una cuenta administrativa para preparar el esquema.

**Modalidad Compose:** configurar primero ORACLE_ADMIN_PASSWORD y las credenciales locales en `.env`, y ejecutar:

```bash
docker compose up -d db
docker compose ps
docker compose logs -f db
```

Compose publica Oracle en **127.0.0.1:1521**, usa FREEPDB1 y conserva datos en el volumen configurado. El healthcheck ejecuta SELECT 1 como administrador: no verifica las 26 tablas ni carga SQL. La inicialización puede tardar varios minutos; consultar estado y logs, no asumir un tiempo fijo.

No hay montaje de scripts de inicialización para el DDL/DML. **Compose no crea EDUCAGUATE, sus tablas, el procedimiento ni los datos de ejemplo.**

### 11.2. Crear un esquema vacío

En SQL Developer u otro cliente, conectar a la **PDB destino**, no a CDB$ROOT, con una cuenta administrativa. Para Compose: host 127.0.0.1, puerto 1521, servicio FREEPDB1, SYS con rol SYSDBA y la contraseña administrativa propia. Para Oracle nativo, utilizar los datos de su instalación.

Comprobar la PDB antes de crear el usuario:

```sql
SELECT SYS_CONTEXT('USERENV', 'CON_NAME') AS contenedor FROM DUAL;
```

Para un esquema nuevo llamado EDUCAGUATE, un administrador puede preparar los siguientes privilegios y cuota. Sustituir el marcador de contraseña de manera privada; no ejecutar CREATE USER si el usuario ya existe:

```sql
CREATE USER EDUCAGUATE IDENTIFIED BY "REEMPLAZAR_POR_CLAVE_LOCAL";
GRANT CREATE SESSION, CREATE TABLE, CREATE TRIGGER, CREATE PROCEDURE TO EDUCAGUATE;
ALTER USER EDUCAGUATE QUOTA UNLIMITED ON USERS;
```

USERS es el tablespace usado en el ejemplo; si la instalación utiliza otro, el administrador debe asignar el tablespace y cuota apropiados. Otro nombre de esquema también es posible si coincide con DB_USER. Estos pasos administrativos son preparación externa, no un archivo SQL adicional del repositorio.

Desconectar la cuenta administrativa y abrir una conexión como el usuario de aplicación. Verificar:

```sql
SELECT USER, SYS_CONTEXT('USERENV', 'CON_NAME') AS contenedor FROM DUAL;
SELECT COUNT(*) AS tablas_existentes FROM USER_TABLES;
```

Si ya existen tablas, detener la instalación y revisar el esquema elegido. Un conteo cero tampoco prueba ausencia de otros objetos: utilizar un esquema nuevo evita colisiones. El DDL no es idempotente.

### 11.3. Ejecutar los tres archivos oficiales

Como usuario de aplicación y en la PDB correcta, usar **Ejecutar script (F5)** en SQL Developer, o un cliente compatible con los separadores PL/SQL y las instrucciones del maestro.

Orden recomendado:

1. [database/ddl/05_DDL_Oracle_EducaGuate.sql](database/ddl/05_DDL_Oracle_EducaGuate.sql): estructura, índices y triggers.
2. [database/dml/07_Script_Maestro_INSERTS_EducaGuate.sql](database/dml/07_Script_Maestro_INSERTS_EducaGuate.sql): datos, estados históricos y cierre de actas.
3. [database/procedures/01_sp_ProcesarAsignacionEstudiante.sql](database/procedures/01_sp_ProcesarAsignacionEstudiante.sql): procedimiento usado por el formulario de asignación.

Revisar cada salida antes de continuar. Si un paso falla, no repetirlo ciegamente ni continuar con la carga siguiente. El DDL puede dejar objetos creados antes de un error. El maestro incluye WHENEVER SQLERROR, dos UPDATE y un COMMIT **antes de sus consultas finales de verificación**, no en la última línea. No ejecutarlo dos veces sobre los mismos datos.

El procedimiento puede crearse después del DDL y antes del DML; no se necesita para cargar el maestro, pero sí para asignar desde la web.

### 11.4. Verificación de solo lectura

```sql
SELECT COUNT(*) AS tablas FROM USER_TABLES;

SELECT object_name, object_type, status
FROM USER_OBJECTS
WHERE object_type IN ('TRIGGER', 'PROCEDURE')
ORDER BY object_type, object_name;

SELECT name, type, line, position, text
FROM USER_ERRORS
ORDER BY name, sequence;

SELECT COUNT(*) AS estudiantes FROM ESTUDIANTE;
SELECT COUNT(*) AS asignaciones FROM ASIGNACION;
SELECT COUNT(*) AS detalles FROM DETALLE_ACTA;
```

En un esquema exclusivo recién cargado se esperan **26 tablas, 14 estudiantes, 32 asignaciones y 24 detalles**. Deben existir ocho triggers y SP_PROCESARASIGNACIONESTUDIANTE en estado VALID; revisar USER_ERRORS. Un conteo de tablas no comprueba por sí solo las constraints ni la compilación.

Estos son resultados esperados por los archivos; cada integrante debe obtener y revisar los resultados de su propia instalación.

## 12. Ejecutar la aplicación

Preparar previamente la base según la sección 11 y la conexión según la sección 10.

### 12.1. Aplicación nativa

Desde la raíz, con Python 3.12 disponible:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m flask --app run.py run --host=127.0.0.1 --port=5000
```

Si el ejecutable local se llama python o python3, comprobar que sea la versión elegida y ajustar solo ese nombre.

El CSS compilado `app/static/css/styles.css` está incluido en el repositorio, por lo que Node no es necesario para servir los estilos ya generados. Si se modifican estilos o utilidades de las plantillas, instalar Node.js 22/npm y compilar desde la raíz:

```bash
npm ci
npm run build:css
```

Para desarrollo continuo puede utilizarse `npm run watch:css` en otra terminal. Estos comandos instalan dependencias frontend o actualizan el CSS: forman parte de la preparación de desarrollo, no de una verificación de solo lectura.

### 12.2. Aplicación y Oracle con Compose

Con el servicio db preparado y el esquema ya cargado:

```bash
docker compose up -d --build web
docker compose ps
docker compose logs -f web
```

Dockerfile compila Tailwind con Node y prepara Python con requirements.txt. La imagen web copia app/, run.py y database/queries/; no instala ni ejecuta el DDL/DML/procedimiento y no incluye la suite tests/.

Compose monta `./app:/app/app`, de modo que el CSS del host prevalece sobre el generado dentro de la imagen. Si se cambian estilos o utilidades, mantener actualizado el CSS del host con los comandos de compilación anteriores. FLASK_DEBUG permite recarga de desarrollo del código montado; cambiar dependencias requiere reconstruir la imagen.

El servicio web de este Compose depende del servicio db y utiliza su red interna; no corresponde a la modalidad nativa con Oracle externo.

### 12.3. Acceso y comprobaciones

Abrir en el navegador:

- [Inicio](http://127.0.0.1:5000/).
- [Salud de Oracle](http://127.0.0.1:5000/health/db).

También se puede consultar:

```bash
curl http://127.0.0.1:5000/
curl http://127.0.0.1:5000/health/db
```

La raíz devuelve HTML si se solicita text/html y JSON para clientes como curl; `/?format=json` fuerza JSON. La raíz puede responder aunque Oracle no esté disponible. El health consulta USER_TABLES y devuelve el conteo; si falla, responde 503. Solo se esperan 26 si ese usuario tiene exclusivamente las tablas del proyecto. No es una prueba completa de los módulos.

Estos arranques usan el servidor de desarrollo de Flask. El repositorio no define un despliegue productivo con servidor WSGI, autenticación y control de acceso.

## 13. Datos de demostración

El maestro está diseñado para poblar las 26 tablas; los resultados siguientes son deducciones estáticas para una carga inicial intacta y fechas compatibles:

| Caso | Datos confirmados |
|---|---|
| Alto promedio e insolvencia | EG2025001, Ana Lucia Lopez Perez: promedio histórico 92.33 y cuota de agosto de 2026 por Q650 sin pago |
| Conflicto de horario del alumno | EG2025002, Bruno Mateo Garcia Ruiz: BD1-A lunes 18–20 frente a WEB1-A lunes 19–21 |
| Ocupación | BD1-A y BD1-B de 2026/SEGUNDO tienen máximo 1 y disponible 0 |
| Colisión física | PROG2-A y WEB1-A en A101 el lunes |
| Virtualidad | PY1-V de 2026/SEGUNDO: tres alumnos y cuatro sesiones; consulta 8 deduce 83.33% |
| Reprobación histórica | BD1=5, PROG2=4, RED1=3, SO1=2, MAT1=1 |
| Certificación existente | Código CERT-EG2025002-001; también CERT-DB2025001-001 |
| Sección sin notas | BD2-A actual tiene un alumno y cuatro actividades; consulta 10 puede mostrar DOC001/TITULAR y DOC003/CATEDRATICO |

Para estudiar el procedimiento, el DML prepara los siguientes casos para **2026 / SEGUNDO**:

| Carné → sección | Resultado esperado |
|---|---|
| EG2025009 → BD2-A | EXITO, apoyado en equivalencia de BD1 |
| EG2025001 → BD2-A | RECHAZADO: INSOLVENTE |
| DB2025004 → BD2-A | RECHAZADO: FALTA_PRERREQUISITO |
| EG2025002 → WEB1-A | RECHAZADO: TRASLAPE_HORARIO |
| DB2025003 → BD1-B | RECHAZADO: SIN_CUPO |

Invocar el procedimiento o enviar formularios de escritura cambia datos; esta tabla no es una instrucción de prueba inocua. Los casos pueden cambiar tras nuevas operaciones. Las consultas temporales dependen del reloj Oracle y de los estados almacenados: 2026/SEGUNDO es el período marcado ACTIVO por el maestro, no un “ciclo actual” que se actualice automáticamente cada año.

## 14. Pruebas y verificaciones seguras

Revisar el código de cada prueba antes de ejecutarla. **No utilizar unittest discover indiscriminadamente.** Hay módulos que se conectan a Oracle al importarse y suites que crean estructuras o confirman cambios.

Para una comprobación acotada de interfaz/configuración sin conectar a Oracle, las siguientes dos suites usan HTTP local y simulaciones. Con dependencias instaladas, ejecutar en Bash:

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHON_DOTENV_DISABLED=1 DB_PASSWORD='' FLASK_ENV=development FLASK_DEBUG=0 \
python -B -m unittest tests.test_ui_tailwind tests.test_seguridad_infra
```

La desactivación de dotenv y DB_PASSWORD vacío seleccionan el engine SQLite en memoria para estas comprobaciones, sin crear el esquema Oracle. Estas pruebas no validan triggers ni el procedimiento.

Otras familias requieren distinguir su aislamiento:

- `tests/test_fase_1.py` usa la conexión configurada a Oracle y contextos que confirman transacciones; no es una prueba puramente aislada.
- Algunas suites con sufijo `_isolated` llaman create_app() sin imponer una URI SQLite. No basta el nombre para garantizar aislamiento respecto del .env.
- `tests/test_sp_asignacion.py` contiene commits, limpieza de datos y DDL de triggers de prueba; no ejecutarlo contra datos reales.
- `tests/test_sp_asignacion_oracle.py` tiene gate RUN_ORACLE_INTEGRATION y exige TEST_DB_* para `EDUCA_TEST` en 127.0.0.1:1522/FREEPDB1. Realiza escrituras temporales con rollback externo; requiere esquema y procedimiento preparados en la instancia aislada.
- [tests/docker-compose.test.yml](tests/docker-compose.test.yml) define una instancia de pruebas en 1522, con credencial administrativa TEST_DB_ADMIN_PASSWORD. No crea por sí solo el usuario, las tablas ni el procedimiento de prueba.
- SQLite y mocks sirven para probar servicios o respuestas HTTP; no reproducen todas las reglas Oracle.

No se publica un total de pruebas aprobadas ni se acredita integración Oracle sin ejecutar y registrar la validación correspondiente.

## 15. Seguridad, operación y colaboración

### Acceso y secretos

CSRFProtect está habilitado globalmente para solicitudes mutativas. **CSRF no es autenticación ni autorización.** Los usuarios que alcancen la aplicación no tienen separación por cuentas o permisos implementada.

Compose publica web y Oracle en 127.0.0.1. Mantener el alcance local para esta entrega. No exponer el depurador ni considerar el servidor Flask de desarrollo una instalación de producción. Las comprobaciones de Config sobre production no sustituyen revisar el comando real de arranque y su configuración de depuración.

No publicar .env, contraseñas, claves de firma ni cadenas de conexión con credenciales. .gitignore excluye .env, entornos y cachés, pero no impide forzar su inclusión ni elimina secretos ya versionados.

### Comandos habituales de Compose

```bash
docker compose ps
docker compose logs -f web
docker compose logs -f db
docker compose stop
```

`stop` detiene servicios sin eliminar el volumen. `up -d` inicia o recrea servicios según la configuración; no es equivalente a un reinicio garantizado.

**No usar la opción de eliminación de volúmenes de Compose para solucionar errores.** El volumen oracle_data, por defecto educaguate-oracle-data, contiene los datos persistidos. Eliminarlo destruye esa base.

### Problemas frecuentes

| Síntoma | Qué revisar |
|---|---|
| No inicia por ModuleNotFoundError, por ejemplo segno | Entorno virtual activo y dependencias de requirements.txt instaladas en ese intérprete |
| Falla conexión desde Python nativo | DB_HOST del host, puerto, servicio, usuario, contraseña y disponibilidad del motor; no usar db salvo que resuelva en esa red |
| ORA-12154 | Identificador/conexión; un puerto ocupado es un problema distinto, no su explicación automática |
| Puerto 1521 ocupado | Otra instancia o servicio escuchando; no detener ni borrar bases sin revisar |
| /health/db devuelve 503 | Logs, motor, listener, PDB y credenciales; no implica únicamente falta de espera |
| Raíz responde pero módulos fallan | La raíz no valida Oracle; revisar esquema, datos y compilación del procedimiento |
| Asignación informa fallo genérico | Procedimiento instalado/VALID y conexión correcta; revisar logs sin compartir secretos |
| Un reporte aparece vacío | Distinguir ausencia de filas de un error anunciado en la pantalla; revisar datos y filtros |
| Estilos no reflejan cambios | Compilar Tailwind y recordar que el montaje Compose usa el CSS del host |
| QR no abre desde teléfono | La URL codificada puede ser localhost y Compose está limitado al acceso local |

### GitHub Flow del grupo

Conservar main como rama estable; desarrollar en ramas `feature/<nombre>` o `bugfix/<nombre>` e integrar mediante Pull Requests y revisión. Usar commits descriptivos. Revisar `git status` y el diff antes de confirmar; no incluir secretos, entornos virtuales ni cachés.

La documentación debe describir implementación comprobable. Los requisitos académicos y comentarios sirven de contexto, pero no demuestran capacidades futuras ni pruebas exitosas.
