import math
import re
from typing import Any
from sqlalchemy import select, func, or_, text
from sqlalchemy.orm import Session, selectinload, joinedload
from app.database import get_db_session
from app.models.academic import Estudiante, EstudiantePensum, Pensum, CarreraPrograma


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
            .where(Estudiante.carne == carne.strip().upper())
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


def is_carne_available(
    carne: str,
    exclude_id: int | None = None,
    db_session: Session | None = None
) -> bool:
    """
    Verifica si un número de carné está disponible en el catálogo de estudiantes.
    Permite excluir un id_estudiante para operaciones de rectificación/edición.
    """
    session, should_close = _get_session(db_session)
    try:
        stmt = select(Estudiante.id_estudiante).where(
            func.upper(Estudiante.carne) == carne.strip().upper()
        )
        if exclude_id is not None:
            stmt = stmt.where(Estudiante.id_estudiante != exclude_id)
        return session.scalar(stmt) is None
    finally:
        if should_close:
            session.close()


def is_dpi_available(
    dpi: str,
    exclude_id: int | None = None,
    db_session: Session | None = None
) -> bool:
    """
    Verifica si un DPI está disponible en el catálogo de estudiantes.
    """
    session, should_close = _get_session(db_session)
    try:
        stmt = select(Estudiante.id_estudiante).where(
            Estudiante.dpi == dpi.strip()
        )
        if exclude_id is not None:
            stmt = stmt.where(Estudiante.id_estudiante != exclude_id)
        return session.scalar(stmt) is None
    finally:
        if should_close:
            session.close()


def is_email_available(
    correo: str,
    exclude_id: int | None = None,
    db_session: Session | None = None
) -> bool:
    """
    Verifica si un correo institucional está disponible en el catálogo de estudiantes.
    """
    session, should_close = _get_session(db_session)
    try:
        stmt = select(Estudiante.id_estudiante).where(
            func.lower(Estudiante.correo_institucional) == correo.strip().lower()
        )
        if exclude_id is not None:
            stmt = stmt.where(Estudiante.id_estudiante != exclude_id)
        return session.scalar(stmt) is None
    finally:
        if should_close:
            session.close()


def validate_career_and_pensum(
    id_programa: int,
    id_pensum: int,
    db_session: Session | None = None
) -> tuple[bool, str | None]:
    """
    Valida en base de datos que la carrera exista y esté ACTIVA, y que el pensum exista,
    esté VIGENTE y pertenezca efectivamente a la carrera indicada.
    Retorna (True, None) si es válido, o (False, mensaje_error) si es inválido.
    """
    session, should_close = _get_session(db_session)
    try:
        carrera = session.get(CarreraPrograma, id_programa)
        if carrera is None:
            return False, f"La carrera con ID {id_programa} no existe."
        if carrera.estado != "ACTIVO":
            return False, f"La carrera '{carrera.nombre}' se encuentra inactiva para nuevas admisiones."

        pensum = session.get(Pensum, id_pensum)
        if pensum is None:
            return False, f"El pensum con ID {id_pensum} no existe."
        if pensum.estado != "VIGENTE":
            return False, f"El pensum versión '{pensum.version}' no se encuentra vigente."
        if pensum.id_programa != id_programa:
            return False, (
                f"El pensum versión '{pensum.version}' no pertenece a la carrera "
                f"'{carrera.nombre}'."
            )

        return True, None
    finally:
        if should_close:
            session.close()


