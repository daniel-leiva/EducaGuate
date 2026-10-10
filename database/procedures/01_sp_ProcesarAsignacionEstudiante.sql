CREATE OR REPLACE PROCEDURE sp_ProcesarAsignacionEstudiante (
    p_carne       IN ESTUDIANTE.carne%TYPE,
    p_seccion     IN SECCION.codigo%TYPE,
    p_anio        IN PERIODO_ACADEMICO.anio%TYPE,
    p_ciclo       IN PERIODO_ACADEMICO.ciclo%TYPE,
    p_resultado   OUT VARCHAR2
) AS
    v_id_estudiante   ESTUDIANTE.id_estudiante%TYPE;
    v_id_periodo      PERIODO_ACADEMICO.id_periodo%TYPE;
    v_estado_periodo  PERIODO_ACADEMICO.estado%TYPE;
    v_id_seccion      SECCION.id_seccion%TYPE;
    v_id_curso        SECCION.id_curso%TYPE;
    v_cupo            SECCION.cupo_disponible%TYPE;
    v_estado_seccion  SECCION.estado%TYPE;
    v_id_pensum       ESTUDIANTE_PENSUM.id_pensum%TYPE;
    v_id_intento      INTENTO_ASIGNACION.id_intento%TYPE;
    v_count           NUMBER;
    v_deuda           NUMBER;
    v_momento_solicitud DATE := SYSDATE;
