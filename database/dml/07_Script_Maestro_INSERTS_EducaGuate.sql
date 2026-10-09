-- ============================================================================
-- EDU CAGUATE - PROYECTO FINAL BASES DE DATOS I - GRUPO 3
-- Script maestro de datos de prueba para Oracle
-- Requiere: 05_DDL_Oracle_EducaGuate.sql ejecutado previamente
-- Oracle 12.2+
-- ============================================================================
-- OBJETIVOS DEL JUEGO DE DATOS
-- 1) Poblar las 26 tablas del modelo.
-- 2) Mantener integridad con PK, FK, CHECK, UNIQUE y triggers del DDL.
-- 3) Dejar escenarios suficientes para las 10 consultas obligatorias.
-- 4) Dejar preparados los cinco casos futuros de sp_ProcesarAsignacionEstudiante:
--      - asignacion correcta
--      - insolvente
--      - falta de prerrequisito
--      - traslape de horario
--      - seccion sin cupo
--
-- EJECUCION RECOMENDADA:
-- - Ejecutar UNA sola vez sobre un esquema limpio creado con el DDL oficial.
-- - Usar SQL Developer en modo Run Script (F5), SQLcl o SQL*Plus.
-- ============================================================================

SET DEFINE OFF
WHENEVER SQLERROR EXIT SQL.SQLCODE ROLLBACK

-- ============================================================================
-- 1. CARRERAS / PROGRAMAS
-- ============================================================================
INSERT INTO CARRERA_PROGRAMA (codigo, nombre, tipo, estado)
VALUES ('TEC-SIS', 'Tecnico en Desarrollo de Software', 'CARRERA_TECNICA', 'ACTIVO');

INSERT INTO CARRERA_PROGRAMA (codigo, nombre, tipo, estado)
VALUES ('DIP-BD', 'Diplomado en Bases de Datos', 'DIPLOMADO', 'ACTIVO');

-- ============================================================================
-- 2. PENSUM
-- ============================================================================
INSERT INTO PENSUM (id_programa, version, anio_vigencia, estado)
SELECT id_programa, '2025.1', 2025, 'VIGENTE'
  FROM CARRERA_PROGRAMA
 WHERE codigo = 'TEC-SIS';

INSERT INTO PENSUM (id_programa, version, anio_vigencia, estado)
SELECT id_programa, '2025.1', 2025, 'VIGENTE'
  FROM CARRERA_PROGRAMA
 WHERE codigo = 'DIP-BD';

-- ============================================================================
-- 3. ESTUDIANTES
-- ============================================================================
INSERT INTO ESTUDIANTE (carne,dpi,nombres,apellidos,correo_institucional,telefono,direccion)
SELECT 'EG2025001','3000000000001','Ana Lucia','Lopez Perez','ana.lopez@educaguate.edu.gt','5551-0001','Chiquimula, Guatemala' FROM DUAL UNION ALL
SELECT 'EG2025002','3000000000002','Bruno Mateo','Garcia Ruiz','bruno.garcia@educaguate.edu.gt','5551-0002','Chiquimula, Guatemala' FROM DUAL UNION ALL
SELECT 'EG2025003','3000000000003','Carla Sofia','Morales Diaz','carla.morales@educaguate.edu.gt','5551-0003','Chiquimula, Guatemala' FROM DUAL UNION ALL
SELECT 'EG2025004','3000000000004','Diego Alejandro','Perez Soto','diego.perez@educaguate.edu.gt','5551-0004','Chiquimula, Guatemala' FROM DUAL UNION ALL
SELECT 'EG2025005','3000000000005','Elena Maria','Ramirez Cruz','elena.ramirez@educaguate.edu.gt','5551-0005','Chiquimula, Guatemala' FROM DUAL UNION ALL
SELECT 'EG2025006','3000000000006','Fernando Jose','Castillo Lopez','fernando.castillo@educaguate.edu.gt','5551-0006','Chiquimula, Guatemala' FROM DUAL UNION ALL
SELECT 'EG2025007','3000000000007','Gabriela Isabel','Mendez Paz','gabriela.mendez@educaguate.edu.gt','5551-0007','Chiquimula, Guatemala' FROM DUAL UNION ALL
SELECT 'EG2025008','3000000000008','Hugo Andres','Ortiz Reyes','hugo.ortiz@educaguate.edu.gt','5551-0008','Chiquimula, Guatemala' FROM DUAL UNION ALL
SELECT 'EG2025009','3000000000009','Isabel Fernanda','Vasquez Leon','isabel.vasquez@educaguate.edu.gt','5551-0009','Chiquimula, Guatemala' FROM DUAL UNION ALL
SELECT 'EG2025010','3000000000010','Juan Pablo','Herrera Gomez','juan.herrera@educaguate.edu.gt','5551-0010','Chiquimula, Guatemala' FROM DUAL UNION ALL
SELECT 'DB2025001','3000000000011','Karla Andrea','Flores Molina','karla.flores@educaguate.edu.gt','5552-0001','Zacapa, Guatemala' FROM DUAL UNION ALL
SELECT 'DB2025002','3000000000012','Luis Fernando','Cabrera Mejia','luis.cabrera@educaguate.edu.gt','5552-0002','Zacapa, Guatemala' FROM DUAL UNION ALL
SELECT 'DB2025003','3000000000013','Monica Alejandra','Santos Rivas','monica.santos@educaguate.edu.gt','5552-0003','Zacapa, Guatemala' FROM DUAL UNION ALL
SELECT 'DB2025004','3000000000014','Nicolas Eduardo','Aguilar Pinto','nicolas.aguilar@educaguate.edu.gt','5552-0004','Zacapa, Guatemala' FROM DUAL;

-- ============================================================================
-- 4. ESTUDIANTE_PENSUM
-- ============================================================================
INSERT INTO ESTUDIANTE_PENSUM (id_estudiante, id_pensum, fecha_ingreso, estado)
SELECT e.id_estudiante, p.id_pensum, DATE '2025-01-10', 'ACTIVO'
  FROM ESTUDIANTE e
  JOIN PENSUM p ON 1 = 1
  JOIN CARRERA_PROGRAMA cp ON cp.id_programa = p.id_programa
 WHERE e.carne LIKE 'EG%'
   AND cp.codigo = 'TEC-SIS'
   AND p.version = '2025.1';

INSERT INTO ESTUDIANTE_PENSUM (id_estudiante, id_pensum, fecha_ingreso, estado)
SELECT e.id_estudiante, p.id_pensum, DATE '2025-01-10', 'ACTIVO'
  FROM ESTUDIANTE e
  JOIN PENSUM p ON 1 = 1
  JOIN CARRERA_PROGRAMA cp ON cp.id_programa = p.id_programa
 WHERE e.carne LIKE 'DB%'
   AND cp.codigo = 'DIP-BD'
   AND p.version = '2025.1';

-- ============================================================================
-- 5. CURSOS
-- ============================================================================
INSERT INTO CURSO (codigo,nombre,creditos,horas_teoricas,horas_practicas)
SELECT 'PROG1','Programacion I',4,3,2 FROM DUAL UNION ALL
SELECT 'PROG2','Programacion II',4,3,2 FROM DUAL UNION ALL
SELECT 'BD1','Bases de Datos I',4,3,2 FROM DUAL UNION ALL
SELECT 'BD2','Bases de Datos II',4,3,2 FROM DUAL UNION ALL
SELECT 'WEB1','Desarrollo Web I',4,2,3 FROM DUAL UNION ALL
SELECT 'RED1','Redes I',3,2,2 FROM DUAL UNION ALL
SELECT 'SO1','Sistemas Operativos',4,3,2 FROM DUAL UNION ALL
SELECT 'MAT1','Matematica I',4,4,0 FROM DUAL UNION ALL
SELECT 'EST1','Estadistica',3,3,0 FROM DUAL UNION ALL
SELECT 'PY1','Python I',3,2,3 FROM DUAL;

-- ============================================================================
-- 6. PENSUM_CURSO
-- ============================================================================
INSERT INTO PENSUM_CURSO (id_pensum, id_curso, nivel_ciclo_sugerido, obligatorio)
SELECT p.id_pensum, c.id_curso,
       CASE c.codigo
         WHEN 'PROG1' THEN 1 WHEN 'MAT1' THEN 1
         WHEN 'PROG2' THEN 2 WHEN 'RED1' THEN 2
         WHEN 'BD1'   THEN 3 WHEN 'SO1'  THEN 3
         WHEN 'BD2'   THEN 4 WHEN 'WEB1' THEN 4
       END,
       'S'
  FROM PENSUM p
  JOIN CARRERA_PROGRAMA cp ON cp.id_programa = p.id_programa
  JOIN CURSO c ON c.codigo IN ('PROG1','PROG2','BD1','BD2','WEB1','RED1','SO1','MAT1')
 WHERE cp.codigo = 'TEC-SIS'
   AND p.version = '2025.1';

