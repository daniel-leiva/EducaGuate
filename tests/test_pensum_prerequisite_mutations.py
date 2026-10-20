import os
import unittest
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.models.academic import CarreraPrograma, Curso, Pensum, PensumCurso, Prerrequisito
from app.services import pensum_service


class TestPensumPrerequisiteMutationsOracle(unittest.TestCase):
    """Pruebas Oracle aisladas de malla curricular y prerrequisitos."""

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
                "Pruebas Oracle de prerrequisitos omitidas: faltan "
                + ", ".join(missing)
            )

        cls.db_host = os.environ["TEST_DB_HOST"]
        cls.db_port = os.environ["TEST_DB_PORT"]
        cls.db_service = os.environ["TEST_DB_SERVICE"]
        cls.db_user = os.environ["TEST_DB_USER"].upper()
        cls.db_password = os.environ["TEST_DB_PASSWORD"]

        if cls.db_host != "127.0.0.1":
            raise AssertionError("BLOQUEO: Oracle debe usar exclusivamente 127.0.0.1.")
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
        cls.Session = sessionmaker(bind=cls.engine, autoflush=False, autocommit=False)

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
        self.career = CarreraPrograma(
            codigo=f"PR-{self.run_prefix}-{uuid4().hex[:6].upper()}",
            nombre="Carrera de pruebas de prerrequisitos",
            tipo="CARRERA_TECNICA",
            estado="ACTIVO",
        )
        self.session.add(self.career)
        self.session.flush()
        self.pensum = Pensum(
            id_programa=self.career.id_programa,
            version=f"PR-{uuid4().hex[:8].upper()}",
            anio_vigencia=2026,
            estado="VIGENTE",
        )
        self.session.add(self.pensum)
        self.session.flush()
        self.courses = []
        for code in ("PRE-101", "PRE-201", "PRE-301"):
            course = Curso(
                codigo=f"{code}-{self.run_prefix}",
                nombre=f"Curso {code}",
                creditos=3,
                horas_teoricas=2,
                horas_practicas=1,
            )
            self.session.add(course)
            self.session.flush()
            self.courses.append(course)
            pensum_service.add_pensum_course(
                self.pensum.id_pensum,
                {
                    "id_curso": course.id_curso,
                    "nivel_ciclo_sugerido": len(self.courses),
                    "obligatorio": "S",
                },
                self.session,
            )

    def tearDown(self):
        try:
            self.session.rollback()
        finally:
            self.session.close()

    def test_create_and_query_prerequisite(self):
        relation = pensum_service.add_prerequisite(
            self.pensum.id_pensum,
            {
                "id_curso_objetivo": self.courses[1].id_curso,
                "id_curso_requerido": self.courses[0].id_curso,
            },
            self.session,
        )
        self.assertIsNotNone(
            self.session.get(
                Prerrequisito,
                (
                    relation.id_pensum,
                    relation.id_curso_objetivo,
                    relation.id_curso_requerido,
                ),
            )
        )

    def test_multiple_prerequisites_and_cycle_protection(self):
        add = pensum_service.add_prerequisite
        add(
            self.pensum.id_pensum,
            {"id_curso_objetivo": self.courses[2].id_curso, "id_curso_requerido": self.courses[0].id_curso},
            self.session,
        )
        add(
            self.pensum.id_pensum,
            {"id_curso_objetivo": self.courses[2].id_curso, "id_curso_requerido": self.courses[1].id_curso},
            self.session,
        )
        add(
            self.pensum.id_pensum,
            {"id_curso_objetivo": self.courses[1].id_curso, "id_curso_requerido": self.courses[0].id_curso},
            self.session,
        )
        with self.assertRaises(ValueError):
            add(
                self.pensum.id_pensum,
                {"id_curso_objetivo": self.courses[0].id_curso, "id_curso_requerido": self.courses[2].id_curso},
                self.session,
            )

    def test_duplicate_is_rejected_by_service_and_database(self):
        data = {
            "id_curso_objetivo": self.courses[1].id_curso,
            "id_curso_requerido": self.courses[0].id_curso,
        }
        pensum_service.add_prerequisite(self.pensum.id_pensum, data, self.session)
        with self.assertRaises(ValueError):
            pensum_service.add_prerequisite(self.pensum.id_pensum, data, self.session)

        with self.assertRaises(IntegrityError):
            self.session.execute(
                text(
                    "INSERT INTO PRERREQUISITO "
                    "(id_pensum, id_curso_objetivo, id_curso_requerido) "
                    "VALUES (:p, :o, :r)"
                ),
                {
                    "p": self.pensum.id_pensum,
                    "o": self.courses[1].id_curso,
                    "r": self.courses[0].id_curso,
                },
            )

    def test_update_and_delete_relation_preserve_assignments(self):
        relation = pensum_service.add_prerequisite(
            self.pensum.id_pensum,
            {"id_curso_objetivo": self.courses[2].id_curso, "id_curso_requerido": self.courses[0].id_curso},
            self.session,
        )
        pensum_service.update_prerequisite(
            self.pensum.id_pensum,
            relation.id_curso_objetivo,
            relation.id_curso_requerido,
            {"id_curso_requerido": self.courses[1].id_curso},
            self.session,
        )
        pensum_service.delete_prerequisite(
            self.pensum.id_pensum,
            relation.id_curso_objetivo,
            self.courses[1].id_curso,
            self.session,
        )
        self.assertIsNotNone(
            self.session.get(
                PensumCurso,
                (self.pensum.id_pensum, self.courses[2].id_curso),
            )
        )


if __name__ == "__main__":
    unittest.main()
