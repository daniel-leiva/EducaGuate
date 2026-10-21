import math
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, joinedload

from app.database import get_db_session
from app.models.academic import (
    CarreraPrograma,
    Curso,
    EstudiantePensum,
    Pensum,
    PensumCurso,
    Prerrequisito,
)


def _get_session(db_session: Session | None = None) -> tuple[Session, bool]:
    """
    Retorna la sesión proporcionada o una sesión de Flask para lectura.
    El booleano indica si la sesión debe cerrarse al finalizar la operación.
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


def get_pensum_by_id(
    id_pensum: int, db_session: Session | None = None
) -> Pensum | None:
    """Obtiene un pensum por ID con su carrera asociada precargada."""
    session, should_close = _get_session(db_session)
    try:
        stmt = (
            select(Pensum)
            .where(Pensum.id_pensum == id_pensum)
            .options(joinedload(Pensum.programa))
        )
        pensum = session.scalar(stmt)

        if pensum and should_close:
            session.expunge_all()

        return pensum
    finally:
        if should_close:
            session.close()


def list_pensums(
    page: int = 1,
    per_page: int = 10,
    search: str | None = None,
    id_programa: int | None = None,
    estado: str | None = None,
    db_session: Session | None = None,
) -> dict[str, Any]:
    """
    Lista pensums con paginación, búsqueda por versión y filtros académicos.
    Retorna objetos ORM con la carrera asociada precargada.
    """
    page = max(1, int(page))
    per_page = max(1, min(100, int(per_page)))

    session, should_close = _get_session(db_session)
    try:
        query = select(Pensum)

        if search and search.strip():
            escaped = (
                search.strip()
                .replace("\\", "\\\\")
                .replace("%", "\\%")
                .replace("_", "\\_")
                .upper()
            )
            query = query.where(
                func.upper(Pensum.version).like(f"%{escaped}%", escape="\\")
            )

        if id_programa is not None:
            query = query.where(Pensum.id_programa == id_programa)

        if estado and estado.strip():
            query = query.where(Pensum.estado == estado.strip())

        count_stmt = select(func.count()).select_from(query.order_by(None).subquery())
        total = session.scalar(count_stmt) or 0
        total_pages = max(1, math.ceil(total / per_page)) if total > 0 else 1

        offset = (page - 1) * per_page
        items_stmt = (
            query.order_by(
                Pensum.anio_vigencia.desc(),
                Pensum.version.desc(),
                Pensum.id_pensum.asc(),
            )
            .offset(offset)
            .limit(per_page)
            .options(joinedload(Pensum.programa))
        )
        items = list(session.scalars(items_stmt).all())

        if should_close:
            session.expunge_all()

        return {
            "items": items,
            "total": total,
            "page": page,
            "per_page": per_page,
            "total_pages": total_pages,
        }
    finally:
        if should_close:
            session.close()


def is_pensum_version_available(
    id_programa: int,
    version: str,
    exclude_id: int | None = None,
    db_session: Session | None = None,
) -> bool:
    """
    Verifica si una versión está disponible dentro de una carrera.
    Permite excluir un pensum específico durante una edición.
    """
    session, should_close = _get_session(db_session)
    try:
        normalized_version = version.strip().upper()
        stmt = select(Pensum.id_pensum).where(
            Pensum.id_programa == id_programa,
            func.upper(Pensum.version) == normalized_version,
        )
        if exclude_id is not None:
            stmt = stmt.where(Pensum.id_pensum != exclude_id)

        return session.scalar(stmt) is None
    finally:
        if should_close:
            session.close()


def _validate_pensum_data(
    data: dict[str, Any], require_programa: bool = True
) -> tuple[int | None, str, int]:
    """Normaliza y valida los datos editables de un pensum."""
    id_programa = data.get("id_programa")
    if require_programa or id_programa is not None:
        if isinstance(id_programa, bool):
            raise ValueError("El programa académico seleccionado no es válido.")
        try:
            id_programa = int(id_programa)
        except (TypeError, ValueError):
            raise ValueError("El programa académico seleccionado no es válido.")
        if id_programa <= 0:
            raise ValueError("El programa académico seleccionado no es válido.")

    raw_version = data.get("version")
    if not isinstance(raw_version, str):
        raise ValueError("La versión del pensum es obligatoria.")
    version = raw_version.strip()
    if not version:
        raise ValueError("La versión del pensum es obligatoria.")
    if len(version) > 30:
        raise ValueError("La versión del pensum no puede superar 30 caracteres.")

    raw_anio = data.get("anio_vigencia")
    if isinstance(raw_anio, bool):
        raise ValueError("El año de vigencia debe ser un número entero entre 2000 y 2100.")
    try:
        anio_vigencia = int(raw_anio)
    except (TypeError, ValueError):
        raise ValueError("El año de vigencia debe ser un número entero entre 2000 y 2100.")
    if str(raw_anio).strip() != str(anio_vigencia):
        raise ValueError("El año de vigencia debe ser un número entero entre 2000 y 2100.")
    if not 2000 <= anio_vigencia <= 2100:
        raise ValueError("El año de vigencia debe estar entre 2000 y 2100.")

    return id_programa, version, anio_vigencia


def create_pensum(data: dict[str, Any], db_session: Session | None = None) -> int:
    """
    Crea un pensum vigente asociado a una carrera existente.
    """
    id_programa, version, anio_vigencia = _validate_pensum_data(data)

    def _execute(session: Session) -> int:
        if session.get(CarreraPrograma, id_programa) is None:
            raise ValueError(
                f"La carrera con ID {id_programa} no existe en el sistema."
            )

        if not is_pensum_version_available(
            id_programa, version, db_session=session
        ):
            raise ValueError(
                f"La versión de pensum '{version}' ya existe para la carrera seleccionada."
            )

        pensum = Pensum(
            id_programa=id_programa,
            version=version,
            anio_vigencia=anio_vigencia,
            estado="VIGENTE",
        )
        session.add(pensum)
        session.flush()
        return pensum.id_pensum

    if db_session is not None:
        return _execute(db_session)

    with get_db_session() as session:
        return _execute(session)


def update_pensum(
    id_pensum: int, data: dict[str, Any], db_session: Session | None = None
) -> int:
    """
    Actualiza la versión y el año de vigencia de un pensum existente.
    La carrera asociada no se modifica.
    """
    _id_programa, version, anio_vigencia = _validate_pensum_data(
        data, require_programa=False
    )

    def _execute(session: Session) -> int:
        pensum = session.get(Pensum, id_pensum)
        if pensum is None:
            raise ValueError(
                f"El pensum con ID {id_pensum} no existe en el sistema."
            )

        if not is_pensum_version_available(
            pensum.id_programa,
            version,
            exclude_id=id_pensum,
            db_session=session,
        ):
            raise ValueError(
                f"La versión de pensum '{version}' ya existe para la carrera seleccionada."
            )

        pensum.version = version
        pensum.anio_vigencia = anio_vigencia
        session.flush()
        return pensum.id_pensum

    if db_session is not None:
        return _execute(db_session)

    with get_db_session() as session:
        return _execute(session)


def deactivate_pensum(id_pensum: int, db_session: Session | None = None) -> None:
    """Desactiva un pensum existente sin eliminarlo ni su relación con la carrera."""

    def _execute(session: Session) -> None:
        pensum = session.get(Pensum, id_pensum)
        if pensum is None:
            raise ValueError(f"El pensum con ID {id_pensum} no existe en el sistema.")

        if pensum.estado == "INACTIVO":
            return

        pensum.estado = "INACTIVO"
        session.flush()

    if db_session is not None:
        _execute(db_session)
        return

    with get_db_session() as session:
        _execute(session)


def activate_pensum(id_pensum: int, db_session: Session | None = None) -> None:
    """Reactiva un pensum existente sin alterar su carrera ni su versión."""

    def _execute(session: Session) -> None:
        pensum = session.get(Pensum, id_pensum)
        if pensum is None:
            raise ValueError(f"El pensum con ID {id_pensum} no existe en el sistema.")

        if pensum.estado == "VIGENTE":
            return

        pensum.estado = "VIGENTE"
        session.flush()

    if db_session is not None:
        _execute(db_session)
        return

    with get_db_session() as session:
        _execute(session)


def check_pensum_deletability(
    id_pensum: int, db_session: Session | None = None
) -> tuple[bool, str | None]:
    """
    Verifica si un pensum puede eliminarse sin afectar relaciones académicas.
    """
    session, should_close = _get_session(db_session)
    try:
        pensum = session.get(Pensum, id_pensum)
        if pensum is None:
            raise ValueError(f"El pensum con ID {id_pensum} no existe en el sistema.")

        estudiante_count = session.scalar(
            select(func.count(EstudiantePensum.id_pensum)).where(
                EstudiantePensum.id_pensum == id_pensum
            )
        ) or 0
        curso_count = session.scalar(
            text(
                "SELECT COUNT(*) FROM PENSUM_CURSO "
                "WHERE id_pensum = :id_pensum"
            ),
            {"id_pensum": id_pensum},
        ) or 0

        dependencias = []
        if estudiante_count:
            dependencias.append(
                f"{estudiante_count} estudiante(s) matriculado(s)"
            )
        if curso_count:
            dependencias.append(f"{curso_count} curso(s) en la malla curricular")

        if dependencias:
            return (
                False,
                f"El pensum '{pensum.version}' no puede eliminarse porque posee "
                f"dependencias registradas: {'; '.join(dependencias)}.",
            )

        return True, None
    finally:
        if should_close:
            session.close()


def delete_pensum_exceptional(
    id_pensum: int, db_session: Session | None = None
) -> None:
    """
    Elimina físicamente un pensum únicamente cuando no tiene dependencias.
    """
    def _execute(session: Session) -> None:
        stmt = (
            select(Pensum)
            .where(Pensum.id_pensum == id_pensum)
            .with_for_update()
        )
        pensum = session.scalar(stmt)
        if pensum is None:
            raise ValueError(f"El pensum con ID {id_pensum} no existe en el sistema.")

        can_delete, reason = check_pensum_deletability(
            id_pensum, db_session=session
        )
        if not can_delete:
            raise ValueError(reason)

        session.delete(pensum)
        session.flush()

    if db_session is not None:
        _execute(db_session)
        return

    with get_db_session() as session:
        _execute(session)


def _validate_pensum_course_data(data: dict[str, Any]) -> tuple[int, int, str]:
    try:
        id_curso = int(data.get("id_curso"))
    except (TypeError, ValueError):
        raise ValueError("El curso seleccionado no es válido.")
    try:
        ciclo = int(data.get("nivel_ciclo_sugerido"))
    except (TypeError, ValueError):
        raise ValueError("El ciclo sugerido debe ser un entero entre 1 y 99.")
    obligatorio = data.get("obligatorio")

    if id_curso <= 0:
        raise ValueError("El curso seleccionado no es válido.")
    if not 1 <= ciclo <= 99:
        raise ValueError("El ciclo sugerido debe estar entre 1 y 99.")
    if obligatorio not in ("S", "N"):
        raise ValueError("La obligatoriedad debe ser S o N.")
    return id_curso, ciclo, obligatorio


def list_pensum_courses(
    id_pensum: int, db_session: Session | None = None
) -> list[PensumCurso]:
    """Lista los cursos de una malla ordenados por ciclo y código."""
    session, should_close = _get_session(db_session)
    try:
        if session.get(Pensum, id_pensum) is None:
            raise ValueError(f"El pensum con ID {id_pensum} no existe en el sistema.")
        stmt = (
            select(PensumCurso)
            .where(PensumCurso.id_pensum == id_pensum)
            .join(PensumCurso.curso)
            .options(joinedload(PensumCurso.curso))
            .order_by(
                PensumCurso.nivel_ciclo_sugerido,
                Curso.codigo,
            )
        )
        items = list(session.scalars(stmt).all())
        if should_close:
            session.expunge_all()
        return items
    finally:
        if should_close:
            session.close()


def add_pensum_course(
    id_pensum: int,
    data: dict[str, Any],
    db_session: Session | None = None,
) -> PensumCurso:
    """Asigna un curso existente a un Pensum."""
    id_curso, ciclo, obligatorio = _validate_pensum_course_data(data)

    def _execute(session: Session) -> PensumCurso:
        if session.get(Pensum, id_pensum) is None:
            raise ValueError(f"El pensum con ID {id_pensum} no existe en el sistema.")
        if session.get(Curso, id_curso) is None:
            raise ValueError(f"El curso con ID {id_curso} no existe en el sistema.")
        if session.get(PensumCurso, (id_pensum, id_curso)) is not None:
            raise ValueError("El curso ya está asignado a este pensum.")
        assignment = PensumCurso(
            id_pensum=id_pensum,
            id_curso=id_curso,
            nivel_ciclo_sugerido=ciclo,
            obligatorio=obligatorio,
        )
        session.add(assignment)
        session.flush()
        return assignment

    if db_session is not None:
        return _execute(db_session)
    with get_db_session() as session:
        return _execute(session)


def update_pensum_course(
    id_pensum: int,
    id_curso: int,
    data: dict[str, Any],
    db_session: Session | None = None,
) -> PensumCurso:
    """Actualiza ciclo y obligatoriedad de una asignación."""
    _id_curso, ciclo, obligatorio = _validate_pensum_course_data(
        {**data, "id_curso": id_curso}
    )

    def _execute(session: Session) -> PensumCurso:
        assignment = session.get(PensumCurso, (id_pensum, id_curso))
        if assignment is None:
            raise ValueError("El curso no está asignado a este pensum.")
        assignment.nivel_ciclo_sugerido = ciclo
        assignment.obligatorio = obligatorio
        session.flush()
        return assignment

    if db_session is not None:
        return _execute(db_session)
    with get_db_session() as session:
        return _execute(session)


def delete_pensum_course(
    id_pensum: int,
    id_curso: int,
    db_session: Session | None = None,
) -> None:
    """Retira una asignación si no participa en prerrequisitos."""

    def _execute(session: Session) -> None:
        assignment = session.get(PensumCurso, (id_pensum, id_curso))
        if assignment is None:
            raise ValueError("El curso no está asignado a este pensum.")
        dependency_count = session.scalar(
            text(
                "SELECT COUNT(*) FROM PRERREQUISITO "
                "WHERE id_pensum = :id_pensum "
                "AND (id_curso_objetivo = :id_curso "
                "OR id_curso_requerido = :id_curso)"
            ),
            {"id_pensum": id_pensum, "id_curso": id_curso},
        ) or 0
        if dependency_count:
            raise ValueError(
                "No se puede retirar el curso porque participa en prerrequisitos."
            )
        session.delete(assignment)
        session.flush()

    if db_session is not None:
        _execute(db_session)
        return
    with get_db_session() as session:
        _execute(session)


def _validate_prerequisite_ids(data: dict[str, Any]) -> tuple[int, int]:
    try:
        objective = int(data.get("id_curso_objetivo"))
        required = int(data.get("id_curso_requerido"))
    except (TypeError, ValueError):
        raise ValueError("Los cursos seleccionados no son válidos.")
    if objective <= 0 or required <= 0:
        raise ValueError("Los cursos seleccionados no son válidos.")
    if objective == required:
        raise ValueError("Un curso no puede ser prerrequisito de sí mismo.")
    return objective, required


def _get_pensum_assignment(
    session: Session, id_pensum: int, id_curso: int
) -> PensumCurso:
    assignment = session.get(PensumCurso, (id_pensum, id_curso))
    if assignment is None:
        raise ValueError("Ambos cursos deben pertenecer a la malla del Pensum.")
    return assignment


def _would_create_prerequisite_cycle(
    session: Session,
    id_pensum: int,
    id_curso_objetivo: int,
    id_curso_requerido: int,
    exclude: tuple[int, int] | None = None,
) -> bool:
    """Comprueba si required -> objective cerraría un ciclo dirigido."""
    edges: dict[int, set[int]] = {}
    stmt = select(Prerrequisito).where(Prerrequisito.id_pensum == id_pensum)
    for relation in session.scalars(stmt):
        if exclude and (
            relation.id_curso_objetivo,
            relation.id_curso_requerido,
        ) == exclude:
            continue
        edges.setdefault(
            relation.id_curso_requerido, set()
        ).add(relation.id_curso_objetivo)

    pending = [id_curso_objetivo]
    visited: set[int] = set()
    while pending:
        current = pending.pop()
        if current == id_curso_requerido:
            return True
        if current in visited:
            continue
        visited.add(current)
        pending.extend(edges.get(current, ()))
    return False


def list_prerequisites(
    id_pensum: int,
    id_curso_objetivo: int | None = None,
    db_session: Session | None = None,
) -> list[Prerrequisito]:
    """Lista prerrequisitos con los datos de ambos cursos precargados."""
    session, should_close = _get_session(db_session)
    try:
        if session.get(Pensum, id_pensum) is None:
            raise ValueError(f"El pensum con ID {id_pensum} no existe en el sistema.")
        stmt = select(Prerrequisito).where(Prerrequisito.id_pensum == id_pensum)
        if id_curso_objetivo is not None:
            stmt = stmt.where(
                Prerrequisito.id_curso_objetivo == id_curso_objetivo
            )
        stmt = stmt.options(
            joinedload(Prerrequisito.objetivo).joinedload(PensumCurso.curso),
            joinedload(Prerrequisito.requerido).joinedload(PensumCurso.curso),
        ).order_by(
            Prerrequisito.id_curso_objetivo,
            Prerrequisito.id_curso_requerido,
        )
        result = list(session.scalars(stmt).unique().all())
        if should_close:
            session.expunge_all()
        return result
    finally:
        if should_close:
            session.close()


def add_prerequisite(
    id_pensum: int,
    data: dict[str, Any],
    db_session: Session | None = None,
) -> Prerrequisito:
    """Agrega una relación y rechaza duplicados y ciclos."""
    objective, required = _validate_prerequisite_ids(data)

    def _execute(session: Session) -> Prerrequisito:
        if session.get(Pensum, id_pensum) is None:
            raise ValueError(f"El pensum con ID {id_pensum} no existe en el sistema.")
        _get_pensum_assignment(session, id_pensum, objective)
        _get_pensum_assignment(session, id_pensum, required)
        if session.get(Prerrequisito, (id_pensum, objective, required)):
            raise ValueError("El prerrequisito ya existe.")
        if _would_create_prerequisite_cycle(
            session, id_pensum, objective, required
        ):
            raise ValueError("La relación crearía un ciclo de prerrequisitos.")
        relation = Prerrequisito(
            id_pensum=id_pensum,
            id_curso_objetivo=objective,
            id_curso_requerido=required,
        )
        session.add(relation)
        session.flush()
        return relation

    if db_session is not None:
        return _execute(db_session)
    with get_db_session() as session:
        return _execute(session)


def update_prerequisite(
    id_pensum: int,
    id_curso_objetivo: int,
    id_curso_requerido: int,
    data: dict[str, Any],
    db_session: Session | None = None,
) -> Prerrequisito:
    """Cambia el curso requerido manteniendo el objetivo."""
    objective, required = _validate_prerequisite_ids(
        {
            "id_curso_objetivo": id_curso_objetivo,
            "id_curso_requerido": data.get("id_curso_requerido"),
        }
    )

    def _execute(session: Session) -> Prerrequisito:
        relation = session.get(
            Prerrequisito,
            (id_pensum, id_curso_objetivo, id_curso_requerido),
        )
        if relation is None:
            raise ValueError("El prerrequisito no existe.")
        _get_pensum_assignment(session, id_pensum, objective)
        _get_pensum_assignment(session, id_pensum, required)
        if required != id_curso_requerido and session.get(
            Prerrequisito, (id_pensum, objective, required)
        ):
            raise ValueError("El prerrequisito ya existe.")
        if _would_create_prerequisite_cycle(
            session,
            id_pensum,
            objective,
            required,
            exclude=(objective, id_curso_requerido),
        ):
            raise ValueError("La relación crearía un ciclo de prerrequisitos.")
        relation.id_curso_requerido = required
        session.flush()
        return relation

    if db_session is not None:
        return _execute(db_session)
    with get_db_session() as session:
        return _execute(session)


def delete_prerequisite(
    id_pensum: int,
    id_curso_objetivo: int,
    id_curso_requerido: int,
    db_session: Session | None = None,
) -> None:
    """Elimina solo la relación, nunca los cursos ni sus asignaciones."""

    def _execute(session: Session) -> None:
        relation = session.get(
            Prerrequisito,
            (id_pensum, id_curso_objetivo, id_curso_requerido),
        )
        if relation is None:
            raise ValueError("El prerrequisito no existe.")
        session.delete(relation)
        session.flush()

    if db_session is not None:
        _execute(db_session)
        return
    with get_db_session() as session:
        _execute(session)
