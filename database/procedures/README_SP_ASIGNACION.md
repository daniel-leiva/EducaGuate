# `sp_ProcesarAsignacionEstudiante` — validación e instalación

Estado: **procedimiento NO instalado por esta ronda**. La instalación requiere
autorización expresa porque `CREATE OR REPLACE PROCEDURE` es DDL y no se revierte
mediante `ROLLBACK`.

## 1. Contrato del procedimiento

Fuente: `database/procedures/01_sp_ProcesarAsignacionEstudiante.sql`.

Firma: **4 parámetros `IN` + 1 parámetro `OUT VARCHAR2`** (5 parámetros en total).

| Parámetro | Tipo | Origen |
| --- | --- | --- |
| `p_carne` | `ESTUDIANTE.carne%TYPE` | `ESTUDIANTE.carne` |
| `p_seccion` | `SECCION.codigo%TYPE` | `SECCION.codigo` |
| `p_anio` | `PERIODO_ACADEMICO.anio%TYPE` | `PERIODO_ACADEMICO.anio` |
| `p_ciclo` | `PERIODO_ACADEMICO.ciclo%TYPE` | `PERIODO_ACADEMICO.ciclo` |
| `p_resultado` | `OUT VARCHAR2` | código de resultado |

Códigos de resultado documentados:

- Éxito: `EXITO`.
- Rechazos de negocio: `RECHAZADO: INSOLVENTE`, `RECHAZADO: FALTA_PRERREQUISITO`,
  `RECHAZADO: TRASLAPE_HORARIO`, `RECHAZADO: SIN_CUPO`.
- Estados no ejecutables: `ESTUDIANTE_INEXISTENTE`, `PERIODO_INEXISTENTE`,
  `PERIODO_NO_ELEGIBLE`, `SECCION_INEXISTENTE`, `SECCION_NO_ELEGIBLE`,
  `DUPLICADO`, `SIN_PENSUM_ACTIVO`, `PENSUM_AMBIGUO`.

Tablas modificadas en el camino exitoso: `SECCION` (decremento de
`cupo_disponible`), `INTENTO_ASIGNACION` (insert `ACEPTADO`),
`ASIGNACION` (insert `ACTIVA`). En rechazos por solvencia, prerrequisito,
traslape o cupo inserta un `INTENTO_ASIGNACION` con `RECHAZADO` y su
`motivo_rechazo`.

### Orden real de validaciones (importante para las pruebas)

El procedimiento corta en el primer fallo encontrado. Este orden determina qué
fixtures necesita cada escenario:

| Paso | Validación | Resultado al fallar | ¿Requiere pensum ACTIVO? |
| --- | --- | --- | --- |
| 1 | Estudiante existe | `ESTUDIANTE_INEXISTENTE` | No |
| 2 | Período existe | `PERIODO_INEXISTENTE` | No |
| 2b | Período no `CERRADO` | `PERIODO_NO_ELEGIBLE` | No |
| 3 | Sección existe en el período | `SECCION_INEXISTENTE` | No |
| 3b | Sección no `CERRADA`/`CANCELADA` | `SECCION_NO_ELEGIBLE` | No |
| 4 | Sin asignación previa | `DUPLICADO` | No |
| 5 | Sin deuda vencida | `RECHAZADO: INSOLVENTE` | No |
| 6 | `ESTUDIANTE_PENSUM` `ACTIVO` | `SIN_PENSUM_ACTIVO` / `PENSUM_AMBIGUO` | **Sí** |
| 7 | Prerrequisitos cumplidos | `RECHAZADO: FALTA_PRERREQUISITO` | **Sí** |
| 8 | Sin traslape de horario | `RECHAZADO: TRASLAPE_HORARIO` | **Sí** |
| 9 | `cupo_disponible > 0` | `RECHAZADO: SIN_CUPO` | **Sí** |
| — | Éxito | `EXITO` | **Sí** |

Consecuencia: los escenarios que esperan `EXITO`, `DUPLICADO` (2.ª llamada tras
un éxito), `RECHAZADO: SIN_CUPO` y `RECHAZADO: TRASLAPE_HORARIO` necesitan que el
estudiante tenga un `ESTUDIANTE_PENSUM` `ACTIVO`, porque los pasos 7-9 son
posteriores al paso 6. Por eso `_fixture()` de la suite crea el pensum activo por
defecto.

## 2. Compatibilidad transaccional con pruebas reversibles

Verificado por inspección estática:

- **Sin `COMMIT`** en ninguna rama.
- **Sin `PRAGMA AUTONOMOUS_TRANSACTION`**.
- **Sin DDL ni SQL dinámico** (`EXECUTE IMMEDIATE` ausente).
- Único `ROLLBACK`: `ROLLBACK TO inicio_asignacion` (línea 184), parcial y dentro
  de la transacción del llamador; **preserva el rollback externo**.