INSERT INTO PENSUM_CURSO (id_pensum, id_curso, nivel_ciclo_sugerido, obligatorio)
SELECT p.id_pensum, c.id_curso,
       CASE c.codigo
         WHEN 'BD1'  THEN 1 WHEN 'PY1' THEN 1
         WHEN 'BD2'  THEN 2 WHEN 'EST1' THEN 2
       END,
       'S'
  FROM PENSUM p
  JOIN CARRERA_PROGRAMA cp ON cp.id_programa = p.id_programa
  JOIN CURSO c ON c.codigo IN ('BD1','BD2','EST1','PY1')
 WHERE cp.codigo = 'DIP-BD'
   AND p.version = '2025.1';

-- ============================================================================
-- 7. PRERREQUISITOS
-- ============================================================================
INSERT INTO PRERREQUISITO (id_pensum,id_curso_objetivo,id_curso_requerido)
SELECT p.id_pensum, obj.id_curso, req.id_curso
  FROM PENSUM p
  JOIN CARRERA_PROGRAMA cp ON cp.id_programa = p.id_programa
  CROSS JOIN CURSO obj
  CROSS JOIN CURSO req
 WHERE cp.codigo = 'TEC-SIS' AND p.version = '2025.1'
   AND obj.codigo = 'PROG2' AND req.codigo = 'PROG1';

INSERT INTO PRERREQUISITO (id_pensum,id_curso_objetivo,id_curso_requerido)
SELECT p.id_pensum, obj.id_curso, req.id_curso
  FROM PENSUM p
  JOIN CARRERA_PROGRAMA cp ON cp.id_programa = p.id_programa
  CROSS JOIN CURSO obj
  CROSS JOIN CURSO req
 WHERE cp.codigo = 'TEC-SIS' AND p.version = '2025.1'
   AND obj.codigo = 'BD1' AND req.codigo = 'PROG2';

INSERT INTO PRERREQUISITO (id_pensum,id_curso_objetivo,id_curso_requerido)
SELECT p.id_pensum, obj.id_curso, req.id_curso
  FROM PENSUM p
  JOIN CARRERA_PROGRAMA cp ON cp.id_programa = p.id_programa
  CROSS JOIN CURSO obj
  CROSS JOIN CURSO req
 WHERE cp.codigo = 'TEC-SIS' AND p.version = '2025.1'
   AND obj.codigo = 'BD2' AND req.codigo = 'BD1';

INSERT INTO PRERREQUISITO (id_pensum,id_curso_objetivo,id_curso_requerido)
SELECT p.id_pensum, obj.id_curso, req.id_curso
  FROM PENSUM p
  JOIN CARRERA_PROGRAMA cp ON cp.id_programa = p.id_programa
  CROSS JOIN CURSO obj
  CROSS JOIN CURSO req
 WHERE cp.codigo = 'TEC-SIS' AND p.version = '2025.1'
   AND obj.codigo = 'WEB1' AND req.codigo = 'PROG2';

INSERT INTO PRERREQUISITO (id_pensum,id_curso_objetivo,id_curso_requerido)
SELECT p.id_pensum, obj.id_curso, req.id_curso
  FROM PENSUM p
  JOIN CARRERA_PROGRAMA cp ON cp.id_programa = p.id_programa
  CROSS JOIN CURSO obj
  CROSS JOIN CURSO req
 WHERE cp.codigo = 'DIP-BD' AND p.version = '2025.1'
   AND obj.codigo = 'BD2' AND req.codigo = 'BD1';

-- ============================================================================
-- 8. MODULOS TEMATICOS
-- ============================================================================
INSERT INTO MODULO_TEMATICO (id_curso,nombre,descripcion,orden)
SELECT id_curso,'Fundamentos','Conceptos fundamentales del curso.',1 FROM CURSO;

INSERT INTO MODULO_TEMATICO (id_curso,nombre,descripcion,orden)
SELECT id_curso,'Aplicacion practica','Ejercicios y aplicacion de los contenidos.',2
  FROM CURSO
 WHERE codigo IN ('PROG1','PROG2','BD1','BD2','WEB1','PY1');

-- ============================================================================
-- 9. EQUIVALENCIAS
-- Se usan para mantener coherencia de prerrequisitos en los datos historicos
-- y para preparar escenarios futuros del procedimiento.
-- ============================================================================
-- PROG1 reconocido antes de cursar PROG2 en 2025/PRIMERO.
INSERT INTO EQUIVALENCIA (id_estudiante,id_curso_reconocido,fecha,observacion)
SELECT e.id_estudiante,c.id_curso,DATE '2025-01-05','Equivalencia de Programacion I aprobada por coordinacion.'
  FROM ESTUDIANTE e CROSS JOIN CURSO c
 WHERE e.carne IN ('EG2025001','EG2025002','EG2025003','EG2025004','EG2025005')
   AND c.codigo='PROG1';

-- PROG2 reconocido para estudiantes que cursaran BD1 en 2025/SEGUNDO.
INSERT INTO EQUIVALENCIA (id_estudiante,id_curso_reconocido,fecha,observacion)
SELECT e.id_estudiante,c.id_curso,DATE '2025-06-10','Equivalencia de Programacion II aprobada por coordinacion.'
  FROM ESTUDIANTE e CROSS JOIN CURSO c
 WHERE e.carne IN ('EG2025006','EG2025007','EG2025008','EG2025009','EG2025010')
   AND c.codigo='PROG2';

-- EG2025002 y EG2025003 reprobaron PROG2 historicamente, pero luego obtuvieron
-- equivalencia; asi pueden cursar BD1 en el ciclo actual.
INSERT INTO EQUIVALENCIA (id_estudiante,id_curso_reconocido,fecha,observacion)
SELECT e.id_estudiante,c.id_curso,DATE '2026-06-10','Equivalencia posterior de Programacion II.'
  FROM ESTUDIANTE e CROSS JOIN CURSO c
 WHERE e.carne IN ('EG2025002','EG2025003')
   AND c.codigo='PROG2';

-- EG2025009 reprobo BD1 historicamente, pero posteriormente obtuvo equivalencia.
-- Queda como caso limpio de asignacion correcta futura a BD2-A.
INSERT INTO EQUIVALENCIA (id_estudiante,id_curso_reconocido,fecha,observacion)
SELECT e.id_estudiante,c.id_curso,DATE '2026-06-10','Reconocimiento de Bases de Datos I cursada externamente.'
  FROM ESTUDIANTE e CROSS JOIN CURSO c
 WHERE e.carne='EG2025009' AND c.codigo='BD1';

-- DB2025001 cumple el prerrequisito de BD2 por equivalencia y queda asignada
-- a BD2-A sin notas, haciendo significativo el escenario de la consulta 10.
INSERT INTO EQUIVALENCIA (id_estudiante,id_curso_reconocido,fecha,observacion)
SELECT e.id_estudiante,c.id_curso,DATE '2026-06-10','Equivalencia de Bases de Datos I para el diplomado.'
  FROM ESTUDIANTE e CROSS JOIN CURSO c
 WHERE e.carne='DB2025001' AND c.codigo='BD1';

-- ============================================================================
-- 10. PERIODOS ACADEMICOS
-- El segundo ciclo 2026 queda ACTIVO. Sus fechas permiten que al 08-oct-2026
-- haya transcurrido mas del 60% del ciclo, util para la consulta 10.
-- ============================================================================
INSERT INTO PERIODO_ACADEMICO (anio,ciclo,fecha_inicio,fecha_fin,estado)
SELECT 2025,'PRIMERO',DATE '2025-01-15',DATE '2025-05-31','CERRADO' FROM DUAL UNION ALL
SELECT 2025,'SEGUNDO',DATE '2025-07-01',DATE '2025-11-15','CERRADO' FROM DUAL UNION ALL
SELECT 2026,'PRIMERO',DATE '2026-01-15',DATE '2026-05-31','CERRADO' FROM DUAL UNION ALL
SELECT 2026,'SEGUNDO',DATE '2026-07-01',DATE '2026-11-15','ACTIVO' FROM DUAL;

