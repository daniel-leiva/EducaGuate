from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.models.academic import Estudiante
from app.models.financial import Cuota, Pago
from app.services.quota_service import _get_session, _pagado_por_cuota

# Medios de pago admitidos (ck_pago_medio del DDL).
MEDIOS_PAGO = ("EFECTIVO", "TARJETA", "TRANSFERENCIA", "DEPOSITO", "OTRO")


def _parse_monto_pago(value: Any) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise ValueError("El monto del pago es obligatorio.")
    try:
        monto = Decimal(str(value).strip())
    except (InvalidOperation, ArithmeticError):
        raise ValueError("El monto del pago debe ser un número válido.")
    if monto <= 0:
        raise ValueError("El monto del pago debe ser mayor a cero.")
    return monto


def _validate_referencia(value: Any) -> str:
    referencia = (value or "").strip()
    if not referencia:
        raise ValueError("La referencia del pago es obligatoria.")
    if len(referencia) > 100:
        raise ValueError("La referencia del pago no puede superar 100 caracteres.")
    return referencia


def _validate_medio(value: Any) -> str:
    medio = (value or "").strip().upper()
    if medio not in MEDIOS_PAGO:
        raise ValueError("El medio de pago indicado no está permitido por el DDL.")
    return medio


def list_pagos(
    id_cuota: int | None = None,
    id_estudiante: int | None = None,
    db_session: Session | None = None,
) -> list[dict[str, Any]]:
    """Historial de pagos con datos de su cuota y estudiante; filtros opcionales."""
    session, should_close = _get_session(db_session)
    try:
        stmt = (
            select(Pago, Cuota, Estudiante)
            .join(Cuota, Cuota.id_cuota == Pago.id_cuota)
            .join(Estudiante, Estudiante.id_estudiante == Cuota.id_estudiante)
            .order_by(Pago.fecha.desc(), Pago.id_pago.desc())
        )
        if id_cuota is not None:
            stmt = stmt.where(Pago.id_cuota == id_cuota)
        if id_estudiante is not None:
            stmt = stmt.where(Cuota.id_estudiante == id_estudiante)
        rows = session.execute(stmt).all()
        return [
            {
                "pago": pago,
                "id_pago": pago.id_pago,
                "id_cuota": pago.id_cuota,
                "fecha": pago.fecha,
                "monto": Decimal(str(pago.monto)),
                "referencia": pago.referencia,
                "medio": pago.medio,
                "periodo_cobro": cuota.periodo_cobro,
                "monto_cuota": Decimal(str(cuota.monto)),
                "estado_cuota": cuota.estado,
                "id_estudiante": estudiante.id_estudiante,
                "carne": estudiante.carne,
                "estudiante": f"{estudiante.nombres} {estudiante.apellidos}",
            }
            for pago, cuota, estudiante in rows
        ]
    finally:
        if should_close:
            session.close()


def get_pago(id_pago: int, db_session: Session | None = None) -> Pago:
    session, should_close = _get_session(db_session)
    try:
        pago = session.get(Pago, id_pago)
        if pago is None:
            raise ValueError("El pago solicitado no existe.")
        return pago
    finally:
        if should_close:
            session.close()


def register_pago(
    id_cuota: int, data: dict[str, Any], db_session: Session | None = None
) -> int:
    """
    Registra un pago asociado a una cuota con integridad transaccional.

    Reglas oficiales aplicadas por servicio (el DDL no declara triggers financieros):
    - La cuota debe existir y no estar ANULADA ni saldada.
    - 0 < monto del pago <= saldo pendiente de la cuota (parciales admitidos por el modelo).
    - La referencia es única (uq_pago_referencia).
    - Al cubrir el monto total, la cuota pasa a PAGADA en la misma transacción.
    """
    session, should_close = _get_session(db_session)
    try:
        cuota = session.get(Cuota, id_cuota)
        if cuota is None:
            raise ValueError("La cuota indicada no existe.")
        if cuota.estado == "ANULADA":
            raise ValueError("No se pueden registrar pagos sobre una cuota anulada.")

        monto = _parse_monto_pago(data.get("monto"))
        referencia = _validate_referencia(data.get("referencia"))
        medio = _validate_medio(data.get("medio"))

        pagado = _pagado_por_cuota(session, id_cuota)
        saldo = Decimal(str(cuota.monto)) - pagado
        if saldo <= 0:
            raise ValueError("La cuota ya se encuentra saldada.")
        if monto > saldo:
            raise ValueError(
                f"El monto del pago ({monto}) excede el saldo pendiente de la cuota ({saldo})."
            )

        duplicado = session.execute(
            select(Pago.id_pago).where(Pago.referencia == referencia)
        ).scalar()
        if duplicado is not None:
            raise ValueError("La referencia del pago ya existe.")

        pago = Pago(
            id_cuota=id_cuota,
            monto=monto,
            referencia=referencia,
            medio=medio,
        )
        session.add(pago)
        session.flush()

        if pagado + monto >= Decimal(str(cuota.monto)):
            cuota.estado = "PAGADA"

        if should_close:
            session.commit()
        return pago.id_pago
    except IntegrityError as exc:
        session.rollback()
        raise ValueError(
            "No se pudo registrar el pago: referencia duplicada o restricción del DDL."
        ) from exc
    finally:
        if should_close:
            session.close()