Conclusión: el procedimiento es **compatible con pruebas reversibles**. Toda su
actividad ocurre en la transacción del llamador y desaparece con el `ROLLBACK`
externo.

Riesgos operativos a tener en cuenta:

- `SELECT ... FOR UPDATE` sobre `ESTUDIANTE` y `SECCION` toma locks de fila. En
  pruebas concurrentes puede bloquear; la suite fija `call_timeout`.
- Usa `SYSDATE` como momento de solicitud: válido con los datos sintéticos.
- `ROLLBACK TO` interno implica que, ante error técnico, el propio SP descarta
  sus cambios parciales antes de re-elevar la excepción.

## 3. Contrato Flask ↔ PL/SQL

`app/services/operations_service.py::assign_student` invoca el procedimiento
mediante `cursor.callproc` con `output = cursor.var(str)`.

Normalización aplicada (coherente con el DDL y los códigos institucionales):

- `carne`: `.strip().upper()` — coincide con `ESTUDIANTE.carne`.
- `codigo_seccion`: `.strip().upper()` — coincide con `SECCION.codigo`.
- `ciclo`: `.strip().upper()` — coincide con `PERIODO_ACADEMICO.ciclo`.

El procedimiento compara con igualdad exacta (`WHERE codigo = p_seccion`,
`WHERE anio = p_anio AND ciclo = p_ciclo`), y en la base institucional los
códigos son mayúsculas. Sin normalización, un valor en minúsculas produce
`SECCION_INEXISTENTE` o `PERIODO_INEXISTENTE` espurios.

Manejo de resultados: `assign_student` devuelve el texto del `OUT` sin
interpretarlo. Los rechazos de negocio son valores devueltos, no excepciones; un
`DatabaseError` real (SP ausente, error técnico) sí se propaga. La ruta
`operations.create_assignment` distingue `EXITO` del resto mediante `flash`.

Nota conocida (no corregida en esta ronda): los rechazos ya incluyen el prefijo
`RECHAZADO: ` en el `OUT`, y la ruta antepone "Asignación rechazada: ", lo que
duplica el matiz. Es un detalle de redacción de UI, no de contrato.

## 4. Suite heredada `tests/test_sp_asignacion.py` — riesgos

**No modificar ni ejecutar.** Reemplazo/eliminación pendiente de decisión.

Riesgos verificados por inspección estática:

1. **7 `COMMIT` explícitos** (líneas 56, 111, 206, 218, 291, 318, 356). No es una
   suite reversible: confirma cambios reales en la base.
2. **DDL**: `CREATE OR REPLACE TRIGGER trg_test_fail_p13` (línea 241) y
   `DROP TRIGGER trg_test_fail_p13` (línea 270). Viola la restricción de no DDL.
3. **Dependencia de datos preexistentes**: usa IDs y carnés reales
   (`id_estudiante` 4 y 5; carnés `EG2025004`, `EG2025001`, `EG2025002`,
   `EG2025003`, `EG2025005`, `EG2025008`; secciones `PY1-V`, `PROG2-A`, `BD1-A`,
   `BD2-A`). Cualquier variación del estado de EDUCA_TEST rompe la suite.
4. **Residuos posibles**: `P15_CommitLlamador` comitea y luego compensa con
   `DELETE ... WHERE id_intento > :max`; si falla a mitad, deja intentos
   persistidos. `P13` puede dejar `trg_test_fail_p13` si el `DROP` falla.
5. **Limpieza no transaccional**: P16/P17 restauran cupos con `UPDATE` +
   `commit`, sin garantía de reversión.
6. **No expone gate ni runner**: no la ejecuta ningún runner/CI; es un script
   `main()` que se conecta y muta al invocarse directamente.

Por todo esto **no debe usarse** para la validación reversible. La suite nueva
`tests/test_sp_asignacion_oracle.py` la reemplaza funcionalmente.

## 5. Instalación controlada en EDUCA_TEST

`CREATE OR REPLACE PROCEDURE` es DDL: **no se deshace con rollback**. La
instalación NO se ejecuta hasta contar con autorización expresa y con todas las
comprobaciones previas del apartado 5.1.

### 5.1 Comprobaciones previas obligatorias (sobre conexión real)

Antes de cualquier DDL se debe comprobar y registrar:

