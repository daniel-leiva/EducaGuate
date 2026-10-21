import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.academic import Estudiante
from app.models.financial import Certificacion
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


def create_certificacion(
    id_estudiante: int, data: dict[str, Any], db_session: Session | None = None
) -> int:
    """
    Emite una certificación EMITIDA para un estudiante existente.
    El DDL no exige solvencia para emitir; no se agregan flujos de autorización
    ni firmas que no estén especificados.
    """
    session, should_close = _get_session(db_session)
    try:
        if not id_estudiante:
            raise ValueError("El estudiante de la certificación es obligatorio.")
        if session.get(Estudiante, id_estudiante) is None:
            raise ValueError("El estudiante indicado no existe.")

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
