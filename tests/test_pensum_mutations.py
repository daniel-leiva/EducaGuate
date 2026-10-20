import os
import unittest
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.models.academic import (
    CarreraPrograma,
    Curso,
    Estudiante,
    EstudiantePensum,
    Pensum,
)
from app.services import pensum_service


class TestPensumMutationsOracle(unittest.TestCase):
    """Pruebas transaccionales de Pensum contra un Oracle de pruebas aislado."""

    @classmethod
    def setUpClass(cls):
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
                "Pruebas Oracle de Pensum omitidas: faltan "
                + ", ".join(missing)
            )

        cls.db_host = os.environ["TEST_DB_HOST"]
        cls.db_port = os.environ["TEST_DB_PORT"]
        cls.db_service = os.environ["TEST_DB_SERVICE"]
        cls.db_user = os.environ["TEST_DB_USER"].upper()
        cls.db_password = os.environ["TEST_DB_PASSWORD"]

        if cls.db_host not in {"127.0.0.1", "localhost"}:
            raise AssertionError("BLOQUEO: Oracle debe ser un host local.")
        if cls.db_port != "1522":
            raise AssertionError("BLOQUEO: las pruebas requieren el puerto 1522.")
        if cls.db_service != "FREEPDB1":
            raise AssertionError("BLOQUEO: servicio Oracle inesperado.")
        if cls.db_user != "EDUCA_TEST":
            raise AssertionError("BLOQUEO: usuario esperado EDUCA_TEST.")

        dsn = URL.create(
            "oracle+oracledb",
            username=cls.db_user,
            password=cls.db_password,
            host=cls.db_host,
            port=int(cls.db_port),
            query={"service_name": cls.db_service},
        )
        cls.engine = create_engine(dsn, pool_pre_ping=True)
        cls.Session = sessionmaker(
            bind=cls.engine,
            autoflush=False,
            autocommit=False,
        )

        with cls.engine.connect() as connection:
            session_user = connection.execute(
                text("SELECT SYS_CONTEXT('USERENV', 'SESSION_USER') FROM DUAL")
            ).scalar()
            con_name = connection.execute(
                text("SELECT SYS_CONTEXT('USERENV', 'CON_NAME') FROM DUAL")
            ).scalar()
            if str(session_user).upper() != "EDUCA_TEST":
                raise AssertionError("BLOQUEO: sesión Oracle no autorizada.")
            if str(con_name).upper() != "FREEPDB1":
                raise AssertionError("BLOQUEO: PDB Oracle no autorizada.")

        cls.run_prefix = uuid4().hex[:10].upper()

    @classmethod
    def tearDownClass(cls):
        engine = getattr(cls, "engine", None)
        if engine is not None:
            engine.dispose()

    def setUp(self):
        self.session = self.Session()
        self.carrera = CarreraPrograma(
            codigo=f"PT-{self.run_prefix}-{uuid4().hex[:6].upper()}",
            nombre="Carrera de Pruebas de Pensum",
            tipo="CARRERA_TECNICA",
            estado="ACTIVO",
        )
        self.session.add(self.carrera)
        self.session.flush()

    def tearDown(self):
        try:
            self.session.rollback()
        finally:
            self.session.close()

    def _create_pensum(self, version="2025-A", year=2025):
        pensum = Pensum(
            id_programa=self.carrera.id_programa,
            version=version,
            anio_vigencia=year,
            estado="VIGENTE",
        )
        self.session.add(pensum)
        self.session.flush()
        return pensum

    def test_create_valid_pensum_and_query_data(self):
        pensum_id = pensum_service.create_pensum(
            {
                "id_programa": self.carrera.id_programa,
                "version": "2026-A",
                "anio_vigencia": 2026,
            },
            db_session=self.session,
        )

        pensum = self.session.get(Pensum, pensum_id)
        self.assertIsNotNone(pensum)
        self.assertEqual(pensum.id_programa, self.carrera.id_programa)
        self.assertEqual(pensum.version, "2026-A")
        self.assertEqual(pensum.anio_vigencia, 2026)
        self.assertEqual(pensum.estado, "VIGENTE")

    def test_update_version_and_year(self):
        pensum = self._create_pensum()

        pensum_service.update_pensum(
            pensum.id_pensum,
            {"version": "2027-B", "anio_vigencia": 2027},
            db_session=self.session,
        )

        self.session.expire_all()
        updated = self.session.get(Pensum, pensum.id_pensum)
        self.assertEqual(updated.version, "2027-B")
        self.assertEqual(updated.anio_vigencia, 2027)
        self.assertEqual(updated.id_programa, self.carrera.id_programa)

    def test_activate_and_deactivate_pensum(self):
        pensum = self._create_pensum()

        pensum_service.deactivate_pensum(
            pensum.id_pensum, db_session=self.session
        )
        self.session.expire_all()
        self.assertEqual(
            self.session.get(Pensum, pensum.id_pensum).estado,
            "INACTIVO",
        )

        pensum_service.activate_pensum(
            pensum.id_pensum, db_session=self.session
        )
        self.session.expire_all()
        self.assertEqual(
            self.session.get(Pensum, pensum.id_pensum).estado,
            "VIGENTE",
        )

    def test_oracle_rejects_duplicate_version_for_same_career(self):
        self._create_pensum(version="UNICA", year=2025)
        duplicate = Pensum(
            id_programa=self.carrera.id_programa,
            version="UNICA",
            anio_vigencia=2026,
            estado="VIGENTE",
        )
        self.session.add(duplicate)

        with self.assertRaises(IntegrityError):
            self.session.flush()

    def test_service_blocks_delete_with_student_dependency(self):
        pensum = self._create_pensum()
        student = Estudiante(
            carne=f"C{self.run_prefix}{uuid4().hex[:6]}",
            dpi=f"{uuid4().int % 10**13:013d}",
            nombres="Estudiante",
            apellidos="Pensum",
            correo_institucional=f"{uuid4().hex[:10]}@test.invalid",
        )
        self.session.add(student)
        self.session.flush()
        self.session.add(
            EstudiantePensum(
                id_estudiante=student.id_estudiante,
                id_pensum=pensum.id_pensum,
                estado="ACTIVO",
            )
        )
        self.session.flush()

        can_delete, reason = pensum_service.check_pensum_deletability(
            pensum.id_pensum, db_session=self.session
        )
        self.assertFalse(can_delete)
        self.assertIn("estudiante", reason.lower())
        with self.assertRaises(ValueError):
            pensum_service.delete_pensum_exceptional(
                pensum.id_pensum, db_session=self.session
            )
        self.assertIsNotNone(self.session.get(Pensum, pensum.id_pensum))

    def test_service_blocks_delete_with_course_dependency(self):
        pensum = self._create_pensum(version="CON-CURSO")
        course = Curso(
            codigo=f"CT-{self.run_prefix}-{uuid4().hex[:6].upper()}",
            nombre="Curso de Dependencia",
            creditos=3,
            horas_teoricas=2,
            horas_practicas=1,
        )
        self.session.add(course)
        self.session.flush()
        self.session.execute(
            text(
                "INSERT INTO PENSUM_CURSO "
                "(id_pensum, id_curso, nivel_ciclo_sugerido, obligatorio) "
                "VALUES (:id_pensum, :id_curso, 1, 'S')"
            ),
            {"id_pensum": pensum.id_pensum, "id_curso": course.id_curso},
        )
        self.session.flush()

        can_delete, reason = pensum_service.check_pensum_deletability(
            pensum.id_pensum, db_session=self.session
        )
        self.assertFalse(can_delete)
        self.assertIn("curso", reason.lower())
        with self.assertRaises(ValueError):
            pensum_service.delete_pensum_exceptional(
                pensum.id_pensum, db_session=self.session
            )
        self.assertIsNotNone(self.session.get(Pensum, pensum.id_pensum))

    def test_delete_pensum_without_dependencies(self):
        pensum = self._create_pensum(version="ELIMINABLE")

        can_delete, reason = pensum_service.check_pensum_deletability(
            pensum.id_pensum, db_session=self.session
        )
        self.assertTrue(can_delete)
        self.assertIsNone(reason)

        pensum_service.delete_pensum_exceptional(
            pensum.id_pensum, db_session=self.session
        )
        self.session.flush()
        self.assertIsNone(self.session.get(Pensum, pensum.id_pensum))

    def test_oracle_rejects_year_outside_allowed_range(self):
        invalid_pensum = Pensum(
            id_programa=self.carrera.id_programa,
            version="ANIO-INVALIDO",
            anio_vigencia=1999,
            estado="VIGENTE",
        )
        self.session.add(invalid_pensum)

        with self.assertRaises(IntegrityError):
            self.session.flush()


if __name__ == "__main__":
    unittest.main()
