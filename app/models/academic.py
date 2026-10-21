from decimal import Decimal
from sqlalchemy import (
    Date,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    Numeric,
    String,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base


class CarreraPrograma(Base):
    """
    Modelo ORM para la tabla CARRERA_PROGRAMA.
    Representa una carrera técnica, diplomado o curso libre oficial.
    """
    __tablename__ = "CARRERA_PROGRAMA"

    id_programa: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    codigo: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    nombre: Mapped[str] = mapped_column(String(120), nullable=False)
    tipo: Mapped[str] = mapped_column(String(30), nullable=False)
    estado: Mapped[str] = mapped_column(String(15), nullable=False, server_default="ACTIVO")

    # Relación uno-a-muchos con PENSUM
    pensums: Mapped[list["Pensum"]] = relationship(
        "Pensum",
        back_populates="programa",
        order_by="desc(Pensum.anio_vigencia)"
    )

    def __repr__(self) -> str:
        return f"<CarreraPrograma id={self.id_programa} codigo='{self.codigo}' estado='{self.estado}'>"


class Pensum(Base):
    """
    Modelo ORM para la tabla PENSUM.
    Representa una versión y malla curricular asociada a una carrera o programa.
    """
    __tablename__ = "PENSUM"

    id_pensum: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_programa: Mapped[int] = mapped_column(
        Integer, ForeignKey("CARRERA_PROGRAMA.id_programa"), nullable=False
    )
    version: Mapped[str] = mapped_column(String(30), nullable=False)
    anio_vigencia: Mapped[int] = mapped_column(Integer, nullable=False)
    estado: Mapped[str] = mapped_column(String(15), nullable=False, server_default="VIGENTE")

    # Relaciones
    programa: Mapped["CarreraPrograma"] = relationship("CarreraPrograma", back_populates="pensums")
    estudiantes_pensum: Mapped[list["EstudiantePensum"]] = relationship(
        "EstudiantePensum", back_populates="pensum"
    )
    cursos_malla: Mapped[list["PensumCurso"]] = relationship(
        "PensumCurso", back_populates="pensum", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Pensum id={self.id_pensum} prog_id={self.id_programa} version='{self.version}' estado='{self.estado}'>"


class Estudiante(Base):
    """
    Modelo ORM para la tabla ESTUDIANTE.
    Contiene los datos de identificación legal y contacto institucional.
    Nota: La tabla ESTUDIANTE en Oracle no tiene columna 'estado'; el estado
    académico reside en sus matrículas (ESTUDIANTE_PENSUM).
    """
    __tablename__ = "ESTUDIANTE"

    id_estudiante: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    carne: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    dpi: Mapped[str] = mapped_column(String(13), unique=True, nullable=False)
    nombres: Mapped[str] = mapped_column(String(100), nullable=False)
    apellidos: Mapped[str] = mapped_column(String(100), nullable=False)
    correo_institucional: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    telefono: Mapped[str | None] = mapped_column(String(25), nullable=True)
    direccion: Mapped[str | None] = mapped_column(String(250), nullable=True)

    # Relación uno-a-muchos con ESTUDIANTE_PENSUM ordenada por fecha de ingreso descendente
    matriculas: Mapped[list["EstudiantePensum"]] = relationship(
        "EstudiantePensum",
        back_populates="estudiante",
        order_by="desc(EstudiantePensum.fecha_ingreso)"
    )

    @property
    def nombre_completo(self) -> str:
        return f"{self.nombres} {self.apellidos}"

    @property
    def matricula_activa(self) -> "EstudiantePensum | None":
        """Retorna la matrícula activa si existe, o None si no hay ninguna activa."""
        for m in self.matriculas:
            if m.estado == "ACTIVO":
                return m
        return None

    def __repr__(self) -> str:
        return f"<Estudiante id={self.id_estudiante} carne='{self.carne}'>"


class EstudiantePensum(Base):
    """
    Modelo ORM para la tabla ESTUDIANTE_PENSUM.
    Representa la relación de matrícula de un estudiante con un pensum específico.
    Clave primaria compuesta: (id_estudiante, id_pensum).
    """
    __tablename__ = "ESTUDIANTE_PENSUM"

    id_estudiante: Mapped[int] = mapped_column(
        Integer, ForeignKey("ESTUDIANTE.id_estudiante"), primary_key=True
    )
    id_pensum: Mapped[int] = mapped_column(
        Integer, ForeignKey("PENSUM.id_pensum"), primary_key=True
    )
    fecha_ingreso: Mapped[Date] = mapped_column(
        Date, nullable=False, server_default=text("SYSDATE")
    )
    estado: Mapped[str] = mapped_column(String(20), nullable=False, server_default="ACTIVO")

    # Relaciones
    estudiante: Mapped["Estudiante"] = relationship("Estudiante", back_populates="matriculas")
    pensum: Mapped["Pensum"] = relationship("Pensum", back_populates="estudiantes_pensum")

    def __repr__(self) -> str:
        return f"<EstudiantePensum est_id={self.id_estudiante} pensum_id={self.id_pensum} estado='{self.estado}'>"


class Curso(Base):
    """
    Modelo ORM para la tabla CURSO.
    Representa un curso del catálogo académico institucional.

    Nota: La tabla CURSO en Oracle no tiene columna 'estado'; su vigencia se
    determina por su presencia en mallas (PENSUM_CURSO) y secciones programadas.
    """
    __tablename__ = "CURSO"

    id_curso: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    codigo: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    nombre: Mapped[str] = mapped_column(String(120), nullable=False)
    creditos: Mapped[int] = mapped_column(Integer, nullable=False)
    horas_teoricas: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("0.00"), server_default=text("0")
    )
    horas_practicas: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("0.00"), server_default=text("0")
    )
    pensums_malla: Mapped[list["PensumCurso"]] = relationship(
        "PensumCurso", back_populates="curso"
    )

    @property
    def total_horas(self) -> Decimal:
        """Suma de horas teóricas y prácticas del curso."""
        return (self.horas_teoricas or Decimal("0.00")) + (self.horas_practicas or Decimal("0.00"))

    def __repr__(self) -> str:
        return f"<Curso id={self.id_curso} codigo='{self.codigo}' creditos={self.creditos}>"


