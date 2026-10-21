import math
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from app.database import get_db_session
from app.models.academic import Curso

# Límites derivados del DDL oficial: NUMBER(3) para créditos, NUMBER(5,2) para horas.
MAX_CREDITOS = 999
MAX_HORAS = Decimal("999.99")

# Tablas dependientes de CURSO con su columna referenciante (nombres literales del DDL).
DEPENDENCY_SPECS = (
    ("pensum_curso", "Cursos en mallas curriculares (pensum-curso)", "PENSUM_CURSO", "id_curso"),
    ("modulo_tematico", "Módulos temáticos", "MODULO_TEMATICO", "id_curso"),
    ("equivalencia", "Equivalencias reconocidas", "EQUIVALENCIA", "id_curso_reconocido"),
    ("seccion", "Secciones programadas", "SECCION", "id_curso"),
)


def _get_session(db_session: Session | None = None) -> tuple[Session, bool]:
    """
    Retorna la sesión a utilizar y un booleano indicando si debe cerrarse al terminar.
    Si el llamador provee db_session, NO se cierra. Si es None, se abre una sesión desde
    las extensiones de Flask y se marca para cierre seguro.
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


# ---------------------------------------------------------------------------
# Normalización y validación de datos
# ---------------------------------------------------------------------------
def _normalize_codigo(value: Any) -> str:
    return (value or "").strip().upper() if isinstance(value, str) else str(value or "").strip().upper()


def _validate_codigo(codigo: str) -> str:
    if not codigo:
        raise ValueError("El código del curso es obligatorio.")
    if len(codigo) > 20:
        raise ValueError("El código del curso no puede superar 20 caracteres.")
    return codigo


def _validate_nombre(nombre: str) -> str:
    if not nombre:
        raise ValueError("El nombre del curso es obligatorio.")
    if len(nombre) > 120:
        raise ValueError("El nombre del curso no puede superar 120 caracteres.")
    return nombre


def _parse_creditos(value: Any) -> int:
    if isinstance(value, bool):
        raise ValueError("La cantidad de créditos debe ser un número entero mayor a cero.")
    if isinstance(value, int):
        parsed = value
    else:
        raw = str(value).strip()
        if not raw:
            raise ValueError("La cantidad de créditos es obligatoria.")
        try:
            decimal_value = Decimal(raw)
        except (InvalidOperation, ValueError, ArithmeticError):
            raise ValueError("La cantidad de créditos debe ser un número entero.")
        if decimal_value != decimal_value.to_integral_value():
            raise ValueError("La cantidad de créditos debe ser un número entero.")
        parsed = int(decimal_value)

    if parsed <= 0:
        raise ValueError("La cantidad de créditos debe ser mayor a cero.")
    if parsed > MAX_CREDITOS:
        raise ValueError(f"La cantidad de créditos no puede superar {MAX_CREDITOS}.")
    return parsed


def _parse_horas(value: Any, label: str = "horas") -> Decimal:
    try:
        decimal_value = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, ArithmeticError):
        raise ValueError(f"Las {label} deben ser un número válido.")
    if decimal_value < 0:
        raise ValueError(f"Las {label} no pueden ser negativas.")
    if decimal_value > MAX_HORAS:
        raise ValueError(f"Las {label} no pueden superar {MAX_HORAS}.")
    return decimal_value.quantize(Decimal("0.01"))


def _validate_payload(data: dict[str, Any]) -> tuple[str, str, int, Decimal, Decimal]:
    codigo = _validate_codigo(_normalize_codigo(data.get("codigo")))
    nombre = _validate_nombre((data.get("nombre") or "").strip() if isinstance(data.get("nombre"), str) else str(data.get("nombre") or "").strip())
    creditos = _parse_creditos(data.get("creditos"))
    horas_teoricas = _parse_horas(data.get("horas_teoricas"), "horas teóricas")
    horas_practicas = _parse_horas(data.get("horas_practicas"), "horas prácticas")

    if horas_teoricas + horas_practicas <= 0:
        raise ValueError("La suma de las horas teóricas y prácticas debe ser mayor a cero.")

    return codigo, nombre, creditos, horas_teoricas, horas_practicas


# ---------------------------------------------------------------------------
# Consultas
# ---------------------------------------------------------------------------
def get_course_by_id(id_curso: int, db_session: Session | None = None) -> Curso | None:
    """Obtiene un curso por su ID primario."""
    session, should_close = _get_session(db_session)
    try:
        curso = session.get(Curso, id_curso)
        if curso and should_close:
            session.expunge_all()
        return curso
    finally:
        if should_close:
            session.close()


def get_course_by_codigo(codigo: str, db_session: Session | None = None) -> Curso | None:
    """Obtiene un curso por su código único oficial."""
    session, should_close = _get_session(db_session)
    try:
        stmt = select(Curso).where(Curso.codigo == _normalize_codigo(codigo))
        curso = session.scalar(stmt)
        if curso and should_close:
            session.expunge_all()
        return curso
    finally:
        if should_close:
            session.close()

"""
Lista cursos con paginación determinista y búsqueda por código o nombre.

