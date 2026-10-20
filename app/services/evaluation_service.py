from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Callable

from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db_session
from app.models.evaluation import ActividadEvaluativa, Asistencia, NotaActividad, SesionClase
from app.models.operations import Asignacion, Seccion

ALLOWED_ACTIVITY_TYPES = {
    "TAREA", "FORO", "EXAMEN_PARCIAL", "LABORATORIO", "PROYECTO_FINAL", "OTRA"
}
ALLOWED_ATTENDANCE = {"PRESENTE", "AUSENTE", "TARDE", "JUSTIFICADA"}


def _execute(db_session: Session | None, callback: Callable[[Session], Any]) -> Any:
    if db_session is not None:
        return callback(db_session)
    with get_db_session() as session:
        return callback(session)


def _parse_datetime(value: str) -> datetime:
    try:
        return datetime.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("La fecha debe tener formato YYYY-MM-DDTHH:MM.") from exc


def _activity_values(data: dict[str, Any]) -> tuple[str, str, Decimal, datetime]:
    activity_type = str(data["tipo"]).strip().upper()
    if activity_type not in ALLOWED_ACTIVITY_TYPES:
        raise ValueError("El tipo de actividad no es válido.")
    name = str(data["nombre"]).strip()
    if not name:
        raise ValueError("El nombre de la actividad es obligatorio.")
    try:
        weight = Decimal(str(data["ponderacion"]))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError("La ponderación debe ser numérica.") from exc
    if weight <= 0 or weight > 100:
        raise ValueError("La ponderación debe estar entre 0.01 y 100.")
    return activity_type, name, weight, _parse_datetime(data["fecha_entrega"])


def list_activities(id_seccion: int, db_session: Session | None = None):
    return _execute(db_session, lambda session: list(session.scalars(
        select(ActividadEvaluativa).where(
            ActividadEvaluativa.id_seccion == id_seccion
        ).order_by(ActividadEvaluativa.fecha_entrega)
    )))


def get_activity(id_actividad: int, db_session: Session | None = None):
    return _execute(db_session, lambda session: session.get(ActividadEvaluativa, id_actividad))


def create_activity(id_seccion: int, data: dict[str, Any], db_session: Session | None = None) -> int:
    activity_type, name, weight, due_at = _activity_values(data)

    def save(session: Session) -> int:
        if session.get(Seccion, id_seccion) is None:
            raise ValueError("La sección no existe.")
        total = session.scalar(select(func.coalesce(func.sum(
            ActividadEvaluativa.ponderacion
        ), 0)).where(ActividadEvaluativa.id_seccion == id_seccion))
        if Decimal(str(total)) + weight > 100:
            raise ValueError("La suma de ponderaciones no puede superar 100.")
        item = ActividadEvaluativa(
            id_seccion=id_seccion, tipo=activity_type, nombre=name,
            ponderacion=weight, fecha_entrega=due_at,
        )
        session.add(item)
        session.flush()
        return item.id_actividad
    try:
        return _execute(db_session, save)
    except IntegrityError as exc:
        raise ValueError("La actividad no cumple las restricciones de integridad.") from exc


def update_activity(id_actividad: int, data: dict[str, Any], db_session: Session | None = None) -> None:
    activity_type, name, weight, due_at = _activity_values(data)

    def save(session: Session) -> None:
        item = session.get(ActividadEvaluativa, id_actividad)
        if item is None:
            raise ValueError("La actividad no existe.")
        total = session.scalar(select(func.coalesce(func.sum(
            ActividadEvaluativa.ponderacion
        ), 0)).where(
            ActividadEvaluativa.id_seccion == item.id_seccion,
            ActividadEvaluativa.id_actividad != id_actividad,
        ))
        if Decimal(str(total)) + weight > 100:
            raise ValueError("La suma de ponderaciones no puede superar 100.")
        item.tipo, item.nombre, item.ponderacion, item.fecha_entrega = (
            activity_type, name, weight, due_at
        )
        session.flush()
    _execute(db_session, save)


def delete_activity(id_actividad: int, db_session: Session | None = None) -> None:
    def remove(session: Session) -> None:
        item = session.get(ActividadEvaluativa, id_actividad)
        if item is None:
            raise ValueError("La actividad no existe.")
        if session.scalar(select(func.count()).select_from(NotaActividad).where(
            NotaActividad.id_actividad == id_actividad
        )):
            raise ValueError("No se puede eliminar una actividad con notas registradas.")
        session.delete(item)
        session.flush()
    _execute(db_session, remove)


def section_grade_rows(id_seccion: int, db_session: Session | None = None):
    def read(session: Session):
        rows = session.execute(select(
            Asignacion.id_asignacion, Asignacion.id_estudiante,
            ActividadEvaluativa.id_actividad, ActividadEvaluativa.nombre,
            ActividadEvaluativa.ponderacion, NotaActividad.nota_obtenida,
        ).join(
            ActividadEvaluativa,
            ActividadEvaluativa.id_seccion == Asignacion.id_seccion,
        ).outerjoin(
            NotaActividad,
            (NotaActividad.id_asignacion == Asignacion.id_asignacion)
            & (NotaActividad.id_actividad == ActividadEvaluativa.id_actividad),
        ).where(Asignacion.id_seccion == id_seccion).order_by(
            Asignacion.id_estudiante, ActividadEvaluativa.id_actividad
        ))
        result = []
        accumulated: dict[int, Decimal] = {}
        for row in rows:
            item = dict(row._mapping)
            assignment_id = item["id_asignacion"]
            accumulated[assignment_id] = accumulated.get(
                assignment_id, Decimal("0")
            ) + (item["nota_obtenida"] or Decimal("0"))
            item["zona_acumulada"] = accumulated[assignment_id]
            result.append(item)
        return result
    return _execute(db_session, read)


