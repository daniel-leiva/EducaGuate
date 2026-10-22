import uuid
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.academic import Curso, Estudiante
from app.models.evaluation import ActaSeccion, DetalleActa
from app.models.financial import Certificacion
from app.models.operations import Asignacion, PeriodoAcademico, Seccion
from app.services import solvencia_service
from app.services.quota_service import _get_session

ESTADOS_CERTIFICACION = ("EMITIDA", "ANULADA")


def _validate_tipo(value: Any) -> str:
    tipo = (value or "").strip()
    if not tipo:
        raise ValueError("El tipo de certificación es obligatorio.")
    if len(tipo) > 50:
        raise ValueError("El tipo de certificación no puede superar 50 caracteres.")
    return tipo


def _generar_credenciales() -> tuple[str, str]:
    """Genera código de verificación y token QR únicos (columnas UNIQUE del DDL)."""
    codigo = f"CERT-{uuid.uuid4().hex[:12].upper()}"
    token = f"EG-CERT-{uuid.uuid4().hex}"
    return codigo, token


def list_certificaciones(
    id_estudiante: int | None = None,
    estado: str | None = None,
    db_session: Session | None = None,
) -> list[dict[str, Any]]:
    """Listado de certificaciones con datos del estudiante; filtros opcionales."""
    if estado is not None and estado not in ESTADOS_CERTIFICACION:
        raise ValueError("El estado de certificación indicado no es válido.")

    session, should_close = _get_session(db_session)
    try:
        stmt = (
            select(Certificacion, Estudiante)
            .join(Estudiante, Estudiante.id_estudiante == Certificacion.id_estudiante)
            .order_by(Certificacion.fecha_emision.desc(), Certificacion.id_certificacion.desc())
        )
        if id_estudiante is not None:
            stmt = stmt.where(Certificacion.id_estudiante == id_estudiante)
        if estado is not None:
            stmt = stmt.where(Certificacion.estado == estado)
        rows = session.execute(stmt).all()
        return [
            {
                "certificacion": cert,
                "id_certificacion": cert.id_certificacion,
                "id_estudiante": cert.id_estudiante,
                "tipo": cert.tipo,
                "fecha_emision": cert.fecha_emision,
                "codigo_verificacion": cert.codigo_verificacion,
                "token_qr": cert.token_qr,
                "estado": cert.estado,
                "carne": estudiante.carne,
                "estudiante": f"{estudiante.nombres} {estudiante.apellidos}",
            }
            for cert, estudiante in rows
        ]
    finally:
        if should_close:
            session.close()


def get_certificacion(
    id_certificacion: int, db_session: Session | None = None
) -> Certificacion:
    session, should_close = _get_session(db_session)
    try:
        cert = session.get(Certificacion, id_certificacion)
        if cert is None:
            raise ValueError("La certificación solicitada no existe.")
        return cert
    finally:
        if should_close:
            session.close()


def get_certificacion_por_token(
    token: str, db_session: Session | None = None
) -> Certificacion | None:
    """Busca una certificación por su token QR o por su código de verificación.

    Devuelve ``None`` cuando no hay coincidencias: la verificación pública
    distingue así el documento "no encontrado" del documento "anulado".
    """
    codigo = (token or "").strip().upper()
    if not codigo:
        return None
    session, should_close = _get_session(db_session)
    try:
        return session.scalar(
            select(Certificacion).where(
                or_(
                    func.upper(Certificacion.token_qr) == codigo,
                    func.upper(Certificacion.codigo_verificacion) == codigo,
                )
            )
        )
    finally:
        if should_close:
            session.close()