-- ============================================================================
-- 11. DOCENTES
-- ============================================================================
INSERT INTO DOCENTE (codigo,nombres,apellidos,correo,estado)
SELECT 'DOC001','Alicia Maria','Gomez Roldan','alicia.gomez@educaguate.edu.gt','ACTIVO' FROM DUAL UNION ALL
SELECT 'DOC002','Carlos Eduardo','Mendez Lopez','carlos.mendez@educaguate.edu.gt','ACTIVO' FROM DUAL UNION ALL
SELECT 'DOC003','Elena Patricia','Ruiz Morales','elena.ruiz@educaguate.edu.gt','ACTIVO' FROM DUAL UNION ALL
SELECT 'DOC004','Jorge Antonio','Paz Castillo','jorge.paz@educaguate.edu.gt','ACTIVO' FROM DUAL UNION ALL
SELECT 'DOC005','Sofia Beatriz','Herrera Diaz','sofia.herrera@educaguate.edu.gt','ACTIVO' FROM DUAL;

-- ============================================================================
-- 12. AULAS
-- ============================================================================
INSERT INTO AULA (codigo,nombre,tipo,capacidad)
SELECT 'A101','Aula 101','AULA',35 FROM DUAL UNION ALL
SELECT 'A202','Aula 202','AULA',30 FROM DUAL UNION ALL
SELECT 'LAB01','Laboratorio de Computacion 1','LABORATORIO',25 FROM DUAL;

-- ============================================================================
-- 13. SECCIONES
-- Historicas: resultados para certificacion, promedios, reprobacion y desercion.
-- Actuales: ocupacion >90%, virtualidad, traslapes y pruebas del procedimiento.
-- ============================================================================

-- 2025 / PRIMERO Y SEGUNDO
INSERT INTO SECCION (id_curso,id_periodo,codigo,modalidad,cupo_maximo,cupo_disponible,enlace_virtual,estado)
SELECT c.id_curso,p.id_periodo,'BD1-A','PRESENCIAL',30,24,NULL,'CERRADA'
  FROM CURSO c CROSS JOIN PERIODO_ACADEMICO p
 WHERE c.codigo='BD1' AND p.anio=2025 AND p.ciclo='SEGUNDO';

INSERT INTO SECCION (id_curso,id_periodo,codigo,modalidad,cupo_maximo,cupo_disponible,enlace_virtual,estado)
SELECT c.id_curso,p.id_periodo,'PROG2-A','PRESENCIAL',30,25,NULL,'CERRADA'
  FROM CURSO c CROSS JOIN PERIODO_ACADEMICO p
 WHERE c.codigo='PROG2' AND p.anio=2025 AND p.ciclo='PRIMERO';

INSERT INTO SECCION (id_curso,id_periodo,codigo,modalidad,cupo_maximo,cupo_disponible,enlace_virtual,estado)
SELECT c.id_curso,p.id_periodo,'REDES-A','PRESENCIAL',25,21,NULL,'CERRADA'
  FROM CURSO c CROSS JOIN PERIODO_ACADEMICO p
 WHERE c.codigo='RED1' AND p.anio=2025 AND p.ciclo='SEGUNDO';

-- 2026 / PRIMERO
INSERT INTO SECCION (id_curso,id_periodo,codigo,modalidad,cupo_maximo,cupo_disponible,enlace_virtual,estado)
SELECT c.id_curso,p.id_periodo,'SO1-A','PRESENCIAL',25,22,NULL,'CERRADA'
  FROM CURSO c CROSS JOIN PERIODO_ACADEMICO p
 WHERE c.codigo='SO1' AND p.anio=2026 AND p.ciclo='PRIMERO';

INSERT INTO SECCION (id_curso,id_periodo,codigo,modalidad,cupo_maximo,cupo_disponible,enlace_virtual,estado)
SELECT c.id_curso,p.id_periodo,'MAT1-A','PRESENCIAL',25,23,NULL,'CERRADA'
  FROM CURSO c CROSS JOIN PERIODO_ACADEMICO p
 WHERE c.codigo='MAT1' AND p.anio=2026 AND p.ciclo='PRIMERO';

INSERT INTO SECCION (id_curso,id_periodo,codigo,modalidad,cupo_maximo,cupo_disponible,enlace_virtual,estado)
SELECT c.id_curso,p.id_periodo,'PY1-V','VIRTUAL',20,16,'https://campus.educaguate.edu.gt/py1-2026-1','CERRADA'
  FROM CURSO c CROSS JOIN PERIODO_ACADEMICO p
 WHERE c.codigo='PY1' AND p.anio=2026 AND p.ciclo='PRIMERO';

-- 2026 / SEGUNDO (ciclo actual)
INSERT INTO SECCION (id_curso,id_periodo,codigo,modalidad,cupo_maximo,cupo_disponible,enlace_virtual,estado)
SELECT c.id_curso,p.id_periodo,'BD1-A','PRESENCIAL',1,0,NULL,'ABIERTA'
  FROM CURSO c CROSS JOIN PERIODO_ACADEMICO p
 WHERE c.codigo='BD1' AND p.anio=2026 AND p.ciclo='SEGUNDO';

INSERT INTO SECCION (id_curso,id_periodo,codigo,modalidad,cupo_maximo,cupo_disponible,enlace_virtual,estado)
SELECT c.id_curso,p.id_periodo,'BD1-B','PRESENCIAL',1,0,NULL,'ABIERTA'
  FROM CURSO c CROSS JOIN PERIODO_ACADEMICO p
 WHERE c.codigo='BD1' AND p.anio=2026 AND p.ciclo='SEGUNDO';

INSERT INTO SECCION (id_curso,id_periodo,codigo,modalidad,cupo_maximo,cupo_disponible,enlace_virtual,estado)
SELECT c.id_curso,p.id_periodo,'PROG2-A','PRESENCIAL',10,8,NULL,'ABIERTA'
  FROM CURSO c CROSS JOIN PERIODO_ACADEMICO p
 WHERE c.codigo='PROG2' AND p.anio=2026 AND p.ciclo='SEGUNDO';

INSERT INTO SECCION (id_curso,id_periodo,codigo,modalidad,cupo_maximo,cupo_disponible,enlace_virtual,estado)
SELECT c.id_curso,p.id_periodo,'WEB1-A','PRESENCIAL',10,10,NULL,'ABIERTA'
  FROM CURSO c CROSS JOIN PERIODO_ACADEMICO p
 WHERE c.codigo='WEB1' AND p.anio=2026 AND p.ciclo='SEGUNDO';

INSERT INTO SECCION (id_curso,id_periodo,codigo,modalidad,cupo_maximo,cupo_disponible,enlace_virtual,estado)
SELECT c.id_curso,p.id_periodo,'PY1-V','VIRTUAL',20,17,'https://campus.educaguate.edu.gt/py1-2026-2','ABIERTA'
  FROM CURSO c CROSS JOIN PERIODO_ACADEMICO p
 WHERE c.codigo='PY1' AND p.anio=2026 AND p.ciclo='SEGUNDO';

INSERT INTO SECCION (id_curso,id_periodo,codigo,modalidad,cupo_maximo,cupo_disponible,enlace_virtual,estado)
SELECT c.id_curso,p.id_periodo,'BD2-A','HIBRIDA',10,9,'https://campus.educaguate.edu.gt/bd2-2026-2','ABIERTA'
  FROM CURSO c CROSS JOIN PERIODO_ACADEMICO p
 WHERE c.codigo='BD2' AND p.anio=2026 AND p.ciclo='SEGUNDO';

-- ============================================================================
-- 14. SECCION_DOCENTE
-- ============================================================================
INSERT INTO SECCION_DOCENTE (id_seccion,id_docente,rol)
WITH datos (anio,ciclo,seccion,cod_docente,rol) AS (
  SELECT 2025,'SEGUNDO','BD1-A','DOC001','TITULAR' FROM DUAL UNION ALL
  SELECT 2025,'SEGUNDO','BD1-A','DOC002','INSTRUCTOR' FROM DUAL UNION ALL
  SELECT 2025,'PRIMERO','PROG2-A','DOC004','TITULAR' FROM DUAL UNION ALL
  SELECT 2025,'SEGUNDO','REDES-A','DOC005','TITULAR' FROM DUAL UNION ALL
  SELECT 2026,'PRIMERO','SO1-A','DOC001','TITULAR' FROM DUAL UNION ALL
  SELECT 2026,'PRIMERO','MAT1-A','DOC004','TITULAR' FROM DUAL UNION ALL
  SELECT 2026,'PRIMERO','PY1-V','DOC005','TITULAR' FROM DUAL UNION ALL
  SELECT 2026,'SEGUNDO','BD1-A','DOC001','TITULAR' FROM DUAL UNION ALL
  SELECT 2026,'SEGUNDO','BD1-A','DOC002','INSTRUCTOR' FROM DUAL UNION ALL
  SELECT 2026,'SEGUNDO','BD1-B','DOC001','TITULAR' FROM DUAL UNION ALL
  SELECT 2026,'SEGUNDO','PROG2-A','DOC004','TITULAR' FROM DUAL UNION ALL
  SELECT 2026,'SEGUNDO','WEB1-A','DOC004','TITULAR' FROM DUAL UNION ALL
  SELECT 2026,'SEGUNDO','PY1-V','DOC005','TITULAR' FROM DUAL UNION ALL
  SELECT 2026,'SEGUNDO','BD2-A','DOC001','TITULAR' FROM DUAL UNION ALL
  SELECT 2026,'SEGUNDO','BD2-A','DOC003','CATEDRATICO' FROM DUAL
)
SELECT s.id_seccion,d.id_docente,x.rol
  FROM datos x
  JOIN PERIODO_ACADEMICO p ON p.anio=x.anio AND p.ciclo=x.ciclo
  JOIN SECCION s ON s.id_periodo=p.id_periodo AND s.codigo=x.seccion
  JOIN DOCENTE d ON d.codigo=x.cod_docente;