BEGIN
    SAVEPOINT inicio_asignacion;

    -- 1. Buscar estudiante y bloquear
    BEGIN
        SELECT id_estudiante INTO v_id_estudiante
        FROM ESTUDIANTE
        WHERE carne = p_carne
        FOR UPDATE;
    EXCEPTION
        WHEN NO_DATA_FOUND THEN
            p_resultado := 'ESTUDIANTE_INEXISTENTE';
            RETURN;
    END;

    -- 2. Buscar periodo
    BEGIN
        SELECT id_periodo, estado INTO v_id_periodo, v_estado_periodo
        FROM PERIODO_ACADEMICO
        WHERE anio = p_anio AND ciclo = p_ciclo;
    EXCEPTION
        WHEN NO_DATA_FOUND THEN
            p_resultado := 'PERIODO_INEXISTENTE';
            RETURN;
    END;

    IF v_estado_periodo = 'CERRADO' THEN
        p_resultado := 'PERIODO_NO_ELEGIBLE';
        RETURN;
    END IF;

    -- 3. Buscar seccion y bloquear
    BEGIN
        SELECT id_seccion, id_curso, cupo_disponible, estado 
        INTO v_id_seccion, v_id_curso, v_cupo, v_estado_seccion
        FROM SECCION 
        WHERE codigo = p_seccion AND id_periodo = v_id_periodo
        FOR UPDATE;
    EXCEPTION
        WHEN NO_DATA_FOUND THEN
            p_resultado := 'SECCION_INEXISTENTE';
            RETURN;
    END;

    IF v_estado_seccion IN ('CERRADA', 'CANCELADA') THEN
        p_resultado := 'SECCION_NO_ELEGIBLE';
        RETURN;
    END IF;

    -- 4. Duplicidad
    SELECT COUNT(*) INTO v_count 
    FROM ASIGNACION 
    WHERE id_estudiante = v_id_estudiante AND id_seccion = v_id_seccion;
    
    IF v_count > 0 THEN
        p_resultado := 'DUPLICADO';
        RETURN;
    END IF;

    -- 5. Solvencia
    SELECT NVL(SUM(saldo), 0)
    INTO v_deuda
    FROM (
        SELECT c.monto - COALESCE((SELECT SUM(monto) FROM PAGO p WHERE p.id_cuota = c.id_cuota), 0) AS saldo
        FROM CUOTA c
        WHERE c.id_estudiante = v_id_estudiante 
          AND c.estado <> 'ANULADA' 
          AND c.fecha_vencimiento < v_momento_solicitud
    )
    WHERE saldo > 0;

    IF v_deuda > 0 THEN
        INSERT INTO INTENTO_ASIGNACION(id_estudiante, id_seccion, resultado, motivo_rechazo)
        VALUES (v_id_estudiante, v_id_seccion, 'RECHAZADO', 'INSOLVENTE');
        p_resultado := 'RECHAZADO: INSOLVENTE';
        RETURN;
    END IF;

    -- 6. Prerrequisitos
    BEGIN
        SELECT id_pensum INTO v_id_pensum 
        FROM ESTUDIANTE_PENSUM 
        WHERE id_estudiante = v_id_estudiante AND estado = 'ACTIVO';
    EXCEPTION
        WHEN NO_DATA_FOUND THEN
            p_resultado := 'SIN_PENSUM_ACTIVO';
            RETURN;
        WHEN TOO_MANY_ROWS THEN
            p_resultado := 'PENSUM_AMBIGUO';
            RETURN;
    END;

    SELECT COUNT(*) INTO v_count
    FROM PRERREQUISITO pre
    WHERE pre.id_pensum = v_id_pensum 
      AND pre.id_curso_objetivo = v_id_curso
      AND NOT EXISTS (
          SELECT 1 FROM ASIGNACION a
          JOIN SECCION s_req ON a.id_seccion = s_req.id_seccion
          JOIN ACTA_SECCION ac ON s_req.id_seccion = ac.id_seccion
          JOIN DETALLE_ACTA da ON a.id_asignacion = da.id_asignacion AND ac.id_acta = da.id_acta
          WHERE a.id_estudiante = v_id_estudiante
            AND s_req.id_curso = pre.id_curso_requerido
            AND ac.estado = 'CERRADA'
            AND da.estado_resultado = 'APROBADO'
            AND ac.fecha_cierre <= v_momento_solicitud
      )
      AND NOT EXISTS (
          SELECT 1 FROM EQUIVALENCIA eq
          WHERE eq.id_estudiante = v_id_estudiante
            AND eq.id_curso_reconocido = pre.id_curso_requerido
            AND eq.fecha <= v_momento_solicitud
      );

    IF v_count > 0 THEN
        INSERT INTO INTENTO_ASIGNACION(id_estudiante, id_seccion, resultado, motivo_rechazo)
        VALUES (v_id_estudiante, v_id_seccion, 'RECHAZADO', 'FALTA_PRERREQUISITO');
        p_resultado := 'RECHAZADO: FALTA_PRERREQUISITO';
        RETURN;
    END IF;

    -- 7. Traslapes
    SELECT COUNT(*) INTO v_count
    FROM ASIGNACION a
    JOIN SECCION s_asig ON a.id_seccion = s_asig.id_seccion
    JOIN HORARIO_SECCION h1 ON a.id_seccion = h1.id_seccion
    JOIN HORARIO_SECCION h2 ON h2.id_seccion = v_id_seccion
    WHERE a.id_estudiante = v_id_estudiante
      AND a.estado = 'ACTIVA'
      AND s_asig.id_periodo = v_id_periodo
      AND h1.dia_semana = h2.dia_semana
      AND h1.hora_inicio < h2.hora_fin
      AND h1.hora_fin > h2.hora_inicio
      AND a.id_seccion <> v_id_seccion;

    IF v_count > 0 THEN
        INSERT INTO INTENTO_ASIGNACION(id_estudiante, id_seccion, resultado, motivo_rechazo)
        VALUES (v_id_estudiante, v_id_seccion, 'RECHAZADO', 'TRASLAPE_HORARIO');
        p_resultado := 'RECHAZADO: TRASLAPE_HORARIO';
        RETURN;
    END IF;

    -- 8. Cupo
    IF v_cupo <= 0 THEN
        INSERT INTO INTENTO_ASIGNACION(id_estudiante, id_seccion, resultado, motivo_rechazo)
        VALUES (v_id_estudiante, v_id_seccion, 'RECHAZADO', 'SIN_CUPO');
        p_resultado := 'RECHAZADO: SIN_CUPO';
        RETURN;
    END IF;

    -- 9. ACEPTADO
    UPDATE SECCION SET cupo_disponible = cupo_disponible - 1 WHERE id_seccion = v_id_seccion;

    INSERT INTO INTENTO_ASIGNACION(id_estudiante, id_seccion, resultado)
    VALUES (v_id_estudiante, v_id_seccion, 'ACEPTADO')
    RETURNING id_intento INTO v_id_intento;

    INSERT INTO ASIGNACION(id_estudiante, id_seccion, id_intento, estado)
    VALUES (v_id_estudiante, v_id_seccion, v_id_intento, 'ACTIVA');

    p_resultado := 'EXITO';

EXCEPTION
    WHEN OTHERS THEN
        ROLLBACK TO inicio_asignacion;
        RAISE;
END;
/
