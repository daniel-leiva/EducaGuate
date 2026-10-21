from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_db_read_session


_QUERY_DIR = Path(__file__).resolve().parents[2] / "database" / "queries"


def _load_query(filename: str) -> str:
    """Carga un archivo SQL oficial; falla explícitamente si no está disponible.

    Un archivo ausente indica un despliegue incompleto (por ejemplo, la imagen
    Docker sin el directorio database/), no una consulta sin resultados.
    """
    path = _QUERY_DIR / filename
    if not path.is_file():
        raise RuntimeError(
            f"No existe la consulta oficial requerida: {path}. "
            f"Verifique que el directorio '{_QUERY_DIR.parent}' esté presente "
            f"en el despliegue."
        )
    return path.read_text(encoding="utf-8")


def _rows(session: Session, filename: str) -> list[dict[str, Any]]:
    """Ejecuta la consulta oficial y normaliza los nombres de columna a mayúsculas."""
    result = session.execute(text(_load_query(filename)))
    return [
        {str(key).upper(): value for key, value in row._mapping.items()}
        for row in result.fetchall()
    ]


def top_students_by_career(
    career: str | None = None,
    db_session: Session | None = None,
) -> list[dict[str, Any]]:
    """Ejecuta Consulta 2 y aplica el filtro opcional por nombre de carrera."""
    if db_session is not None:
        rows = _rows(db_session, "02_top10_promedio_carrera.sql")
    else:
        with get_db_read_session() as session:
            rows = _rows(session, "02_top10_promedio_carrera.sql")
    if career and career.strip():
        term = career.strip().casefold()
        rows = [row for row in rows if term in str(row["CARRERA"]).casefold()]
    return rows


def sections_over_90_percent(
    db_session: Session | None = None,
) -> list[dict[str, Any]]:
    """Ejecuta Consulta 3 para el período académico activo."""
    if db_session is not None:
        return _rows(db_session, "03_secciones_ocupacion_90.sql")
    with get_db_read_session() as session:
        return _rows(session, "03_secciones_ocupacion_90.sql")


def high_average_insolvent_students(
    search: str | None = None,
    db_session: Session | None = None,
) -> list[dict[str, Any]]:
    if db_session is not None:
        rows = _rows(db_session, "07_promedio_alto_insolvencia.sql")
    else:
        with get_db_read_session() as session:
            rows = _rows(session, "07_promedio_alto_insolvencia.sql")
    if search and search.strip():
        term = search.strip().casefold()
        rows = [
            row for row in rows
            if term in str(row.get("CARNE", "")).casefold()
            or term in str(row.get("NOMBRE_ESTUDIANTE", "")).casefold()
        ]
    return rows


def top_reproved_courses(
    db_session: Session | None = None,
) -> list[dict[str, Any]]:
    """Ejecuta Consulta 9: los cinco cursos con mayor cantidad de estudiantes reprobados."""
    if db_session is not None:
        return _rows(db_session, "09_top5_asignaturas_reprobadas.sql")
    with get_db_read_session() as session:
        return _rows(session, "09_top5_asignaturas_reprobadas.sql")