-- ============================================================================
-- 15. HORARIOS
-- El aula A101 presenta traslape real el lunes:
-- PROG2-A 18:00-20:00 y WEB1-A 19:00-21:00 (2026/SEGUNDO).
-- ============================================================================
INSERT INTO HORARIO_SECCION (id_seccion,id_aula,dia_semana,hora_inicio,hora_fin)
WITH datos (anio,ciclo,seccion,aula,dia,hora_ini,hora_fin) AS (
  SELECT 2025,'SEGUNDO','BD1-A','LAB01','MARTES','18:00','20:00' FROM DUAL UNION ALL
  SELECT 2025,'PRIMERO','PROG2-A','A101','MIERCOLES','18:00','20:00' FROM DUAL UNION ALL
  SELECT 2025,'SEGUNDO','REDES-A','A202','JUEVES','18:00','20:00' FROM DUAL UNION ALL
  SELECT 2026,'PRIMERO','SO1-A','LAB01','MARTES','18:00','20:00' FROM DUAL UNION ALL
  SELECT 2026,'PRIMERO','MAT1-A','A202','SABADO','08:00','11:00' FROM DUAL UNION ALL
  SELECT 2026,'PRIMERO','PY1-V',NULL,'MIERCOLES','20:00','21:30' FROM DUAL UNION ALL
  SELECT 2026,'SEGUNDO','BD1-A','LAB01','LUNES','18:00','20:00' FROM DUAL UNION ALL
  SELECT 2026,'SEGUNDO','BD1-B','LAB01','MIERCOLES','18:00','20:00' FROM DUAL UNION ALL
  SELECT 2026,'SEGUNDO','PROG2-A','A101','LUNES','18:00','20:00' FROM DUAL UNION ALL
  SELECT 2026,'SEGUNDO','WEB1-A','A101','LUNES','19:00','21:00' FROM DUAL UNION ALL
  SELECT 2026,'SEGUNDO','PY1-V',NULL,'MIERCOLES','20:00','21:30' FROM DUAL UNION ALL
  SELECT 2026,'SEGUNDO','BD2-A','LAB01','JUEVES','18:00','20:00' FROM DUAL
)
SELECT s.id_seccion,a.id_aula,x.dia,x.hora_ini,x.hora_fin
  FROM datos x
  JOIN PERIODO_ACADEMICO p ON p.anio=x.anio AND p.ciclo=x.ciclo
  JOIN SECCION s ON s.id_periodo=p.id_periodo AND s.codigo=x.seccion
  LEFT JOIN AULA a ON a.codigo=x.aula;

-- ============================================================================
-- 16. INTENTOS DE ASIGNACION ACEPTADOS
-- Cada intento aceptado generara una ASIGNACION en el siguiente bloque.
-- ============================================================================
INSERT INTO INTENTO_ASIGNACION (id_estudiante,id_seccion,fecha_hora,resultado,motivo_rechazo)
WITH datos (carne,anio,ciclo,seccion,fecha_hora) AS (
  -- 2025 / SEGUNDO - BD1
  SELECT 'EG2025001',2025,'SEGUNDO','BD1-A',TIMESTAMP '2025-06-25 08:01:00' FROM DUAL UNION ALL
  SELECT 'EG2025006',2025,'SEGUNDO','BD1-A',TIMESTAMP '2025-06-25 08:02:00' FROM DUAL UNION ALL
  SELECT 'EG2025007',2025,'SEGUNDO','BD1-A',TIMESTAMP '2025-06-25 08:03:00' FROM DUAL UNION ALL
  SELECT 'EG2025008',2025,'SEGUNDO','BD1-A',TIMESTAMP '2025-06-25 08:04:00' FROM DUAL UNION ALL
  SELECT 'EG2025009',2025,'SEGUNDO','BD1-A',TIMESTAMP '2025-06-25 08:05:00' FROM DUAL UNION ALL
  SELECT 'EG2025010',2025,'SEGUNDO','BD1-A',TIMESTAMP '2025-06-25 08:06:00' FROM DUAL UNION ALL
  -- 2025 / SEGUNDO - PROG2
  SELECT 'EG2025001',2025,'PRIMERO','PROG2-A',TIMESTAMP '2025-01-10 09:01:00' FROM DUAL UNION ALL
  SELECT 'EG2025002',2025,'PRIMERO','PROG2-A',TIMESTAMP '2025-01-10 09:02:00' FROM DUAL UNION ALL
  SELECT 'EG2025003',2025,'PRIMERO','PROG2-A',TIMESTAMP '2025-01-10 09:03:00' FROM DUAL UNION ALL
  SELECT 'EG2025004',2025,'PRIMERO','PROG2-A',TIMESTAMP '2025-01-10 09:04:00' FROM DUAL UNION ALL
  SELECT 'EG2025005',2025,'PRIMERO','PROG2-A',TIMESTAMP '2025-01-10 09:05:00' FROM DUAL UNION ALL
  -- 2025 / SEGUNDO - REDES
  SELECT 'EG2025006',2025,'SEGUNDO','REDES-A',TIMESTAMP '2025-06-25 10:01:00' FROM DUAL UNION ALL
  SELECT 'EG2025007',2025,'SEGUNDO','REDES-A',TIMESTAMP '2025-06-25 10:02:00' FROM DUAL UNION ALL
  SELECT 'EG2025008',2025,'SEGUNDO','REDES-A',TIMESTAMP '2025-06-25 10:03:00' FROM DUAL UNION ALL
  SELECT 'EG2025009',2025,'SEGUNDO','REDES-A',TIMESTAMP '2025-06-25 10:04:00' FROM DUAL UNION ALL
  -- 2026 / PRIMERO
  SELECT 'EG2025001',2026,'PRIMERO','SO1-A',TIMESTAMP '2026-01-10 08:01:00' FROM DUAL UNION ALL
  SELECT 'EG2025008',2026,'PRIMERO','SO1-A',TIMESTAMP '2026-01-10 08:02:00' FROM DUAL UNION ALL
  SELECT 'EG2025010',2026,'PRIMERO','SO1-A',TIMESTAMP '2026-01-10 08:03:00' FROM DUAL UNION ALL
  SELECT 'EG2025002',2026,'PRIMERO','MAT1-A',TIMESTAMP '2026-01-10 09:01:00' FROM DUAL UNION ALL
  SELECT 'EG2025003',2026,'PRIMERO','MAT1-A',TIMESTAMP '2026-01-10 09:02:00' FROM DUAL UNION ALL
  SELECT 'DB2025001',2026,'PRIMERO','PY1-V',TIMESTAMP '2026-01-10 10:01:00' FROM DUAL UNION ALL
  SELECT 'DB2025002',2026,'PRIMERO','PY1-V',TIMESTAMP '2026-01-10 10:02:00' FROM DUAL UNION ALL
  SELECT 'DB2025003',2026,'PRIMERO','PY1-V',TIMESTAMP '2026-01-10 10:03:00' FROM DUAL UNION ALL
  SELECT 'DB2025004',2026,'PRIMERO','PY1-V',TIMESTAMP '2026-01-10 10:04:00' FROM DUAL UNION ALL
  -- 2026 / SEGUNDO - actuales
  SELECT 'EG2025002',2026,'SEGUNDO','BD1-A',TIMESTAMP '2026-06-25 08:01:00' FROM DUAL UNION ALL
  SELECT 'EG2025003',2026,'SEGUNDO','BD1-B',TIMESTAMP '2026-06-25 08:02:00' FROM DUAL UNION ALL
  SELECT 'EG2025004',2026,'SEGUNDO','PROG2-A',TIMESTAMP '2026-06-25 08:03:00' FROM DUAL UNION ALL
  SELECT 'EG2025005',2026,'SEGUNDO','PROG2-A',TIMESTAMP '2026-06-25 08:04:00' FROM DUAL UNION ALL
  SELECT 'DB2025001',2026,'SEGUNDO','PY1-V',TIMESTAMP '2026-06-25 08:05:00' FROM DUAL UNION ALL
  SELECT 'DB2025002',2026,'SEGUNDO','PY1-V',TIMESTAMP '2026-06-25 08:06:00' FROM DUAL UNION ALL
  SELECT 'DB2025003',2026,'SEGUNDO','PY1-V',TIMESTAMP '2026-06-25 08:07:00' FROM DUAL UNION ALL
  SELECT 'DB2025001',2026,'SEGUNDO','BD2-A',TIMESTAMP '2026-06-25 08:08:00' FROM DUAL
)
SELECT e.id_estudiante,s.id_seccion,x.fecha_hora,'ACEPTADO',NULL
  FROM datos x
  JOIN ESTUDIANTE e ON e.carne=x.carne
  JOIN PERIODO_ACADEMICO p ON p.anio=x.anio AND p.ciclo=x.ciclo
  JOIN SECCION s ON s.id_periodo=p.id_periodo AND s.codigo=x.seccion;

