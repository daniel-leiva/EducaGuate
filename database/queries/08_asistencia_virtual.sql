-- ============================================================================
-- CONSULTA 8: Porcentaje promedio de asistencia en cursos virtuales
-- ============================================================================
-- Calcula el porcentaje de asistencia promedio para los alumnos inscritos 
-- en cursos con modalidad 100 % virtual, basándose en registros explícitos.
-- La ausencia de un registro de asistencia para una sesión existente se 
-- considera 'no favorable' (0 asistencias).
-- Tratamiento de estudiantes desertores: Se excluyen las asignaciones ANULADAS,
-- pero las asignaciones DESERTADAS sí se mantienen en el cálculo, castigando
-- su promedio con 0% en las sesiones a las que falten tras su deserción.
-- ============================================================================

WITH SesionesElegibles AS (
    SELECT 
        id_seccion,
        COUNT(id_sesion) AS total_sesiones
    FROM SESION_CLASE
    -- Solo contamos sesiones exigibles (hasta hoy)
    WHERE fecha <= SYSDATE
    GROUP BY id_seccion
),
AsistenciaFavorables AS (
    SELECT 
        asi.id_asignacion,
        COUNT(asi.id_sesion) AS favorables
    FROM ASISTENCIA asi
    JOIN SESION_CLASE sc ON asi.id_sesion = sc.id_sesion
    WHERE asi.estado IN ('PRESENTE', 'TARDE', 'JUSTIFICADA')
      AND sc.fecha <= SYSDATE
    GROUP BY asi.id_asignacion
),
EstadisticaEstudiante AS (
    SELECT 
        a.id_seccion,
        a.id_asignacion,
        se.total_sesiones,
        -- Un estudiante con 0 registros explícitos favorables obtiene 0%
        (COALESCE(af.favorables, 0) * 100.0) / NULLIF(se.total_sesiones, 0) AS porcentaje_individual
    FROM ASIGNACION a
    JOIN SesionesElegibles se ON a.id_seccion = se.id_seccion
    LEFT JOIN AsistenciaFavorables af ON a.id_asignacion = af.id_asignacion
    JOIN SECCION s ON a.id_seccion = s.id_seccion
    WHERE s.modalidad = 'VIRTUAL' 
      AND a.estado <> 'ANULADA'
)
SELECT 
    c.codigo AS codigo_curso,
    c.nombre AS nombre_curso,
    s.codigo AS codigo_seccion,
    s.modalidad,
    COUNT(ee.id_asignacion) AS total_estudiantes,
    MAX(ee.total_sesiones) AS total_sesiones_elegibles,
    ROUND(AVG(ee.porcentaje_individual), 2) AS porcentaje_promedio_asistencia
FROM SECCION s
JOIN CURSO c ON s.id_curso = c.id_curso
JOIN EstadisticaEstudiante ee ON s.id_seccion = ee.id_seccion
WHERE s.modalidad = 'VIRTUAL'
GROUP BY 
    c.codigo,
    c.nombre,
    s.codigo,
    s.modalidad
ORDER BY 
    c.nombre, 
    s.codigo;
