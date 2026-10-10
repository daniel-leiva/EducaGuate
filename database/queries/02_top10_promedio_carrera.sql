-- ============================================================================
-- Consulta 2: Top 10 de promedios ponderados por carrera
-- Requisito: Mostrar el Top 10 de estudiantes con el mejor promedio ponderado 
--            acumulado por carrera.
-- Parámetros: Ninguno
-- Estrategia: 1. Calcular el promedio ponderado agrupado única y exclusivamente 
--                por estudiante (evita multiplicar notas si hay varios pensum).
--             2. Obtener la relación única de carrera activa por estudiante 
--                (DISTINCT id_estudiante, id_programa).
--             3. Unir y calcular el ROW_NUMBER particionado por ID de carrera 
--                (y no por nombre, previendo homónimos) con desempate por carné.
-- ============================================================================
WITH PromedioEstudiante AS (
    SELECT 
        e.id_estudiante,
        e.carne,
        e.nombres,
        e.apellidos,
        SUM(da.nota_final * c.creditos) / NULLIF(SUM(c.creditos), 0) AS promedio_ponderado
    FROM ESTUDIANTE e
    JOIN ASIGNACION a ON e.id_estudiante = a.id_estudiante
    JOIN DETALLE_ACTA da ON a.id_asignacion = da.id_asignacion
    JOIN ACTA_SECCION ac ON da.id_acta = ac.id_acta
    JOIN SECCION s ON a.id_seccion = s.id_seccion
    JOIN CURSO c ON s.id_curso = c.id_curso
    WHERE ac.estado = 'CERRADA'
    GROUP BY e.id_estudiante, e.carne, e.nombres, e.apellidos
),
CarrerasActivas AS (
    SELECT DISTINCT ep.id_estudiante, pen.id_programa
    FROM ESTUDIANTE_PENSUM ep
    JOIN PENSUM pen ON ep.id_pensum = pen.id_pensum
    WHERE ep.estado = 'ACTIVO'
),
Ranking AS (
    SELECT 
        cp.nombre AS carrera,
        pe.carne,
        pe.nombres,
        pe.apellidos,
        ROUND(pe.promedio_ponderado, 2) AS promedio_ponderado,
        ROW_NUMBER() OVER(PARTITION BY cp.id_programa ORDER BY pe.promedio_ponderado DESC, pe.carne ASC) AS posicion
    FROM PromedioEstudiante pe
    JOIN CarrerasActivas ca ON pe.id_estudiante = ca.id_estudiante
    JOIN CARRERA_PROGRAMA cp ON ca.id_programa = cp.id_programa
)
SELECT 
    carrera,
    carne,
    nombres,
    apellidos,
    promedio_ponderado,
    posicion
FROM Ranking
WHERE posicion <= 10
ORDER BY carrera ASC, posicion ASC;
