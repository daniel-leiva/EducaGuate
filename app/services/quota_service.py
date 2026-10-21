import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.academic import Estudiante
from app.models.financial import Cuota, Pago

# Formato oficial de CUOTA.periodo_cobro (ck_cuota_periodo del DDL).
PERIODO_RE = re.compile(r"^[0-9]{4}-(0[1-9]|1[0-2])$")
ESTADOS_CUOTA = ("PENDIENTE", "PAGADA", "ANULADA")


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


def _parse_monto(value: Any) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise ValueError("El monto de la cuota es obligatorio.")
    try:
        monto = Decimal(str(value).strip())
    except (InvalidOperation, ArithmeticError):
        raise ValueError("El monto de la cuota debe ser un número válido.")
    if monto <= 0:
        raise ValueError("El monto de la cuota debe ser mayor a cero.")
    return monto


def _parse_fecha(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str) and value.strip():
        try:
            return date.fromisoformat(value.strip())
        except ValueError:
            raise ValueError("La fecha de vencimiento debe tener formato YYYY-MM-DD.")
    raise ValueError("La fecha de vencimiento es obligatoria.")


def _validate_periodo(value: Any) -> str:
    periodo = (value or "").strip()
    if not periodo:
        raise ValueError("El periodo de cobro es obligatorio (formato YYYY-MM).")
    if not PERIODO_RE.match(periodo):
        raise ValueError("El periodo de cobro debe tener el formato YYYY-MM.")
    return periodo


def _pagado_por_cuota(session: Session, id_cuota: int) -> Decimal:
    total = session.execute(
        select(func.coalesce(func.sum(Pago.monto), 0)).where(Pago.id_cuota == id_cuota)
    ).scalar()
    return Decimal(str(total or 0))


def _es_vencida(cuota: Cuota, pagado: Decimal, hoy: date | None = None) -> bool:
    """Vencida = derivada oficial: no ANULADA, saldo > 0 y fecha ya vencida (nunca columna)."""
    if cuota.estado == "ANULADA":
        return False
    saldo = Decimal(str(cuota.monto)) - pagado
    hoy = hoy or date.today()
    return saldo > 0 and cuota.fecha_vencimiento < hoy


def get_cuota(id_cuota: int, db_session: Session | None = None) -> Cuota:
    session, should_close = _get_session(db_session)
    try:
        cuota = session.get(Cuota, id_cuota)
        if cuota is None:
            raise ValueError("La cuota solicitada no existe.")
        return cuota
    finally:
        if should_close:
            session.close()


def list_cuotas(
    id_estudiante: int | None = None,
    estado: str | None = None,
    db_session: Session | None = None,
) -> list[dict[str, Any]]:
    """Lista cuotas con pagado, saldo y marca de vencida; filtros por estudiante y estado."""
    if estado is not None and estado not in ESTADOS_CUOTA:
        raise ValueError("El estado de cuota indicado no es válido.")

    session, should_close = _get_session(db_session)
    try:
        stmt = (
            select(Cuota, Estudiante.carne, Estudiante.nombres, Estudiante.apellidos)
            .join(Estudiante, Estudiante.id_estudiante == Cuota.id_estudiante)
            .order_by(Cuota.fecha_vencimiento.asc(), Cuota.id_cuota.asc())
        )
        if id_estudiante is not None:
            stmt = stmt.where(Cuota.id_estudiante == id_estudiante)
        if estado is not None:
            stmt = stmt.where(Cuota.estado == estado)
        rows = session.execute(stmt).all()

        hoy = date.today()
        result: list[dict[str, Any]] = []
        for cuota, carne, nombres, apellidos in rows:
            pagado = _pagado_por_cuota(session, cuota.id_cuota)
            monto = Decimal(str(cuota.monto))
            result.append({
                "cuota": cuota,
                "id_cuota": cuota.id_cuota,
                "id_estudiante": cuota.id_estudiante,
                "carne": carne,
                "estudiante": f"{nombres} {apellidos}",
                "periodo_cobro": cuota.periodo_cobro,
                "monto": monto,
                "fecha_vencimiento": cuota.fecha_vencimiento,
                "estado": cuota.estado,
                "pagado": pagado,
                "saldo": monto - pagado,
                "es_vencida": _es_vencida(cuota, pagado, hoy),
            })
        return result
    finally:
        if should_close:
            session.close()