-- ============================================================================
-- 17. ASIGNACIONES
-- Una fila por cada intento ACEPTADO. El trigger valida estudiante/seccion/intento.
-- ============================================================================
INSERT INTO ASIGNACION (id_estudiante,id_seccion,id_intento,fecha_asignacion,estado)
SELECT ia.id_estudiante,
       ia.id_seccion,
       ia.id_intento,
       ia.fecha_hora + INTERVAL '1' MINUTE,
       CASE WHEN p.estado='CERRADO' THEN 'FINALIZADA' ELSE 'ACTIVA' END
  FROM INTENTO_ASIGNACION ia
  JOIN SECCION s ON s.id_seccion=ia.id_seccion
  JOIN PERIODO_ACADEMICO p ON p.id_periodo=s.id_periodo
 WHERE ia.resultado='ACEPTADO';

-- Casos de desercion historica para la consulta 5.
UPDATE ASIGNACION a
   SET estado='DESERTADA'
 WHERE EXISTS (
       SELECT 1
         FROM ESTUDIANTE e
         JOIN SECCION s ON s.id_seccion=a.id_seccion
         JOIN PERIODO_ACADEMICO p ON p.id_periodo=s.id_periodo
        WHERE e.id_estudiante=a.id_estudiante
          AND (
              (e.carne='EG2025010' AND p.anio=2025 AND p.ciclo='SEGUNDO' AND s.codigo='BD1-A') OR
              (e.carne='EG2025005' AND p.anio=2025 AND p.ciclo='PRIMERO' AND s.codigo='PROG2-A') OR
              (e.carne='EG2025009' AND p.anio=2025 AND p.ciclo='SEGUNDO' AND s.codigo='REDES-A') OR
              (e.carne='EG2025010' AND p.anio=2026 AND p.ciclo='PRIMERO' AND s.codigo='SO1-A') OR
              (e.carne='EG2025003' AND p.anio=2026 AND p.ciclo='PRIMERO' AND s.codigo='MAT1-A')
          )
 );

-- ============================================================================
-- 18. INTENTOS RECHAZADOS
-- Escenarios requeridos para consultas y prueba futura del procedimiento.
-- ============================================================================
INSERT INTO INTENTO_ASIGNACION (id_estudiante,id_seccion,fecha_hora,resultado,motivo_rechazo)
WITH datos (carne,anio,ciclo,seccion,fecha_hora,motivo) AS (
  -- Insolvente: EG2025001 tiene BD1 aprobado, pero cuota vencida pendiente.
  SELECT 'EG2025001',2026,'SEGUNDO','BD2-A',TIMESTAMP '2026-09-05 09:00:00','INSOLVENTE' FROM DUAL UNION ALL
  -- Falta prerrequisito: DB2025004 no tiene BD1 aprobado/equivalente para BD2.
  SELECT 'DB2025004',2026,'SEGUNDO','BD2-A',TIMESTAMP '2026-09-05 09:05:00','FALTA_PRERREQUISITO' FROM DUAL UNION ALL
  -- Traslape: EG2025002 cursa BD1-A lunes 18:00-20:00 y WEB1-A es lunes 19:00-21:00.
  SELECT 'EG2025002',2026,'SEGUNDO','WEB1-A',TIMESTAMP '2026-09-05 09:10:00','TRASLAPE_HORARIO' FROM DUAL UNION ALL
  -- Sin cupo: BD1-B tiene cupo maximo 1, disponible 0.
  SELECT 'DB2025003',2026,'SEGUNDO','BD1-B',TIMESTAMP '2026-09-05 09:15:00','SIN_CUPO' FROM DUAL
)
SELECT e.id_estudiante,s.id_seccion,x.fecha_hora,'RECHAZADO',x.motivo
  FROM datos x
  JOIN ESTUDIANTE e ON e.carne=x.carne
  JOIN PERIODO_ACADEMICO p ON p.anio=x.anio AND p.ciclo=x.ciclo
  JOIN SECCION s ON s.id_periodo=p.id_periodo AND s.codigo=x.seccion;

-- ============================================================================
-- 19. ACTIVIDADES EVALUATIVAS
-- Historicas: una actividad final de 100 puntos para simplificar evidencia.
-- Actual BD1-A: evaluacion continua variada que suma 100.
-- Actual BD2-A: actividades que suman 100 pero SIN NOTAS, para consulta 10.
-- ============================================================================
INSERT INTO ACTIVIDAD_EVALUATIVA (id_seccion,tipo,nombre,ponderacion,fecha_publicacion,fecha_entrega)
WITH datos (anio,ciclo,seccion,fecha_pub,fecha_entrega) AS (
  SELECT 2025,'SEGUNDO','BD1-A',TIMESTAMP '2025-10-15 08:00:00',TIMESTAMP '2025-11-05 23:59:00' FROM DUAL UNION ALL
  SELECT 2025,'PRIMERO','PROG2-A',TIMESTAMP '2025-05-01 08:00:00',TIMESTAMP '2025-05-20 23:59:00' FROM DUAL UNION ALL
  SELECT 2025,'SEGUNDO','REDES-A',TIMESTAMP '2025-10-15 08:00:00',TIMESTAMP '2025-11-05 23:59:00' FROM DUAL UNION ALL
  SELECT 2026,'PRIMERO','SO1-A',TIMESTAMP '2026-05-01 08:00:00',TIMESTAMP '2026-05-20 23:59:00' FROM DUAL UNION ALL
  SELECT 2026,'PRIMERO','MAT1-A',TIMESTAMP '2026-05-01 08:00:00',TIMESTAMP '2026-05-20 23:59:00' FROM DUAL UNION ALL
  SELECT 2026,'PRIMERO','PY1-V',TIMESTAMP '2026-05-01 08:00:00',TIMESTAMP '2026-05-20 23:59:00' FROM DUAL
)
SELECT s.id_seccion,'PROYECTO_FINAL','Evaluacion final',100,x.fecha_pub,x.fecha_entrega
  FROM datos x
  JOIN PERIODO_ACADEMICO p ON p.anio=x.anio AND p.ciclo=x.ciclo
  JOIN SECCION s ON s.id_periodo=p.id_periodo AND s.codigo=x.seccion;

-- BD1-A 2026/SEGUNDO: cinco tipos de actividad, total = 100.
INSERT INTO ACTIVIDAD_EVALUATIVA (id_seccion,tipo,nombre,ponderacion,fecha_publicacion,fecha_entrega)
WITH datos (tipo,nombre,ponderacion,fecha_pub,fecha_entrega) AS (
  SELECT 'TAREA','Tarea de normalizacion',15,TIMESTAMP '2026-07-10 08:00:00',TIMESTAMP '2026-07-20 23:59:00' FROM DUAL UNION ALL
  SELECT 'FORO','Foro de modelo relacional',10,TIMESTAMP '2026-07-22 08:00:00',TIMESTAMP '2026-07-28 23:59:00' FROM DUAL UNION ALL
  SELECT 'EXAMEN_PARCIAL','Primer parcial',25,TIMESTAMP '2026-08-10 08:00:00',TIMESTAMP '2026-08-15 20:00:00' FROM DUAL UNION ALL
  SELECT 'LABORATORIO','Laboratorio SQL',20,TIMESTAMP '2026-09-01 08:00:00',TIMESTAMP '2026-09-10 23:59:00' FROM DUAL UNION ALL
  SELECT 'PROYECTO_FINAL','Proyecto final',30,TIMESTAMP '2026-09-20 08:00:00',TIMESTAMP '2026-10-25 23:59:00' FROM DUAL
)
SELECT s.id_seccion,x.tipo,x.nombre,x.ponderacion,x.fecha_pub,x.fecha_entrega
  FROM datos x
  JOIN PERIODO_ACADEMICO p ON p.anio=2026 AND p.ciclo='SEGUNDO'
  JOIN SECCION s ON s.id_periodo=p.id_periodo AND s.codigo='BD1-A';

