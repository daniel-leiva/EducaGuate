from datetime import datetime
from typing import Any, Callable

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.database import get_db_session
from app.models.academic import Curso, Estudiante
from app.models.operations import (
    Aula,
    Asignacion,
    Docente,
    HorarioSeccion,
    PeriodoAcademico,
    Seccion,
    SeccionDocente,
)


def _session(db_session: Session | None) -> tuple[Session, bool]:
    if db_session is not None:
        return db_session, False
    from flask import current_app, has_app_context
    if not has_app_context() or "db_session_factory" not in current_app.extensions:
        raise RuntimeError("Se requiere una sesión inyectada o un contexto Flask activo.")
    return current_app.extensions["db_session_factory"](), True


def _execute(db_session: Session | None, callback: Callable[[Session], Any]) -> Any:
    if db_session is not None:
        return callback(db_session)
    with get_db_session() as session:
        return callback(session)


def list_docentes(db_session: Session | None = None) -> list[Docente]:
    session, close = _session(db_session)
    try:
        result = list(session.scalars(select(Docente).order_by(Docente.apellidos, Docente.nombres)))
        if close:
            session.expunge_all()
        return result
    finally:
        if close:
            session.close()


def create_docente(data: dict[str, Any], db_session: Session | None = None) -> int:
    def save(session: Session) -> int:
        if not all((data["codigo"].strip(), data["nombres"].strip(), data["apellidos"].strip())):
            raise ValueError("Los datos del docente son obligatorios.")
        docente = Docente(
            codigo=data["codigo"].strip(),
            nombres=data["nombres"].strip(),
            apellidos=data["apellidos"].strip(),
            correo=data["correo"].strip().lower(),
        )
        session.add(docente)
        session.flush()
        return docente.id_docente
    try:
        return _execute(db_session, save)
    except IntegrityError as exc:
        raise ValueError("El código o correo del docente ya está registrado.") from exc


def update_docente(id_docente: int, data: dict[str, Any], db_session: Session | None = None) -> None:
    def save(session: Session) -> None:
        docente = session.get(Docente, id_docente)
        if docente is None:
            raise ValueError("El docente no existe.")
        if not all((data["codigo"].strip(), data["nombres"].strip(), data["apellidos"].strip())):
            raise ValueError("Los datos del docente son obligatorios.")
        docente.codigo = data["codigo"].strip()
        docente.nombres = data["nombres"].strip()
        docente.apellidos = data["apellidos"].strip()
        docente.correo = data["correo"].strip().lower()
        session.flush()
    try:
        _execute(db_session, save)
    except IntegrityError as exc:
        raise ValueError("El código o correo del docente ya está registrado.") from exc


def delete_docente(id_docente: int, db_session: Session | None = None) -> None:
    def remove(session: Session) -> None:
        docente = session.get(Docente, id_docente)
        if docente is None:
            raise ValueError("El docente no existe.")
        if session.scalar(
            select(func.count()).select_from(SeccionDocente).where(
                SeccionDocente.id_docente == id_docente
            )
        ):
            raise ValueError("No se puede eliminar un docente asociado a una sección.")
        session.delete(docente)
        session.flush()
    try:
        _execute(db_session, remove)
    except IntegrityError as exc:
        raise ValueError("No se puede eliminar un docente asociado a una sección.") from exc


def list_aulas(db_session: Session | None = None) -> list[Aula]:
    session, close = _session(db_session)
    try:
        result = list(session.scalars(select(Aula).order_by(Aula.codigo)))
        if close:
            session.expunge_all()
        return result
    finally:
        if close:
            session.close()


def create_aula(data: dict[str, Any], db_session: Session | None = None) -> int:
    def save(session: Session) -> int:
        tipo = data["tipo"].strip().upper()
        if tipo not in {"AULA", "LABORATORIO"}:
            raise ValueError("El tipo de aula no es válido.")
        capacidad = _validate_capacity(data["capacidad"])
        aula = Aula(
            codigo=data["codigo"].strip(),
            nombre=data["nombre"].strip(),
            tipo=tipo,
            capacidad=capacidad,
        )
        session.add(aula)
        session.flush()
        return aula.id_aula
    try:
        return _execute(db_session, save)
    except IntegrityError as exc:
        raise ValueError("El código del aula ya está registrado.") from exc


