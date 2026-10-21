from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Cuota(Base):
    """CUOTA — tabla financiera oficial del DDL (sin triggers; el estado lo gobierna la aplicación)."""

    __tablename__ = "CUOTA"

    id_cuota: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_estudiante: Mapped[int] = mapped_column(
        ForeignKey("ESTUDIANTE.id_estudiante"), nullable=False
    )
    periodo_cobro: Mapped[str] = mapped_column(String(7), nullable=False)
    monto: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    fecha_vencimiento: Mapped[date] = mapped_column(Date, nullable=False)
    estado: Mapped[str] = mapped_column(String(15), nullable=False, default="PENDIENTE")


class Pago(Base):
    """PAGO — tabla financiera oficial del DDL; registro inmutable (el modelo no expone estado)."""

    __tablename__ = "PAGO"

    id_pago: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_cuota: Mapped[int] = mapped_column(ForeignKey("CUOTA.id_cuota"), nullable=False)
    fecha: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow
    )
    monto: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    referencia: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    medio: Mapped[str] = mapped_column(String(20), nullable=False)


class Certificacion(Base):
    """CERTIFICACION — tabla documental oficial del DDL; emisión y anulación según CHECK estado."""

    __tablename__ = "CERTIFICACION"

    id_certificacion: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True
    )
    id_estudiante: Mapped[int] = mapped_column(
        ForeignKey("ESTUDIANTE.id_estudiante"), nullable=False
    )
    tipo: Mapped[str] = mapped_column(String(50), nullable=False)
    fecha_emision: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow
    )
    codigo_verificacion: Mapped[str] = mapped_column(
        String(100), unique=True, nullable=False
    )
    token_qr: Mapped[str] = mapped_column(String(500), unique=True, nullable=False)
    estado: Mapped[str] = mapped_column(String(15), nullable=False, default="EMITIDA")