class PensumCurso(Base):
    """Curso asignado a una malla curricular de Pensum."""

    __tablename__ = "PENSUM_CURSO"

    id_pensum: Mapped[int] = mapped_column(
        Integer, ForeignKey("PENSUM.id_pensum"), primary_key=True
    )
    id_curso: Mapped[int] = mapped_column(
        Integer, ForeignKey("CURSO.id_curso"), primary_key=True
    )
    nivel_ciclo_sugerido: Mapped[int] = mapped_column(Integer, nullable=False)
    obligatorio: Mapped[str] = mapped_column(
        String(1), nullable=False, server_default="S"
    )

    pensum: Mapped["Pensum"] = relationship("Pensum", back_populates="cursos_malla")
    curso: Mapped["Curso"] = relationship("Curso", back_populates="pensums_malla")

    def __repr__(self) -> str:
        return (
            f"<PensumCurso pensum_id={self.id_pensum} "
            f"curso_id={self.id_curso} ciclo={self.nivel_ciclo_sugerido}>"
        )


class Prerrequisito(Base):
    """Relación dirigida entre cursos de una misma malla curricular."""

    __tablename__ = "PRERREQUISITO"

    id_pensum: Mapped[int] = mapped_column(Integer, primary_key=True)
    id_curso_objetivo: Mapped[int] = mapped_column(Integer, primary_key=True)
    id_curso_requerido: Mapped[int] = mapped_column(Integer, primary_key=True)

    __table_args__ = (
        ForeignKeyConstraint(
            ["id_pensum", "id_curso_objetivo"],
            ["PENSUM_CURSO.id_pensum", "PENSUM_CURSO.id_curso"],
            name="fk_prerreq_objetivo",
        ),
        ForeignKeyConstraint(
            ["id_pensum", "id_curso_requerido"],
            ["PENSUM_CURSO.id_pensum", "PENSUM_CURSO.id_curso"],
            name="fk_prerreq_requerido",
        ),
        CheckConstraint(
            "id_curso_objetivo <> id_curso_requerido",
            name="ck_prerreq_distinto",
        ),
    )

    objetivo: Mapped["PensumCurso"] = relationship(
        "PensumCurso",
        foreign_keys=[id_pensum, id_curso_objetivo],
        primaryjoin=(
            "and_(Prerrequisito.id_pensum == PensumCurso.id_pensum, "
            "Prerrequisito.id_curso_objetivo == PensumCurso.id_curso)"
        ),
    )
    requerido: Mapped["PensumCurso"] = relationship(
        "PensumCurso",
        foreign_keys=[id_pensum, id_curso_requerido],
        primaryjoin=(
            "and_(Prerrequisito.id_pensum == PensumCurso.id_pensum, "
            "Prerrequisito.id_curso_requerido == PensumCurso.id_curso)"
        ),
        overlaps="objetivo",
    )

    def __repr__(self) -> str:
        return (
            f"<Prerrequisito pensum_id={self.id_pensum} "
            f"objetivo={self.id_curso_objetivo} requerido={self.id_curso_requerido}>"
        )
