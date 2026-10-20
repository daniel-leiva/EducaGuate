"""Integración Oracle aislada del Bloque 2; no se ejecuta por defecto."""

import os
import unittest
from contextlib import contextmanager
from datetime import date
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.operations import Aula
from app.services import operations_service, report_service


class TestOperationsOracle(unittest.TestCase):
    """Pruebas reversibles contra EDUCA_TEST, nunca contra el esquema principal."""

    @classmethod
    def setUpClass(cls):
        if os.environ.get("RUN_ORACLE_INTEGRATION") != "1":
            raise unittest.SkipTest("Suite Oracle preparada, no ejecutada por defecto.")
        required = (
            "TEST_DB_HOST",
            "TEST_DB_PORT",
            "TEST_DB_SERVICE",
            "TEST_DB_USER",
            "TEST_DB_PASSWORD",
        )
        missing = [name for name in required if not os.environ.get(name)]
        if missing:
            raise unittest.SkipTest(
                f"Faltan credenciales aisladas: {', '.join(missing)}"
            )

        cls.host = os.environ["TEST_DB_HOST"]
        cls.port = os.environ["TEST_DB_PORT"]
        cls.service = os.environ["TEST_DB_SERVICE"]
        cls.user = os.environ["TEST_DB_USER"].upper()
        if cls.host != "127.0.0.1" or cls.port != "1522":
            raise unittest.SkipTest("La integración exige 127.0.0.1:1522.")
        if cls.service != "FREEPDB1" or cls.user != "EDUCA_TEST":
            raise unittest.SkipTest("La integración exige EDUCA_TEST/FREEPDB1.")

        cls.engine = create_engine(
            URL.create(
                "oracle+oracledb",
                username=cls.user,
                password=os.environ["TEST_DB_PASSWORD"],
                host=cls.host,
                port=int(cls.port),
                query={"service_name": cls.service},
            )
        )
        cls.prefix = f"OP{uuid4().hex[:10].upper()}"
        with cls.engine.connect() as connection:
            session_user, con_name = connection.execute(
                text(
                    "SELECT SYS_CONTEXT('USERENV', 'SESSION_USER'), "
                    "SYS_CONTEXT('USERENV', 'CON_NAME') FROM DUAL"
                )
            ).one()
            if session_user != "EDUCA_TEST" or con_name != "FREEPDB1":
                raise unittest.SkipTest(
                    "La conexión no pertenece al contenedor aislado."
                )

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "engine", None) is not None:
            cls.engine.dispose()

    @contextmanager
    def transaction(self):
        """Entrega una sesión controlada y revierte siempre la transacción externa."""
        connection = self.engine.connect()
        transaction = connection.begin()
        session = Session(bind=connection, autoflush=False, expire_on_commit=False)
        try:
            yield session
        finally:
            session.close()
            transaction.rollback()
            connection.close()

    def _academic_fixture(self, session: Session) -> dict[str, int | str]:
        """Crea carrera, pensum, estudiante, cursos y período temporales."""
        suffix = self.prefix
        carne = f"{suffix}E"
        course_code = f"{suffix}C"
        course_code_2 = f"{suffix}D"
        period_cycle = f"C{suffix}"
        career_code = f"{suffix}P"
        pensum_version = f"{suffix}V"
        dpi = f"{uuid4().int % 10**13:013d}"

        session.execute(
            text(
                "INSERT INTO CARRERA_PROGRAMA "
                "(codigo, nombre, tipo, estado) "
                "VALUES (:codigo, :nombre, 'CARRERA_TECNICA', 'ACTIVO')"
            ),
            {"codigo": career_code, "nombre": f"Carrera {suffix}"},
        )
        program_id = session.execute(
            text("SELECT id_programa FROM CARRERA_PROGRAMA WHERE codigo = :codigo"),
            {"codigo": career_code},
        ).scalar_one()
        session.execute(
            text(
                "INSERT INTO PENSUM "
                "(id_programa, version, anio_vigencia, estado) "
                "VALUES (:programa, :version, 2026, 'VIGENTE')"
            ),
            {"programa": program_id, "version": pensum_version},
        )
        pensum_id = session.execute(
            text("SELECT id_pensum FROM PENSUM WHERE version = :version"),
            {"version": pensum_version},
        ).scalar_one()
        session.execute(
            text(
                "INSERT INTO ESTUDIANTE "
                "(carne, dpi, nombres, apellidos, correo_institucional) "
                "VALUES (:carne, :dpi, :nombres, :apellidos, :correo)"
            ),
            {
                "carne": carne,
                "dpi": dpi,
                "nombres": "Estudiante",
                "apellidos": f"Temporal {suffix}",
                "correo": f"{suffix.lower()}@example.test",
            },
        )
        student_id = session.execute(
            text("SELECT id_estudiante FROM ESTUDIANTE WHERE carne = :carne"),
            {"carne": carne},
        ).scalar_one()
        session.execute(
            text(
                "INSERT INTO ESTUDIANTE_PENSUM "
                "(id_estudiante, id_pensum, estado) "
                "VALUES (:estudiante, :pensum, 'ACTIVO')"
            ),
            {"estudiante": student_id, "pensum": pensum_id},
        )
        for code, name in (
            (course_code, f"Curso {suffix}"),
            (course_code_2, f"Curso auxiliar {suffix}"),
        ):
            session.execute(
                text(
                    "INSERT INTO CURSO "
                    "(codigo, nombre, creditos, horas_teoricas, horas_practicas) "
                    "VALUES (:codigo, :nombre, 3, 3, 0)"
                ),
                {"codigo": code, "nombre": name},
            )
        course_id = session.execute(
            text("SELECT id_curso FROM CURSO WHERE codigo = :codigo"),
            {"codigo": course_code},
        ).scalar_one()
        course_id_2 = session.execute(
            text("SELECT id_curso FROM CURSO WHERE codigo = :codigo"),
            {"codigo": course_code_2},
        ).scalar_one()
        session.execute(
            text(
                "INSERT INTO PENSUM_CURSO "
                "(id_pensum, id_curso, nivel_ciclo_sugerido, obligatorio) "
                "VALUES (:pensum, :curso, 1, 'S')"
            ),
            {"pensum": pensum_id, "curso": course_id},
        )
        session.execute(
            text(
                "INSERT INTO PERIODO_ACADEMICO "
                "(anio, ciclo, fecha_inicio, fecha_fin, estado) "
                "VALUES (2026, :ciclo, :inicio, :fin, 'ACTIVO')"
            ),
            {
                "ciclo": period_cycle,
                "inicio": date(2026, 1, 1),
                "fin": date(2026, 12, 31),
            },
        )
        period_id = session.execute(
            text(
                "SELECT id_periodo FROM PERIODO_ACADEMICO "
                "WHERE anio = 2026 AND ciclo = :ciclo"
            ),
            {"ciclo": period_cycle},
        ).scalar_one()
        return {
            "student_id": student_id,
            "pensum_id": pensum_id,
            "course_id": course_id,
            "course_id_2": course_id_2,
            "period_id": period_id,
            "carne": carne,
        }

    def test_isolated_transaction_boundary(self):
        with self.transaction() as session:
            self.assertEqual(
                session.execute(text("SELECT 1 FROM DUAL")).scalar_one(),
                1,
            )

    def test_operations_crud_relationships_and_constraints(self):
        with self.transaction() as session:
            fixture = self._academic_fixture(session)
            docente_id = operations_service.create_docente(
                {
                    "codigo": f"{self.prefix}D",
                    "nombres": "Docente",
                    "apellidos": "Integracion",
                    "correo": f"{self.prefix.lower()}@example.test",
                },
                db_session=session,
            )
            aula_id = operations_service.create_aula(
                {
                    "codigo": f"{self.prefix}A",
                    "nombre": "Aula integración",
                    "tipo": "AULA",
                    "capacidad": 30,
                },
                db_session=session,
            )
            section_id = operations_service.create_seccion(
                {
                    "id_curso": fixture["course_id"],
                    "id_periodo": fixture["period_id"],
                    "codigo": f"{self.prefix}S",
                    "modalidad": "PRESENCIAL",
                    "cupo_maximo": 20,
                },
                db_session=session,
            )
            operations_service.update_docente(
                docente_id,
                {
                    "codigo": f"{self.prefix}D2",
                    "nombres": "Docente Actualizado",
                    "apellidos": "Integracion",
                    "correo": f"{self.prefix.lower()}2@example.test",
                },
                db_session=session,
            )
            operations_service.update_aula(
                aula_id,
                {
                    "codigo": f"{self.prefix}A2",
                    "nombre": "Aula actualizada",
                    "tipo": "LABORATORIO",
                    "capacidad": 40,
                },
                db_session=session,
            )
            operations_service.update_seccion(
                section_id,
                {
                    "id_curso": fixture["course_id_2"],
                    "id_periodo": fixture["period_id"],
                    "codigo": f"{self.prefix}S2",
                    "modalidad": "HIBRIDA",
                    "cupo_maximo": 20,
                },
                db_session=session,
            )
            operations_service.add_docente_to_seccion(
                section_id, docente_id, "TITULAR", db_session=session
            )
            horario_id = operations_service.add_horario(
                section_id,
                {
                    "id_aula": aula_id,
                    "dia_semana": "LUNES",
                    "hora_inicio": "08:00",
                    "hora_fin": "10:00",
                },
                db_session=session,
            )
            operations_service.update_docente_in_seccion(
                section_id, docente_id, "INSTRUCTOR", db_session=session
            )
            operations_service.update_horario(
                horario_id,
                {
                    "id_aula": aula_id,
                    "dia_semana": "MARTES",
                    "hora_inicio": "09:00",
                    "hora_fin": "11:00",
                },
                db_session=session,
            )
            with self.assertRaises(ValueError):
                operations_service.delete_seccion(section_id, db_session=session)
            with self.assertRaises(ValueError):
                operations_service.delete_docente(docente_id, db_session=session)
            with self.assertRaises(ValueError):
                operations_service.delete_aula(aula_id, db_session=session)
            operations_service.delete_horario(horario_id, db_session=session)
            operations_service.remove_docente_from_seccion(
                section_id, docente_id, db_session=session
            )
            operations_service.delete_seccion(section_id, db_session=session)
            operations_service.delete_aula(aula_id, db_session=session)
            operations_service.delete_docente(docente_id, db_session=session)

    def test_oracle_constraints_are_enforced_without_schema_changes(self):
        with self.transaction() as session:
            with self.assertRaises(IntegrityError):
                with session.begin_nested():
                    session.add(
                        Aula(
                            codigo=f"{self.prefix}BAD",
                            nombre="Aula inválida",
                            tipo="TIPO_INVALIDO",
                            capacidad=0,
                        )
                    )
                    session.flush()
            self.assertEqual(
                session.execute(
                    text("SELECT COUNT(*) FROM AULA WHERE codigo = :codigo"),
                    {"codigo": f"{self.prefix}BAD"},
                ).scalar_one(),
                0,
            )

    def test_query_2_returns_controlled_weighted_average(self):
        with self.transaction() as session:
            fixture = self._academic_fixture(session)
            section_id = operations_service.create_seccion(
                {
                    "id_curso": fixture["course_id"],
                    "id_periodo": fixture["period_id"],
                    "codigo": f"{self.prefix}Q2",
                    "modalidad": "PRESENCIAL",
                    "cupo_maximo": 10,
                },
                db_session=session,
            )
            intento_id = session.execute(
                text(
                    "INSERT INTO INTENTO_ASIGNACION "
                    "(id_estudiante, id_seccion, resultado) "
                    "VALUES (:estudiante, :seccion, 'ACEPTADO')"
                ),
                {
                    "estudiante": fixture["student_id"],
                    "seccion": section_id,
                },
            )
            intento_id = session.execute(
                text(
                    "SELECT id_intento FROM INTENTO_ASIGNACION "
                    "WHERE id_estudiante = :estudiante AND id_seccion = :seccion "
                    "ORDER BY id_intento DESC FETCH FIRST 1 ROWS ONLY"
                ),
                {
                    "estudiante": fixture["student_id"],
                    "seccion": section_id,
                },
            ).scalar_one()
            assignment_id = session.execute(
                text(
                    "INSERT INTO ASIGNACION "
                    "(id_estudiante, id_seccion, id_intento, estado) "
                    "VALUES (:estudiante, :seccion, :intento, 'ACTIVA')"
                ),
                {
                    "estudiante": fixture["student_id"],
                    "seccion": section_id,
                    "intento": intento_id,
                },
            )
            assignment_id = session.execute(
                text(
                    "SELECT id_asignacion FROM ASIGNACION "
                    "WHERE id_estudiante = :estudiante AND id_seccion = :seccion"
                ),
                {
                    "estudiante": fixture["student_id"],
                    "seccion": section_id,
                },
            ).scalar_one()
            acta_id = session.execute(
                text(
                    "INSERT INTO ACTA_SECCION "
                    "(id_seccion, estado) "
                    "VALUES (:seccion, 'ABIERTA')"
                ),
                {"seccion": section_id},
            )
            acta_id = session.execute(
                text("SELECT id_acta FROM ACTA_SECCION WHERE id_seccion = :seccion"),
                {"seccion": section_id},
            ).scalar_one()
            session.execute(
                text(
                    "INSERT INTO DETALLE_ACTA "
                    "(id_asignacion, id_acta, nota_final, "
                    "porcentaje_asistencia, estado_resultado) "
                    "VALUES (:asignacion, :acta, 90, 100, 'APROBADO')"
                ),
                {"asignacion": assignment_id, "acta": acta_id},
            )
            session.execute(
                text(
                    "INSERT INTO ACTIVIDAD_EVALUATIVA "
                    "(id_seccion, tipo, nombre, ponderacion, fecha_entrega) "
                    "VALUES (:seccion, 'OTRA', :nombre, 100, "
                    "SYSTIMESTAMP + INTERVAL '1' DAY)"
                ),
                {"seccion": section_id, "nombre": f"Actividad {self.prefix}"},
            )
            session.execute(
                text(
                    "UPDATE ACTA_SECCION "
                    "SET estado = 'CERRADA', fecha_cierre = SYSTIMESTAMP "
                    "WHERE id_acta = :acta"
                ),
                {"acta": acta_id},
            )
            rows = report_service.top_students_by_career(db_session=session)
            result = next(
                row for row in rows if row["CARNE"] == fixture["carne"]
            )
            self.assertEqual(result["CARRERA"], f"Carrera {self.prefix}")
            self.assertEqual(float(result["PROMEDIO_PONDERADO"]), 90.0)
            self.assertEqual(result["POSICION"], 1)

    def test_query_3_returns_only_section_above_ninety_percent(self):
        with self.transaction() as session:
            fixture = self._academic_fixture(session)
            high_id = operations_service.create_seccion(
                {
                    "id_curso": fixture["course_id"],
                    "id_periodo": fixture["period_id"],
                    "codigo": f"{self.prefix}HI",
                    "modalidad": "PRESENCIAL",
                    "cupo_maximo": 10,
                },
                db_session=session,
            )
            low_id = operations_service.create_seccion(
                {
                    "id_curso": fixture["course_id_2"],
                    "id_periodo": fixture["period_id"],
                    "codigo": f"{self.prefix}LO",
                    "modalidad": "PRESENCIAL",
                    "cupo_maximo": 10,
                },
                db_session=session,
            )
            session.execute(
                text(
                    "UPDATE SECCION SET cupo_disponible = 0 "
                    "WHERE id_seccion = :id"
                ),
                {"id": high_id},
            )
            session.execute(
                text(
                    "UPDATE SECCION SET cupo_disponible = 1 "
                    "WHERE id_seccion = :id"
                ),
                {"id": low_id},
            )
            rows = report_service.sections_over_90_percent(db_session=session)
            codes = {row["CODIGO_SECCION"] for row in rows}
            high = next(row for row in rows if row["CODIGO_SECCION"] == f"{self.prefix}HI")
            self.assertIn(f"{self.prefix}HI", codes)
            self.assertNotIn(f"{self.prefix}LO", codes)
            self.assertEqual(float(high["PORCENTAJE_OCUPACION"]), 100.0)

    def test_assignment_procedure_is_deployed_without_commit_or_autonomous_transaction(self):
        with self.transaction() as session:
            deployed = session.execute(
                text(
                    "SELECT COUNT(*) FROM USER_OBJECTS "
                    "WHERE OBJECT_NAME = 'SP_PROCESARASIGNACIONESTUDIANTE' "
                    "AND OBJECT_TYPE = 'PROCEDURE'"
                )
            ).scalar_one()
            if not deployed:
                self.skipTest(
                    "sp_ProcesarAsignacionEstudiante no está desplegado en EDUCA_TEST."
                )
            source = "\n".join(
                row[0]
                for row in session.execute(
                    text(
                        "SELECT TEXT FROM USER_SOURCE "
                        "WHERE NAME = 'SP_PROCESARASIGNACIONESTUDIANTE' "
                        "AND TYPE = 'PROCEDURE' ORDER BY LINE"
                    )
                )
            )
            self.assertNotIn("PRAGMA AUTONOMOUS_TRANSACTION", source.upper())
            self.assertNotIn("COMMIT", source.upper())
            self.assertIn("SAVEPOINT INICIO_ASIGNACION", source.upper())
            self.assertIn("ROLLBACK TO INICIO_ASIGNACION", source.upper())
