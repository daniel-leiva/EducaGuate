"""Reporte de inasistencias y zona de riesgo (HU-EDU-03).

Definiciones deterministas y auditables del reporte:

* **Primera mitad del ciclo**: punto medio del periodo académico,
  ``fecha_inicio + TRUNC((fecha_fin - fecha_inicio) / 2)``. Se cuentan las
  actividades evaluativas con ``fecha_entrega <= punto medio`` y las sesiones de
  clase con ``fecha <= punto medio`` (el punto medio es el inicio de ese día).
* **Zona de la primera mitad**: suma de las notas de las actividades evaluativas
  de la sección cuya entrega no supera el punto medio.
* **Criterio de riesgo**: ``zona < 31`` puntos. Una zona de 31 puntos **no** es
  riesgo.
* **Inasistencias registradas**: cantidad de registros de asistencia en estado
  ``AUSENTE`` de las sesiones de la primera mitad.
* **Porcentaje de asistencia correspondiente**: ``PRESENTE|TARDE|JUSTIFICADA``
  sobre las sesiones de la primera mitad. ``has_sesiones`` distingue "todavía
  no hay sesiones" de un 0 % real (mismo patrón que
  ``evaluation_service.attendance_summary``).
"""

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any, Callable

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.database import get_db_read_session
from app.models.academic import (
    CarreraPrograma,
    Curso,
    Estudiante,
    EstudiantePensum,
    Pensum,
)
from app.models.evaluation import ActividadEvaluativa, Asistencia, NotaActividad, SesionClase
from app.models.operations import Asignacion, PeriodoAcademico, Seccion

# Umbral oficial de riesgo: la zona debe ser **menor** que 31 puntos.
UMBRAL_ZONA_RIESGO = Decimal("31")
# Asistencias que cuentan como asistencia (mismo criterio que attendance_summary).
ASISTENCIAS_CONTABILIZADAS = ("PRESENTE", "TARDE", "JUSTIFICADA")


def _execute(db_session: Session | None, callback: Callable[[Session], Any]) -> Any:
    if db_session is not None:
        return callback(db_session)
    with get_db_read_session() as session:
        return callback(session)