-- BD2-A 2026/SEGUNDO: el catedratico tiene actividades, pero no se registran notas.
INSERT INTO ACTIVIDAD_EVALUATIVA (id_seccion,tipo,nombre,ponderacion,fecha_publicacion,fecha_entrega)
WITH datos (tipo,nombre,ponderacion,fecha_pub,fecha_entrega) AS (
  SELECT 'TAREA','Tarea de optimizacion',20,TIMESTAMP '2026-07-15 08:00:00',TIMESTAMP '2026-07-25 23:59:00' FROM DUAL UNION ALL
  SELECT 'EXAMEN_PARCIAL','Parcial de SQL avanzado',30,TIMESTAMP '2026-08-05 08:00:00',TIMESTAMP '2026-08-10 20:00:00' FROM DUAL UNION ALL
  SELECT 'LABORATORIO','Laboratorio PL/SQL',20,TIMESTAMP '2026-08-20 08:00:00',TIMESTAMP '2026-08-30 23:59:00' FROM DUAL UNION ALL
  SELECT 'PROYECTO_FINAL','Proyecto de base de datos',30,TIMESTAMP '2026-09-05 08:00:00',TIMESTAMP '2026-10-30 23:59:00' FROM DUAL
)
SELECT s.id_seccion,x.tipo,x.nombre,x.ponderacion,x.fecha_pub,x.fecha_entrega
  FROM datos x
  JOIN PERIODO_ACADEMICO p ON p.anio=2026 AND p.ciclo='SEGUNDO'
  JOIN SECCION s ON s.id_periodo=p.id_periodo AND s.codigo='BD2-A';

-- ============================================================================
-- 20. NOTAS HISTORICAS
-- Cada seccion historica tiene una actividad de 100 puntos; la nota coincide
-- con la nota final que posteriormente quedara oficializada en DETALLE_ACTA.
-- ============================================================================
INSERT INTO NOTA_ACTIVIDAD (id_asignacion,id_actividad,nota_obtenida,fecha_registro)
WITH notas (carne,anio,ciclo,seccion,nota) AS (
  -- BD1: 5 reprobados
  SELECT 'EG2025001',2025,'SEGUNDO','BD1-A',95 FROM DUAL UNION ALL
  SELECT 'EG2025006',2025,'SEGUNDO','BD1-A',55 FROM DUAL UNION ALL
  SELECT 'EG2025007',2025,'SEGUNDO','BD1-A',50 FROM DUAL UNION ALL
  SELECT 'EG2025008',2025,'SEGUNDO','BD1-A',75 FROM DUAL UNION ALL
  SELECT 'EG2025009',2025,'SEGUNDO','BD1-A',40 FROM DUAL UNION ALL
  SELECT 'EG2025010',2025,'SEGUNDO','BD1-A',0 FROM DUAL UNION ALL
  -- PROG2: 4 reprobados
  SELECT 'EG2025001',2025,'PRIMERO','PROG2-A',92 FROM DUAL UNION ALL
  SELECT 'EG2025002',2025,'PRIMERO','PROG2-A',58 FROM DUAL UNION ALL
  SELECT 'EG2025003',2025,'PRIMERO','PROG2-A',45 FROM DUAL UNION ALL
  SELECT 'EG2025004',2025,'PRIMERO','PROG2-A',60 FROM DUAL UNION ALL
  SELECT 'EG2025005',2025,'PRIMERO','PROG2-A',0 FROM DUAL UNION ALL
  -- REDES: 3 reprobados
  SELECT 'EG2025006',2025,'SEGUNDO','REDES-A',88 FROM DUAL UNION ALL
  SELECT 'EG2025007',2025,'SEGUNDO','REDES-A',50 FROM DUAL UNION ALL
  SELECT 'EG2025008',2025,'SEGUNDO','REDES-A',55 FROM DUAL UNION ALL
  SELECT 'EG2025009',2025,'SEGUNDO','REDES-A',0 FROM DUAL UNION ALL
  -- SO1: 2 reprobados
  SELECT 'EG2025001',2026,'PRIMERO','SO1-A',90 FROM DUAL UNION ALL
  SELECT 'EG2025008',2026,'PRIMERO','SO1-A',50 FROM DUAL UNION ALL
  SELECT 'EG2025010',2026,'PRIMERO','SO1-A',0 FROM DUAL UNION ALL
  -- MAT1: 1 reprobado
  SELECT 'EG2025002',2026,'PRIMERO','MAT1-A',88 FROM DUAL UNION ALL
  SELECT 'EG2025003',2026,'PRIMERO','MAT1-A',0 FROM DUAL UNION ALL
  -- PY1: todos aprobados
  SELECT 'DB2025001',2026,'PRIMERO','PY1-V',94 FROM DUAL UNION ALL
  SELECT 'DB2025002',2026,'PRIMERO','PY1-V',86 FROM DUAL UNION ALL
  SELECT 'DB2025003',2026,'PRIMERO','PY1-V',78 FROM DUAL UNION ALL
  SELECT 'DB2025004',2026,'PRIMERO','PY1-V',65 FROM DUAL
)
SELECT a.id_asignacion,ae.id_actividad,n.nota,
       CASE WHEN n.anio=2025 AND n.ciclo='PRIMERO' THEN TIMESTAMP '2025-05-21 10:00:00'
            WHEN n.anio=2025 AND n.ciclo='SEGUNDO' THEN TIMESTAMP '2025-11-06 10:00:00'
            ELSE TIMESTAMP '2026-05-21 10:00:00' END
  FROM notas n
  JOIN ESTUDIANTE e ON e.carne=n.carne
  JOIN PERIODO_ACADEMICO p ON p.anio=n.anio AND p.ciclo=n.ciclo
  JOIN SECCION s ON s.id_periodo=p.id_periodo AND s.codigo=n.seccion
  JOIN ASIGNACION a ON a.id_estudiante=e.id_estudiante AND a.id_seccion=s.id_seccion
  JOIN ACTIVIDAD_EVALUATIVA ae ON ae.id_seccion=s.id_seccion AND ae.nombre='Evaluacion final';

-- Notas parciales del BD1-A actual para demostrar zona acumulada.
INSERT INTO NOTA_ACTIVIDAD (id_asignacion,id_actividad,nota_obtenida,fecha_registro)
WITH notas (actividad,nota) AS (
  SELECT 'Tarea de normalizacion',13 FROM DUAL UNION ALL
  SELECT 'Foro de modelo relacional',9 FROM DUAL UNION ALL
  SELECT 'Primer parcial',19 FROM DUAL UNION ALL
  SELECT 'Laboratorio SQL',17 FROM DUAL UNION ALL
  SELECT 'Proyecto final',24 FROM DUAL
)
SELECT a.id_asignacion,ae.id_actividad,n.nota,TIMESTAMP '2026-10-01 18:00:00'
  FROM notas n
  JOIN ESTUDIANTE e ON e.carne='EG2025002'
  JOIN PERIODO_ACADEMICO p ON p.anio=2026 AND p.ciclo='SEGUNDO'
  JOIN SECCION s ON s.id_periodo=p.id_periodo AND s.codigo='BD1-A'
  JOIN ASIGNACION a ON a.id_estudiante=e.id_estudiante AND a.id_seccion=s.id_seccion
  JOIN ACTIVIDAD_EVALUATIVA ae ON ae.id_seccion=s.id_seccion AND ae.nombre=n.actividad;

-- ============================================================================
-- 21. SESIONES DE CLASE DEL CURSO VIRTUAL ACTUAL
-- ============================================================================
INSERT INTO SESION_CLASE (id_seccion,fecha,tema)
WITH sesiones (fecha,tema) AS (
  SELECT TIMESTAMP '2026-07-08 20:00:00','Introduccion a Python' FROM DUAL UNION ALL
  SELECT TIMESTAMP '2026-07-15 20:00:00','Estructuras de control' FROM DUAL UNION ALL
  SELECT TIMESTAMP '2026-07-22 20:00:00','Funciones' FROM DUAL UNION ALL
  SELECT TIMESTAMP '2026-07-29 20:00:00','Colecciones' FROM DUAL
)
SELECT s.id_seccion,x.fecha,x.tema
  FROM sesiones x
  JOIN PERIODO_ACADEMICO p ON p.anio=2026 AND p.ciclo='SEGUNDO'
  JOIN SECCION s ON s.id_periodo=p.id_periodo AND s.codigo='PY1-V';