def update_aula(id_aula: int, data: dict[str, Any], db_session: Session | None = None) -> None:
    def save(session: Session) -> None:
        aula = session.get(Aula, id_aula)
        if aula is None:
            raise ValueError("El aula no existe.")
        tipo = data["tipo"].strip().upper()
        if tipo not in {"AULA", "LABORATORIO"}:
            raise ValueError("El tipo de aula no es válido.")
        aula.codigo = data["codigo"].strip()
        aula.nombre = data["nombre"].strip()
        aula.tipo = tipo
        aula.capacidad = _validate_capacity(data["capacidad"])
        session.flush()
    try:
        _execute(db_session, save)
    except IntegrityError as exc:
        raise ValueError("El código del aula ya está registrado.") from exc


def delete_aula(id_aula: int, db_session: Session | None = None) -> None:
    def remove(session: Session) -> None:
        aula = session.get(Aula, id_aula)
        if aula is None:
            raise ValueError("El aula no existe.")
        if session.scalar(
            select(func.count()).select_from(HorarioSeccion).where(
                HorarioSeccion.id_aula == id_aula
            )
        ):
            raise ValueError("No se puede eliminar un aula utilizada por un horario.")
        session.delete(aula)
        session.flush()
    try:
        _execute(db_session, remove)
    except IntegrityError as exc:
        raise ValueError("No se puede eliminar un aula utilizada por un horario.") from exc


def _validate_capacity(value: Any) -> int:
    try:
        capacity = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("La capacidad debe ser un entero positivo.") from exc
    if capacity <= 0:
        raise ValueError("La capacidad debe ser mayor que cero.")
    return capacity


def list_periodos(db_session: Session | None = None) -> list[PeriodoAcademico]:
    session, close = _session(db_session)
    try:
        result = list(session.scalars(select(PeriodoAcademico).order_by(PeriodoAcademico.anio.desc())))
        if close:
            session.expunge_all()
        return result
    finally:
        if close:
            session.close()


def list_secciones(db_session: Session | None = None) -> list[Seccion]:
    session, close = _session(db_session)
    try:
        stmt = select(Seccion).options(
            joinedload(Seccion.curso), joinedload(Seccion.periodo)
        ).order_by(Seccion.codigo)
        result = list(session.scalars(stmt))
        if close:
            session.expunge_all()
        return result
    finally:
        if close:
            session.close()


def get_seccion(id_seccion: int, db_session: Session | None = None) -> Seccion | None:
    session, close = _session(db_session)
    try:
        stmt = select(Seccion).where(Seccion.id_seccion == id_seccion).options(
            joinedload(Seccion.curso),
            joinedload(Seccion.periodo),
            joinedload(Seccion.docentes).joinedload(SeccionDocente.docente),
            joinedload(Seccion.horarios).joinedload(HorarioSeccion.aula),
        )
        seccion = session.execute(stmt).unique().scalar_one_or_none()
        if seccion is not None and close:
            session.expunge_all()
        return seccion
    finally:
        if close:
            session.close()


def create_seccion(data: dict[str, Any], db_session: Session | None = None) -> int:
    max_cupo = _validate_cupo(data["cupo_maximo"])
    modalidad = _validate_modalidad(data["modalidad"])
    if modalidad == "VIRTUAL" and not (data.get("enlace_virtual") or "").strip():
        raise ValueError("Las secciones virtuales requieren un enlace.")

    def save(session: Session) -> int:
        if session.get(Curso, int(data["id_curso"])) is None:
            raise ValueError("El curso no existe.")
        if session.get(PeriodoAcademico, int(data["id_periodo"])) is None:
            raise ValueError("El período académico no existe.")
        seccion = Seccion(
            id_curso=int(data["id_curso"]),
            id_periodo=int(data["id_periodo"]),
            codigo=data["codigo"].strip(),
            modalidad=modalidad,
            cupo_maximo=max_cupo,
            cupo_disponible=max_cupo,
            enlace_virtual=(data.get("enlace_virtual") or "").strip() or None,
        )
        session.add(seccion)
        session.flush()
        return seccion.id_seccion
    try:
        return _execute(db_session, save)
    except IntegrityError as exc:
        raise ValueError("El código de sección ya existe para ese período.") from exc


def _validate_cupo(value: Any) -> int:
    try:
        cupo = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("El cupo máximo debe ser un número entero positivo.") from exc
    if cupo <= 0:
        raise ValueError("El cupo máximo debe ser mayor que cero.")
    return cupo


