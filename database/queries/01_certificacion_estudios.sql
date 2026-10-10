-- ============================================================================
-- Consulta 1: Certificación de estudios por carné
-- Requisito: Obtener la certificación de estudios de un estudiante a partir 
--            de su carné, mostrando código de asignatura, nombre del curso, 
--            ciclo en que lo cursó, nota final y estado (Aprobado/Reprobado).
-- Parámetros: :p_carne (bind variable Oracle)
-- Estrategia: JOIN desde ESTUDIANTE hasta CURSO y PERIODO_ACADEMICO pasando
--             por ASIGNACION y DETALLE_ACTA. Se filtran actas en estado 
--             CERRADA para garantizar resultados oficiales.
-- ============================================================================
SELECT
    c.codigo AS codigo_asignatura,
    c.nombre AS nombre_curso,
    p.anio,
    p.ciclo,
    da.nota_final,
    da.estado_resultado
FROM ESTUDIANTE e
JOIN ASIGNACION a ON e.id_estudiante = a.id_estudiante
JOIN DETALLE_ACTA da ON a.id_asignacion = da.id_asignacion
JOIN ACTA_SECCION ac ON da.id_acta = ac.id_acta
JOIN SECCION s ON a.id_seccion = s.id_seccion
JOIN CURSO c ON s.id_curso = c.id_curso
JOIN PERIODO_ACADEMICO p ON s.id_periodo = p.id_periodo
WHERE e.carne = :p_carne
  AND ac.estado = 'CERRADA'
ORDER BY p.anio ASC, p.ciclo ASC, c.codigo ASC;
