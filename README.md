# Sistema Académico y Campus Virtual - EducaGuate

## 1. Presentación del proyecto EducaGuate
EducaGuate es la plataforma centralizada de gestión académica, financiera y administrativa, diseñada e implementada por el **Grupo 3** para el curso de Bases de Datos I.

## 2. Objetivos generales del sistema
Proveer una solución transaccional robusta capaz de administrar el ciclo de vida del estudiante: inscripciones, asignaciones, evaluación docente, gestión financiera y emisión de actas, garantizando la integridad referencial y auditoría a nivel de base de datos.

## 3. Arquitectura tecnológica
- **Backend:** Python 3.12 con Flask 3.x (Application Factory + Blueprints).
- **ORM:** SQLAlchemy 2.x usando el controlador `python-oracledb`.
- **Base de Datos:** Oracle Database 26ai Free.
- **Gestor de Migraciones:** Alembic (configurado, pero restringido).
- **Entorno Local:** Docker Compose.
- **Metodología Oficial:** Database First.

## 4. Estructura de carpetas
- `app/`: Código fuente de la aplicación Flask.
  - `models/`: Declaraciones ORM (Base).
  - `routes/`: Blueprints de los módulos del sistema.
- `database/`: Scripts SQL oficiales que actúan como la única fuente de verdad.
- `migrations/`: Configuración de Alembic para uso futuro.
- `tests/`: Suite de pruebas automatizadas locales.
- `compose.yaml` / `Dockerfile`: Definición de infraestructura local.

## 5. Prerrequisitos
- Git instalado.
- Docker y Docker Compose (Versión V2).
- Python 3.12+ (para desarrollo nativo local).
- Un cliente de base de datos como DBeaver o Oracle SQL Developer.

*Nota de entorno:* Todo el procedimiento documentado a continuación está validado y basado en un ecosistema probado de **Windows + WSL Ubuntu + Docker Desktop**. Aún no se ha certificado de extremo a extremo en una computadora limpia con un sistema operativo diferente.

## 6. Instalación y configuración inicial
Clona el repositorio desde GitHub/GitLab (una vez publicado) e ingresa al directorio:
```bash
git clone <url-del-repo> educa_guate
cd educa_guate
```

## 7. Preparación del archivo `.env`
Duplica el archivo de ejemplo para crear tu entorno local. **Jamás agregues el archivo `.env` a los commits.**
```bash
cp .env.example .env
```
Abre `.env` en tu editor y define contraseñas seguras para `ORACLE_ADMIN_PASSWORD` (usuario SYS) y `DB_PASSWORD` (usuario de aplicación).

**Configuración de Host (`DB_HOST`)**:
Configura `DB_HOST=127.0.0.1` en tu archivo `.env`. Esto te permitirá conectarte a Oracle cuando ejecutes pruebas locales o scripts desde tu propia terminal (fuera de Docker). No te preocupes por el contenedor Flask: Docker Compose sobrescribirá automáticamente esta variable a `DB_HOST=db` (su red interna) al iniciar el servicio `web`, garantizando que ambos entornos funcionen sin problemas.

## 8. Inicio de Oracle con Docker Compose
Para iniciar exclusivamente el contenedor de base de datos:
```bash
docker compose up -d db
```
*Nota: La primera vez, Oracle descargará la imagen y tomará varios minutos en inicializarse. Puedes monitorear el progreso con `docker compose logs -f db` hasta ver el mensaje de base de datos lista y "healthy".*

## 9. Creación del usuario Oracle `EDUCAGUATE`
Una vez que Oracle esté *healthy*, abre tu cliente SQL (DBeaver o SQL Developer) y conéctate como administrador, especificando el uso de la Pluggable Database:
- **Host:** localhost
- **Puerto:** 1521
- **Servicio:** FREEPDB1
- **Usuario:** SYS
- **Rol / Privilegio:** SYSDBA
- **Contraseña:** (La que pusiste en `ORACLE_ADMIN_PASSWORD`)

Ejecuta el siguiente bloque SQL para habilitar el entorno. (Reemplaza `<tu_password_seguro>` por el valor de `DB_PASSWORD`. Si contiene caracteres especiales, mantén las comillas dobles):
```sql
-- Asegurar que estamos en la Pluggable Database correcta
ALTER SESSION SET CONTAINER=FREEPDB1;

-- Crear el usuario únicamente si no existe
DECLARE
    v_count NUMBER;
BEGIN
    SELECT COUNT(*) INTO v_count FROM dba_users WHERE username = 'EDUCAGUATE';
    IF v_count = 0 THEN
        EXECUTE IMMEDIATE 'CREATE USER EDUCAGUATE IDENTIFIED BY "<tu_password_seguro>"';
    END IF;
END;
/

-- Otorgar los privilegios exactos requeridos por el DDL y la aplicación
GRANT CONNECT, RESOURCE, CREATE VIEW, CREATE SYNONYM TO EDUCAGUATE;
ALTER USER EDUCAGUATE QUOTA UNLIMITED ON USERS;
```

