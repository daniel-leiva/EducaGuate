import unittest
from decimal import Decimal

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.models.base import Base
from app.models.academic import Curso
from app.services import course_service


class TestCourseServices(unittest.TestCase):
    """
    Pruebas de servicio y mapeo ORM para CURSO usando SQLite en memoria.
    NO se asume equivalencia con Oracle: las restricciones CHECK/UNIQUE reales se
    validan en tests/test_course_mutations.py contra el Oracle aislado EDUCA_TEST.
    """

    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(cls.engine)
        cls.Session = sessionmaker(bind=cls.engine, autocommit=False, autoflush=False)

    def setUp(self):
        self.session = self.Session()
        # Tablas dependientes mínimas (nombres/columnas del DDL oficial) para ejercitar
        # el control de dependencias de eliminación sin tocar Oracle.
        for ddl in (
            "CREATE TABLE IF NOT EXISTS PENSUM_CURSO (id_pensum INTEGER, id_curso INTEGER)",
            "CREATE TABLE IF NOT EXISTS MODULO_TEMATICO (id_modulo INTEGER, id_curso INTEGER)",
            "CREATE TABLE IF NOT EXISTS EQUIVALENCIA (id_equivalencia INTEGER, id_curso_reconocido INTEGER)",
            """CREATE TABLE IF NOT EXISTS SECCION (
                id_seccion INTEGER, id_curso INTEGER, id_periodo INTEGER,
                codigo VARCHAR(20), modalidad VARCHAR(15),
                cupo_maximo INTEGER, cupo_disponible INTEGER,
                enlace_virtual VARCHAR(500), estado VARCHAR(15)
            )""",
        ):
            self.session.execute(text(ddl))
        self.session.commit()

    def tearDown(self):
        self.session.rollback()
        self.session.close()

    # Helpers -----------------------------------------------------------------
    def _create(self, codigo="CUR-001", nombre="Curso Demo", creditos=3, ht=2, hp=2):
        return course_service.create_course(
            {
                "codigo": codigo,
                "nombre": nombre,
                "creditos": creditos,
                "horas_teoricas": ht,
                "horas_practicas": hp,
            },
            db_session=self.session,
        )

    # 1. Mapeo ORM contra DDL ------------------------------------------------
    def test_01_orm_mapping_against_ddl(self):
        self.assertEqual(Curso.__tablename__, "CURSO")
        cols = {c.name for c in Curso.__table__.columns}
        self.assertEqual(
            cols,
            {"id_curso", "codigo", "nombre", "creditos", "horas_teoricas", "horas_practicas"},
        )
        self.assertTrue(Curso.__table__.columns["id_curso"].primary_key)
        self.assertTrue(Curso.__table__.columns["codigo"].unique)
        # La tabla CURSO no tiene columna de estado en el DDL oficial.
        self.assertNotIn("estado", cols)

    # 2. Creación -------------------------------------------------------------
    def test_02_create_returns_id_and_persists(self):
        new_id = self._create(codigo="CUR-100", nombre="Algoritmos", creditos=4, ht=3, hp=1)
        self.assertIsNotNone(new_id)
        self.session.flush()
        curso = course_service.get_course_by_id(new_id, db_session=self.session)
        self.assertIsNotNone(curso)
        self.assertEqual(curso.codigo, "CUR-100")
        self.assertEqual(curso.nombre, "Algoritmos")
        self.assertEqual(curso.creditos, 4)
        self.assertEqual(Decimal(curso.horas_teoricas), Decimal("3.00"))
        self.assertEqual(Decimal(curso.horas_practicas), Decimal("1.00"))

    def test_03_code_normalized_and_unique(self):
        self._create(codigo="cur-abc")
        self.session.flush()
        curso = course_service.get_course_by_codigo("cur-abc", db_session=self.session)
        self.assertIsNotNone(curso)
        self.assertEqual(curso.codigo, "CUR-ABC")
        self.assertFalse(course_service.is_course_code_available("CUR-ABC", db_session=self.session))
        self.assertTrue(course_service.is_course_code_available("CUR-XYZ", db_session=self.session))
        self.assertTrue(
            course_service.is_course_code_available(
                "CUR-ABC", exclude_id=curso.id_curso, db_session=self.session
            )
        )

    # 3. Listado, búsqueda y paginación --------------------------------------
    def test_04_list_search_and_pagination(self):
        self._create(codigo="CUR-001", nombre="Programación I")
        self._create(codigo="CUR-002", nombre="Bases de Datos")
        self._create(codigo="CUR-003", nombre="Programación II")
        self.session.flush()

        page1 = course_service.list_courses(page=1, per_page=2, db_session=self.session)
        self.assertEqual(page1["total"], 3)
        self.assertEqual(page1["total_pages"], 2)
        self.assertEqual(len(page1["items"]), 2)
        self.assertEqual(page1["items"][0].codigo, "CUR-001")

        page2 = course_service.list_courses(page=2, per_page=2, db_session=self.session)
        self.assertEqual(len(page2["items"]), 1)
        self.assertEqual(page2["items"][0].codigo, "CUR-003")

        by_code = course_service.list_courses(search="CUR-00", db_session=self.session)
        self.assertEqual(by_code["total"], 3)

        by_name = course_service.list_courses(search="programaci", db_session=self.session)
        self.assertEqual(by_name["total"], 2)

        none = course_service.list_courses(search="inexistente", db_session=self.session)
        self.assertEqual(none["total"], 0)

        # El escape de comodines debe impedir coincidencias amplias por '%'.
        literal = course_service.list_courses(search="%", db_session=self.session)
        self.assertEqual(literal["total"], 0)

    # 4. Validaciones de servicio --------------------------------------------
    def test_05_validation_errors(self):
        base = {"codigo": "CUR-900", "nombre": "Válido", "creditos": 3, "horas_teoricas": 2, "horas_practicas": 2}
        cases = [
            ({**base, "codigo": ""}, "código"),
            ({**base, "codigo": "X" * 21}, "código"),
            ({**base, "nombre": ""}, "nombre"),
            ({**base, "nombre": "N" * 121}, "nombre"),
            ({**base, "creditos": 0}, "créditos"),
            ({**base, "creditos": -1}, "créditos"),
            ({**base, "creditos": 1000}, "créditos"),
            ({**base, "creditos": "3.5"}, "créditos"),
            ({**base, "creditos": "abc"}, "créditos"),
            ({**base, "horas_teoricas": -1}, "horas"),
            ({**base, "horas_practicas": -1}, "horas"),
            ({**base, "horas_teoricas": 0, "horas_practicas": 0}, "horas"),
            ({**base, "horas_teoricas": 1000, "horas_practicas": 0}, "horas"),
            ({**base, "horas_teoricas": "abc"}, "horas"),
        ]
        for data, keyword in cases:
            with self.subTest(data=data):
                with self.assertRaises(ValueError) as ctx:
                    course_service.create_course(data, db_session=self.session)
                self.assertIn(keyword.lower(), str(ctx.exception).lower())

    # 5. Edición --------------------------------------------------------------
    def test_06_update(self):
        cid = self._create(codigo="CUR-200", nombre="Original", creditos=2, ht=1, hp=1)
        self.session.flush()
        course_service.update_course(
            cid,
            {"codigo": "CUR-201", "nombre": "Actualizado", "creditos": 5, "horas_teoricas": 4, "horas_practicas": 2},
            db_session=self.session,
        )
        self.session.flush()
        curso = course_service.get_course_by_id(cid, db_session=self.session)
        self.assertEqual(curso.codigo, "CUR-201")
        self.assertEqual(curso.nombre, "Actualizado")
        self.assertEqual(curso.creditos, 5)

        with self.assertRaises(ValueError):
            course_service.update_course(99999, {"codigo": "X", "nombre": "Y", "creditos": 1, "horas_teoricas": 1, "horas_practicas": 0}, db_session=self.session)

    def test_07_update_duplicate_code_rejected(self):
        self._create(codigo="CUR-301")
        cid = self._create(codigo="CUR-302")
        self.session.flush()
        with self.assertRaises(ValueError):
            course_service.update_course(
                cid,
                {"codigo": "CUR-301", "nombre": "Choque", "creditos": 1, "horas_teoricas": 1, "horas_practicas": 0},
                db_session=self.session,
            )

    # 6. Dependencias y eliminación ------------------------------------------
    def test_08_dependencies_and_deletability(self):
        cid = self._create(codigo="CUR-400")
        self.session.flush()

        can_delete, reason = course_service.check_course_deletability(cid, db_session=self.session)
        self.assertTrue(can_delete)
        self.assertIsNone(reason)

        self.session.execute(
            text(
                """INSERT INTO SECCION
                (id_seccion, id_curso, id_periodo, codigo, modalidad,
                 cupo_maximo, cupo_disponible, estado)
                VALUES (1, :cid, 1, 'SEC-1', 'PRESENCIAL', 20, 20, 'PLANIFICADA')"""
            ), {"cid": cid}
        )
        self.session.execute(
            text(
                "INSERT INTO PENSUM_CURSO "
                "(id_pensum, id_curso, nivel_ciclo_sugerido, obligatorio) "
                "VALUES (1, :cid, 1, 'S')"
            ),
            {"cid": cid},
        )
        self.session.flush()

        deps = course_service.get_course_dependencies(cid, db_session=self.session)
        by_key = {d["key"]: d["count"] for d in deps}
        self.assertEqual(by_key["seccion"], 1)
        self.assertEqual(by_key["pensum_curso"], 1)
        self.assertEqual(by_key["modulo_tematico"], 0)

        can_delete, reason = course_service.check_course_deletability(cid, db_session=self.session)
        self.assertFalse(can_delete)
        self.assertIsInstance(reason, str)
        self.assertTrue(reason.strip())

    def test_09_delete_exceptional(self):
        cid = self._create(codigo="CUR-500")
        self.session.flush()
        course_service.delete_course_exceptional(cid, db_session=self.session)
        self.session.flush()
        self.assertIsNone(course_service.get_course_by_id(cid, db_session=self.session))

        with self.assertRaises(ValueError):
            course_service.delete_course_exceptional(99999, db_session=self.session)

    def test_10_delete_blocked_by_dependency(self):
        cid = self._create(codigo="CUR-600")
        self.session.flush()
        self.session.execute(
            text("INSERT INTO MODULO_TEMATICO (id_modulo, id_curso) VALUES (1, :cid)"), {"cid": cid}
        )
        self.session.flush()
        with self.assertRaises(ValueError):
            course_service.delete_course_exceptional(cid, db_session=self.session)
        # El curso debe seguir existiendo (no se elimina nada relacionado).
        self.assertIsNotNone(course_service.get_course_by_id(cid, db_session=self.session))

    # 7. Precisión Decimal ----------------------------------------------------
    def test_11_decimal_precision(self):
        cid = self._create(codigo="CUR-700", ht="1.5", hp=Decimal("2.25"))
        self.session.flush()
        curso = course_service.get_course_by_id(cid, db_session=self.session)
        self.assertEqual(Decimal(curso.horas_teoricas), Decimal("1.50"))
        self.assertEqual(Decimal(curso.horas_practicas), Decimal("2.25"))


if __name__ == "__main__":
    unittest.main()