Retorna un diccionario con metadatos de paginación.
La clave 'items' contiene instancias ORM de Curso.
"""

def list_courses(
    page: int = 1,
    per_page: int = 10,
    search: str | None = None,
    db_session: Session | None = None,
) -> dict[str, Any]:
    """
    Lista cursos con paginación determinista y búsqueda por código o nombre.
    Retorna un diccionario estructurado apto para Jinja2.
    """
    page = max(1, int(page))
    per_page = max(1, min(100, int(per_page)))

    session, should_close = _get_session(db_session)
    try:
        query = select(Curso)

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
                    func.upper(Curso.codigo).like(term, escape="\\"),
                    func.upper(Curso.nombre).like(term, escape="\\"),
                )
            )

        count_stmt = select(func.count()).select_from(query.order_by(None).subquery())
        total = session.scalar(count_stmt) or 0
        total_pages = max(1, math.ceil(total / per_page)) if total > 0 else 1

        offset = (page - 1) * per_page
        items_stmt = query.order_by(Curso.codigo.asc()).offset(offset).limit(per_page)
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


def is_course_code_available(
    codigo: str, exclude_id: int | None = None, db_session: Session | None = None
) -> bool:
    """
    Verifica si un código de curso está disponible en el catálogo oficial.
    Permite excluir un id_curso específico para operaciones de edición.
    """
    session, should_close = _get_session(db_session)
    try:
        stmt = select(Curso.id_curso).where(Curso.codigo == _normalize_codigo(codigo))
        if exclude_id is not None:
            stmt = stmt.where(Curso.id_curso != exclude_id)
        return session.scalar(stmt) is None
    finally:
        if should_close:
            session.close()


# ---------------------------------------------------------------------------
# Mutaciones
# ---------------------------------------------------------------------------
def create_course(data: dict[str, Any], db_session: Session | None = None) -> int:
    """
    Crea un nuevo curso en el catálogo institucional.
    Retorna el id_curso generado por la base de datos.
    """
    codigo, nombre, creditos, horas_teoricas, horas_practicas = _validate_payload(data)

    def _execute(session: Session) -> int:
        if not is_course_code_available(codigo, db_session=session):
            raise ValueError(f"El código del curso '{codigo}' ya existe en el catálogo institucional.")

        curso = Curso(
            codigo=codigo,
            nombre=nombre,
            creditos=creditos,
            horas_teoricas=horas_teoricas,
            horas_practicas=horas_practicas,
        )
        session.add(curso)
        session.flush()
        return curso.id_curso

    if db_session is not None:
        return _execute(db_session)
    with get_db_session() as session:
        return _execute(session)


def update_course(id_curso: int, data: dict[str, Any], db_session: Session | None = None) -> int:
    """
    Actualiza código, nombre, créditos y horas de un curso existente.
    Retorna el id_curso confirmado.
    """
    codigo, nombre, creditos, horas_teoricas, horas_practicas = _validate_payload(data)

    def _execute(session: Session) -> int:
        curso = session.get(Curso, id_curso)
        if curso is None:
            raise ValueError(f"El curso con ID {id_curso} no existe en el sistema.")

        if not is_course_code_available(codigo, exclude_id=id_curso, db_session=session):
            raise ValueError(f"El código del curso '{codigo}' ya está asignado a otro curso.")

        curso.codigo = codigo
        curso.nombre = nombre
        curso.creditos = creditos
        curso.horas_teoricas = horas_teoricas
        curso.horas_practicas = horas_practicas
        session.flush()
        return curso.id_curso

    if db_session is not None:
        return _execute(db_session)
    with get_db_session() as session:
        return _execute(session)


# ---------------------------------------------------------------------------
# Dependencias y eliminación excepcional
# ---------------------------------------------------------------------------
def _count_dependencies(session: Session, id_curso: int) -> dict[str, int]:
    counts: dict[str, int] = {}
    for key, _label, table, column in DEPENDENCY_SPECS:
        counts[key] = session.execute(
            text(f"SELECT COUNT(*) FROM {table} WHERE {column} = :id_curso"),
            {"id_curso": id_curso},
        ).scalar() or 0
    return counts


def get_course_dependencies(id_curso: int, db_session: Session | None = None) -> list[dict[str, Any]]:
    """
    Retorna el resumen de dependencias de un curso agrupadas por tipo, apto para plantillas.
    """
    session, should_close = _get_session(db_session)
    try:
        counts = _count_dependencies(session, id_curso)
        return [
            {"key": key, "label": label, "count": counts.get(key, 0)}
            for key, label, _table, _column in DEPENDENCY_SPECS
        ]
    finally:
        if should_close:
            session.close()


def check_course_deletability(
    id_curso: int, db_session: Session | None = None
) -> tuple[bool, str | None]:
    """
    Evalúa si un curso es elegible para eliminación física excepcional.
    Solo se permite si no posee ninguna dependencia en mallas, módulos, equivalencias ni secciones.
    Retorna (True, None) si es elegible, o (False, motivo_bloqueo) si no lo es.
    """
    session, should_close = _get_session(db_session)
    try:
        curso = session.get(Curso, id_curso)
        if curso is None:
            raise ValueError(f"El curso con ID {id_curso} no existe en el sistema.")

        counts = _count_dependencies(session, id_curso)
        total = sum(counts.values())
        if total > 0:
            detalle = "; ".join(
                f"{counts[key]} {label.lower()}"
                for key, label, _table, _column in DEPENDENCY_SPECS
                if counts.get(key, 0) > 0
            )
            return (
                False,
                f"El curso '{curso.codigo}' no puede eliminarse porque posee dependencias registradas: {detalle}.",
            )

        return True, None
    finally:
        if should_close:
            session.close()


def delete_course_exceptional(id_curso: int, db_session: Session | None = None) -> None:
    """
    Elimina físicamente un curso creado por error que no posee ninguna dependencia.
    Revalida las condiciones dentro de la transacción bajo bloqueo pesimista.
    """
    def _execute(session: Session) -> None:
        stmt = select(Curso).where(Curso.id_curso == id_curso).with_for_update()
        curso = session.scalar(stmt)
        if curso is None:
            raise ValueError(f"El curso con ID {id_curso} no existe en el sistema.")

        can_delete, reason = check_course_deletability(id_curso, db_session=session)
        if not can_delete:
            raise ValueError(reason)

        session.delete(curso)
        session.flush()

    if db_session is not None:
        _execute(db_session)
    else:
        with get_db_session() as session:
            _execute(session)
