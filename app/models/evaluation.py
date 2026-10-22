from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ActividadEvaluativa(Base):
    __tablename__ = "ACTIVIDAD_EVALUATIVA"

    id_actividad: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_seccion: Mapped[int] = mapped_column(
        ForeignKey("SECCION.id_seccion"), nullable=False
    )
    tipo: Mapped[str] = mapped_column(String(25), nullable=False)
    nombre: Mapped[str] = mapped_column(String(150), nullable=False)
    ponderacion: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    fecha_publicacion: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow
    )
    fecha_entrega: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class NotaActividad(Base):
    __tablename__ = "NOTA_ACTIVIDAD"

    id_asignacion: Mapped[int] = mapped_column(
        ForeignKey("ASIGNACION.id_asignacion"), primary_key=True
    )
    id_actividad: Mapped[int] = mapped_column(
        ForeignKey("ACTIVIDAD_EVALUATIVA.id_actividad"), primary_key=True
    )
    nota_obtenida: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    fecha_registro: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow
    )


class SesionClase(Base):
    __tablename__ = "SESION_CLASE"

    id_sesion: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_seccion: Mapped[int] = mapped_column(
        ForeignKey("SECCION.id_seccion"), nullable=False
    )
    fecha: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    tema: Mapped[str | None] = mapped_column(String(250))


class Asistencia(Base):
    __tablename__ = "ASISTENCIA"

    id_asignacion: Mapped[int] = mapped_column(
        ForeignKey("ASIGNACION.id_asignacion"), primary_key=True
    )
    id_sesion: Mapped[int] = mapped_column(
        ForeignKey("SESION_CLASE.id_sesion"), primary_key=True
    )
    estado: Mapped[str] = mapped_column(String(15), nullable=False)


class ActaSeccion(Base):
    """Acta de una sección. El cierre es definitivo: una acta CERRADA no puede
    modificarse, reabrirse ni eliminarse (trigger trg_acta_cierre_definitivo)."""

    __tablename__ = "ACTA_SECCION"

    id_acta: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_seccion: Mapped[int] = mapped_column(
        ForeignKey("SECCION.id_seccion"), nullable=False, unique=True
    )
    fecha_cierre: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    estado: Mapped[str] = mapped_column(
        String(15), nullable=False, default="ABIERTA", server_default="ABIERTA"
    )

    __table_args__ = (
        CheckConstraint("estado IN ('ABIERTA', 'CERRADA')", name="ck_acta_estado"),
        CheckConstraint(
            "(estado = 'ABIERTA' AND fecha_cierre IS NULL) "
            "OR (estado = 'CERRADA' AND fecha_cierre IS NOT NULL)",
            name="ck_acta_cierre",
        ),
    )


class DetalleActa(Base):
    """Detalle oficial del acta por asignación. `estado_resultado` lo deriva el
    trigger trg_detalle_valida_contexto (nota 61 y asistencia 80)."""

    __tablename__ = "DETALLE_ACTA"

    id_asignacion: Mapped[int] = mapped_column(
        ForeignKey("ASIGNACION.id_asignacion"), primary_key=True
    )
    id_acta: Mapped[int] = mapped_column(
        ForeignKey("ACTA_SECCION.id_acta"), nullable=False
    )
    nota_final: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    porcentaje_asistencia: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    estado_resultado: Mapped[str] = mapped_column(String(15), nullable=False)

    __table_args__ = (
        CheckConstraint("nota_final BETWEEN 0 AND 100", name="ck_detalle_nota"),
        CheckConstraint(
            "porcentaje_asistencia BETWEEN 0 AND 100", name="ck_detalle_asistencia"
        ),
        CheckConstraint(
            "estado_resultado IN ('APROBADO', 'REPROBADO')", name="ck_detalle_estado"
        ),
    )
