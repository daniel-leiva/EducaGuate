"""Servicio de actas de sección.

El cierre de un acta es definitivo: una vez en estado ``CERRADA`` el acta no
puede modificarse, reabrirse ni eliminarse, y las notas de su sección quedan
bloqueadas. Esa regla ya está garantizada en base de datos por los triggers
``trg_acta_cierre_definitivo``, ``trg_nota_bloqueo_acta`` y
``trg_detalle_bloqueo_acta``; este servicio aplica la misma lógica antes de
intentar el cierre para poder explicar el bloqueo en español y para que el
proceso sea atómico.
"""

import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Callable

from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db_session
from app.errors import CHECK_CONSTRAINT_MESSAGES, TRIGGER_BUSINESS_MESSAGES, UNIQUE_CONSTRAINT_MESSAGES
from app.models.academic import Estudiante
from app.models.evaluation import (
    ActividadEvaluativa,
    ActaSeccion,
    Asistencia,
    DetalleActa,
    NotaActividad,
    SesionClase,
)
from app.models.operations import Asignacion, Seccion

# Regla oficial de aprobación: nota mínima 61 y asistencia mínima 80 %.
NOTA_MINIMA_APROBACION = Decimal("61")
ASISTENCIA_MINIMA_APROBACION = Decimal("80")
ESTADO_APROBADO = "APROBADO"
ESTADO_REPROBADO = "REPROBADO"
ESTADO_ACTA_ABIERTA = "ABIERTA"
ESTADO_ACTA_CERRADA = "CERRADA"
# Asistencias que cuentan como asistencia (mismo criterio que attendance_summary).
ASISTENCIAS_CONTABILIZADAS = ("PRESENTE", "TARDE", "JUSTIFICADA")
# Tolerancia del trigger trg_acta_cierre_definitivo al comparar ponderaciones.
TOLERANCIA_PONDERACION = Decimal("0.001")


def _execute(db_session: Session | None, callback: Callable[[Session], Any]) -> Any:
    if db_session is not None:
        return callback(db_session)
    with get_db_session() as session:
        return callback(session)


def _decimal(value: Any, mensaje: str) -> Decimal:
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(mensaje) from exc


def _codigo_ora(exc: Exception) -> str | None:
    match = re.search(r"ORA-(20\d{3})", str(exc))
    return match.group(1) if match else None


def _mensaje_db(exc: Exception) -> str:
    """Traduce un error de base de datos reutilizando el catálogo centralizado."""
    codigo = _codigo_ora(exc)
    if codigo and codigo in TRIGGER_BUSINESS_MESSAGES:
        return TRIGGER_BUSINESS_MESSAGES[codigo]
    texto = str(exc)
    for nombre, mensaje in UNIQUE_CONSTRAINT_MESSAGES.items():
        if nombre in texto:
            return mensaje
    for nombre, mensaje in CHECK_CONSTRAINT_MESSAGES.items():
        if nombre in texto:
            return mensaje
    return "No fue posible completar la operación sobre el acta."


def calcular_estado_resultado(nota_final: Any, porcentaje_asistencia: Any) -> str:
    """Misma regla que aplica el trigger trg_detalle_valida_contexto."""
    nota = _decimal(nota_final, "La nota final debe ser numérica.")
    asistencia = _decimal(porcentaje_asistencia, "El porcentaje de asistencia debe ser numérico.")
    if nota >= NOTA_MINIMA_APROBACION and asistencia >= ASISTENCIA_MINIMA_APROBACION:
        return ESTADO_APROBADO
    return ESTADO_REPROBADO


