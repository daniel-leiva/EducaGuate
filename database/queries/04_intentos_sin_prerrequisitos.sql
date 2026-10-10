-- ============================================================================
-- CONSULTA 4: Intentos sin todos los prerrequisitos (Reconstrucción)
-- ============================================================================
-- Busca intentos de asignación rechazados por 'FALTA_PRERREQUISITO' y reconstruye
-- cuál era el prerrequisito faltante (según el pensum activo del estudiante)
-- validando que en ese momento (fecha_hora del intento) no existía un acta
-- cerrada y aprobada, ni una equivalencia.
-- Modificado para incluir TODOS los intentos con dicho motivo, 
-- calculando el prerrequisito faltante como información adicional.
-- ============================================================================

SELECT 
    ia.id_intento,
    e.carne,
    e.nombres || ' ' || e.apellidos AS nombre_estudiante,
    c_obj.codigo AS curso_intentado,
    ia.fecha_hora AS fecha_intento,
    ia.motivo_rechazo,
    LISTAGG(c_req.codigo, ', ') WITHIN GROUP (ORDER BY c_req.codigo) AS prerrequisitos_faltantes_calculados
FROM INTENTO_ASIGNACION ia
JOIN ESTUDIANTE e ON ia.id_estudiante = e.id_estudiante
JOIN SECCION s ON ia.id_seccion = s.id_seccion
JOIN CURSO c_obj ON s.id_curso = c_obj.id_curso
LEFT JOIN ESTUDIANTE_PENSUM ep ON e.id_estudiante = ep.id_estudiante AND ep.estado = 'ACTIVO'
LEFT JOIN PRERREQUISITO pre ON pre.id_pensum = ep.id_pensum AND pre.id_curso_objetivo = s.id_curso
LEFT JOIN PENSUM_CURSO pc_req ON pc_req.id_pensum = pre.id_pensum AND pc_req.id_curso = pre.id_curso_requerido
LEFT JOIN CURSO c_req ON pc_req.id_curso = c_req.id_curso
    AND NOT EXISTS (
        SELECT 1
        FROM ASIGNACION a
        JOIN SECCION s_req ON a.id_seccion = s_req.id_seccion
        JOIN ACTA_SECCION ac ON s_req.id_seccion = ac.id_seccion
        JOIN DETALLE_ACTA da ON a.id_asignacion = da.id_asignacion AND ac.id_acta = da.id_acta
        WHERE a.id_estudiante = ia.id_estudiante
          AND s_req.id_curso = pre.id_curso_requerido
          AND ac.estado = 'CERRADA'
          AND da.estado_resultado = 'APROBADO'
          AND ac.fecha_cierre <= ia.fecha_hora
    )
    AND NOT EXISTS (
        SELECT 1
        FROM EQUIVALENCIA eq
        WHERE eq.id_estudiante = ia.id_estudiante
          AND eq.id_curso_reconocido = pre.id_curso_requerido
          AND eq.fecha <= ia.fecha_hora
    )
WHERE ia.motivo_rechazo = 'FALTA_PRERREQUISITO'
GROUP BY 
    ia.id_intento,
    e.carne,
    e.nombres,
    e.apellidos,
    c_obj.codigo,
    ia.fecha_hora,
    ia.motivo_rechazo
ORDER BY ia.fecha_hora DESC;