def create_cuota(data: dict[str, Any], db_session: Session | None = None) -> int:
    """Crea una cuota PENDIENTE validando estudiante, periodo, monto y unicidad (estudiante, periodo)."""
    session, should_close = _get_session(db_session)
    try:
        id_estudiante = data.get("id_estudiante")
        if not id_estudiante:
            raise ValueError("El estudiante de la cuota es obligatorio.")
        if session.get(Estudiante, id_estudiante) is None:
            raise ValueError("El estudiante indicado no existe.")

        periodo = _validate_periodo(data.get("periodo_cobro"))
        monto = _parse_monto(data.get("monto"))
        fecha = _parse_fecha(data.get("fecha_vencimiento"))

        duplicada = session.execute(
            select(Cuota.id_cuota).where(
                Cuota.id_estudiante == id_estudiante,
                Cuota.periodo_cobro == periodo,
            )
        ).scalar()
        if duplicada is not None:
            raise ValueError(
                "Ya existe una cuota para ese estudiante en el periodo indicado."
            )

        cuota = Cuota(
            id_estudiante=id_estudiante,
            periodo_cobro=periodo,
            monto=monto,
            fecha_vencimiento=fecha,
            estado="PENDIENTE",
        )
        session.add(cuota)
        session.flush()
        if should_close:
            session.commit()
        return cuota.id_cuota
    except IntegrityError as exc:
        session.rollback()
        raise ValueError(
            "No se pudo crear la cuota: verifique estudiante, periodo y restricciones del DDL."
        ) from exc
    finally:
        if should_close:
            session.close()


def update_cuota(
    id_cuota: int, data: dict[str, Any], db_session: Session | None = None
) -> Cuota:
    """
    Edita periodo, monto y fecha de vencimiento.
    Restricción: solo cuotas sin pagos registrados (los pagos fijan el monto histórico).
    El estudiante y el estado no son editables (los gobierna el modelo/pagos).
    """
    session, should_close = _get_session(db_session)
    try:
        cuota = session.get(Cuota, id_cuota)
        if cuota is None:
            raise ValueError("La cuota solicitada no existe.")
        if _pagado_por_cuota(session, id_cuota) > 0:
            raise ValueError("No es posible editar una cuota con pagos registrados.")

        periodo = _validate_periodo(data.get("periodo_cobro"))
        monto = _parse_monto(data.get("monto"))
        fecha = _parse_fecha(data.get("fecha_vencimiento"))

        if periodo != cuota.periodo_cobro:
            duplicada = session.execute(
                select(Cuota.id_cuota).where(
                    Cuota.id_estudiante == cuota.id_estudiante,
                    Cuota.periodo_cobro == periodo,
                )
            ).scalar()
            if duplicada is not None:
                raise ValueError(
                    "Ya existe una cuota para ese estudiante en el periodo indicado."
                )

        cuota.periodo_cobro = periodo
        cuota.monto = monto
        cuota.fecha_vencimiento = fecha
        session.flush()
        if should_close:
            session.commit()
        return cuota
    except IntegrityError as exc:
        session.rollback()
        raise ValueError(
            "No se pudo actualizar la cuota por restricciones del DDL."
        ) from exc
    finally:
        if should_close:
            session.close()


def anular_cuota(id_cuota: int, db_session: Session | None = None) -> Cuota:
    """Anula manualmente una cuota PENDIENTE y sin pagos (estado gobernado por la aplicación)."""
    session, should_close = _get_session(db_session)
    try:
        cuota = session.get(Cuota, id_cuota)
        if cuota is None:
            raise ValueError("La cuota solicitada no existe.")
        if cuota.estado != "PENDIENTE":
            raise ValueError("Solo cuotas pendientes pueden anularse.")
        if _pagado_por_cuota(session, id_cuota) > 0:
            raise ValueError("No es posible anular una cuota con pagos registrados.")
        cuota.estado = "ANULADA"
        session.flush()
        if should_close:
            session.commit()
        return cuota
    finally:
        if should_close:
            session.close()


def delete_cuota(id_cuota: int, db_session: Session | None = None) -> None:
    """Elimina una cuota solo cuando no existen pagos asociados (relación impeditiva)."""
    session, should_close = _get_session(db_session)
    try:
        cuota = session.get(Cuota, id_cuota)
        if cuota is None:
            raise ValueError("La cuota solicitada no existe.")
        if _pagado_por_cuota(session, id_cuota) > 0:
            raise ValueError("No es posible eliminar una cuota con pagos registrados.")
        session.delete(cuota)
        session.flush()
        if should_close:
            session.commit()
    finally:
        if should_close:
            session.close()