## 10. Ejecución del DDL oficial
Antes de modificar el esquema, debes salir de la conexión administrativa:
1. **Desconéctate de la sesión de `SYS`**.
2. Crea una nueva conexión en tu cliente SQL utilizando las credenciales del usuario de aplicación (`EDUCAGUATE`), asegurándote de usar el servicio `FREEPDB1`.

Verifica que estás en el contenedor y usuario correctos ejecutando:
```sql
SELECT USER, SYS_CONTEXT('USERENV', 'CON_NAME') FROM DUAL;
-- Debe devolver EDUCAGUATE y FREEPDB1.
```

A continuación, comprueba si el esquema está vacío:
```sql
SELECT COUNT(*) FROM USER_TABLES;
```
*(Nota: La vista `USER_TABLES` corresponde exclusivamente a las tablas del usuario activo en sesión).*

**PUNTO DE CONTROL:** Si el resultado es `0`, puedes continuar. Si es mayor a cero, **DETENTE**. Significa que la base de datos ya contiene objetos o datos de una instalación anterior.

Si el resultado fue `0`, carga en tu cliente el archivo:
- `1. database/ddl/05_DDL_Oracle_EducaGuate.sql`

*(IMPORTANTE: En Oracle SQL Developer debes utilizar la opción **Ejecutar script (F5)** para procesar el archivo completo de una sola vez. Revisa la consola para confirmar que no hubo errores. Si el DDL arroja errores, **NO continúes** con los inserts).*

## 11. Ejecución de los INSERTS oficiales
Únicamente si el DDL anterior finalizó de manera exitosa, mantén la conexión como `EDUCAGUATE`.
Carga y procesa mediante **"Ejecutar script" (F5)** el archivo maestro de datos:
- `2. database/dml/07_Script_Maestro_INSERTS_EducaGuate.sql`

*Nota:* El archivo oficial ya incluye una instrucción `COMMIT;` en su última línea. Verifica en la bitácora de salida de tu cliente SQL que la ejecución haya alcanzado exitosamente ese `COMMIT;` interno sin ser interrumpida por errores de integridad o sintaxis.

## 12. Validación de la base de datos
Para verificar que todo se instaló correctamente, ejecuta las siguientes validaciones de solo lectura:

**Verificación de estructura:**
```sql
SELECT COUNT(*) FROM USER_TABLES; -- Debe arrojar 26
```

**Verificación de datos:**
```sql
SELECT COUNT(*) FROM ESTUDIANTE; -- Debe arrojar 14
SELECT COUNT(*) FROM ASIGNACION; -- Debe arrojar 32
SELECT COUNT(*) FROM DETALLE_ACTA; -- Debe arrojar 24
```

## 13. Inicio del servicio Flask
Construye y levanta la aplicación Python:
```bash
docker compose up -d --build web
```
El contenedor Flask está configurado con recarga automática para desarrollo local (hot-reload) gracias a la variable `FLASK_DEBUG` inyectada desde `.env`.

## 14. Pruebas de funcionamiento
Comprueba los puntos de acceso básicos desde tu navegador o terminal:
- Raíz: `http://127.0.0.1:5000/`
- Salud de BD: `http://127.0.0.1:5000/health/db` (Debe indicar "tablas": 26).

También puedes ejecutar la suite de pruebas local. Dado que la carpeta `tests/` no se incluye en la imagen Docker de producción, las pruebas deben ejecutarse utilizando un entorno virtual Python desde tu terminal host:
```bash
# Solo la primera vez:
python3 -m venv .venv
source .venv/bin/activate  # En Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Ejecución de la prueba:
.venv/bin/python -m unittest tests.test_fase_1
```

## 15. Comandos habituales de desarrollo
- Ver estado: `docker compose ps`
- Ver logs interactivos: `docker compose logs -f web`
- Detener servicios sin borrar datos: `docker compose stop`
- Reiniciar entorno: `docker compose up -d`

## 16. Estrategia de colaboración mediante GitHub Flow
Trabajaremos con el flujo simplificado:
1. La rama `main` es sagrada y contiene código estable.
2. Todo desarrollo ocurre en ramas independientes (Ej. `feature/modulo-financiero`).
3. Se integran mediante Pull Requests (PR).