def _validate_modalidad(value: str) -> str:
    modalidad = (value or "").strip().upper()
    if modalidad not in {"PRESENCIAL", "HIBRIDA", "VIRTUAL"}:
        raise ValueError("La modalidad de la sección no es válida.")
    return modalidad


def update_seccion(
    id_seccion: int, data: dict[str, Any], db_session: Session | None = None
) -> None:
    max_cupo = _validate_cupo(data["cupo_maximo"])
    modalidad = _validate_modalidad(data["modalidad"])
    enlace = (data.get("enlace_virtual") or "").strip() or None
    if modalidad == "VIRTUAL" and not enlace:
        raise ValueError("Las secciones virtuales requieren un enlace.")

    def save(session: Session) -> None:
        seccion = session.get(Seccion, id_seccion)
        if seccion is None:
            raise ValueError("La sección no existe.")
        if session.get(Curso, int(data["id_curso"])) is None:
            raise ValueError("El curso no existe.")
        if session.get(PeriodoAcademico, int(data["id_periodo"])) is None:
            raise ValueError("El período académico no existe.")
        ocupados = (seccion.cupo_maximo or 0) - (seccion.cupo_disponible or 0)
        if max_cupo < ocupados:
            raise ValueError(
                f"El cupo máximo no puede ser menor que los {ocupados} cupos ocupados."
            )
        seccion.id_curso = int(data["id_curso"])
        seccion.id_periodo = int(data["id_periodo"])
        seccion.codigo = data["codigo"].strip()
        seccion.modalidad = modalidad
        seccion.cupo_maximo = max_cupo
        seccion.cupo_disponible = max_cupo - ocupados
        seccion.enlace_virtual = enlace
        session.flush()

    try:
        _execute(db_session, save)
    except IntegrityError as exc:
        raise ValueError("El código de sección ya existe para ese período.") from exc


def delete_seccion(id_seccion: int, db_session: Session | None = None) -> None:
    def remove(session: Session) -> None:
        seccion = session.get(Seccion, id_seccion)
        if seccion is None:
            raise ValueError("La sección no existe.")
        occupied = session.scalar(
            select(func.count()).select_from(Asignacion).where(
                Asignacion.id_seccion == id_seccion
            )
        ) or 0
        docente_count = session.scalar(
            select(func.count()).select_from(SeccionDocente).where(
                SeccionDocente.id_seccion == id_seccion
            )
        ) or 0
        horario_count = session.scalar(
            select(func.count()).select_from(HorarioSeccion).where(
                HorarioSeccion.id_seccion == id_seccion
            )
        ) or 0
        dependencies = []
        if occupied:
            dependencies.append("asignaciones")
        if docente_count:
            dependencies.append("docentes asociados")
        if horario_count:
            dependencies.append("horarios")
        if dependencies:
            raise ValueError(
                "No se puede eliminar la sección porque tiene "
                + ", ".join(dependencies)
                + "."
            )
        session.delete(seccion)
        session.flush()

    try:
        _execute(db_session, remove)
    except IntegrityError as exc:
        raise ValueError("No se puede eliminar la sección por sus relaciones existentes.") from exc


def add_docente_to_seccion(
    id_seccion: int, id_docente: int, rol: str, db_session: Session | None = None
) -> None:
    def save(session: Session) -> None:
        if session.get(Seccion, id_seccion) is None or session.get(Docente, id_docente) is None:
            raise ValueError("La sección o el docente no existe.")
        session.add(SeccionDocente(id_seccion=id_seccion, id_docente=id_docente, rol=rol))
        session.flush()
    try:
        _execute(db_session, save)
    except IntegrityError as exc:
        raise ValueError("El docente ya está asociado a esta sección.") from exc


def update_docente_in_seccion(
    id_seccion: int,
    id_docente: int,
    rol: str,
    db_session: Session | None = None,
) -> None:
    if rol not in {"TITULAR", "CATEDRATICO", "INSTRUCTOR"}:
        raise ValueError("El rol docente no es válido.")

    def save(session: Session) -> None:
        relation = session.get(
            SeccionDocente, {"id_seccion": id_seccion, "id_docente": id_docente}
        )
        if relation is None:
            raise ValueError("La asociación docente no existe.")
        relation.rol = rol
        session.flush()

    _execute(db_session, save)