def punto_medio_periodo(periodo: PeriodoAcademico) -> date:
    """Punto medio del ciclo: ``fecha_inicio + TRUNC((fecha_fin - fecha_inicio) / 2)``."""
    dias = (periodo.fecha_fin - periodo.fecha_inicio).days
    return periodo.fecha_inicio + timedelta(days=dias // 2)


def _carrera_activa_subquery():
    """Carrera del pensum activo del estudiante (el vigente más nuevo si hay varios)."""
    return (
        select(CarreraPrograma.id_programa)
        .join(Pensum, Pensum.id_programa == CarreraPrograma.id_programa)
        .join(EstudiantePensum, EstudiantePensum.id_pensum == Pensum.id_pensum)
        .where(
            EstudiantePensum.id_estudiante == Estudiante.id_estudiante,
            EstudiantePensum.estado == "ACTIVO",
        )
        .order_by(Pensum.anio_vigencia.desc())
        .limit(1)
        .scalar_subquery()
    )


def _carrera_nombre_subquery():
    return (
        select(CarreraPrograma.nombre)
        .join(Pensum, Pensum.id_programa == CarreraPrograma.id_programa)
        .join(EstudiantePensum, EstudiantePensum.id_pensum == Pensum.id_pensum)
        .where(
            EstudiantePensum.id_estudiante == Estudiante.id_estudiante,
            EstudiantePensum.estado == "ACTIVO",
        )
        .order_by(Pensum.anio_vigencia.desc())
        .limit(1)
        .scalar_subquery()
    )


def _resolver_periodo(session: Session, id_periodo: int | None) -> PeriodoAcademico | None:
    """Periodo del reporte: el indicado, el activo o el más reciente."""
    if id_periodo:
        return session.get(PeriodoAcademico, id_periodo)
    activo = session.scalar(
        select(PeriodoAcademico)
        .where(PeriodoAcademico.estado == "ACTIVO")
        .order_by(PeriodoAcademico.fecha_inicio.desc())
        .limit(1)
    )
    if activo is not None:
        return activo
    return session.scalar(
        select(PeriodoAcademico).order_by(PeriodoAcademico.fecha_inicio.desc()).limit(1)
    )


def _payload_vacio(mensaje: str = "", solo_riesgo: bool = True) -> dict[str, Any]:
    return {
        "periodo": None,
        "punto_medio": None,
        "umbral": UMBRAL_ZONA_RIESGO,
        "filas": [],
        "mensaje": mensaje,
        "solo_riesgo": solo_riesgo,
    }


def reporte_riesgo(
    id_periodo: int | None = None,
    id_carrera: int | None = None,
    id_seccion: int | None = None,
    solo_riesgo: bool = True,
    db_session: Session | None = None,
) -> dict[str, Any]:
    """Zona de la primera mitad, inasistencias y asistencia de cada estudiante.

    ``solo_riesgo`` mantiene únicamente a los estudiantes cuya zona de la
    primera mitad es **menor** que ``UMBRAL_ZONA_RIESGO``.
    """
    def read(session: Session) -> dict[str, Any]:
        periodo = _resolver_periodo(session, id_periodo)
        if periodo is None:
            return _payload_vacio("No hay períodos académicos registrados.")

        punto_medio = punto_medio_periodo(periodo)
        corte = datetime.combine(punto_medio, time.min)

        stmt = (
            select(
                Asignacion.id_asignacion,
                Estudiante.carne,
                Estudiante.nombres,
                Estudiante.apellidos,
                Seccion.id_seccion,
                Seccion.codigo.label("seccion_codigo"),
                Seccion.id_curso,
                _carrera_nombre_subquery().label("carrera"),
            )
            .join(Estudiante, Estudiante.id_estudiante == Asignacion.id_estudiante)
            .join(Seccion, Seccion.id_seccion == Asignacion.id_seccion)
            .where(
                Seccion.id_periodo == periodo.id_periodo,
                Asignacion.estado != "ANULADA",
            )
        )
        if id_carrera:
            stmt = stmt.where(_carrera_activa_subquery() == id_carrera)
        if id_seccion:
            stmt = stmt.where(Seccion.id_seccion == id_seccion)
        base = session.execute(stmt).all()

        if not base:
            return {
                "periodo": periodo,
                "punto_medio": punto_medio,
                "umbral": UMBRAL_ZONA_RIESGO,
                "filas": [],
                "mensaje": "",
                "solo_riesgo": solo_riesgo,
            }

        id_asignaciones = [row.id_asignacion for row in base]
        id_secciones = list({row.id_seccion for row in base})
        id_cursos = list({row.id_curso for row in base})

        zonas = dict(session.execute(
            select(
                NotaActividad.id_asignacion,
                func.coalesce(func.sum(NotaActividad.nota_obtenida), 0),
            ).join(
                ActividadEvaluativa,
                ActividadEvaluativa.id_actividad == NotaActividad.id_actividad,
            ).where(
                NotaActividad.id_asignacion.in_(id_asignaciones),
                ActividadEvaluativa.id_seccion.in_(id_secciones),
                ActividadEvaluativa.fecha_entrega <= corte,
            ).group_by(NotaActividad.id_asignacion)
        ).all())

        sesiones_por_seccion = dict(session.execute(
            select(SesionClase.id_seccion, func.count())
            .where(
                SesionClase.id_seccion.in_(id_secciones),
                SesionClase.fecha <= corte,
            ).group_by(SesionClase.id_seccion)
        ).all())

        asistencia = {
            row.id_asignacion: (int(row.ausentes or 0), int(row.asistidas or 0))
            for row in session.execute(
                select(
                    Asistencia.id_asignacion,
                    func.sum(case((Asistencia.estado == "AUSENTE", 1), else_=0)).label("ausentes"),
                    func.sum(case(
                        (Asistencia.estado.in_(ASISTENCIAS_CONTABILIZADAS), 1), else_=0
                    )).label("asistidas"),
                ).join(
                    SesionClase, SesionClase.id_sesion == Asistencia.id_sesion
                ).where(
                    Asistencia.id_asignacion.in_(id_asignaciones),
                    SesionClase.id_seccion.in_(id_secciones),
                    SesionClase.fecha <= corte,
                ).group_by(Asistencia.id_asignacion)
            ).all()
        }

        nombres_curso = dict(session.execute(
            select(Curso.id_curso, Curso.nombre).where(Curso.id_curso.in_(id_cursos))
        ).all())

        filas: list[dict[str, Any]] = []
        for row in base:
            zona = Decimal(str(zonas.get(row.id_asignacion, 0) or 0))
            sesiones = sesiones_por_seccion.get(row.id_seccion, 0) or 0
            ausentes, asistidas = asistencia.get(row.id_asignacion, (0, 0))
            porcentaje = round(asistidas * 100 / sesiones, 2) if sesiones else 0.0
            filas.append({
                "id_asignacion": row.id_asignacion,
                "carne": row.carne,
                "estudiante_nombre": f"{row.nombres} {row.apellidos}",
                "carrera": row.carrera or "",
                "seccion_codigo": row.seccion_codigo,
                "curso": nombres_curso.get(row.id_curso, ""),
                "zona": zona,
                "inasistencias": ausentes,
                "porcentaje_asistencia": porcentaje,
                "has_sesiones": sesiones > 0,
                "sesiones": sesiones,
                "en_riesgo": zona < UMBRAL_ZONA_RIESGO,
            })

        filas.sort(key=lambda item: (item["zona"], item["estudiante_nombre"]))
        if solo_riesgo:
            filas = [fila for fila in filas if fila["en_riesgo"]]

        return {
            "periodo": periodo,
            "punto_medio": punto_medio,
            "umbral": UMBRAL_ZONA_RIESGO,
            "filas": filas,
            "mensaje": "",
            "solo_riesgo": solo_riesgo,
        }
    return _execute(db_session, read)
