# EducaGuate

Sistema Académico y Campus Virtual para la administración integral de estudiantes, carreras, pensums, secciones, evaluaciones, actas, pagos y certificaciones con verificación QR sobre Oracle Database.

## Vista previa

| Inicio y navegación | Carreras y programas | Malla curricular y prerrequisitos |
| :---: | :---: | :---: |
| ![Inicio y navegación](docs/screenshots/01-inicio-y-navegacion.png) | ![Carreras y programas](docs/screenshots/02-carreras-y-programas.png) | ![Malla curricular y prerrequisitos](docs/screenshots/03-malla-curricular-y-prerrequisitos.png) |

| Secciones, cupos y modalidades | Actividades y ponderaciones | Reporte de reprobaciones |
| :---: | :---: | :---: |
| ![Secciones, cupos y modalidades](docs/screenshots/04-secciones-cupos-y-modalidades.png) | ![Actividades y ponderaciones](docs/screenshots/05-actividades-y-ponderaciones.png) | ![Reporte de reprobaciones](docs/screenshots/06-reporte-agregado-de-reprobaciones.png) |

## Características principales

- **Gestión académica:** administración de estudiantes (expedientes, matrícula inicial, retiros), carreras/programas, cursos y pensums con malla curricular y validación de prerrequisitos.
- **Operaciones y asignación:** gestión de docentes, aulas, secciones y horarios; asignación de estudiantes mediante el procedimiento almacenado PL/SQL `sp_ProcesarAsignacionEstudiante` (validación de solvencia, prerrequisitos, traslapes de horario y cupo).
- **Evaluación y actas:** registro de actividades evaluativas ponderadas, notas, sesiones de clase, asistencia, cierre definitivo de actas protegido por triggers en Oracle y reporte de zona de riesgo.
- **Módulo financiero y certificaciones:** administración de cuotas, registro de pagos/abonos, cálculo de solvencia y emisión de certificaciones con código QR SVG verificable e impresión HTML.
- **Consultas académicas:** 10 consultas SQL oficiales en Oracle, con vistas web para certificación de estudios, top 10 de promedios por carrera, secciones con ocupación superior al 90%, promedios altos con insolvencia y top 5 de asignaturas reprobadas.

## Tecnologías utilizadas

- **Backend:** Python 3.12, Flask 3.1.3, SQLAlchemy 2.1.4, Flask-WTF 1.2.2 (protección CSRF), `python-oracledb` 26.0.1, `segno` 1.6.6 (QR SVG).
- **Base de datos:** Oracle Database (26 tablas, 33 llaves foráneas, 8 triggers PL/SQL, procedimiento almacenado y modelado en Oracle SQL Developer Data Modeler).
- **Frontend:** Jinja2, Tailwind CSS v4 (`@tailwindcss/cli`), CSS y JavaScript nativo.
- **Contenedores:** Docker y Docker Compose.

## Contexto y estado del proyecto

Proyecto académico desarrollado por el **Grupo 3** para el curso **Bases de Datos I**.

- **Arquitectura Database First:** el esquema, las restricciones de integridad y los triggers se definen en los scripts SQL oficiales de `database/` y no se crean automáticamente desde la aplicación.
- **Limitaciones comprobadas:** no cuenta con autenticación de usuarios ni control de acceso por roles; no incluye mantenimiento web para períodos académicos, equivalencias o módulos temáticos; la impresión de certificaciones se realiza en el navegador (`window.print()`) sin generación de PDF en servidor.

## Autor y colaboradores

- **Daniel Alejandro Arita Leiva** ([@daniel-leiva](https://github.com/daniel-leiva)) — Inicialización técnica, consultas SQL oficiales, procedimiento PL/SQL de asignación, infraestructura base de Flask y Tailwind CSS v4, módulos de estudiantes, carreras y certificación de estudios, institucionalización de interfaz, modelos relacionales de Oracle Data Modeler y documentación.
- **German Ronaldo Perez Girón** ([@Hershade](https://github.com/Hershade)) — Módulos de cursos, pensums, malla curricular y prerrequisitos, operaciones académicas (docentes, aulas, secciones, horarios y asignación vía procedimiento Oracle), evaluación (actividades, notas, asistencia y cierre de actas), reporte de zona de riesgo, módulo financiero (cuotas, pagos, solvencia y certificaciones con QR verificable) y consultas académicas en web.