def _filas_asignacion(
    session: Session, id_seccion: int, id_acta: int | None
) -> list[dict[str, Any]]:
    """Asignaciones no anuladas de la sección con zona, asistencia y detalle."""
    rows = session.execute(
        select(
            Asignacion.id_asignacion,
            Asignacion.estado.label("estado_asignacion"),
            Estudiante.carne,
            Estudiante.nombres,
            Estudiante.apellidos,
            func.coalesce(func.sum(NotaActividad.nota_obtenida), 0).label("zona"),
        ).join(
            Estudiante, Estudiante.id_estudiante == Asignacion.id_estudiante,
        ).outerjoin(
            NotaActividad, NotaActividad.id_asignacion == Asignacion.id_asignacion,
        ).where(
            Asignacion.id_seccion == id_seccion,
            Asignacion.estado != "ANULADA",
        ).group_by(
            Asignacion.id_asignacion, Asignacion.estado,
            Estudiante.carne, Estudiante.nombres, Estudiante.apellidos,
        ).order_by(Estudiante.apellidos, Estudiante.nombres)
    ).all()

    total_sesiones = session.scalar(
        select(func.count()).select_from(SesionClase).where(
            SesionClase.id_seccion == id_seccion
        )
    ) or 0
    estados = session.execute(
        select(Asistencia.id_asignacion, Asistencia.estado)
        .join(SesionClase, SesionClase.id_sesion == Asistencia.id_sesion)
        .where(SesionClase.id_seccion == id_seccion)
    ).all()
    por_asignacion: dict[int, list[str]] = {}
    for id_asignacion, estado in estados:
        por_asignacion.setdefault(id_asignacion, []).append(estado)

    detalles: dict[int, DetalleActa] = {}
    if id_acta is not None:
        for detalle in session.scalars(
            select(DetalleActa).where(DetalleActa.id_acta == id_acta)
        ):
            detalles[detalle.id_asignacion] = detalle

    filas = []
    for row in rows:
        registradas = por_asignacion.get(row.id_asignacion, [])
        asistidas = sum(1 for estado in registradas if estado in ASISTENCIAS_CONTABILIZADAS)
        porcentaje = round(asistidas * 100 / total_sesiones, 2) if total_sesiones else 0.0
        detalle = detalles.get(row.id_asignacion)
        filas.append({
            "id_asignacion": row.id_asignacion,
            "carne": row.carne,
            "estudiante_nombre": f"{row.nombres} {row.apellidos}",
            "estado_asignacion": row.estado_asignacion,
            "zona": Decimal(str(row.zona or 0)),
            "sesiones": total_sesiones,
            "asistidas": asistidas,
            "porcentaje_calculado": porcentaje,
            "tiene_detalle": detalle is not None,
            "nota_final": None if detalle is None else Decimal(str(detalle.nota_final)),
            "porcentaje_asistencia": (
                None if detalle is None else Decimal(str(detalle.porcentaje_asistencia))
            ),
            "estado_resultado": None if detalle is None else detalle.estado_resultado,
        })
    return filas


def _payload(session: Session, seccion: Seccion, acta: ActaSeccion | None) -> dict[str, Any]:
    ponderacion_total = session.scalar(
        select(func.coalesce(func.sum(ActividadEvaluativa.ponderacion), 0)).where(
            ActividadEvaluativa.id_seccion == seccion.id_seccion
        )
    ) or Decimal("0")
    filas = _filas_asignacion(
        session, seccion.id_seccion, None if acta is None else acta.id_acta
    )
    pendientes = [fila for fila in filas if not fila["tiene_detalle"]]

    bloqueos: list[str] = []
    if acta is None:
        bloqueos.append("La sección todavía no tiene acta: debe crearla antes de cerrarla.")
    else:
        if abs(Decimal(str(ponderacion_total)) - 100) > TOLERANCIA_PONDERACION:
            bloqueos.append(
                "Las ponderaciones de las actividades de la sección deben sumar 100 puntos "
                f"(actual: {ponderacion_total})."
            )
        if pendientes:
            bloqueos.append(
                f"Falta registrar el detalle de {len(pendientes)} asignación(es) no anulada(s)."
            )

    return {
        "seccion": {
            "id_seccion": seccion.id_seccion,
            "codigo": seccion.codigo,
            "curso": seccion.curso.nombre if seccion.curso else "",
            "periodo": (
                f"{seccion.periodo.anio} / {seccion.periodo.ciclo}" if seccion.periodo else ""
            ),
            "estado": seccion.estado,
        },
        "acta": None if acta is None else {
            "id_acta": acta.id_acta,
            "estado": acta.estado,
            "fecha_cierre": acta.fecha_cierre,
        },
        "estado_acta": "SIN_ACTA" if acta is None else acta.estado,
        "ponderacion_total": Decimal(str(ponderacion_total)),
        "filas": filas,
        "pendientes": len(pendientes),
        "bloqueos": bloqueos,
        "puede_cerrar": bool(acta is not None and acta.estado == ESTADO_ACTA_ABIERTA and not bloqueos),
    }


def consultar_acta(id_seccion: int, db_session: Session | None = None) -> dict[str, Any]:
    """Estado del acta de la sección y detalle por asignación."""
    def read(session: Session) -> dict[str, Any]:
        seccion = session.get(Seccion, id_seccion)
        if seccion is None:
            raise ValueError("La sección no existe.")
        acta = session.scalar(
            select(ActaSeccion).where(ActaSeccion.id_seccion == id_seccion)
        )
        return _payload(session, seccion, acta)
    return _execute(db_session, read)