## 17. Convenciones de ramas y commits
- Nomenclatura de ramas: `feature/<nombre>`, `bugfix/<nombre>`.
- Mensajes de commit descriptivos y cortos.
- **PROHIBIDO:** Hacer commit del archivo `.env`, carpetas `.venv/` o cachés de Python. (El archivo `.gitignore` ya está configurado para impedirlo, pero revisa siempre antes de hacer `git commit`).

## 18. Política Database First y restricciones de Alembic
El esquema maestro de la base de datos pertenece estrictamente a los scripts de la carpeta `database/`.
Alembic está inicializado únicamente como **infraestructura futura**.
Por el momento, existe una barrera de seguridad explícita en `migrations/env.py` que abortará cualquier intento de autogenerar código.
**Restricciones actuales:**
- Prohibido ejecutar `alembic revision --autogenerate`, `alembic stamp`, `alembic upgrade` o `alembic downgrade`.
- Prohibido usar `Base.metadata.create_all()` en SQLAlchemy.
- Prohibido modificar la estructura de las 26 tablas existentes.

## 19. Solución de problemas frecuentes
- **Flask no detecta cambios:** Verifica que en `.env` exista la línea `FLASK_DEBUG=1`.
- **Fallo de conexión ORA-12154 o puerto ocupado:** Verifica con `docker compose ps` si otro contenedor usa el puerto 1521.
- **El endpoint /health/db muestra error 503:** La base de datos aún no ha cargado (esperar 2 minutos si recién corrió el compose up), o la contraseña en `.env` no coincide con la creada en Oracle.

## 20. Advertencias de seguridad
- **PELIGRO:** Ejecutar `docker compose down -v` destruirá el volumen persistente `educaguate-oracle-data`. Oracle se borrará completamente y perderás todos los cambios no guardados en scripts.
- Nunca compartas tu `.env` real en chats ni foros públicos.

## 21. Módulos de cierre de actas, reporte de riesgo y certificación verificable
Estos tres módulos se agregaron sobre el DDL oficial de 26 tablas: no crean tablas, columnas ni procedimientos nuevos.

### 21.1 Cierre definitivo de actas
- Pantalla del acta por sección: `http://127.0.0.1:5000/operaciones/secciones/<id_seccion>/acta`.
- Se captura el detalle por asignación (nota final y porcentaje de asistencia) y el resultado se deriva de la regla institucional **nota ≥ 61 y asistencia ≥ 80 → APROBADO**.
- El cierre exige que la ponderación total sea 100 y que cada asignación vigente tenga detalle; al cerrar, el acta queda `CERRADA` con `fecha_cierre` y **no puede modificarse, reabrirse ni eliminarse** (lo garantiza el trigger `trg_acta_cierre_definitivo`).

### 21.2 Reporte de inasistencias y zona de riesgo
- Reporte: `http://127.0.0.1:5000/operaciones/reportes/riesgo` (filtros por período, carrera y sección).
- **Primera mitad del ciclo:** punto medio del período académico, `fecha_inicio + TRUNC((fecha_fin - fecha_inicio) / 2)`. Solo se consideran actividades con `fecha_entrega <= punto medio` y sesiones de clase con `fecha <= punto medio`.
- **Zona de riesgo:** suma de las notas de esa primera mitad; el estudiante está en riesgo cuando la zona es **menor a 31** (31 no es riesgo).
- **Inasistencias registradas:** cantidad de asistencias en estado `AUSENTE` de las sesiones de la primera mitad. **Porcentaje de asistencia correspondiente:** `PRESENTE|TARDE|JUSTIFICADA` sobre esas mismas sesiones; la pantalla distingue "sin sesiones" de un 0 % real.

### 21.3 Certificación de estudios con QR verificable
- Emisión y detalle: `http://127.0.0.1:5000/financiero/certificaciones` y `/financiero/certificaciones/<id_certificacion>`.
- El detalle muestra una **imagen QR real** (SVG generado en el servidor con `segno`, sin servicios externos) que codifica la ruta pública de verificación, y lista los **cursos aprobados** derivados de `DETALLE_ACTA`/`ACTA_SECCION` de actas cerradas.
- Vista imprimible: `/financiero/certificaciones/<id_certificacion>/imprimir`.
- Verificación pública: `/financiero/verificar` (buscar por código `CERT-…` o token `EG-CERT-…`) y `/financiero/verificar/<token>`, que distingue documento **válido**, **anulado** y **no encontrado** y solo expone datos académicos (sin DPI, correo, teléfono ni dirección).