| Comprobación | Cómo |
| --- | --- |
| `USER` es `EDUCA_TEST` | `SELECT USER FROM DUAL;` |
| `CON_NAME` es `FREEPDB1` | `SELECT SYS_CONTEXT('USERENV','CON_NAME') FROM DUAL;` |
| Host `127.0.0.1` | cadena de conexión usada |
| Puerto `1522` | cadena de conexión usada |
| Oracle principal apagado | verificar que `127.0.0.1:1521` no acepta conexión |
| Objeto existente y estado previo | consulta de 5.2 |
| Respaldo seguro previo | ver 5.2 |

Si cualquiera falla, **abortar sin ejecutar DDL**.

### 5.2 Respaldo previo de la definición existente

Si el objeto ya existe, exportar su fuente antes de reemplazarlo. La salida debe
escribirse en una ubicación con permisos restringidos y **no** en un archivo de
texto plano versionado:

```sql
-- Ejecutar antes de instalar. Guardar la salida fuera del repositorio.
SET LONG 100000
SET PAGESIZE 0
SET TRIMSPOOL ON
SELECT text FROM USER_SOURCE
 WHERE name = 'SP_PROCESARASIGNACIONESTUDIANTE'
   AND type = 'PROCEDURE'
 ORDER BY line;
```

Estado previo del objeto:

```sql
SELECT object_name, object_type, status, created, last_ddl_time
  FROM USER_OBJECTS
 WHERE object_name = 'SP_PROCESARASIGNACIONESTUDIANTE';
```

### 5.3 Instalación sin exponer la contraseña

La contraseña **nunca** debe aparecer en argv, historial, logs ni en un archivo
persistente de texto plano. `sqlplus "user/pass@dsn"` queda prohibido por
exponerla en la lista de procesos.

Procedimiento recomendado — la credencial se lee de forma interactiva por
`stdin` (sin eco en el historial ni en `ps`) y el script se ejecuta con `@`:

```bash
# 1. Entrar en SQL*Plus sin credenciales en la línea de comandos.
sqlplus -S /nolog

# 2. Dentro de SQL*Plus, conectar de forma interactiva.
#    La contraseña se escribe en el prompt y no queda en argv ni en el historial
#    del shell si se antepone un espacio o se desactiva el historial.
SQL> CONNECT EDUCA_TEST@127.0.0.1:1522/FREEPDB1
Enter password: ********

# 3. Verificar identidad y entorno ANTES de cualquier DDL.
SQL> SELECT USER, SYS_CONTEXT('USERENV','CON_NAME') FROM DUAL;
SQL> SELECT object_name, status FROM USER_OBJECTS
  2   WHERE object_name = 'SP_PROCESARASIGNACIONESTUDIANTE';

# 4. Instalar el archivo del procedimiento.
SQL> @database/procedures/01_sp_ProcesarAsignacionEstudiante.sql

# 5. Verificar el resultado y salir.
SQL> SELECT object_name, status FROM USER_OBJECTS
  2   WHERE object_name = 'SP_PROCESARASIGNACIONESTUDIANTE';
SQL> EXIT
```

Alternativa equivalente si se usa un gestor de secretos que inyecte la
credencial por un descriptor de archivo o por `stdin`, sin pasar nunca por
`argv`:

```bash
# El gestor escribe usuario/clave por stdin; no aparecen en la línea de comandos.
<gestor-de-secretos> | sqlplus -S /nolog
```

Reglas que deben respetarse siempre:

- No usar `export PASSWORD=...` seguido de interpolación en la línea de comandos
  del cliente: sigue quedando en `argv` y en el historial del shell.
- No escribir la contraseña en archivos `.sql`, `.env` versionados, `SPOOL` ni
  logs.
- Preferir SYS_CONTEXT/FREEPDB1 verificados en 5.1 antes del `@`.

### 5.3.1 Instalación mediante `python-oracledb` (sin SQL*Plus)

Cuando no hay `sqlplus` disponible (por ejemplo, dentro de la imagen
`educaguate-web`, que es una imagen Python), la definición se puede instalar con
`python-oracledb`. El archivo **no** se envía a `cursor.execute()` tal cual: hay
que quitar **solo** el separador de cliente.

**Reglas de preparación del SQL**

1. **Conservar el `;` final** de `END sp_ProcesarAsignacionEstudiante;`. Ese punto
   y coma **es sintaxis PL/SQL**, no un terminador de cliente. Eliminarlo produce
   `PLS-00103: Encountered the symbol "end-of-file" when expecting …` y deja el
   procedimiento `INVALID`.
2. **Eliminar únicamente la línea independiente `/`.** Es un separador de
   SQL\*Plus sin significado para Oracle; enviarla provoca un error de sintaxis.
3. No alterar el cuerpo del procedimiento, sus parámetros ni ninguna otra
   instrucción.
4. `python-oracledb` no necesita un `;` **adicional** al del `END`: requiere
   exactamente ese.

**Ejemplo mínimo y correcto**

