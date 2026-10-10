-- ============================================================================
-- CONSULTA 5: Tasa de Deserción/Reprobación por Curso y Docente
-- ============================================================================
-- Calcula el porcentaje de desertores y reprobados sobre el total de inscritos
-- para secciones finalizadas en los últimos 12 meses.
-- Modificado para incluir INSTRUCTOR, agrupar por rol, y calcular la tasa 
-- combinada (deserción o reprobación) previniendo duplicidad de estado.
-- ============================================================================

SELECT
    d.codigo AS codigo_docente,
    d.nombres || ' ' || d.apellidos AS nombre_docente,
    sd.rol AS rol_docente,
    c.codigo AS codigo_curso,
    c.nombre AS nombre_curso,
    COUNT(DISTINCT a.id_asignacion) AS total_asignados,
    COUNT(DISTINCT CASE WHEN a.estado = 'DESERTADA' THEN a.id_asignacion END) AS total_desertores,
    COUNT(DISTINCT CASE WHEN da.estado_resultado = 'REPROBADO' THEN a.id_asignacion END) AS total_reprobados,
    COUNT(DISTINCT CASE WHEN a.estado = 'DESERTADA' OR da.estado_resultado = 'REPROBADO' THEN a.id_asignacion END) AS total_combinado,
    ROUND(COUNT(DISTINCT CASE WHEN a.estado = 'DESERTADA' THEN a.id_asignacion END) * 100.0 / NULLIF(COUNT(DISTINCT a.id_asignacion), 0), 2) AS tasa_desercion_pct,
    ROUND(COUNT(DISTINCT CASE WHEN da.estado_resultado = 'REPROBADO' THEN a.id_asignacion END) * 100.0 / NULLIF(COUNT(DISTINCT a.id_asignacion), 0), 2) AS tasa_reprobacion_pct,
    ROUND(COUNT(DISTINCT CASE WHEN a.estado = 'DESERTADA' OR da.estado_resultado = 'REPROBADO' THEN a.id_asignacion END) * 100.0 / NULLIF(COUNT(DISTINCT a.id_asignacion), 0), 2) AS tasa_combinada_pct
FROM SECCION s
JOIN PERIODO_ACADEMICO p ON s.id_periodo = p.id_periodo
JOIN CURSO c ON s.id_curso = c.id_curso
JOIN SECCION_DOCENTE sd ON s.id_seccion = sd.id_seccion
JOIN DOCENTE d ON sd.id_docente = d.id_docente
LEFT JOIN ASIGNACION a ON s.id_seccion = a.id_seccion
LEFT JOIN ACTA_SECCION ac ON s.id_seccion = ac.id_seccion
LEFT JOIN DETALLE_ACTA da ON a.id_asignacion = da.id_asignacion AND ac.id_acta = da.id_acta
WHERE p.fecha_fin BETWEEN ADD_MONTHS(SYSDATE, -12) AND SYSDATE
  AND sd.rol IN ('TITULAR', 'CATEDRATICO', 'INSTRUCTOR')
GROUP BY 
    d.codigo, 
    d.nombres, 
    d.apellidos, 
    sd.rol,
    c.codigo, 
    c.nombre
ORDER BY 
    d.apellidos, 
    d.nombres, 
    c.nombre,
    sd.rol;
