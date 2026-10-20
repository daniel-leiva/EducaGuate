"""Integración Oracle reversible del Bloque 3; no se ejecuta por defecto."""

import os
import unittest
from contextlib import contextmanager
from datetime import date, datetime
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import DatabaseError
from sqlalchemy.orm import Session

from app.services import evaluation_service, report_service


class TestEvaluationOracle(unittest.TestCase):
    """Pruebas temporales contra EDUCA_TEST sin commits ni cambios de esquema."""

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
        if (cls.host, cls.port, cls.service, cls.user) != (
            "127.0.0.1", "1522", "FREEPDB1", "EDUCA_TEST"
        ):
            raise unittest.SkipTest(
                "La integración exige EDUCA_TEST en 127.0.0.1:1522/FREEPDB1."
            )
        cls.engine = create_engine(URL.create(
            "oracle+oracledb",
            username=cls.user,
            password=os.environ["TEST_DB_PASSWORD"],
            host=cls.host,
            port=int(cls.port),
            query={"service_name": cls.service},
        ))
        with cls.engine.connect() as connection:
            session_user, con_name = connection.execute(text(
                "SELECT SYS_CONTEXT('USERENV', 'SESSION_USER'), "
                "SYS_CONTEXT('USERENV', 'CON_NAME') FROM DUAL"
            )).one()
        if session_user != "EDUCA_TEST" or con_name != "FREEPDB1":
            cls.engine.dispose()
            raise unittest.SkipTest("La conexión no pertenece a EDUCA_TEST/FREEPDB1.")
        cls.prefix = f"EV{uuid4().hex[:10].upper()}"

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "engine", None) is not None:
            cls.engine.dispose()

    @contextmanager
    def transaction(self):
        connection = self.engine.connect()
        transaction = connection.begin()
        session = Session(bind=connection, autoflush=False, expire_on_commit=False)
        try:
            yield session
        finally:
            session.close()
            transaction.rollback()
            connection.close()

    def _fixture(self, session: Session) -> dict[str, int | str]:
        suffix = f"{self.prefix}{uuid4().hex[:4].upper()}"
        course_code = f"{suffix}C"
        period_cycle = f"Z{suffix[:5]}"
        carne = f"{suffix}E"
        session.execute(text(
            "INSERT INTO CURSO "
            "(codigo, nombre, creditos, horas_teoricas, horas_practicas) "
            "VALUES (:codigo, :nombre, 3, 3, 0)"
        ), {"codigo": course_code, "nombre": f"Curso {suffix}"})
        course_id = session.execute(text(
            "SELECT id_curso FROM CURSO WHERE codigo = :codigo"
        ), {"codigo": course_code}).scalar_one()
        session.execute(text(
            "INSERT INTO PERIODO_ACADEMICO "
            "(anio, ciclo, fecha_inicio, fecha_fin, estado) "
            "VALUES (2026, :ciclo, DATE '2026-01-01', DATE '2026-12-31', 'ACTIVO')"
        ), {"ciclo": period_cycle})
        period_id = session.execute(text(
            "SELECT id_periodo FROM PERIODO_ACADEMICO WHERE ciclo = :ciclo"
        ), {"ciclo": period_cycle}).scalar_one()
        session.execute(text(
            "INSERT INTO ESTUDIANTE "
            "(carne, dpi, nombres, apellidos, correo_institucional) "
            "VALUES (:carne, :dpi, :nombres, :apellidos, :correo)"
        ), {
            "carne": carne,
            "dpi": f"{uuid4().int % 10**13:013d}",
            "nombres": "Estudiante",
            "apellidos": suffix,
            "correo": f"{suffix.lower()}@example.test",
        })
        student_id = session.execute(text(
            "SELECT id_estudiante FROM ESTUDIANTE WHERE carne = :carne"
        ), {"carne": carne}).scalar_one()
        session.execute(text(
            "INSERT INTO SECCION "
            "(id_curso, id_periodo, codigo, modalidad, cupo_maximo, "
            "cupo_disponible, estado) "
            "VALUES (:curso, :periodo, :codigo, 'PRESENCIAL', 30, 30, 'PLANIFICADA')"
        ), {
            "curso": course_id, "periodo": period_id, "codigo": f"{suffix}S"
        })
        section_id = session.execute(text(
            "SELECT id_seccion FROM SECCION WHERE codigo = :codigo"
        ), {"codigo": f"{suffix}S"}).scalar_one()
        session.execute(text(
            "INSERT INTO INTENTO_ASIGNACION "
            "(id_estudiante, id_seccion, fecha_hora, resultado) "
            "VALUES (:estudiante, :seccion, SYSTIMESTAMP, 'ACEPTADO')"
        ), {"estudiante": student_id, "seccion": section_id})
        attempt_id = session.execute(text(
            "SELECT id_intento FROM INTENTO_ASIGNACION "
            "WHERE id_estudiante = :estudiante AND id_seccion = :seccion"
        ), {"estudiante": student_id, "seccion": section_id}).scalar_one()
        session.execute(text(
            "INSERT INTO ASIGNACION "
            "(id_estudiante, id_seccion, id_intento, fecha_asignacion, estado) "
            "VALUES (:estudiante, :seccion, :intento, SYSTIMESTAMP, 'ACTIVA')"
        ), {
            "estudiante": student_id, "seccion": section_id, "intento": attempt_id
        })
        assignment_id = session.execute(text(
            "SELECT id_asignacion FROM ASIGNACION WHERE id_intento = :intento"
        ), {"intento": attempt_id}).scalar_one()
        return {
            "section_id": section_id,
            "student_id": student_id,
            "assignment_id": assignment_id,
            "carne": carne,
        }

    def _create_activities(self, session: Session, section_id: int):
        first = evaluation_service.create_activity(section_id, {
            "tipo": "TAREA", "nombre": "Tarea Oracle", "ponderacion": 60,
            "fecha_entrega": "2026-11-01T10:00",
        }, db_session=session)
        second = evaluation_service.create_activity(section_id, {
            "tipo": "EXAMEN_PARCIAL", "nombre": "Parcial Oracle",
            "ponderacion": 40, "fecha_entrega": "2026-11-15T10:00",
        }, db_session=session)
        return first, second

    def test_activities_crud_and_weight_constraint(self):
        with self.transaction() as session:
            fixture = self._fixture(session)
            first, second = self._create_activities(session, fixture["section_id"])
            evaluation_service.update_activity(first, {
                "tipo": "TAREA", "nombre": "Tarea editada", "ponderacion": 60,
                "fecha_entrega": "2026-11-02T10:00",
            }, db_session=session)
            with self.assertRaises(ValueError):
                evaluation_service.create_activity(fixture["section_id"], {
                    "tipo": "FORO", "nombre": "Exceso", "ponderacion": 1,
                    "fecha_entrega": "2026-11-20T10:00",
                }, db_session=session)
            evaluation_service.delete_activity(second, db_session=session)
            self.assertEqual(len(evaluation_service.list_activities(
                fixture["section_id"], db_session=session
            )), 1)

    def test_notes_attendance_and_closed_acta_triggers(self):
        with self.transaction() as session:
            fixture = self._fixture(session)
            first, second = self._create_activities(session, fixture["section_id"])
            evaluation_service.save_grade(
                fixture["assignment_id"], first, 60, db_session=session
            )
            evaluation_service.save_grade(
                fixture["assignment_id"], second, 40, db_session=session
            )
            session_id = evaluation_service.create_class_session(
                fixture["section_id"],
                {"fecha": "2026-11-03T08:00", "tema": "Tema Oracle"},
                db_session=session,
            )
            evaluation_service.save_attendance(
                fixture["assignment_id"], session_id, "PRESENTE", db_session=session
            )
            evaluation_service.save_attendance(
                fixture["assignment_id"], session_id, "AUSENTE", db_session=session
            )
            summary = evaluation_service.attendance_summary(
                fixture["section_id"], db_session=session
            )
            self.assertEqual(summary[0]["porcentaje"], 0)
            self.assertFalse(summary[0]["cumple_minimo"])

            session.execute(text(
                "INSERT INTO ACTA_SECCION (id_seccion, estado) "
                "VALUES (:seccion, 'ABIERTA')"
            ), {"seccion": fixture["section_id"]})
            acta_id = session.execute(text(
                "SELECT id_acta FROM ACTA_SECCION WHERE id_seccion = :seccion"
            ), {"seccion": fixture["section_id"]}).scalar_one()
            session.execute(text(
                "INSERT INTO DETALLE_ACTA "
                "(id_asignacion, id_acta, nota_final, "
                "porcentaje_asistencia, estado_resultado) "
                "VALUES (:asignacion, :acta, 100, 100, 'APROBADO')"
            ), {"asignacion": fixture["assignment_id"], "acta": acta_id})
            self.assertEqual(session.execute(text(
                "SELECT estado_resultado FROM DETALLE_ACTA "
                "WHERE id_asignacion = :asignacion"
            ), {"asignacion": fixture["assignment_id"]}).scalar_one(), "APROBADO")
            session.execute(text(
                "UPDATE ACTA_SECCION SET estado = 'CERRADA', "
                "fecha_cierre = SYSTIMESTAMP WHERE id_acta = :acta"
            ), {"acta": acta_id})
            with self.assertRaises(DatabaseError) as caught:
                with session.begin_nested():
                    evaluation_service.save_grade(
                        fixture["assignment_id"], first, 59, db_session=session
                    )
            self.assertIn("ORA-20007", str(caught.exception.orig))
            self.assertEqual(session.execute(text(
                "SELECT nota_obtenida FROM NOTA_ACTIVIDAD "
                "WHERE id_asignacion = :asignacion AND id_actividad = :actividad"
            ), {
                "asignacion": fixture["assignment_id"],
                "actividad": first,
            }).scalar_one(), 60)

    def test_query_7_returns_controlled_insolvent_student(self):
        with self.transaction() as session:
            fixture = self._fixture(session)
            first, second = self._create_activities(session, fixture["section_id"])
            session.execute(text(
                "INSERT INTO ACTA_SECCION (id_seccion, estado) "
                "VALUES (:seccion, 'ABIERTA')"
            ), {"seccion": fixture["section_id"]})
            acta_id = session.execute(text(
                "SELECT id_acta FROM ACTA_SECCION WHERE id_seccion = :seccion"
            ), {"seccion": fixture["section_id"]}).scalar_one()
            session.execute(text(
                "INSERT INTO DETALLE_ACTA "
                "(id_asignacion, id_acta, nota_final, "
                "porcentaje_asistencia, estado_resultado) "
                "VALUES (:asignacion, :acta, 100, 100, 'APROBADO')"
            ), {"asignacion": fixture["assignment_id"], "acta": acta_id})
            self.assertEqual(session.execute(text(
                "SELECT estado_resultado FROM DETALLE_ACTA "
                "WHERE id_asignacion = :asignacion"
            ), {"asignacion": fixture["assignment_id"]}).scalar_one(), "APROBADO")
            session.execute(text(
                "UPDATE ACTA_SECCION SET estado = 'CERRADA', "
                "fecha_cierre = SYSTIMESTAMP WHERE id_acta = :acta"
            ), {"acta": acta_id})
            session.execute(text(
                "INSERT INTO CUOTA "
                "(id_estudiante, periodo_cobro, monto, fecha_vencimiento, estado) "
                "VALUES (:estudiante, :periodo, 125, DATE '2026-01-01', 'PENDIENTE')"
            ), {
                "estudiante": fixture["student_id"],
                "periodo": "2026-11",
            })
            rows = report_service.high_average_insolvent_students(
                fixture["carne"], db_session=session
            )
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["CARNE"], fixture["carne"])
            self.assertGreater(float(rows[0]["PROMEDIO"]), 85)
            self.assertEqual(float(rows[0]["DEUDA_VENCIDA"]), 125)


if __name__ == "__main__":
    unittest.main()