def create_student(
    data: dict[str, Any],
    db_session: Session | None = None
) -> int:
    """
    Crea un nuevo estudiante y su matrícula inicial (ESTUDIANTE_PENSUM) con estado 'ACTIVO'
    de forma estrictamente atómica mediante una única transacción.

    1. Valida datos y restricciones DDL (longitudes, regex de DPI).
    2. Valida carrera 'ACTIVO' y pensum 'VIGENTE' asociado.
    3. Valida unicidad de carné, DPI y correo.
    4. Inserta ESTUDIANTE y obtiene id_estudiante mediante session.flush() sin commit.
    5. Inserta ESTUDIANTE_PENSUM con id_estudiante e id_pensum.
    6. Confirma ambas operaciones en el mismo commit único.

    Retorna el ID confirmado (id_estudiante).
    Si db_session es provista por el llamador, delega el commit a este.
    Si no, administra la transacción completa con get_db_session().
    """
    carne = data.get("carne", "").strip().upper()
    dpi = data.get("dpi", "").strip()
    nombres = data.get("nombres", "").strip()
    apellidos = data.get("apellidos", "").strip()
    correo = data.get("correo_institucional", "").strip()
    telefono = (data.get("telefono") or "").strip() or None
    direccion = (data.get("direccion") or "").strip() or None

    try:
        id_programa = int(data.get("id_programa"))
        id_pensum = int(data.get("id_pensum"))
    except (ValueError, TypeError):
        raise ValueError("Los identificadores de carrera y pensum deben ser numéricos.")

    # Validaciones obligatorias de datos según DDL
    if not carne or len(carne) > 20:
        raise ValueError("El número de carné es obligatorio y no puede exceder 20 caracteres.")
    if not dpi or not re.match(r"^[0-9]{13}$", dpi):
        raise ValueError("El DPI debe contener exactamente 13 dígitos numéricos.")
    if not nombres or len(nombres) > 100:
        raise ValueError("Los nombres son obligatorios y no pueden exceder 100 caracteres.")
    if not apellidos or len(apellidos) > 100:
        raise ValueError("Los apellidos son obligatorios y no pueden exceder 100 caracteres.")
    if not correo or len(correo) > 150:
        raise ValueError("El correo institucional es obligatorio y no puede exceder 150 caracteres.")
    if telefono and len(telefono) > 25:
        raise ValueError("El teléfono no puede exceder 25 caracteres.")
    if direccion and len(direccion) > 250:
        raise ValueError("La dirección no puede exceder 250 caracteres.")

    def _execute(session: Session) -> int:
        # Validación de unicidad previa
        if not is_carne_available(carne, db_session=session):
            raise ValueError(f"El número de carné '{carne}' ya se encuentra asignado a otro estudiante.")
        if not is_dpi_available(dpi, db_session=session):
            raise ValueError(f"El DPI '{dpi}' ya se encuentra registrado en el sistema.")
        if not is_email_available(correo, db_session=session):
            raise ValueError(f"El correo institucional '{correo}' ya pertenece a otro estudiante.")

        # Validación estricta de carrera y pensum en servidor
        es_valido, motivo = validate_career_and_pensum(id_programa, id_pensum, db_session=session)
        if not es_valido:
            raise ValueError(motivo)

        # 1. Crear ESTUDIANTE
        estudiante = Estudiante(
            carne=carne,
            dpi=dpi,
            nombres=nombres,
            apellidos=apellidos,
            correo_institucional=correo,
            telefono=telefono,
            direccion=direccion
        )
        session.add(estudiante)

        # 2. flush() para obtener id_estudiante generado por Oracle IDENTITY sin commit
        session.flush()

        # 3. Crear ESTUDIANTE_PENSUM (matrícula inicial)
        matricula = EstudiantePensum(
            id_estudiante=estudiante.id_estudiante,
            id_pensum=id_pensum,
            estado="ACTIVO",
            fecha_ingreso=func.current_date()
        )
        session.add(matricula)
        session.flush()

        return estudiante.id_estudiante

    if db_session is not None:
        return _execute(db_session)
    else:
        with get_db_session() as session:
            return _execute(session)


