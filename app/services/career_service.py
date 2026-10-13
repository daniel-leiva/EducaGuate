import math
from typing import Any
from sqlalchemy import select, func, or_
from sqlalchemy.orm import Session, selectinload, joinedload
from app.database import get_db_session
from app.models.academic import CarreraPrograma, Pensum

VALID_CARRERA_TIPOS = ("CARRERA_TECNICA", "DIPLOMADO", "CURSO_LIBRE")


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


def get_career_by_id(id_programa: int, db_session: Session | None = None) -> CarreraPrograma | None:
    """
    Obtiene una carrera/programa por su ID primario, con sus pensums pre-cargados.
    """
    session, should_close = _get_session(db_session)
    try:
        stmt = (
            select(CarreraPrograma)
            .where(CarreraPrograma.id_programa == id_programa)
            .options(selectinload(CarreraPrograma.pensums).joinedload(Pensum.programa))
        )
        carrera = session.scalar(stmt)
        if carrera and should_close:
            session.expunge_all()
        return carrera
    finally:
        if should_close:
            session.close()


def get_career_by_codigo(codigo: str, db_session: Session | None = None) -> CarreraPrograma | None:
    """
    Obtiene una carrera/programa por su código único oficial, con sus pensums pre-cargados.
    """
    session, should_close = _get_session(db_session)
    try:
        stmt = (
            select(CarreraPrograma)
            .where(CarreraPrograma.codigo == codigo.strip())
            .options(selectinload(CarreraPrograma.pensums).joinedload(Pensum.programa))
        )
        carrera = session.scalar(stmt)
        if carrera and should_close:
            session.expunge_all()
        return carrera
    finally:
        if should_close:
            session.close()


