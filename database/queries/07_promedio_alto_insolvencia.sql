-- ============================================================================
-- CONSULTA 7: Promedio Alto e Insolvencia
-- ============================================================================
-- Calcula el promedio ponderado histórico de estudiantes y verifica de forma
-- separada e independiente si tienen cuotas vencidas, evitando cartesiones.
-- Muestra únicamente aquellos con un promedio mayor a 85 que estén insolventes.
-- ============================================================================

WITH Solvencia AS (
    SELECT 
        c.id_estudiante,
        SUM(c.monto - COALESCE(p.suma_pagos, 0)) AS monto_adeudado
    FROM CUOTA c
    LEFT JOIN (
        SELECT id_cuota, SUM(monto) AS suma_pagos 
        FROM PAGO 
        GROUP BY id_cuota
    ) p ON c.id_cuota = p.id_cuota
    WHERE c.estado <> 'ANULADA' 
      AND c.fecha_vencimiento < SYSDATE
      AND (c.monto - COALESCE(p.suma_pagos, 0)) > 0
    GROUP BY c.id_estudiante
),
PromedioEstudiante AS (
    SELECT 
        a.id_estudiante,
        SUM(da.nota_final * c.creditos) / NULLIF(SUM(c.creditos), 0) AS promedio_ponderado
    FROM ASIGNACION a
    JOIN DETALLE_ACTA da ON a.id_asignacion = da.id_asignacion
    JOIN ACTA_SECCION ac ON da.id_acta = ac.id_acta
    JOIN SECCION s ON a.id_seccion = s.id_seccion
    JOIN CURSO c ON s.id_curso = c.id_curso
    WHERE ac.estado = 'CERRADA'
    GROUP BY a.id_estudiante
)
SELECT 
    e.carne,
    e.nombres || ' ' || e.apellidos AS nombre_estudiante,
    ROUND(pe.promedio_ponderado, 2) AS promedio,
    s.monto_adeudado AS deuda_vencida
FROM ESTUDIANTE e
JOIN PromedioEstudiante pe ON e.id_estudiante = pe.id_estudiante
JOIN Solvencia s ON e.id_estudiante = s.id_estudiante
WHERE pe.promedio_ponderado > 85
ORDER BY pe.promedio_ponderado DESC;