def update_student(
    id_estudiante: int,
    data: dict[str, Any],
    allow_rectification: bool = False,
    db_session: Session | None = None
) -> int:
    """
    Actualiza datos de un estudiante existente.
    Permite edición ordinaria de nombres, apellidos, correo, teléfono y dirección.
    Permite rectificación administrativa de Carné y DPI únicamente si allow_rectification es True.
    Retorna el id_estudiante confirmado.
    Si db_session es provista por el llamador, delega el commit a este.
    Si no, administra la transacción completa con get_db_session().
    """
    nombres = data.get("nombres", "").strip()
    apellidos = data.get("apellidos", "").strip()
    correo = data.get("correo_institucional", "").strip()
    telefono = (data.get("telefono") or "").strip() or None
    direccion = (data.get("direccion") or "").strip() or None
    carne_nuevo = data.get("carne", "").strip().upper()
    dpi_nuevo = data.get("dpi", "").strip()

    if not nombres or len(nombres) > 100:
        raise ValueError("Los nombres son obligatorios y no pueden exceder 100 caracteres.")
    if not apellidos or len(apellidos) > 100:
        raise ValueError("Los apellidos son obligatorios y no pueden exceder 100 caracteres.")
    if not correo or len(correo) > 150:
        raise ValueError("El correo institucional es obligatorio y no puede exceder 150 caracteres.")
    if telefono and len(telefono) > 25:
        raise ValueError("El teléfono no puede exceder 25 caracteres.")
    if direccion and len(direccion) > 250:
        raise ValueError("La dirección no puede exceder 250 caracteres.")

    def _execute(session: Session) -> int:
        estudiante = session.get(Estudiante, id_estudiante)
        if estudiante is None:
            raise ValueError(f"El estudiante con ID {id_estudiante} no existe en el sistema.")

        # Evaluar rectificación de Carné y DPI
        carne_cambio = (carne_nuevo != estudiante.carne)
        dpi_cambio = (dpi_nuevo != estudiante.dpi)

        if carne_cambio or dpi_cambio:
            if not allow_rectification:
                raise ValueError(
                    "La modificación de Carné o DPI requiere confirmación administrativa "
                    "explícita en servidor."
                )

            if carne_cambio:
                if not carne_nuevo or len(carne_nuevo) > 20:
                    raise ValueError("El número de carné rectificado no puede superar 20 caracteres.")
                if not is_carne_available(carne_nuevo, exclude_id=id_estudiante, db_session=session):
                    raise ValueError(f"El número de carné '{carne_nuevo}' ya pertenece a otro estudiante.")
                estudiante.carne = carne_nuevo

            if dpi_cambio:
                if not re.match(r"^[0-9]{13}$", dpi_nuevo):
                    raise ValueError("El DPI rectificado debe contener exactamente 13 dígitos numéricos.")
                if not is_dpi_available(dpi_nuevo, exclude_id=id_estudiante, db_session=session):
                    raise ValueError(f"El DPI '{dpi_nuevo}' ya pertenece a otro estudiante.")
                estudiante.dpi = dpi_nuevo

        # Actualizar campos ordinarios
        if not is_email_available(correo, exclude_id=id_estudiante, db_session=session):
            raise ValueError(f"El correo institucional '{correo}' ya pertenece a otro estudiante.")

        estudiante.nombres = nombres
        estudiante.apellidos = apellidos
        estudiante.correo_institucional = correo
        estudiante.telefono = telefono
        estudiante.direccion = direccion

        session.flush()
        return estudiante.id_estudiante

    if db_session is not None:
        return _execute(db_session)
    else:
        with get_db_session() as session:
            return _execute(session)


def withdraw_student_enrollment(
    id_estudiante: int,
    id_pensum: int,
    db_session: Session | None = None
) -> None:
    """
    Retira formalmente una matrícula específica de un estudiante (estado 'ACTIVO' -> 'RETIRADO').
    Preserva intacto el historial previo (fecha_ingreso, pensum, notas, asignaciones, cuotas).
    Rechaza transiciones fuera de alcance (matrículas ya retiradas, finalizadas o cambiadas).
    """
    def _execute(session: Session) -> None:
        stmt = (
            select(EstudiantePensum)
            .where(
                EstudiantePensum.id_estudiante == id_estudiante,
                EstudiantePensum.id_pensum == id_pensum,
            )
            .with_for_update()
        )
        matricula = session.scalar(stmt)
        if matricula is None:
            raise ValueError(
                f"No existe matrícula registrada para el estudiante ID {id_estudiante} "
                f"en el pensum ID {id_pensum}."
            )

        if matricula.estado == "RETIRADO":
            raise ValueError("La matrícula ya se encuentra en estado RETIRADO.")

        if matricula.estado != "ACTIVO":
            raise ValueError(
                f"No se puede retirar una matrícula con estado '{matricula.estado}'. "
                "Únicamente las matrículas en estado ACTIVO pueden ser retiradas."
            )

        matricula.estado = "RETIRADO"
        session.flush()

    if db_session is not None:
        _execute(db_session)
    else:
        with get_db_session() as session:
            _execute(session)


