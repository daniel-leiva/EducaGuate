-- ============================================================================
-- Consulta 3: Secciones con ocupación superior al 90 %
-- Requisito: Listar las secciones ofertadas en el ciclo actual que tengan 
--            ocupado más del 90 % de su cupo máximo de alumnos.
-- Parámetros: Ninguno
-- Estrategia: Consultar SECCION filtrando por PERIODO_ACADEMICO en estado 'ACTIVO'.
--             Se aplica la fórmula de ocupación estrictamente mayor a 0.90
--             evitando divisiones por cero.
-- ============================================================================
SELECT 
    p.anio || '/' || p.ciclo AS periodo,
    s.codigo AS codigo_seccion,
    c.nombre AS curso,
    s.cupo_maximo,
    s.cupo_disponible,
    (s.cupo_maximo - s.cupo_disponible) AS cupos_ocupados,
    ROUND(((s.cupo_maximo - s.cupo_disponible) / NULLIF(s.cupo_maximo, 0)) * 100, 2) AS porcentaje_ocupacion
FROM SECCION s
JOIN PERIODO_ACADEMICO p ON s.id_periodo = p.id_periodo
JOIN CURSO c ON s.id_curso = c.id_curso
WHERE p.estado = 'ACTIVO'
  AND ((s.cupo_maximo - s.cupo_disponible) / NULLIF(s.cupo_maximo, 0)) > 0.90
ORDER BY porcentaje_ocupacion DESC, s.codigo ASC;