def list_cursos_aprobados(
    id_estudiante: int, db_session: Session | None = None
) -> list[dict[str, Any]]:
    """Cursos **aprobados** del estudiante según las actas ya cerradas.

    Se derivan de ``DETALLE_ACTA``/``ACTA_SECCION`` porque la tabla
    ``CERTIFICACION`` no tiene columnas de curso. Solo se consideran actas en
    estado ``CERRADA`` y detalles con ``estado_resultado = 'APROBADO'``.
    """
    session, should_close = _get_session(db_session)
    try:
        stmt = (
            select(
                Curso.codigo,
                Curso.nombre,
                PeriodoAcademico.anio,
                PeriodoAcademico.ciclo,
                DetalleActa.nota_final,
                DetalleActa.estado_resultado,
            )
            .select_from(DetalleActa)
            .join(ActaSeccion, ActaSeccion.id_acta == DetalleActa.id_acta)
            .join(Asignacion, Asignacion.id_asignacion == DetalleActa.id_asignacion)
            .join(Seccion, Seccion.id_seccion == Asignacion.id_seccion)
            .join(Curso, Curso.id_curso == Seccion.id_curso)
            .join(
                PeriodoAcademico,
                PeriodoAcademico.id_periodo == Seccion.id_periodo,
            )
            .where(
                Asignacion.id_estudiante == id_estudiante,
                ActaSeccion.estado == "CERRADA",
                DetalleActa.estado_resultado == "APROBADO",
            )
            .order_by(
                PeriodoAcademico.anio,
                PeriodoAcademico.ciclo,
                Curso.codigo,
            )
        )
        rows = session.execute(stmt).all()
        return [
            {
                "codigo_asignatura": row.codigo,
                "nombre_curso": row.nombre,
                "anio": int(row.anio),
                "ciclo": str(row.ciclo),
                "periodo_display": f"{row.anio} — Ciclo {row.ciclo}",
                "nota_final": float(row.nota_final) if row.nota_final is not None else 0.0,
                "estado_resultado": str(row.estado_resultado).upper(),
            }
            for row in rows
        ]
    finally:
        if should_close:
            session.close()


def create_certificacion(
    id_estudiante: int, data: dict[str, Any], db_session: Session | None = None
) -> int:
    """
    Emite una certificación EMITIDA para un estudiante existente y solvente.

    El requisito funcional exige que el estudiante esté al día en sus cuotas
    para solicitar certificaciones académicas. Se reutiliza la lógica oficial
    de ``solvencia_service.get_solvencia_estudiante`` (estado SOLVENTE/INSOLVENTE
    derivado de cuotas no anuladas). El DDL no tiene esa restricción, por lo
    que la validación vive en la capa de servicio.
    """
    session, should_close = _get_session(db_session)
    try:
        if not id_estudiante:
            raise ValueError("El estudiante de la certificación es obligatorio.")
        if session.get(Estudiante, id_estudiante) is None:
            raise ValueError("El estudiante indicado no existe.")

        situacion = solvencia_service.get_solvencia_estudiante(
            id_estudiante, db_session=session
        )
        if situacion["estado_solvencia"] != "SOLVENTE":
            raise ValueError(
                "No se puede emitir la certificación: el estudiante tiene "
                f"Q{situacion['deuda_vencida']} de cuotas vencidas sin pagar. "
                "Regularice su situación financiera e intente nuevamente."
            )

        tipo = _validate_tipo(data.get("tipo"))
        codigo, token = _generar_credenciales()

        cert = Certificacion(
            id_estudiante=id_estudiante,
            tipo=tipo,
            codigo_verificacion=codigo,
            token_qr=token,
            estado="EMITIDA",
        )
        session.add(cert)
        session.flush()
        if should_close:
            session.commit()
        return cert.id_certificacion
    except IntegrityError as exc:
        session.rollback()
        raise ValueError(
            "No se pudo emitir la certificación por restricciones del DDL."
        ) from exc
    finally:
        if should_close:
            session.close()


def anular_certificacion(
    id_certificacion: int, db_session: Session | None = None
) -> Certificacion:
    """Cancela controladamente una certificación EMITIDA (EMITIDA -> ANULADA; sin reversa)."""
    session, should_close = _get_session(db_session)
    try:
        cert = session.get(Certificacion, id_certificacion)
        if cert is None:
            raise ValueError("La certificación solicitada no existe.")
        if cert.estado != "EMITIDA":
            raise ValueError("Solo certificaciones emitidas pueden anularse.")
        cert.estado = "ANULADA"
        session.flush()
        if should_close:
            session.commit()
        return cert
    finally:
        if should_close:
            session.close()
