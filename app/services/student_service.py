import math
from typing import Any
from sqlalchemy import select, func, or_, text
from sqlalchemy.orm import Session, selectinload, joinedload
from app.models.academic import Estudiante, EstudiantePensum, Pensum


def _get_session(db_session: Session | None = None) -> tuple[Session, bool]:
    """
    Retorna la sesión a utilizar y un booleano indicando si debe cerrarse al terminar.
    Si el llamador provee db_session, NO se cierra. Si es None, se abre una sesión de solo
    lectura desde Flask extensions y se marca para cierre seguro.
    """
    if db_session is not None:
        return db_session, False

    from flask import current_app, has_app_context
    if has_app_context() and "db_session_factory" in current_app.extensions:
        factory = current_app.extensions["db_session_factory"]
        return factory(), True

    raise RuntimeError(
        "No se proporcionó 'db_session' y no hay un contexto de aplicación Flask activo "
        "con 'db_session_factory' configurado."
    )


def get_student_by_id(id_estudiante: int, db_session: Session | None = None) -> Estudiante | None:
    """
    Obtiene un estudiante por su ID primario numérico, cargando sus matrículas
    y programas asociados sin generar problemas de instancia desconectada.
    """
    session, should_close = _get_session(db_session)
    try:
        stmt = (
            select(Estudiante)
            .where(Estudiante.id_estudiante == id_estudiante)
            .options(
                selectinload(Estudiante.matriculas).options(
                    joinedload(EstudiantePensum.pensum).joinedload(Pensum.programa),
                    joinedload(EstudiantePensum.estudiante)
                )
            )
        )
        estudiante = session.scalar(stmt)
        if estudiante and should_close:
            session.expunge_all()
        return estudiante
    finally:
        if should_close:
            session.close()


def get_student_by_carne(carne: str, db_session: Session | None = None) -> Estudiante | None:
    """
    Obtiene un estudiante por su carné institucional único (búsqueda exacta).
    """
    session, should_close = _get_session(db_session)
    try:
        stmt = (
            select(Estudiante)
            .where(Estudiante.carne == carne.strip())
            .options(
                selectinload(Estudiante.matriculas).options(
                    joinedload(EstudiantePensum.pensum).joinedload(Pensum.programa),
                    joinedload(EstudiantePensum.estudiante)
                )
            )
        )
        estudiante = session.scalar(stmt)
        if estudiante and should_close:
            session.expunge_all()
        return estudiante
    finally:
        if should_close:
            session.close()


def list_students(
    page: int = 1,
    per_page: int = 10,
    search: str | None = None,
    id_programa: int | None = None,
    estado_matricula: str | None = None,
    db_session: Session | None = None
) -> dict[str, Any]:
    """
    Lista estudiantes con paginación determinista, búsqueda insensible a mayúsculas
    y filtros combinados.

    Regla crítica: Si se especifican conjuntamente id_programa y estado_matricula,
    ambos se evalúan sobre la MISMA matrícula del estudiante para evitar falsos positivos
    y garantizar que no existan registros duplicados en el listado.
    """
    page = max(1, int(page))
    per_page = max(1, min(100, int(per_page)))

    session, should_close = _get_session(db_session)
    try:
        query = select(Estudiante)

        # 1. Filtro textual compatible con Oracle (UPPER + LIKE con escape seguro de comodines)
        if search and search.strip():
            escaped = (
                search.strip()
                .replace("\\", "\\\\")
                .replace("%", "\\%")
                .replace("_", "\\_")
                .upper()
            )
            term = f"%{escaped}%"
            query = query.where(
                or_(
                    func.upper(Estudiante.carne).like(term, escape="\\"),
                    func.upper(Estudiante.nombres).like(term, escape="\\"),
                    func.upper(Estudiante.apellidos).like(term, escape="\\"),
                    func.upper(Estudiante.correo_institucional).like(term, escape="\\")
                )
            )

        # 2. Filtros de carrera y estado evaluados atómicamente sobre la misma matrícula
        if id_programa is not None or (estado_matricula and estado_matricula.strip()):
            subq_matricula = (
                select(1)
                .select_from(EstudiantePensum)
                .join(Pensum, EstudiantePensum.id_pensum == Pensum.id_pensum)
                .where(EstudiantePensum.id_estudiante == Estudiante.id_estudiante)
            )
            if id_programa is not None:
                subq_matricula = subq_matricula.where(Pensum.id_programa == id_programa)
            if estado_matricula and estado_matricula.strip():
                subq_matricula = subq_matricula.where(
                    EstudiantePensum.estado == estado_matricula.strip()
                )

            query = query.where(subq_matricula.exists())

        # 3. Conteo total seguro sin duplicados
        count_stmt = select(func.count()).select_from(query.order_by(None).subquery())
        total = session.scalar(count_stmt) or 0
        total_pages = max(1, math.ceil(total / per_page)) if total > 0 else 1

        # 4. Paginación determinista ordenada por apellidos, nombres y carné
        offset = (page - 1) * per_page
        items_stmt = (
            query.order_by(
                Estudiante.apellidos.asc(),
                Estudiante.nombres.asc(),
                Estudiante.carne.asc()
            )
            .offset(offset)
            .limit(per_page)
            .options(
                selectinload(Estudiante.matriculas).options(
                    joinedload(EstudiantePensum.pensum).joinedload(Pensum.programa),
                    joinedload(EstudiantePensum.estudiante)
                )
            )
        )
        items = list(session.scalars(items_stmt).all())

        if should_close:
            session.expunge_all()

        return {
            "items": items,
            "total": total,
            "page": page,
            "per_page": per_page,
            "total_pages": total_pages
        }
    finally:
        if should_close:
            session.close()