-- ============================================================================
-- 22. ASISTENCIA DEL CURSO 100% VIRTUAL
-- ============================================================================
INSERT INTO ASISTENCIA (id_asignacion,id_sesion,estado)
WITH datos (carne,fecha,estado) AS (
  SELECT 'DB2025001',TIMESTAMP '2026-07-08 20:00:00','PRESENTE' FROM DUAL UNION ALL
  SELECT 'DB2025001',TIMESTAMP '2026-07-15 20:00:00','PRESENTE' FROM DUAL UNION ALL
  SELECT 'DB2025001',TIMESTAMP '2026-07-22 20:00:00','PRESENTE' FROM DUAL UNION ALL
  SELECT 'DB2025001',TIMESTAMP '2026-07-29 20:00:00','PRESENTE' FROM DUAL UNION ALL
  SELECT 'DB2025002',TIMESTAMP '2026-07-08 20:00:00','PRESENTE' FROM DUAL UNION ALL
  SELECT 'DB2025002',TIMESTAMP '2026-07-15 20:00:00','TARDE' FROM DUAL UNION ALL
  SELECT 'DB2025002',TIMESTAMP '2026-07-22 20:00:00','PRESENTE' FROM DUAL UNION ALL
  SELECT 'DB2025002',TIMESTAMP '2026-07-29 20:00:00','AUSENTE' FROM DUAL UNION ALL
  SELECT 'DB2025003',TIMESTAMP '2026-07-08 20:00:00','PRESENTE' FROM DUAL UNION ALL
  SELECT 'DB2025003',TIMESTAMP '2026-07-15 20:00:00','AUSENTE' FROM DUAL UNION ALL
  SELECT 'DB2025003',TIMESTAMP '2026-07-22 20:00:00','JUSTIFICADA' FROM DUAL UNION ALL
  SELECT 'DB2025003',TIMESTAMP '2026-07-29 20:00:00','PRESENTE' FROM DUAL
)
SELECT a.id_asignacion,sc.id_sesion,x.estado
  FROM datos x
  JOIN ESTUDIANTE e ON e.carne=x.carne
  JOIN PERIODO_ACADEMICO p ON p.anio=2026 AND p.ciclo='SEGUNDO'
  JOIN SECCION s ON s.id_periodo=p.id_periodo AND s.codigo='PY1-V'
  JOIN ASIGNACION a ON a.id_estudiante=e.id_estudiante AND a.id_seccion=s.id_seccion
  JOIN SESION_CLASE sc ON sc.id_seccion=s.id_seccion AND sc.fecha=x.fecha;

-- ============================================================================
-- 23. CUOTAS
-- EG2025001 es el caso de alumno con promedio alto e insolvencia.
-- EG2025009 queda solvente para la futura asignacion correcta a BD2-A.
-- ============================================================================
INSERT INTO CUOTA (id_estudiante,periodo_cobro,monto,fecha_vencimiento,estado)
WITH datos (carne,periodo,monto,vencimiento,estado) AS (
  SELECT 'EG2025001','2026-08',650,DATE '2026-08-15','PENDIENTE' FROM DUAL UNION ALL
  SELECT 'EG2025002','2026-08',650,DATE '2026-08-15','PAGADA' FROM DUAL UNION ALL
  SELECT 'EG2025009','2026-08',650,DATE '2026-08-15','PAGADA' FROM DUAL UNION ALL
  SELECT 'DB2025001','2026-08',450,DATE '2026-08-15','PAGADA' FROM DUAL UNION ALL
  SELECT 'DB2025003','2026-08',450,DATE '2026-08-15','PAGADA' FROM DUAL UNION ALL
  SELECT 'DB2025004','2026-08',450,DATE '2026-08-15','PAGADA' FROM DUAL
)
SELECT e.id_estudiante,x.periodo,x.monto,x.vencimiento,x.estado
  FROM datos x
  JOIN ESTUDIANTE e ON e.carne=x.carne;

-- ============================================================================
-- 24. PAGOS
-- No se registra pago para EG2025001, preservando el escenario de insolvencia.
-- ============================================================================
INSERT INTO PAGO (id_cuota,fecha,monto,referencia,medio)
WITH datos (carne,periodo,fecha,monto,referencia,medio) AS (
  SELECT 'EG2025002','2026-08',TIMESTAMP '2026-08-10 10:00:00',650,'TRX-EG2-202608','TRANSFERENCIA' FROM DUAL UNION ALL
  SELECT 'EG2025009','2026-08',TIMESTAMP '2026-08-10 10:05:00',650,'TRX-EG9-202608','TRANSFERENCIA' FROM DUAL UNION ALL
  SELECT 'DB2025001','2026-08',TIMESTAMP '2026-08-11 11:00:00',450,'TRX-DB1-202608','TARJETA' FROM DUAL UNION ALL
  SELECT 'DB2025003','2026-08',TIMESTAMP '2026-08-11 11:05:00',450,'TRX-DB3-202608','TARJETA' FROM DUAL UNION ALL
  SELECT 'DB2025004','2026-08',TIMESTAMP '2026-08-11 11:10:00',450,'TRX-DB4-202608','DEPOSITO' FROM DUAL
)
SELECT c.id_cuota,x.fecha,x.monto,x.referencia,x.medio
  FROM datos x
  JOIN ESTUDIANTE e ON e.carne=x.carne
  JOIN CUOTA c ON c.id_estudiante=e.id_estudiante AND c.periodo_cobro=x.periodo;

-- ============================================================================
-- 25. CERTIFICACIONES
-- ============================================================================
INSERT INTO CERTIFICACION (id_estudiante,tipo,fecha_emision,codigo_verificacion,token_qr,estado)
WITH datos (carne,tipo,fecha,codigo,token) AS (
  SELECT 'EG2025002','CERTIFICACION_ESTUDIOS',TIMESTAMP '2026-06-15 09:00:00','CERT-EG2025002-001','QR:EDUCAGUATE:EG2025002:CERT001' FROM DUAL UNION ALL
  SELECT 'DB2025001','CERTIFICACION_ESTUDIOS',TIMESTAMP '2026-06-15 09:05:00','CERT-DB2025001-001','QR:EDUCAGUATE:DB2025001:CERT001' FROM DUAL
)
SELECT e.id_estudiante,x.tipo,x.fecha,x.codigo,x.token,'EMITIDA'
  FROM datos x
  JOIN ESTUDIANTE e ON e.carne=x.carne;

-- ============================================================================
-- 26. ACTAS HISTORICAS ABIERTAS
-- Deben crearse ABIERTAS por regla del trigger. Se cerraran al final, despues
-- de insertar todos los DETALLE_ACTA.
-- ============================================================================
INSERT INTO ACTA_SECCION (id_seccion,fecha_cierre,estado)
WITH datos (anio,ciclo,seccion) AS (
  SELECT 2025,'SEGUNDO','BD1-A' FROM DUAL UNION ALL
  SELECT 2025,'PRIMERO','PROG2-A' FROM DUAL UNION ALL
  SELECT 2025,'SEGUNDO','REDES-A' FROM DUAL UNION ALL
  SELECT 2026,'PRIMERO','SO1-A' FROM DUAL UNION ALL
  SELECT 2026,'PRIMERO','MAT1-A' FROM DUAL UNION ALL
  SELECT 2026,'PRIMERO','PY1-V' FROM DUAL
)
SELECT s.id_seccion,NULL,'ABIERTA'
  FROM datos x
  JOIN PERIODO_ACADEMICO p ON p.anio=x.anio AND p.ciclo=x.ciclo
  JOIN SECCION s ON s.id_periodo=p.id_periodo AND s.codigo=x.seccion;

