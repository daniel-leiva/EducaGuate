import os
import unittest
from sqlalchemy.engine import URL
from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app import create_app
from app.models.academic import CarreraPrograma, Pensum, Curso
from app.services import course_service


class TestCourseMutationsOracle(unittest.TestCase):
    """
    Suite transaccional para CURSO ejecutada EXCLUSIVAMENTE contra el motor Oracle real
    aislado (contenedor efímero 'oracle_test_db', puerto 1522, usuario EDUCA_TEST).

    Comprueba las restricciones REALES del DDL (uq_curso_codigo, ck_curso_creditos,
    ck_curso_horas, fk_pensum_curso_curso) que SQLite no puede reproducir.
    Se omite automáticamente si TEST_DB_PORT / TEST_DB_PASSWORD no están definidas.
    """

    test_engine = None
    TestSession = None

    @classmethod
    def setUpClass(cls):
        if not os.environ.get("TEST_DB_PORT") or not os.environ.get("TEST_DB_PASSWORD"):
            raise unittest.SkipTest(
                "Pruebas transaccionales de CURSO omitidas: faltan TEST_DB_PORT y TEST_DB_PASSWORD. "
                "Se ejecutan únicamente contra el contenedor temporal aislado en puerto 1522."
            )


        # Identificador exclusivo de esta ejecución de pruebas.
        cls.run_prefix = f"TC{uuid4().hex[:12].upper()}"
        cls._seq = 0
        cls.carrera_id = None
        cls.pensum_id = None

        cls.db_host = os.environ.get("TEST_DB_HOST", "127.0.0.1")
        cls.db_port = os.environ.get("TEST_DB_PORT", "1522")
        cls.db_service = os.environ.get("TEST_DB_SERVICE", "FREEPDB1")
        cls.db_user = os.environ.get("TEST_DB_USER", "EDUCA_TEST").upper()
        cls.db_pass = os.environ["TEST_DB_PASSWORD"]

        # Protocolo de aislamiento multifactor obligatorio
        if cls.db_port != "1522":
            raise AssertionError(
                "BLOQUEO: las pruebas deben utilizar el puerto 1522."
            )

        if cls.db_host not in ("127.0.0.1", "localhost"):
            raise AssertionError(
                "BLOQUEO: las pruebas requieren Oracle local."
            )

        if cls.db_service != "FREEPDB1":
            raise AssertionError(
                "BLOQUEO: servicio Oracle inesperado."
            )
        if cls.db_user != "EDUCA_TEST":
            raise AssertionError(f"BLOQUEO DE SEGURIDAD: usuario esperado EDUCA_TEST, recibido '{cls.db_user}'.")

        dsn = URL.create(
            "oracle+oracledb",
            username=cls.db_user,
            password=cls.db_pass,
            host=cls.db_host,
            port=int(cls.db_port),
            query={"service_name": cls.db_service},
        )
        cls.test_engine = create_engine(dsn, pool_pre_ping=True)
        cls.TestSession = sessionmaker(bind=cls.test_engine, autocommit=False, autoflush=False)

        with cls.test_engine.connect() as conn:
            userenv_user = conn.execute(
                text("SELECT SYS_CONTEXT('USERENV', 'SESSION_USER') FROM DUAL")
            ).scalar()
            userenv_pdb = conn.execute(
                text("SELECT SYS_CONTEXT('USERENV', 'CON_NAME') FROM DUAL")
            ).scalar()
            if userenv_user != "EDUCA_TEST":
                raise AssertionError(f"BLOQUEO DE SEGURIDAD: sesión activa '{userenv_user}', se espera EDUCA_TEST.")
            if userenv_pdb != "FREEPDB1":
                raise AssertionError(f"BLOQUEO DE SEGURIDAD: PDB activa '{userenv_pdb}', se espera FREEPDB1.")

        cls.app = create_app()
        cls.app.config["TESTING"] = True
        cls.app.extensions["db_engine"] = cls.test_engine
        cls.app.extensions["db_session_factory"] = cls.TestSession

        # Datos exclusivos de esta ejecución.
        with cls.TestSession.begin() as session:
            carrera = CarreraPrograma(
                codigo=f"TC-{cls.run_prefix[2:]}",
                nombre="Carrera Soporte Curso Test",
                tipo="CARRERA_TECNICA",
                estado="ACTIVO",
            )
            session.add(carrera)
            session.flush()
            cls.carrera_id = carrera.id_programa

            pensum = Pensum(
                id_programa=cls.carrera_id,
                version="2099",
                anio_vigencia=2099,
                estado="VIGENTE",
            )
            session.add(pensum)
            session.flush()
            cls.pensum_id = pensum.id_pensum

    @classmethod
    def tearDownClass(cls):
        try:
            if cls.TestSession is not None:
                with cls.TestSession.begin() as session:

                    # Eliminar únicamente dependencias del pensum de prueba.
                    if cls.pensum_id is not None:
                        session.execute(
                            text(
                                "DELETE FROM PENSUM_CURSO "
                                "WHERE id_pensum = :id"
                            ),
                            {"id": cls.pensum_id},
                        )

                    # Eliminar solo cursos creados en esta ejecución.
                    if hasattr(cls, "run_prefix"):
                        session.execute(
                            text(
                                "DELETE FROM CURSO "
                                "WHERE codigo LIKE :prefix"
                            ),
                            {"prefix": f"{cls.run_prefix}%"},
                        )

                    # Eliminar el pensum creado para la suite.
                    if cls.pensum_id is not None:
                        session.execute(
                            text(
                                "DELETE FROM PENSUM "
                                "WHERE id_pensum = :id"
                            ),
                            {"id": cls.pensum_id},
                        )

                    # Finalmente eliminar su carrera.
                    if cls.carrera_id is not None:
                        session.execute(
                            text(
                                "DELETE FROM CARRERA_PROGRAMA "
                                "WHERE id_programa = :id"
                            ),
                            {"id": cls.carrera_id},
                        )
        finally:
            if cls.test_engine is not None:
                cls.test_engine.dispose()

    def _next_code(self):
        type(self)._seq += 1
        return f"{type(self).run_prefix}{type(self)._seq:04d}"

    # 1. Alta válida ----------------------------------------------------------
    def test_01_create_course_valid(self):
        code = self._next_code()
        with self.app.app_context():
            new_id = course_service.create_course({
                "codigo": code,
                "nombre": "Curso Transaccional",
                "creditos": 4,
                "horas_teoricas": Decimal("2.50"),
                "horas_practicas": Decimal("1.50"),
            })
            self.assertIsInstance(new_id, int)

            with self.TestSession() as s:
                c = s.get(Curso, new_id)
                self.assertIsNotNone(c)
                self.assertEqual(c.codigo, code)
                self.assertEqual(c.creditos, 4)
                self.assertEqual(Decimal(c.horas_teoricas), Decimal("2.50"))

    # 2. Restricción del DDL: créditos > 0 -----------------------------------
    def test_02_ck_curso_creditos_enforced(self):
        with self.TestSession() as s:
            s.add(Curso(codigo=self._next_code(), nombre="Credito Invalido", creditos=0,
                        horas_teoricas=Decimal("1.00"), horas_practicas=Decimal("0.00")))
            with self.assertRaises(IntegrityError):
                s.flush()
            s.rollback()

    # 3. Restricción del DDL: suma de horas > 0 ------------------------------
    def test_03_ck_curso_horas_enforced(self):
        with self.TestSession() as s:
            s.add(Curso(codigo=self._next_code(), nombre="Horas Invalidas", creditos=3,
                        horas_teoricas=Decimal("0.00"), horas_practicas=Decimal("0.00")))
            with self.assertRaises(IntegrityError):
                s.flush()
            s.rollback()

    # 4. Restricción de unicidad real ----------------------------------------
    def test_04_uq_curso_codigo_enforced(self):
        code = self._next_code()
        with self.app.app_context():
            course_service.create_course({
                "codigo": code, "nombre": "Original", "creditos": 3,
                "horas_teoricas": 2, "horas_practicas": 1,
            })
        with self.TestSession() as s:
            s.add(Curso(codigo=code, nombre="Duplicado", creditos=3,
                        horas_teoricas=Decimal("2.00"), horas_practicas=Decimal("1.00")))
            with self.assertRaises(IntegrityError):
                s.flush()
            s.rollback()

    # 5. Servicio rechaza código duplicado -----------------------------------
    def test_05_service_rejects_duplicate_code(self):
        code = self._next_code()
        with self.app.app_context():
            course_service.create_course({
                "codigo": code, "nombre": "Uno", "creditos": 3,
                "horas_teoricas": 2, "horas_practicas": 1,
            })
            with self.assertRaises(ValueError):
                course_service.create_course({
                    "codigo": code, "nombre": "Dos", "creditos": 3,
                    "horas_teoricas": 2, "horas_practicas": 1,
                })

    # 6. Bloqueo de eliminación por FK real y revalidación en transacción ----
    def test_06_delete_blocked_by_real_fk(self):
        with self.app.app_context():
            curso_id = course_service.create_course({
                "codigo": self._next_code(), "nombre": "Con Dependencias", "creditos": 3,
                "horas_teoricas": 2, "horas_practicas": 1,
            })

            with self.TestSession() as s:
                s.execute(
                    text(
                        "INSERT INTO PENSUM_CURSO (id_pensum, id_curso, nivel_ciclo_sugerido, obligatorio) "
                        "VALUES (:p, :c, 1, 'S')"
                    ),
                    {"p": self.pensum_id, "c": curso_id},
                )
                s.commit()

            # El servicio detecta la dependencia y no elimina.
            with self.assertRaises(ValueError):
                course_service.delete_course_exceptional(curso_id)

            # El motor Oracle rechaza el borrado directo con ORA-02292 (FK real).
            with self.TestSession() as s:
                curso = s.get(Curso, curso_id)
                s.delete(curso)
                with self.assertRaises(IntegrityError):
                    s.flush()
                s.rollback()

    # 7. Edición persistente --------------------------------------------------
    def test_07_update_persists(self):
        with self.app.app_context():
            curso_id = course_service.create_course({
                "codigo": self._next_code(), "nombre": "Editable", "creditos": 3,
                "horas_teoricas": 2, "horas_practicas": 1,
            })
            new_code = self._next_code()
            course_service.update_course(curso_id, {
                "codigo": new_code, "nombre": "Editado", "creditos": 5,
                "horas_teoricas": 3, "horas_practicas": 2,
            })
            with self.TestSession() as s:
                c = s.get(Curso, curso_id)
                self.assertEqual(c.codigo, new_code)
                self.assertEqual(c.creditos, 5)

    # 8. Rollback total sin residuos -----------------------------------------
    def test_08_rollback_leaves_no_residue(self):
        code = self._next_code()
        session = self.TestSession()
        try:
            curso = Curso(codigo=code, nombre="Rollback", creditos=3,
                          horas_teoricas=Decimal("2.00"), horas_practicas=Decimal("1.00"))
            session.add(curso)
            session.flush()
            session.rollback()
        finally:
            session.close()

        with self.TestSession() as verify:
            count = verify.execute(
                text("SELECT COUNT(*) FROM CURSO WHERE codigo = :c"), {"c": code}
            ).scalar()
            self.assertEqual(count, 0)


if __name__ == "__main__":
    unittest.main()