def save_grade(id_asignacion: int, id_actividad: int, nota: Any, db_session: Session | None = None) -> None:
    try:
        value = Decimal(str(nota))
    except (TypeError, ValueError) as exc:
        raise ValueError("La nota debe ser numérica.") from exc
    if value < 0 or value > 100:
        raise ValueError("La nota debe estar entre 0 y 100.")

    def save(session: Session) -> None:
        assignment = session.get(Asignacion, id_asignacion)
        activity = session.get(ActividadEvaluativa, id_actividad)
        if assignment is None or activity is None:
            raise ValueError("La asignación o actividad no existe.")
        if assignment.id_seccion != activity.id_seccion:
            raise ValueError("La asignación y la actividad no pertenecen a la misma sección.")
        if value > activity.ponderacion:
            raise ValueError(
                "La nota no puede superar la ponderación de la actividad."
            )
        grade = session.get(NotaActividad, {
            "id_asignacion": id_asignacion, "id_actividad": id_actividad
        })
        if grade is None:
            session.add(NotaActividad(
                id_asignacion=id_asignacion, id_actividad=id_actividad,
                nota_obtenida=value,
            ))
        else:
            grade.nota_obtenida = value
        session.flush()
    try:
        _execute(db_session, save)
    except IntegrityError as exc:
        raise ValueError("No fue posible registrar la nota.") from exc


def create_class_session(id_seccion: int, data: dict[str, Any], db_session: Session | None = None) -> int:
    when = _parse_datetime(data["fecha"])

    def save(session: Session) -> int:
        if session.get(Seccion, id_seccion) is None:
            raise ValueError("La sección no existe.")
        item = SesionClase(
            id_seccion=id_seccion, fecha=when,
            tema=(data.get("tema") or "").strip() or None,
        )
        session.add(item)
        session.flush()
        return item.id_sesion
    return _execute(db_session, save)


def list_class_sessions(id_seccion: int, db_session: Session | None = None):
    return _execute(db_session, lambda session: list(session.scalars(
        select(SesionClase).where(SesionClase.id_seccion == id_seccion)
        .order_by(SesionClase.fecha)
    )))


def save_attendance(id_asignacion: int, id_sesion: int, estado: str, db_session: Session | None = None) -> None:
    status = str(estado).strip().upper()
    if status not in ALLOWED_ATTENDANCE:
        raise ValueError("El estado de asistencia no es válido.")

    def save(session: Session) -> None:
        assignment = session.get(Asignacion, id_asignacion)
        class_session = session.get(SesionClase, id_sesion)
        if assignment is None or class_session is None:
            raise ValueError("La asignación o sesión no existe.")
        if assignment.id_seccion != class_session.id_seccion:
            raise ValueError("La asignación y sesión no pertenecen a la misma sección.")
        item = session.get(Asistencia, {
            "id_asignacion": id_asignacion, "id_sesion": id_sesion
        })
        if item is None:
            session.add(Asistencia(
                id_asignacion=id_asignacion, id_sesion=id_sesion, estado=status
            ))
        else:
            item.estado = status
        session.flush()
    _execute(db_session, save)


def attendance_summary(id_seccion: int, db_session: Session | None = None):
    def read(session: Session):
        rows = session.execute(select(
            Asignacion.id_asignacion, Asignacion.id_estudiante,
            func.count(SesionClase.id_sesion).label("sesiones"),
            func.sum(case(
                (Asistencia.estado.in_(("PRESENTE", "TARDE", "JUSTIFICADA")), 1),
                else_=0,
            )).label("asistidas"),
        ).outerjoin(SesionClase, SesionClase.id_seccion == Asignacion.id_seccion)
        .outerjoin(Asistencia, (
            Asistencia.id_asignacion == Asignacion.id_asignacion
        ) & (Asistencia.id_sesion == SesionClase.id_sesion))
        .where(Asignacion.id_seccion == id_seccion)
        .group_by(Asignacion.id_asignacion, Asignacion.id_estudiante))
        result = []
        for row in rows:
            sessions = row.sesiones or 0
            attended = row.asistidas or 0
            result.append({
                **dict(row._mapping),
                "porcentaje": attended * 100 / sessions if sessions else 0,
                "cumple_minimo": bool(sessions and attended * 100 / sessions >= 80),
            })
        return result
    return _execute(db_session, read)


def attendance_entries(id_seccion: int, db_session: Session | None = None):
    def read(session: Session):
        rows = session.execute(select(
            Asignacion.id_asignacion,
            Asignacion.id_estudiante,
            SesionClase.id_sesion,
            SesionClase.fecha,
            Asistencia.estado,
        ).join(
            SesionClase, SesionClase.id_seccion == Asignacion.id_seccion
        ).outerjoin(
            Asistencia,
            (Asistencia.id_asignacion == Asignacion.id_asignacion)
            & (Asistencia.id_sesion == SesionClase.id_sesion),
        ).where(Asignacion.id_seccion == id_seccion).order_by(
            SesionClase.fecha, Asignacion.id_estudiante
        ))
        return [dict(row._mapping) for row in rows]
    return _execute(db_session, read)
