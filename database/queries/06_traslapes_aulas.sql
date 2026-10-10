-- ============================================================================
-- CONSULTA 6: Traslapes de horarios en aulas físicas
-- ============================================================================
-- Detecta colisiones de horario en la misma aula física y el mismo día de 
-- la semana, asegurando también que los períodos académicos de ambas secciones 
-- se intersecten (convivencia cronológica).
-- Se usa un self-join riguroso y `s1.id_seccion < s2.id_seccion` para evitar 
-- duplicados espejados.
-- ============================================================================

SELECT
    au.codigo AS codigo_aula,
    au.nombre AS nombre_aula,
    p1.anio || '-' || p1.ciclo AS periodo_1,
    s1.codigo AS seccion_1,
    c1.nombre AS curso_1,
    p2.anio || '-' || p2.ciclo AS periodo_2,
    s2.codigo AS seccion_2,
    c2.nombre AS curso_2,
    h1.dia_semana,
    h1.hora_inicio AS inicio_1,
    h1.hora_fin AS fin_1,
    h2.hora_inicio AS inicio_2,
    h2.hora_fin AS fin_2
FROM HORARIO_SECCION h1
JOIN HORARIO_SECCION h2 
    ON h1.id_aula = h2.id_aula 
   AND h1.dia_semana = h2.dia_semana
JOIN AULA au ON h1.id_aula = au.id_aula
JOIN SECCION s1 ON h1.id_seccion = s1.id_seccion
JOIN CURSO c1 ON s1.id_curso = c1.id_curso
JOIN PERIODO_ACADEMICO p1 ON s1.id_periodo = p1.id_periodo
JOIN SECCION s2 ON h2.id_seccion = s2.id_seccion
JOIN CURSO c2 ON s2.id_curso = c2.id_curso
JOIN PERIODO_ACADEMICO p2 ON s2.id_periodo = p2.id_periodo
WHERE s1.id_seccion < s2.id_seccion
  AND h1.hora_inicio < h2.hora_fin 
  AND h1.hora_fin > h2.hora_inicio
  AND p1.fecha_inicio <= p2.fecha_fin 
  AND p1.fecha_fin >= p2.fecha_inicio
ORDER BY 
    au.codigo, 
    h1.dia_semana, 
    h1.hora_inicio;
