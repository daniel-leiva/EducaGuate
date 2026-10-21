from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, Numeric
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class PeriodoAcademico(Base):
    __tablename__ = "PERIODO_ACADEMICO"

    id_periodo: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    anio: Mapped[int] = mapped_column(Integer, nullable=False)
    ciclo: Mapped[str] = mapped_column(String(20), nullable=False)
    fecha_inicio: Mapped[date] = mapped_column(Date, nullable=False)
    fecha_fin: Mapped[date] = mapped_column(Date, nullable=False)
    estado: Mapped[str] = mapped_column(String(15), nullable=False, default="PLANIFICADO")

    secciones: Mapped[list["Seccion"]] = relationship(back_populates="periodo")


class Docente(Base):
    __tablename__ = "DOCENTE"

    id_docente: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    codigo: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    nombres: Mapped[str] = mapped_column(String(100), nullable=False)
    apellidos: Mapped[str] = mapped_column(String(100), nullable=False)
    correo: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    estado: Mapped[str] = mapped_column(String(15), nullable=False, default="ACTIVO")

    secciones: Mapped[list["SeccionDocente"]] = relationship(
        back_populates="docente", cascade="all, delete-orphan"
    )


class Aula(Base):
    __tablename__ = "AULA"

    id_aula: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    codigo: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)
    capacidad: Mapped[int] = mapped_column(Integer, nullable=False)

    horarios: Mapped[list["HorarioSeccion"]] = relationship(back_populates="aula")


class Seccion(Base):
    __tablename__ = "SECCION"

    id_seccion: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_curso: Mapped[int] = mapped_column(ForeignKey("CURSO.id_curso"), nullable=False)
    id_periodo: Mapped[int] = mapped_column(
        ForeignKey("PERIODO_ACADEMICO.id_periodo"), nullable=False
    )
    codigo: Mapped[str] = mapped_column(String(20), nullable=False)
    modalidad: Mapped[str] = mapped_column(String(15), nullable=False)
    cupo_maximo: Mapped[int] = mapped_column(Integer, nullable=False)
    cupo_disponible: Mapped[int] = mapped_column(Integer, nullable=False)
    enlace_virtual: Mapped[str | None] = mapped_column(String(500))
    estado: Mapped[str] = mapped_column(
        String(15), nullable=False, default="PLANIFICADA"
    )

    curso: Mapped["Curso"] = relationship("Curso")
    periodo: Mapped[PeriodoAcademico] = relationship(back_populates="secciones")
    docentes: Mapped[list["SeccionDocente"]] = relationship(
        back_populates="seccion", cascade="all, delete-orphan"
    )
    horarios: Mapped[list["HorarioSeccion"]] = relationship(
        back_populates="seccion", cascade="all, delete-orphan"
    )


class SeccionDocente(Base):
    __tablename__ = "SECCION_DOCENTE"

    id_seccion: Mapped[int] = mapped_column(
        ForeignKey("SECCION.id_seccion"), primary_key=True
    )
    id_docente: Mapped[int] = mapped_column(
        ForeignKey("DOCENTE.id_docente"), primary_key=True
    )
    rol: Mapped[str] = mapped_column(String(20), nullable=False)

    seccion: Mapped[Seccion] = relationship(back_populates="docentes")
    docente: Mapped[Docente] = relationship(back_populates="secciones")


class HorarioSeccion(Base):
    __tablename__ = "HORARIO_SECCION"

    id_horario: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_seccion: Mapped[int] = mapped_column(
        ForeignKey("SECCION.id_seccion"), nullable=False
    )
    id_aula: Mapped[int | None] = mapped_column(ForeignKey("AULA.id_aula"))
    dia_semana: Mapped[str] = mapped_column(String(10), nullable=False)
    hora_inicio: Mapped[str] = mapped_column(String(5), nullable=False)
    hora_fin: Mapped[str] = mapped_column(String(5), nullable=False)

    seccion: Mapped[Seccion] = relationship(back_populates="horarios")
    aula: Mapped[Aula | None] = relationship(back_populates="horarios")


class IntentoAsignacion(Base):
    __tablename__ = "INTENTO_ASIGNACION"

    id_intento: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_estudiante: Mapped[int] = mapped_column(
        ForeignKey("ESTUDIANTE.id_estudiante"), nullable=False
    )
    id_seccion: Mapped[int] = mapped_column(
        ForeignKey("SECCION.id_seccion"), nullable=False
    )
    fecha_hora: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    resultado: Mapped[str] = mapped_column(String(15), nullable=False)
    motivo_rechazo: Mapped[str | None] = mapped_column(String(150))


class Asignacion(Base):
    __tablename__ = "ASIGNACION"

    id_asignacion: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_estudiante: Mapped[int] = mapped_column(
        ForeignKey("ESTUDIANTE.id_estudiante"), nullable=False
    )
    id_seccion: Mapped[int] = mapped_column(
        ForeignKey("SECCION.id_seccion"), nullable=False
    )
    id_intento: Mapped[int] = mapped_column(
        ForeignKey("INTENTO_ASIGNACION.id_intento"), nullable=False, unique=True
    )
    fecha_asignacion: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    estado: Mapped[str] = mapped_column(String(15), nullable=False, default="ACTIVA")
