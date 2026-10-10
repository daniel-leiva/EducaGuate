-- ============================================================================
-- CONSULTA 9: Cinco asignaturas históricamente más reprobadas
-- ============================================================================
-- Obtiene el ranking de las cinco asignaturas más reprobadas de manera 
-- histórica, considerando actas cerradas. Se cuentan todos los resultados 
-- reprobados sin importar si el mismo estudiante reprobó múltiples veces.
-- ============================================================================

SELECT 
    ROW_NUMBER() OVER (ORDER BY COUNT(da.id_asignacion) DESC, c.codigo ASC) AS posicion,
    c.codigo AS codigo_curso,
    c.nombre AS nombre_curso,
    COUNT(da.id_asignacion) AS total_reprobaciones
FROM DETALLE_ACTA da
JOIN ACTA_SECCION ac ON da.id_acta = ac.id_acta
JOIN SECCION s ON ac.id_seccion = s.id_seccion
JOIN CURSO c ON s.id_curso = c.id_curso
WHERE ac.estado = 'CERRADA'
  AND da.estado_resultado = 'REPROBADO'
GROUP BY 
    c.id_curso,
    c.codigo,
    c.nombre
ORDER BY 
    total_reprobaciones DESC,
    c.codigo ASC
FETCH FIRST 5 ROWS ONLY;
