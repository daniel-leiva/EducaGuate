-- ============================================================================
-- CONSULTA 10: Catedráticos sin notas tras más del 60 % del ciclo
-- ============================================================================
-- Lista los docentes (TITULAR o CATEDRATICO) que no han ingresado ninguna 
-- nota (0 registros en NOTA_ACTIVIDAD) para las actividades configuradas en
-- su sección, a pesar de haber transcurrido > 60% del período activo.
-- ============================================================================

WITH SeccionesElegibles AS (
    SELECT 
        s.id_seccion,
        s.id_curso,
        p.anio,
        p.ciclo,
        p.fecha_inicio,
        p.fecha_fin,
        (SYSDATE - p.fecha_inicio) / NULLIF(p.fecha_fin - p.fecha_inicio, 0) AS porcentaje_transcurrido
    FROM SECCION s
    JOIN PERIODO_ACADEMICO p ON s.id_periodo = p.id_periodo
    WHERE p.estado = 'ACTIVO'
      AND SYSDATE > p.fecha_inicio
      AND p.fecha_fin > p.fecha_inicio
      AND (SYSDATE - p.fecha_inicio) / (p.fecha_fin - p.fecha_inicio) > 0.60
),
EstadisticasSeccion AS (
    SELECT 
        se.id_seccion,
        (SELECT COUNT(*) FROM ASIGNACION a WHERE a.id_seccion = se.id_seccion AND a.estado <> 'ANULADA') AS estudiantes_inscritos,
        (SELECT COUNT(*) FROM ACTIVIDAD_EVALUATIVA ae WHERE ae.id_seccion = se.id_seccion) AS actividades_configuradas,
        (SELECT COUNT(*) 
         FROM NOTA_ACTIVIDAD na 
         JOIN ACTIVIDAD_EVALUATIVA ae ON na.id_actividad = ae.id_actividad 
         WHERE ae.id_seccion = se.id_seccion) AS notas_registradas
    FROM SeccionesElegibles se
)
SELECT 
    d.codigo AS codigo_docente,
    d.nombres || ' ' || d.apellidos AS nombre_docente,
    sd.rol,
    c.codigo AS codigo_curso,
    s.codigo AS codigo_seccion,
    se.anio,
    se.ciclo,
    se.fecha_inicio,
    se.fecha_fin,
    ROUND(se.porcentaje_transcurrido * 100, 2) AS porcentaje_transcurrido,
    es.estudiantes_inscritos,
    es.actividades_configuradas,
    es.notas_registradas
FROM EstadisticasSeccion es
JOIN SeccionesElegibles se ON es.id_seccion = se.id_seccion
JOIN SECCION s ON es.id_seccion = s.id_seccion
JOIN CURSO c ON s.id_curso = c.id_curso
JOIN SECCION_DOCENTE sd ON s.id_seccion = sd.id_seccion
JOIN DOCENTE d ON sd.id_docente = d.id_docente
WHERE sd.rol IN ('TITULAR', 'CATEDRATICO')
  AND es.estudiantes_inscritos > 0
  AND es.actividades_configuradas > 0
  AND es.notas_registradas = 0
ORDER BY 
    se.porcentaje_transcurrido DESC, 
    d.apellidos, 
    c.codigo;
