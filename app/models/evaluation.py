from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String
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