def remove_docente_from_seccion(
    id_seccion: int, id_docente: int, db_session: Session | None = None
) -> None:
    def remove(session: Session) -> None:
        relation = session.get(
            SeccionDocente, {"id_seccion": id_seccion, "id_docente": id_docente}
        )
        if relation is None:
            raise ValueError("La asociación docente no existe.")
        session.delete(relation)
        session.flush()

    _execute(db_session, remove)


def add_horario(
    id_seccion: int, data: dict[str, Any], db_session: Session | None = None
) -> int:
    if data["hora_inicio"] >= data["hora_fin"]:
        raise ValueError("La hora inicial debe ser menor que la hora final.")

    def save(session: Session) -> int:
        if session.get(Seccion, id_seccion) is None:
            raise ValueError("La sección no existe.")
        if data.get("id_aula") and session.get(Aula, int(data["id_aula"])) is None:
            raise ValueError("El aula no existe.")
        horario = HorarioSeccion(
            id_seccion=id_seccion,
            id_aula=int(data["id_aula"]) if data.get("id_aula") else None,
            dia_semana=data["dia_semana"],
            hora_inicio=data["hora_inicio"],
            hora_fin=data["hora_fin"],
        )
        session.add(horario)
        session.flush()
        return horario.id_horario
    try:
        return _execute(db_session, save)
    except IntegrityError as exc:
        raise ValueError("El bloque de horario ya existe para esta sección.") from exc


def list_horarios(id_seccion: int, db_session: Session | None = None) -> list[HorarioSeccion]:
    session, close = _session(db_session)
    try:
        stmt = select(HorarioSeccion).where(
            HorarioSeccion.id_seccion == id_seccion
        ).options(joinedload(HorarioSeccion.aula))
        result = list(session.scalars(stmt))
        if close:
            session.expunge_all()
        return result
    finally:
        if close:
            session.close()


def get_horario(id_horario: int, db_session: Session | None = None) -> HorarioSeccion | None:
    session, close = _session(db_session)
    try:
        horario = session.scalar(
            select(HorarioSeccion).where(HorarioSeccion.id_horario == id_horario)
        )
        if horario is not None and close:
            session.expunge(horario)
        return horario
    finally:
        if close:
            session.close()


def update_horario(
    id_horario: int, data: dict[str, Any], db_session: Session | None = None
) -> None:
    if data["hora_inicio"] >= data["hora_fin"]:
        raise ValueError("La hora inicial debe ser menor que la hora final.")

    def save(session: Session) -> None:
        horario = session.get(HorarioSeccion, id_horario)
        if horario is None:
            raise ValueError("El horario no existe.")
        if data.get("id_aula") and session.get(Aula, int(data["id_aula"])) is None:
            raise ValueError("El aula no existe.")
        horario.id_aula = int(data["id_aula"]) if data.get("id_aula") else None
        horario.dia_semana = data["dia_semana"]
        horario.hora_inicio = data["hora_inicio"]
        horario.hora_fin = data["hora_fin"]
        session.flush()

    try:
        _execute(db_session, save)
    except IntegrityError as exc:
        raise ValueError("El bloque de horario ya existe para esta sección.") from exc


def delete_horario(id_horario: int, db_session: Session | None = None) -> None:
    def remove(session: Session) -> None:
        horario = session.get(HorarioSeccion, id_horario)
        if horario is None:
            raise ValueError("El horario no existe.")
        session.delete(horario)
        session.flush()

    _execute(db_session, remove)


def assign_student(
    carne: str,
    codigo_seccion: str,
    anio: int,
    ciclo: str,
    db_session: Session | None = None,
) -> str:
    def call(session: Session) -> str:
        connection = session.connection()
        raw_connection = connection.connection.dbapi_connection
        cursor = raw_connection.cursor()
        try:
            output = cursor.var(str)
            # El procedimiento compara con igualdad exacta contra códigos
            # institucionales en mayúsculas (SECCION.codigo, PERIODO_ACADEMICO.ciclo),
            # por lo que la normalización debe ser la misma que la de ESTUDIANTE.carne.
            cursor.callproc(
                "sp_ProcesarAsignacionEstudiante",
                [
                    carne.strip().upper(),
                    codigo_seccion.strip().upper(),
                    anio,
                    ciclo.strip().upper(),
                    output,
                ],
            )
            value = output.getvalue()
        finally:
            cursor.close()
        if isinstance(value, (list, tuple)):
            value = value[0]
        return str(value)

    if db_session is not None:
        return call(db_session)
    with get_db_session() as session:
        return call(session)