def check_student_deletability(
    id_estudiante: int,
    db_session: Session | None = None
) -> tuple[bool, list[str]]:
    """
    Evalúa de forma exhaustiva si un estudiante es elegible para eliminación física excepcional.
    Criterio conservador:
    - Registro creado por error sin actividad histórica.
    - Máximo una matrícula inicial vacía en estado 'ACTIVO' (o cero matrículas).
    - Cero equivalencias, intentos de asignación, asignaciones, cuotas o certificaciones.
    Retorna (can_delete: bool, reasons: list[str]).
    """
    session, should_close = _get_session(db_session)
    try:
        estudiante = session.get(Estudiante, id_estudiante)
        if estudiante is None:
            raise ValueError(f"El estudiante con ID {id_estudiante} no existe en el sistema.")

        reasons = []

        # 1. Comprobar matrículas (ESTUDIANTE_PENSUM)
        matriculas = list(
            session.scalars(
                select(EstudiantePensum).where(EstudiantePensum.id_estudiante == id_estudiante)
            ).all()
        )
        if len(matriculas) > 1:
            reasons.append(
                f"Posee {len(matriculas)} matrículas curriculares registradas "
                "(solo se permite máximo una matrícula inicial para eliminación excepcional)."
            )
        elif len(matriculas) == 1:
            if matriculas[0].estado != "ACTIVO":
                reasons.append(
                    f"La matrícula se encuentra en estado '{matriculas[0].estado}' "
                    "(solo se permite matrícula en estado inicial ACTIVO sin historial)."
                )

        # 2. Comprobar antecedentes académicos externos (EQUIVALENCIA)
        count_equiv = session.scalar(
            text("SELECT COUNT(*) FROM EQUIVALENCIA WHERE id_estudiante = :id"),
            {"id": id_estudiante},
        ) or 0
        if count_equiv > 0:
            reasons.append(f"Posee {count_equiv} registro(s) de cursos reconocidos por equivalencia.")

        # 3. Comprobar intentos de asignación (INTENTO_ASIGNACION)
        count_intento = session.scalar(
            text("SELECT COUNT(*) FROM INTENTO_ASIGNACION WHERE id_estudiante = :id"),
            {"id": id_estudiante},
        ) or 0
        if count_intento > 0:
            reasons.append(f"Posee {count_intento} intento(s) de asignación de cursos.")

        # 4. Comprobar asignaciones a cursos (ASIGNACION)
        count_asig = session.scalar(
            text("SELECT COUNT(*) FROM ASIGNACION WHERE id_estudiante = :id"),
            {"id": id_estudiante},
        ) or 0
        if count_asig > 0:
            reasons.append(f"Posee {count_asig} asignación(es) académica(s) a cursos.")

        # 5. Comprobar movimientos financieros (CUOTA)
        count_cuota = session.scalar(
            text("SELECT COUNT(*) FROM CUOTA WHERE id_estudiante = :id"),
            {"id": id_estudiante},
        ) or 0
        if count_cuota > 0:
            reasons.append(f"Posee {count_cuota} cuota(s) o movimientos financieros registrados.")

        # 6. Comprobar certificaciones emitidas (CERTIFICACION)
        count_cert = session.scalar(
            text("SELECT COUNT(*) FROM CERTIFICACION WHERE id_estudiante = :id"),
            {"id": id_estudiante},
        ) or 0
        if count_cert > 0:
            reasons.append(f"Posee {count_cert} certificación(es) oficial(es) emitida(s).")

        return (len(reasons) == 0, reasons)
    finally:
        if should_close:
            session.close()