def preparar_acta(id_seccion: int, db_session: Session | None = None) -> dict[str, Any]:
    """Crea el acta en estado ABIERTA si la sección todavía no tiene una."""
    def save(session: Session) -> dict[str, Any]:
        seccion = session.get(Seccion, id_seccion)
        if seccion is None:
            raise ValueError("La sección no existe.")
        acta = session.scalar(
            select(ActaSeccion).where(ActaSeccion.id_seccion == id_seccion)
        )
        if acta is None:
            acta = ActaSeccion(
                id_seccion=id_seccion, estado=ESTADO_ACTA_ABIERTA, fecha_cierre=None
            )
            session.add(acta)
            session.flush()
        return _payload(session, seccion, acta)
    try:
        return _execute(db_session, save)
    except IntegrityError as exc:
        raise ValueError("La sección ya tiene un acta registrada.") from exc


def guardar_detalle(
    id_asignacion: int,
    nota_final: Any,
    porcentaje_asistencia: Any,
    db_session: Session | None = None,
) -> None:
    """Registra o actualiza el detalle oficial de una asignación del acta."""
    nota = _decimal(nota_final, "La nota final debe ser numérica.")
    asistencia = _decimal(
        porcentaje_asistencia, "El porcentaje de asistencia debe ser numérico."
    )
    if nota < 0 or nota > 100:
        raise ValueError("La nota final debe estar entre 0 y 100.")
    if asistencia < 0 or asistencia > 100:
        raise ValueError("El porcentaje de asistencia debe estar entre 0 y 100.")

    def save(session: Session) -> None:
        asignacion = session.get(Asignacion, id_asignacion)
        if asignacion is None:
            raise ValueError("La asignación no existe.")
        if asignacion.estado == "ANULADA":
            raise ValueError(
                "No se puede registrar el detalle de una asignación anulada."
            )
        acta = session.scalar(
            select(ActaSeccion).where(ActaSeccion.id_seccion == asignacion.id_seccion)
        )
        if acta is None:
            raise ValueError(
                "La sección no tiene acta: debe crearla antes de registrar el detalle."
            )
        if acta.estado == ESTADO_ACTA_CERRADA:
            raise ValueError(TRIGGER_BUSINESS_MESSAGES["20008"])
        estado = calcular_estado_resultado(nota, asistencia)
        detalle = session.get(DetalleActa, {"id_asignacion": id_asignacion})
        if detalle is None:
            session.add(DetalleActa(
                id_asignacion=id_asignacion, id_acta=acta.id_acta,
                nota_final=nota, porcentaje_asistencia=asistencia,
                estado_resultado=estado,
            ))
        else:
            detalle.id_acta = acta.id_acta
            detalle.nota_final = nota
            detalle.porcentaje_asistencia = asistencia
            detalle.estado_resultado = estado
        session.flush()
    try:
        _execute(db_session, save)
    except DBAPIError as exc:
        raise ValueError(_mensaje_db(exc)) from exc


def cerrar_acta(id_seccion: int, db_session: Session | None = None) -> dict[str, Any]:
    """Cierra el acta de forma definitiva. Si algo falla, no queda nada a medias."""
    def save(session: Session) -> dict[str, Any]:
        acta = session.scalar(
            select(ActaSeccion).where(ActaSeccion.id_seccion == id_seccion)
        )
        if acta is None:
            raise ValueError("La sección no tiene acta: debe crearla antes de cerrarla.")
        if acta.estado == ESTADO_ACTA_CERRADA:
            raise ValueError(TRIGGER_BUSINESS_MESSAGES["20011"])
        seccion = session.get(Seccion, id_seccion)
        payload = _payload(session, seccion, acta)
        if payload["bloqueos"]:
            raise ValueError(payload["bloqueos"][0])
        acta.estado = ESTADO_ACTA_CERRADA
        acta.fecha_cierre = datetime.utcnow()
        session.flush()
        payload = _payload(session, seccion, acta)
        payload["acta"] = {
            "id_acta": acta.id_acta,
            "estado": acta.estado,
            "fecha_cierre": acta.fecha_cierre,
        }
        payload["estado_acta"] = acta.estado
        payload["puede_cerrar"] = False
        return payload
    try:
        return _execute(db_session, save)
    except DBAPIError as exc:
        raise ValueError(_mensaje_db(exc)) from exc