def get_student_enrollments(
    id_estudiante: int,
    db_session: Session | None = None
) -> list[EstudiantePensum]:
    """
    Obtiene el historial cronológico de matrículas de un estudiante, ordenado
    por fecha de ingreso descendente, con sus programas y versiones de pensum cargados.
    """
    session, should_close = _get_session(db_session)
    try:
        stmt = (
            select(EstudiantePensum)
            .where(EstudiantePensum.id_estudiante == id_estudiante)
            .order_by(EstudiantePensum.fecha_ingreso.desc())
            .options(
                joinedload(EstudiantePensum.pensum).joinedload(Pensum.programa),
                joinedload(EstudiantePensum.estudiante)
            )
        )
        matriculas = list(session.scalars(stmt).all())
        if should_close:
            session.expunge_all()
        return matriculas
    finally:
        if should_close:
            session.close()


def get_student_academic_summary(
    id_estudiante: int,
    db_session: Session | None = None
) -> dict[str, Any]:
    """
    Consolida la información base de expediente académico y estado financiero
    en estricto modo de solo lectura, consultando las tablas oficiales de actas cerradas,
    equivalencias y cuotas/pagos.
    """
    session, should_close = _get_session(db_session)
    try:
        # A. Cursos y notas en actas oficialmente CERRADAS
        calificaciones_stmt = text("""
            SELECT
                c.codigo AS codigo_curso,
                c.nombre AS nombre_curso,
                c.creditos,
                p.anio,
                p.ciclo,
                da.nota_final,
                da.estado_resultado
            FROM ASIGNACION a
            JOIN DETALLE_ACTA da ON a.id_asignacion = da.id_asignacion
            JOIN ACTA_SECCION ac ON da.id_acta = ac.id_acta
            JOIN SECCION s ON a.id_seccion = s.id_seccion
            JOIN CURSO c ON s.id_curso = c.id_curso
            JOIN PERIODO_ACADEMICO p ON s.id_periodo = p.id_periodo
            WHERE a.id_estudiante = :id_estudiante
              AND ac.estado = 'CERRADA'
            ORDER BY p.anio ASC, p.ciclo ASC, c.codigo ASC
        """)
        calificaciones_rows = session.execute(
            calificaciones_stmt, {"id_estudiante": id_estudiante}
        ).fetchall()

        cursos_aprobados = []
        cursos_reprobados = []
        suma_ponderada = 0.0
        suma_creditos = 0

        for row in calificaciones_rows:
            item = {
                "codigo": row.codigo_curso,
                "nombre": row.nombre_curso,
                "creditos": int(row.creditos),
                "anio": int(row.anio),
                "ciclo": row.ciclo,
                "nota_final": float(row.nota_final),
                "estado_resultado": row.estado_resultado,
            }
            if row.estado_resultado == "APROBADO":
                cursos_aprobados.append(item)
            else:
                cursos_reprobados.append(item)

            # Promedio acumulado de todas las asignaciones cerradas
            suma_ponderada += float(row.nota_final) * int(row.creditos)
            suma_creditos += int(row.creditos)

        promedio_ponderado = (
            round(suma_ponderada / suma_creditos, 2) if suma_creditos > 0 else None
        )

        # B. Cursos reconocidos por equivalencia (sin inventar columnas no existentes)
        equivalencias_stmt = text("""
            SELECT
                c.codigo AS codigo_curso,
                c.nombre AS nombre_curso,
                c.creditos,
                eq.fecha,
                eq.observacion
            FROM EQUIVALENCIA eq
            JOIN CURSO c ON eq.id_curso_reconocido = c.id_curso
            WHERE eq.id_estudiante = :id_estudiante
            ORDER BY eq.fecha ASC, c.codigo ASC
        """)
        equiv_rows = session.execute(
            equivalencias_stmt, {"id_estudiante": id_estudiante}
        ).fetchall()

        equivalencias = [
            {
                "codigo": r.codigo_curso,
                "nombre": r.nombre_curso,
                "creditos": int(r.creditos),
                "fecha": r.fecha,
                "observacion": r.observacion or "",
            }
            for r in equiv_rows
        ]

        # C. Indicadores básicos de solvencia financiera (cuotas no anuladas)
        solvencia_stmt = text("""
            SELECT
                c.id_cuota,
                c.periodo_cobro,
                c.monto,
                c.fecha_vencimiento,
                COALESCE(p.suma_pagos, 0) AS pagado,
                c.monto - COALESCE(p.suma_pagos, 0) AS saldo,
                CASE
                    WHEN c.fecha_vencimiento < CURRENT_DATE AND (c.monto - COALESCE(p.suma_pagos, 0)) > 0
                    THEN 1 ELSE 0
                END AS es_vencida
            FROM CUOTA c
            LEFT JOIN (
                SELECT id_cuota, SUM(monto) AS suma_pagos
                FROM PAGO
                GROUP BY id_cuota
            ) p ON c.id_cuota = p.id_cuota
            WHERE c.id_estudiante = :id_estudiante
              AND c.estado <> 'ANULADA'
            ORDER BY c.fecha_vencimiento ASC
        """)
        solvencia_rows = session.execute(
            solvencia_stmt, {"id_estudiante": id_estudiante}
        ).fetchall()

        deuda_vencida = 0.0
        saldo_total = 0.0
        cuotas_vencidas_count = 0

        for r in solvencia_rows:
            saldo = float(r.saldo)
            if saldo > 0:
                saldo_total += saldo
                if r.es_vencida == 1:
                    deuda_vencida += saldo
                    cuotas_vencidas_count += 1

        estado_solvencia = "SOLVENTE" if deuda_vencida == 0.0 else "INSOLVENTE"

        # Evitar duplicar créditos si un curso aprobado apareciera repetido
        cursos_aprobados_unicos = {c["codigo"]: c["creditos"] for c in cursos_aprobados}
        creditos_aprobados = sum(cursos_aprobados_unicos.values())
        creditos_equivalencias = sum(eq["creditos"] for eq in equivalencias)

        return {
            "cursos_aprobados": cursos_aprobados,
            "cursos_reprobados": cursos_reprobados,
            "total_aprobados": len(cursos_aprobados),
            "total_reprobados": len(cursos_reprobados),
            "creditos_aprobados": creditos_aprobados,
            "creditos_equivalencias": creditos_equivalencias,
            "total_creditos_acumulados": creditos_aprobados + creditos_equivalencias,
            "promedio_ponderado": promedio_ponderado,
            "equivalencias": equivalencias,
            "estado_solvencia": estado_solvencia,
            "deuda_vencida": round(deuda_vencida, 2),
            "saldo_total_pendiente": round(saldo_total, 2),
            "cuotas_vencidas_count": cuotas_vencidas_count,
        }
    finally:
        if should_close:
            session.close()