def list_careers(
    page: int = 1,
    per_page: int = 10,
    search: str | None = None,
    tipo: str | None = None,
    estado: str | None = None,
    include_inactive: bool = True,
    db_session: Session | None = None
) -> dict[str, Any]:
    """
    Lista carreras/programas con paginación determinista, búsqueda y filtros.
    Retorna un diccionario estructurado apto para Jinja2 y componentes desacoplados.
    """
    # Validación segura de parámetros de paginación
    page = max(1, int(page))
    per_page = max(1, min(100, int(per_page)))

    session, should_close = _get_session(db_session)
    try:
        query = select(CarreraPrograma)

        # Filtro de búsqueda textual compatible con Oracle (UPPER + LIKE con escape seguro de comodines)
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
                    func.upper(CarreraPrograma.codigo).like(term, escape="\\"),
                    func.upper(CarreraPrograma.nombre).like(term, escape="\\")
                )
            )

        # Filtro por tipo de programa oficial
        if tipo and tipo.strip():
            query = query.where(CarreraPrograma.tipo == tipo.strip())

        # Filtro por estado
        if estado and estado.strip():
            query = query.where(CarreraPrograma.estado == estado.strip())
        elif not include_inactive:
            query = query.where(CarreraPrograma.estado == "ACTIVO")

        # Conteo total seguro
        count_stmt = select(func.count()).select_from(query.order_by(None).subquery())
        total = session.scalar(count_stmt) or 0
        total_pages = max(1, math.ceil(total / per_page)) if total > 0 else 1

        # Paginación determinista ordenada por código
        offset = (page - 1) * per_page
        items_stmt = (
            query.order_by(CarreraPrograma.codigo.asc())
            .offset(offset)
            .limit(per_page)
            .options(selectinload(CarreraPrograma.pensums).joinedload(Pensum.programa))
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


def get_career_curricula(
    id_programa: int,
    include_inactive: bool = False,
    db_session: Session | None = None
) -> list[Pensum]:
    """
    Obtiene las versiones de pensum asociadas a una carrera, ordenadas por vigencia.
    """
    session, should_close = _get_session(db_session)
    try:
        query = select(Pensum).where(Pensum.id_programa == id_programa)
        if not include_inactive:
            query = query.where(Pensum.estado == "VIGENTE")

        query = query.order_by(Pensum.anio_vigencia.desc(), Pensum.version.desc()).options(
            joinedload(Pensum.programa)
        )
        curricula = list(session.scalars(query).all())

        if should_close:
            session.expunge_all()

        return curricula
    finally:
        if should_close:
            session.close()


def get_active_careers_with_valid_curricula(
    db_session: Session | None = None
) -> list[CarreraPrograma]:
    """
    Obtiene carreras en estado 'ACTIVO' que poseen al menos un pensum en estado 'VIGENTE'.
    Diseñada para poblar selectores de admisión de nuevos estudiantes.
    """
    session, should_close = _get_session(db_session)
    try:
        subq_pensum_vigente = (
            select(1)
            .select_from(Pensum)
            .where(
                Pensum.id_programa == CarreraPrograma.id_programa,
                Pensum.estado == "VIGENTE"
            )
        )

        stmt = (
            select(CarreraPrograma)
            .where(
                CarreraPrograma.estado == "ACTIVO",
                subq_pensum_vigente.exists()
            )
            .order_by(CarreraPrograma.nombre.asc())
            .options(selectinload(CarreraPrograma.pensums).joinedload(Pensum.programa))
        )
        carreras = list(session.scalars(stmt).all())

        if should_close:
            session.expunge_all()

        return carreras
    finally:
        if should_close:
            session.close()


def is_career_code_available(
    codigo: str,
    exclude_id: int | None = None,
    db_session: Session | None = None
) -> bool:
    """
    Verifica si un código de carrera está disponible en el catálogo oficial.
    Permite excluir un id_programa específico para operaciones de edición.
    """
    session, should_close = _get_session(db_session)
    try:
        stmt = select(CarreraPrograma.id_programa).where(
            func.upper(CarreraPrograma.codigo) == codigo.strip().upper()
        )
        if exclude_id is not None:
            stmt = stmt.where(CarreraPrograma.id_programa != exclude_id)

        existente = session.scalar(stmt)
        return existente is None
    finally:
        if should_close:
            session.close()


def create_career(data: dict[str, Any], db_session: Session | None = None) -> int:
    """
    Crea una nueva carrera o programa académico con estado inicial 'ACTIVO'.
    Retorna el ID confirmado (id_programa) generado por Oracle.
    Si db_session es proporcionada por el llamador, delega el commit a este.
    Si no, maneja la transacción atómica con get_db_session().
    """
    codigo = data.get("codigo", "").strip().upper()
    nombre = data.get("nombre", "").strip()
    tipo = data.get("tipo", "").strip().upper()

    if not codigo or len(codigo) > 20:
        raise ValueError("El código de carrera es obligatorio y no puede superar 20 caracteres.")
    if not nombre or len(nombre) > 120:
        raise ValueError("El nombre de la carrera es obligatorio y no puede superar 120 caracteres.")
    if tipo not in VALID_CARRERA_TIPOS:
        raise ValueError(
            f"Tipo de programa inválido: '{tipo}'. Debe ser uno de {VALID_CARRERA_TIPOS}."
        )

    def _execute(session: Session) -> int:
        if not is_career_code_available(codigo, db_session=session):
            raise ValueError(f"El código de carrera '{codigo}' ya existe en el catálogo institucional.")

        carrera = CarreraPrograma(
            codigo=codigo,
            nombre=nombre,
            tipo=tipo,
            estado="ACTIVO"
        )
        session.add(carrera)
        session.flush()
        return carrera.id_programa

    if db_session is not None:
        return _execute(db_session)
    else:
        with get_db_session() as session:
            return _execute(session)


def update_career(id_programa: int, data: dict[str, Any], db_session: Session | None = None) -> int:
    """
    Actualiza código, nombre y tipo de una carrera existente.
    Respeta el estado actual de la carrera sin alterarlo.
    Retorna el id_programa confirmado.
    Si db_session es proporcionada por el llamador, delega el commit a este.
    Si no, maneja la transacción atómica con get_db_session().
    """
    codigo = data.get("codigo", "").strip().upper()
    nombre = data.get("nombre", "").strip()
    tipo = data.get("tipo", "").strip().upper()

    if not codigo or len(codigo) > 20:
        raise ValueError("El código de carrera es obligatorio y no puede superar 20 caracteres.")
    if not nombre or len(nombre) > 120:
        raise ValueError("El nombre de la carrera es obligatorio y no puede superar 120 caracteres.")
    if tipo not in VALID_CARRERA_TIPOS:
        raise ValueError(
            f"Tipo de programa inválido: '{tipo}'. Debe ser uno de {VALID_CARRERA_TIPOS}."
        )

    def _execute(session: Session) -> int:
        carrera = session.get(CarreraPrograma, id_programa)
        if carrera is None:
            raise ValueError(f"La carrera con ID {id_programa} no existe en el sistema.")

        if not is_career_code_available(codigo, exclude_id=id_programa, db_session=session):
            raise ValueError(f"El código de carrera '{codigo}' ya está asignado a otro programa.")

        carrera.codigo = codigo
        carrera.nombre = nombre
        carrera.tipo = tipo
        session.flush()
        return carrera.id_programa

    if db_session is not None:
        return _execute(db_session)
    else:
        with get_db_session() as session:
            return _execute(session)


def deactivate_career(id_programa: int, db_session: Session | None = None) -> None:
    """
    Inactiva una carrera existente (estado 'ACTIVO' -> 'INACTIVO').
    Bloquea nuevas admisiones de estudiantes sin alterar pensums ni matrículas previas.
    """
    def _execute(session: Session) -> None:
        stmt = (
            select(CarreraPrograma)
            .where(CarreraPrograma.id_programa == id_programa)
            .with_for_update()
        )
        carrera = session.scalar(stmt)
        if carrera is None:
            raise ValueError(f"La carrera con ID {id_programa} no existe en el sistema.")

        if carrera.estado == "INACTIVO":
            raise ValueError(f"La carrera '{carrera.codigo}' ya se encuentra inactiva.")

        carrera.estado = "INACTIVO"
        session.flush()

    if db_session is not None:
        _execute(db_session)
    else:
        with get_db_session() as session:
            _execute(session)


def activate_career(id_programa: int, db_session: Session | None = None) -> None:
    """
    Reactiva una carrera existente (estado 'INACTIVO' -> 'ACTIVO').
    Habilita nuevamente la admisión de estudiantes si cuenta con pensums vigentes.
    """
    def _execute(session: Session) -> None:
        stmt = (
            select(CarreraPrograma)
            .where(CarreraPrograma.id_programa == id_programa)
            .with_for_update()
        )
        carrera = session.scalar(stmt)
        if carrera is None:
            raise ValueError(f"La carrera con ID {id_programa} no existe en el sistema.")

        if carrera.estado == "ACTIVO":
            raise ValueError(f"La carrera '{carrera.codigo}' ya se encuentra activa.")

        carrera.estado = "ACTIVO"
        session.flush()

    if db_session is not None:
        _execute(db_session)
    else:
        with get_db_session() as session:
            _execute(session)


def check_career_deletability(id_programa: int, db_session: Session | None = None) -> tuple[bool, str | None]:
    """
    Evalúa si una carrera es elegible para eliminación física excepcional.
    Solo es permitida si la carrera no posee pensums asociados (COUNT(PENSUM) == 0).
    Retorna (True, None) si es elegible, o (False, motivo_bloqueo) si no lo es.
    """
    session, should_close = _get_session(db_session)
    try:
        carrera = session.get(CarreraPrograma, id_programa)
        if carrera is None:
            raise ValueError(f"La carrera con ID {id_programa} no existe en el sistema.")

        pensum_count = session.scalar(
            select(func.count(Pensum.id_pensum)).where(Pensum.id_programa == id_programa)
        ) or 0

        if pensum_count > 0:
            return (
                False,
                f"La carrera '{carrera.codigo}' posee {pensum_count} versión(es) de pensum asociada(s). "
                f"Para suspender nuevas admisiones, utilice la opción Inactivar Carrera.",
            )

        return True, None
    finally:
        if should_close:
            session.close()


def delete_career_exceptional(id_programa: int, db_session: Session | None = None) -> None:
    """
    Elimina físicamente una carrera creada por error que no posee pensums ni dependencias.
    Revalida las condiciones dentro de la transacción bajo bloqueo pesimista.
    """
    def _execute(session: Session) -> None:
        stmt = (
            select(CarreraPrograma)
            .where(CarreraPrograma.id_programa == id_programa)
            .with_for_update()
        )
        carrera = session.scalar(stmt)
        if carrera is None:
            raise ValueError(f"La carrera con ID {id_programa} no existe en el sistema.")

        can_delete, reason = check_career_deletability(id_programa, db_session=session)
        if not can_delete:
            raise ValueError(reason)

        session.delete(carrera)
        session.flush()

    if db_session is not None:
        _execute(db_session)
    else:
        with get_db_session() as session:
            _execute(session)
