from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models.academic import Estudiante
from app.services.quota_service import _get_session

# Contrato oficial de solvencia (idéntico a student_service.get_student_academic_summary
# y a la Consulta 7): cuotas no ANULADA; saldo = monto - suma(pagos);
# vencida = fecha_vencimiento < CURRENT_DATE AND saldo > 0;
# estado_solvencia = SOLVENTE si deuda_vencida == 0, si no INSOLVENTE.
# No existe tabla SOLVENCIA en el DDL: la solvencia siempre es derivada.

_SOLVENCIA_SQL = text("""
    SELECT
        c.id_cuota,
        c.periodo_cobro,
        c.monto,
        c.fecha_vencimiento,
        c.estado,
        COALESCE(p.suma_pagos, 0) AS pagado,
        c.monto - COALESCE(p.suma_pagos, 0) AS saldo,
        CASE
            WHEN c.fecha_vencimiento < CURRENT_DATE AND (c.monto - COALESCE(p.suma_pagos, 0)) > 0
            THEN 1 ELSE 0
        END AS es_vencida
    FROM CUOTA c
    LEFT JOIN (
        SELECT id_cuota, SUM(monto) AS suma_pagos
        FROM PAGO
        GROUP BY id_cuota
    ) p ON c.id_cuota = p.id_cuota
    WHERE c.id_estudiante = :id_estudiante
      AND c.estado <> 'ANULADA'
    ORDER BY c.fecha_vencimiento ASC
""")


def _acumular(rows) -> dict[str, Any]:
    total_cuotas = 0
    total_monto = Decimal("0")
    total_pagado = Decimal("0")
    saldo_pendiente = Decimal("0")
    deuda_vencida = Decimal("0")
    cuotas_vencidas_count = 0

    for r in rows:
        total_cuotas += 1
        monto = Decimal(str(r.monto))
        pagado = Decimal(str(r.pagado))
        saldo = Decimal(str(r.saldo))
        total_monto += monto
        total_pagado += pagado
        if saldo > 0:
            saldo_pendiente += saldo
            if r.es_vencida == 1:
                deuda_vencida += saldo
                cuotas_vencidas_count += 1

    estado_solvencia = "SOLVENTE" if deuda_vencida == 0 else "INSOLVENTE"
    return {
        "total_cuotas": total_cuotas,
        "total_monto": total_monto,
        "total_pagado": total_pagado,
        "saldo_pendiente": saldo_pendiente,
        "deuda_vencida": deuda_vencida,
        "cuotas_vencidas_count": cuotas_vencidas_count,
        "estado_solvencia": estado_solvencia,
    }


def get_solvencia_estudiante(
    id_estudiante: int, db_session: Session | None = None
) -> dict[str, Any]:
    """
    Situación financiera oficial de un estudiante: totales de cuotas, pagos,
    saldo pendiente, cuotas vencidas y condición SOLVENTE/INSOLVENTE.
    Un estudiante sin cuotas tiene deuda vencida 0 y se muestra con totales en cero.
    """
    session, should_close = _get_session(db_session)
    try:
        estudiante = session.get(Estudiante, id_estudiante)
        if estudiante is None:
            raise ValueError("El estudiante solicitado no existe.")

        rows = session.execute(
            _SOLVENCIA_SQL, {"id_estudiante": id_estudiante}
        ).fetchall()

        resumen = _acumular(rows)
        detalle = [
            {
                "id_cuota": r.id_cuota,
                "periodo_cobro": r.periodo_cobro,
                "monto": Decimal(str(r.monto)),
                "fecha_vencimiento": r.fecha_vencimiento,
                "estado": r.estado,
                "pagado": Decimal(str(r.pagado)),
                "saldo": Decimal(str(r.saldo)),
                "es_vencida": bool(r.es_vencida),
            }
            for r in rows
        ]

        return {
            "estudiante": estudiante,
            "id_estudiante": estudiante.id_estudiante,
            "carne": estudiante.carne,
            "nombre_completo": f"{estudiante.nombres} {estudiante.apellidos}",
            **resumen,
            "detalle": detalle,
        }
    finally:
        if should_close:
            session.close()


def list_situacion_financiera(
    search: str | None = None, db_session: Session | None = None
) -> list[dict[str, Any]]:
    """
    Listado de la situación financiera de todos los estudiantes.
    Ausencia de cuotas se muestra explícitamente con totales en cero
    (contrato oficial: sin cuotas => deuda vencida 0 => SOLVENTE).
    """
    session, should_close = _get_session(db_session)
    try:
        query = select(Estudiante)
        if search and search.strip():
            term = f"%{search.strip().upper()}%"
            query = query.where(
                (Estudiante.carne.ilike(term))
                | (Estudiante.nombres.ilike(term))
                | (Estudiante.apellidos.ilike(term))
            )
        estudiantes = session.execute(
            query.order_by(Estudiante.carne.asc())
        ).scalars().all()

        result: list[dict[str, Any]] = []
        for estudiante in estudiantes:
            situacion = get_solvencia_estudiante(
                estudiante.id_estudiante, db_session=session
            )
            result.append(situacion)
        result.sort(
            key=lambda item: (
                0 if item["estado_solvencia"] == "INSOLVENTE" else 1,
                item["carne"],
            )
        )
        return result
    finally:
        if should_close:
            session.close()