```python
import re, pathlib, oracledb

raw = pathlib.Path("database/procedures/01_sp_ProcesarAsignacionEstudiante.sql").read_text()
# Quitar SOLO la línea independiente '/' (separador de SQL*Plus).
body = re.sub(r"(?m)^\s*/\s*$", "", raw).strip()

# El archivo real cierra con 'END;' (sin repetir el nombre): el nombre del
# procedimiento aparece solo en la firma de apertura. Ambas formas son PL/SQL
# válido, así que se aceptan las dos y se exige que el ';' siga ahí.
assert re.search(r"(?m)^END(?:\s+sp_ProcesarAsignacionEstudiante)?;\s*$", body), \
    "debe conservarse el ';' de la línea END"

conn = oracledb.connect(user=..., password=..., dsn="127.0.0.1:1522/FREEPDB1")
cur = conn.cursor()
# Verificar identidad ANTES del DDL (ver 5.1).
cur.execute("SELECT SYS_CONTEXT('USERENV','SESSION_USER'), "
            "SYS_CONTEXT('USERENV','CON_NAME') FROM DUAL")
assert cur.fetchone() == ("EDUCA_TEST", "FREEPDB1")
cur.execute(body)
```

**Una compilación fallida no es atómica**

`CREATE OR REPLACE PROCEDURE` **registra el objeto antes de compilarlo**. Si la
compilación falla, el objeto **ya existe** en `USER_OBJECTS` con estado `INVALID`
y con sus errores en `USER_ERRORS`. Consecuencias prácticas:

- Nunca asumir "el procedimiento no existe" sin volver a consultar `USER_OBJECTS`
  tras un intento fallido.
- La recuperación es corregir el SQL y ejecutar **una sola vez**
  `CREATE OR REPLACE` (o, si se prefiere un estado limpio, `DROP PROCEDURE` y
  reinstalar). Ambas acciones requieren autorización (ver sección 7).
- No reintentar a ciegas ni interpretar un fallo de compilación como un problema
  de conexión.

**Verificación obligatoria después de instalar**

Siempre consultar ambos diccionarios tras el DDL:

```sql
SELECT object_name, status FROM USER_OBJECTS
 WHERE object_name = 'SP_PROCESARASIGNACIONESTUDIANTE';
-- status debe ser VALID
SELECT line, position, text FROM USER_ERRORS
 WHERE name = 'SP_PROCESARASIGNACIONESTUDIANTE';
-- debe devolver cero filas
```

Una instalación **no se considera correcta** si `status <> 'VALID'` o si
`USER_ERRORS` devuelve filas.

**Autorización y ámbito**

La instalación es DDL y siempre requiere **autorización explícita**. Debe
realizarse **exclusivamente en una instancia de pruebas** (EDUCA_TEST en
`127.0.0.1:1522/FREEPDB1`) con Oracle principal detenido, nunca contra la
instancia principal.

### 5.4 Verificación posterior

```sql
SELECT object_name, status FROM USER_OBJECTS
 WHERE object_name = 'SP_PROCESARASIGNACIONESTUDIANTE';
-- status debe ser VALID
SELECT line, text FROM USER_ERRORS
 WHERE name = 'SP_PROCESARASIGNACIONESTUDIANTE';
-- sin filas
```

La suite nueva detecta automáticamente si el procedimiento está instalado y
`VALID`; si no lo está, reporta la integración como **PENDIENTE** (no como
validación exitosa) y omite las pruebas funcionales.

## 6. Barreras contra Oracle principal

1. Gate `RUN_ORACLE_INTEGRATION=1` obligatorio.
2. Tupla exacta exigida antes de crear el engine:
   `127.0.0.1:1522/FREEPDB1` + usuario `EDUCA_TEST`. Cualquier otro valor,
   incluido el puerto oficial `1521`, se rechaza **sin intentar conexión**.
3. Revalidación de `SYS_CONTEXT('USERENV','SESSION_USER')` y `CON_NAME` en la
   sesión real, con `dispose()` del engine si no coinciden.
4. Credenciales exclusivamente por variables `TEST_DB_*`.
5. Datos 100 % sintéticos con prefijo `SP<uuid>`; ningún id/carné/sección
   preexistente.
6. Transacción externa con `rollback()` obligatorio en `finally`.

## 7. Acciones que requieren autorización

- Ejecutar `python -m unittest tests.test_sp_asignacion_oracle` con
  `RUN_ORACLE_INTEGRATION=1` contra EDUCA_TEST.
- Instalar el procedimiento (`CREATE OR REPLACE PROCEDURE`) en EDUCA_TEST.
- Decidir el destino de `tests/test_sp_asignacion.py` (reemplazo o eliminación).