def delete_student_exceptional(
    id_estudiante: int,
    db_session: Session | None = None
) -> None:
    """
    Ejecuta la eliminación física excepcional de un estudiante creado por error.
    Revalida exhaustivamente la elegibilidad bajo bloqueo pesimista dentro de la transacción.
    Elimina atómicamente la matrícula inicial vacía (si existe) y el registro de estudiante.
    Garantiza rollback total ante cualquier falla de integridad referencial.
    """
    def _execute(session: Session) -> None:
        stmt = (
            select(Estudiante)
            .where(Estudiante.id_estudiante == id_estudiante)
            .with_for_update()
        )
        estudiante = session.scalar(stmt)
        if estudiante is None:
            raise ValueError(f"El estudiante con ID {id_estudiante} no existe en el sistema.")

        can_delete, reasons = check_student_deletability(id_estudiante, db_session=session)
        if not can_delete:
            motivos_str = "; ".join(reasons)
            raise ValueError(
                f"No es posible eliminar al estudiante '{estudiante.carne}': {motivos_str}. "
                "Para dar de baja a un estudiante con historial o actividad, debe gestionar "
                "el cambio de estado de su matrícula a RETIRADO."
            )

        # 1. Eliminar la matrícula inicial vacía en ESTUDIANTE_PENSUM (si existe)
        session.execute(
            text("DELETE FROM ESTUDIANTE_PENSUM WHERE id_estudiante = :id"),
            {"id": id_estudiante},
        )

        # 2. Eliminar el registro del estudiante
        session.delete(estudiante)
        session.flush()

    if db_session is not None:
        _execute(db_session)
    else:
        with get_db_session() as session:
            _execute(session)


def get_student_study_certification(
    carne: str,
    db_session: Session | None = None
) -> dict[str, Any]:
    """
    Ejecuta la Consulta SQL 1 oficial (database/queries/01_certificacion_estudios.sql)
    para generar la certificación de estudios de un estudiante a partir de su carné.

    Requisito oficial:
    'Obtener la certificación de estudios de un estudiante a partir de su carné,
    mostrando código de asignatura, nombre del curso, ciclo en que lo cursó,
    nota final y estado (Aprobado/Reprobado).'

    Estrategia y Arquitectura:
    - Normaliza el carné con strip().upper().
    - Valida existencia del estudiante en ESTUDIANTE.
    - Ejecuta de forma parametrizada la consulta oficial SQL 1 (JOINs estrictos con FKs).
    - Filtra actas en estado 'CERRADA' para certificar exclusivamente notas oficiales definitivas.
    - Trata correctamente nota_final igual a 0 (reprobación con 0 puntos sin falsy coercion).
    - Preserva el ciclo de vida de sesiones de SQLAlchemy: no cierra sesiones externas.
    - Retorna diccionario con datos del estudiante, cursos, totales y estado de búsqueda.
    """
    carne_norm = (carne or "").strip().upper()
    session, should_close = _get_session(db_session)
    try:
        estudiante = get_student_by_carne(carne_norm, db_session=session)
        if not estudiante:
            return {
                "encontrado": False,
                "carne_buscado": carne_norm,
                "estudiante": None,
                "cursos": [],
                "total_cursos": 0,
                "total_aprobados": 0,
                "total_reprobados": 0,
            }

        # Consulta SQL 1 oficial (database/queries/01_certificacion_estudios.sql)
        query_sql = text("""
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
            ORDER BY p.anio ASC, p.ciclo ASC, c.codigo ASC
        """)

        rows = session.execute(query_sql, {"p_carne": carne_norm}).fetchall()

        cursos = []
        total_aprobados = 0
        total_reprobados = 0

        for r in rows:
            # Nota final puede ser 0.0; comprobación estricta contra None
            nota = float(r.nota_final) if r.nota_final is not None else 0.0
            estado = str(r.estado_resultado).upper() if r.estado_resultado else "DESCONOCIDO"

            if estado == "APROBADO":
                total_aprobados += 1
            else:
                total_reprobados += 1

            cursos.append({
                "codigo_asignatura": r.codigo_asignatura,
                "nombre_curso": r.nombre_curso,
                "anio": int(r.anio),
                "ciclo": str(r.ciclo),
                "periodo_display": f"{r.anio} — Ciclo {r.ciclo}",
                "nota_final": nota,
                "estado_resultado": estado,
            })

        return {
            "encontrado": True,
            "carne_buscado": carne_norm,
            "estudiante": estudiante,
            "cursos": cursos,
            "total_cursos": len(cursos),
            "total_aprobados": total_aprobados,
            "total_reprobados": total_reprobados,
        }
    finally:
        if should_close:
            session.close()