-- ============================================================================
-- 27. DETALLE_ACTA
-- El trigger calcula estado_resultado. Se envia un valor valido provisional
-- porque la columna es NOT NULL; el trigger lo normaliza a APROBADO/REPROBADO.
-- ============================================================================
INSERT INTO DETALLE_ACTA (id_asignacion,id_acta,nota_final,porcentaje_asistencia,estado_resultado)
WITH resultados (carne,anio,ciclo,seccion,nota,asistencia) AS (
  -- BD1: 5 reprobados; EG2025008 reprueba por asistencia aunque nota=75.
  SELECT 'EG2025001',2025,'SEGUNDO','BD1-A',95,95 FROM DUAL UNION ALL
  SELECT 'EG2025006',2025,'SEGUNDO','BD1-A',55,90 FROM DUAL UNION ALL
  SELECT 'EG2025007',2025,'SEGUNDO','BD1-A',50,85 FROM DUAL UNION ALL
  SELECT 'EG2025008',2025,'SEGUNDO','BD1-A',75,70 FROM DUAL UNION ALL
  SELECT 'EG2025009',2025,'SEGUNDO','BD1-A',40,90 FROM DUAL UNION ALL
  SELECT 'EG2025010',2025,'SEGUNDO','BD1-A',0,20 FROM DUAL UNION ALL
  -- PROG2: 4 reprobados.
  SELECT 'EG2025001',2025,'PRIMERO','PROG2-A',92,96 FROM DUAL UNION ALL
  SELECT 'EG2025002',2025,'PRIMERO','PROG2-A',58,90 FROM DUAL UNION ALL
  SELECT 'EG2025003',2025,'PRIMERO','PROG2-A',45,88 FROM DUAL UNION ALL
  SELECT 'EG2025004',2025,'PRIMERO','PROG2-A',60,92 FROM DUAL UNION ALL
  SELECT 'EG2025005',2025,'PRIMERO','PROG2-A',0,15 FROM DUAL UNION ALL
  -- REDES: 3 reprobados.
  SELECT 'EG2025006',2025,'SEGUNDO','REDES-A',88,94 FROM DUAL UNION ALL
  SELECT 'EG2025007',2025,'SEGUNDO','REDES-A',50,90 FROM DUAL UNION ALL
  SELECT 'EG2025008',2025,'SEGUNDO','REDES-A',55,85 FROM DUAL UNION ALL
  SELECT 'EG2025009',2025,'SEGUNDO','REDES-A',0,10 FROM DUAL UNION ALL
  -- SO1: 2 reprobados.
  SELECT 'EG2025001',2026,'PRIMERO','SO1-A',90,93 FROM DUAL UNION ALL
  SELECT 'EG2025008',2026,'PRIMERO','SO1-A',50,89 FROM DUAL UNION ALL
  SELECT 'EG2025010',2026,'PRIMERO','SO1-A',0,18 FROM DUAL UNION ALL
  -- MAT1: 1 reprobado.
  SELECT 'EG2025002',2026,'PRIMERO','MAT1-A',88,95 FROM DUAL UNION ALL
  SELECT 'EG2025003',2026,'PRIMERO','MAT1-A',0,25 FROM DUAL UNION ALL
  -- PY1 historico: todos aprobados.
  SELECT 'DB2025001',2026,'PRIMERO','PY1-V',94,100 FROM DUAL UNION ALL
  SELECT 'DB2025002',2026,'PRIMERO','PY1-V',86,95 FROM DUAL UNION ALL
  SELECT 'DB2025003',2026,'PRIMERO','PY1-V',78,90 FROM DUAL UNION ALL
  SELECT 'DB2025004',2026,'PRIMERO','PY1-V',65,85 FROM DUAL
)
SELECT a.id_asignacion,ac.id_acta,r.nota,r.asistencia,'REPROBADO'
  FROM resultados r
  JOIN ESTUDIANTE e ON e.carne=r.carne
  JOIN PERIODO_ACADEMICO p ON p.anio=r.anio AND p.ciclo=r.ciclo
  JOIN SECCION s ON s.id_periodo=p.id_periodo AND s.codigo=r.seccion
  JOIN ASIGNACION a ON a.id_estudiante=e.id_estudiante AND a.id_seccion=s.id_seccion
  JOIN ACTA_SECCION ac ON ac.id_seccion=s.id_seccion;

-- ============================================================================
-- 28. CIERRE DEFINITIVO DE ACTAS
-- El trigger valida que cada seccion sume 100 en ponderaciones y que exista
-- un detalle por cada asignacion no anulada. La fecha historica de cierre
-- se fija al final del periodo correspondiente.
-- ============================================================================
UPDATE ACTA_SECCION ac
   SET estado='CERRADA',
       fecha_cierre=(
           SELECT CAST(p.fecha_fin AS TIMESTAMP) + INTERVAL '18' HOUR
             FROM SECCION s
             JOIN PERIODO_ACADEMICO p ON p.id_periodo=s.id_periodo
            WHERE s.id_seccion=ac.id_seccion
       )
 WHERE EXISTS (
       SELECT 1
         FROM SECCION s
         JOIN PERIODO_ACADEMICO p ON p.id_periodo=s.id_periodo
        WHERE s.id_seccion=ac.id_seccion
          AND p.estado='CERRADO'
 );

-- ============================================================================
-- 29. COMMIT
-- ============================================================================
COMMIT;

-- ============================================================================
-- 30. VERIFICACION RAPIDA DE CARGA
-- Todas las tablas deben devolver una cantidad mayor que cero.
-- ============================================================================
SELECT 'CARRERA_PROGRAMA' tabla, COUNT(*) filas FROM CARRERA_PROGRAMA UNION ALL
SELECT 'PENSUM', COUNT(*) FROM PENSUM UNION ALL
SELECT 'ESTUDIANTE', COUNT(*) FROM ESTUDIANTE UNION ALL
SELECT 'ESTUDIANTE_PENSUM', COUNT(*) FROM ESTUDIANTE_PENSUM UNION ALL
SELECT 'CURSO', COUNT(*) FROM CURSO UNION ALL
SELECT 'PENSUM_CURSO', COUNT(*) FROM PENSUM_CURSO UNION ALL
SELECT 'PRERREQUISITO', COUNT(*) FROM PRERREQUISITO UNION ALL
SELECT 'MODULO_TEMATICO', COUNT(*) FROM MODULO_TEMATICO UNION ALL
SELECT 'EQUIVALENCIA', COUNT(*) FROM EQUIVALENCIA UNION ALL
SELECT 'PERIODO_ACADEMICO', COUNT(*) FROM PERIODO_ACADEMICO UNION ALL
SELECT 'DOCENTE', COUNT(*) FROM DOCENTE UNION ALL
SELECT 'AULA', COUNT(*) FROM AULA UNION ALL
SELECT 'SECCION', COUNT(*) FROM SECCION UNION ALL
SELECT 'SECCION_DOCENTE', COUNT(*) FROM SECCION_DOCENTE UNION ALL
SELECT 'HORARIO_SECCION', COUNT(*) FROM HORARIO_SECCION UNION ALL
SELECT 'INTENTO_ASIGNACION', COUNT(*) FROM INTENTO_ASIGNACION UNION ALL
SELECT 'ASIGNACION', COUNT(*) FROM ASIGNACION UNION ALL
SELECT 'ACTIVIDAD_EVALUATIVA', COUNT(*) FROM ACTIVIDAD_EVALUATIVA UNION ALL
SELECT 'NOTA_ACTIVIDAD', COUNT(*) FROM NOTA_ACTIVIDAD UNION ALL
SELECT 'SESION_CLASE', COUNT(*) FROM SESION_CLASE UNION ALL
SELECT 'ASISTENCIA', COUNT(*) FROM ASISTENCIA UNION ALL
SELECT 'CUOTA', COUNT(*) FROM CUOTA UNION ALL
SELECT 'PAGO', COUNT(*) FROM PAGO UNION ALL
SELECT 'CERTIFICACION', COUNT(*) FROM CERTIFICACION UNION ALL
SELECT 'ACTA_SECCION', COUNT(*) FROM ACTA_SECCION UNION ALL
SELECT 'DETALLE_ACTA', COUNT(*) FROM DETALLE_ACTA
ORDER BY tabla;

-- Escenarios de intentos rechazados: deben aparecer los 4 motivos.
SELECT ia.resultado, ia.motivo_rechazo, COUNT(*) cantidad
  FROM INTENTO_ASIGNACION ia
 WHERE ia.resultado='RECHAZADO'
 GROUP BY ia.resultado, ia.motivo_rechazo
 ORDER BY ia.motivo_rechazo;

-- Secciones actuales llenas (>90% por ocupacion derivada del cupo disponible).
SELECT s.codigo,c.nombre,s.cupo_maximo,s.cupo_disponible,
       ROUND((s.cupo_maximo-s.cupo_disponible)*100/s.cupo_maximo,2) pct_ocupacion
  FROM SECCION s
  JOIN CURSO c ON c.id_curso=s.id_curso
  JOIN PERIODO_ACADEMICO p ON p.id_periodo=s.id_periodo
 WHERE p.anio=2026 AND p.ciclo='SEGUNDO'
   AND ((s.cupo_maximo-s.cupo_disponible)*100/s.cupo_maximo) > 90
 ORDER BY s.codigo;

-- Fin del script maestro de INSERTS.
