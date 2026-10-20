import unittest

from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.models.academic import (
    CarreraPrograma,
    Curso,
    Pensum,
    PensumCurso,
    Prerrequisito,
)
from app.models.base import Base
from app.services import pensum_service


class TestPensumCurriculumServices(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(cls.engine)
        with cls.engine.begin() as connection:
            connection.execute(text("PRAGMA foreign_keys = ON"))
        cls.Session = sessionmaker(bind=cls.engine, autoflush=False)
        with cls.Session.begin() as session:
            career = CarreraPrograma(
                codigo="CUR-MALLA",
                nombre="Carrera de prueba",
                tipo="CARRERA_TECNICA",
                estado="ACTIVO",
            )
            session.add(career)
            session.flush()
            pensum = Pensum(
                id_programa=career.id_programa,
                version="2025",
                anio_vigencia=2025,
                estado="VIGENTE",
            )
            session.add(pensum)
            session.add_all(
                [
                    Curso(
                        codigo="MAT-101",
                        nombre="Matemática",
                        creditos=4,
                        horas_teoricas=40,
                        horas_practicas=0,
                    ),
                    Curso(
                        codigo="FIS-101",
                        nombre="Física",
                        creditos=3,
                        horas_teoricas=30,
                        horas_practicas=10,
                    ),
                    Curso(
                        codigo="QUI-101",
                        nombre="Química",
                        creditos=3,
                        horas_teoricas=30,
                        horas_practicas=10,
                    ),
                    Curso(
                        codigo="BIO-101",
                        nombre="Biología",
                        creditos=3,
                        horas_teoricas=30,
                        horas_practicas=10,
                    ),
                ]
            )
            session.flush()
            cls.pensum_id = pensum.id_pensum
            cls.course_ids = [course.id_curso for course in session.query(Curso).all()]

    def setUp(self):
        self.session = self.Session()

    def tearDown(self):
        self.session.rollback()
        self.session.close()

    def test_list_orders_assignments_by_cycle_and_code(self):
        pensum_service.add_pensum_course(
            self.pensum_id,
            {"id_curso": self.course_ids[1], "nivel_ciclo_sugerido": 2, "obligatorio": "N"},
            self.session,
        )
        pensum_service.add_pensum_course(
            self.pensum_id,
            {"id_curso": self.course_ids[0], "nivel_ciclo_sugerido": 1, "obligatorio": "S"},
            self.session,
        )
        result = pensum_service.list_pensum_courses(self.pensum_id, self.session)
        self.assertEqual([item.nivel_ciclo_sugerido for item in result], [1, 2])

    def test_add_rejects_duplicate_and_invalid_data(self):
        data = {"id_curso": self.course_ids[0], "nivel_ciclo_sugerido": 1, "obligatorio": "S"}
        pensum_service.add_pensum_course(self.pensum_id, data, self.session)
        with self.assertRaisesRegex(ValueError, "ya está asignado"):
            pensum_service.add_pensum_course(self.pensum_id, data, self.session)
        with self.assertRaises(ValueError):
            pensum_service.add_pensum_course(
                self.pensum_id,
                {"id_curso": self.course_ids[1], "nivel_ciclo_sugerido": 100, "obligatorio": "S"},
                self.session,
            )

    def test_add_rejects_missing_resources(self):
        with self.assertRaises(ValueError):
            pensum_service.add_pensum_course(
                99999,
                {"id_curso": self.course_ids[0], "nivel_ciclo_sugerido": 1, "obligatorio": "S"},
                self.session,
            )
        with self.assertRaises(ValueError):
            pensum_service.add_pensum_course(
                self.pensum_id,
                {"id_curso": 99999, "nivel_ciclo_sugerido": 1, "obligatorio": "S"},
                self.session,
            )

    def test_update_persists_in_injected_session(self):
        assignment = pensum_service.add_pensum_course(
            self.pensum_id,
            {"id_curso": self.course_ids[0], "nivel_ciclo_sugerido": 1, "obligatorio": "S"},
            self.session,
        )
        pensum_service.update_pensum_course(
            self.pensum_id,
            assignment.id_curso,
            {"nivel_ciclo_sugerido": 3, "obligatorio": "N"},
            self.session,
        )
        self.assertEqual(self.session.get(PensumCurso, (self.pensum_id, assignment.id_curso)).nivel_ciclo_sugerido, 3)
        self.assertEqual(assignment.obligatorio, "N")

    def test_delete_allows_assignment_without_prerequisite(self):
        pensum_service.add_pensum_course(
            self.pensum_id,
            {"id_curso": self.course_ids[0], "nivel_ciclo_sugerido": 1, "obligatorio": "S"},
            self.session,
        )
        pensum_service.delete_pensum_course(self.pensum_id, self.course_ids[0], self.session)
        self.assertIsNone(self.session.get(PensumCurso, (self.pensum_id, self.course_ids[0])))

    def test_delete_blocks_prerequisite_dependency(self):
        pensum_service.add_pensum_course(
            self.pensum_id,
            {"id_curso": self.course_ids[0], "nivel_ciclo_sugerido": 1, "obligatorio": "S"},
            self.session,
        )
        pensum_service.add_pensum_course(
            self.pensum_id,
            {"id_curso": self.course_ids[1], "nivel_ciclo_sugerido": 2, "obligatorio": "S"},
            self.session,
        )
        self.session.execute(
            text(
                "INSERT INTO PRERREQUISITO "
                "(id_pensum, id_curso_objetivo, id_curso_requerido) "
                "VALUES (:p, :o, :r)"
            ),
            {"p": self.pensum_id, "o": self.course_ids[1], "r": self.course_ids[0]},
        )
        with self.assertRaisesRegex(ValueError, "prerrequisitos"):
            pensum_service.delete_pensum_course(self.pensum_id, self.course_ids[0], self.session)

    def test_delete_missing_assignment_is_rejected(self):
        with self.assertRaises(ValueError):
            pensum_service.delete_pensum_course(self.pensum_id, 99999, self.session)

    def test_rollback_isolation(self):
        pensum_service.add_pensum_course(
            self.pensum_id,
            {"id_curso": self.course_ids[0], "nivel_ciclo_sugerido": 1, "obligatorio": "S"},
            self.session,
        )
        self.session.rollback()
        self.assertIsNone(self.session.get(PensumCurso, (self.pensum_id, self.course_ids[0])))

    def _assign_all_courses(self):
        for index, course_id in enumerate(self.course_ids, start=1):
            pensum_service.add_pensum_course(
                self.pensum_id,
                {
                    "id_curso": course_id,
                    "nivel_ciclo_sugerido": index,
                    "obligatorio": "S",
                },
                self.session,
            )

    def test_prerequisite_supports_multiple_requirements_and_lists_dependencies(self):
        self._assign_all_courses()
        pensum_service.add_prerequisite(
            self.pensum_id,
            {
                "id_curso_objetivo": self.course_ids[2],
                "id_curso_requerido": self.course_ids[0],
            },
            self.session,
        )
        pensum_service.add_prerequisite(
            self.pensum_id,
            {
                "id_curso_objetivo": self.course_ids[2],
                "id_curso_requerido": self.course_ids[1],
            },
            self.session,
        )
        relations = pensum_service.list_prerequisites(
            self.pensum_id, self.course_ids[2], self.session
        )
        self.assertEqual(len(relations), 2)
        self.assertEqual(relations[0].objetivo.curso.codigo, "QUI-101")

    def test_prerequisite_rejects_self_duplicate_and_unassigned_courses(self):
        self._assign_all_courses()
        data = {
            "id_curso_objetivo": self.course_ids[0],
            "id_curso_requerido": self.course_ids[0],
        }
        with self.assertRaisesRegex(ValueError, "sí mismo"):
            pensum_service.add_prerequisite(self.pensum_id, data, self.session)
        valid = {
            "id_curso_objetivo": self.course_ids[1],
            "id_curso_requerido": self.course_ids[0],
        }
        pensum_service.add_prerequisite(self.pensum_id, valid, self.session)
        with self.assertRaisesRegex(ValueError, "ya existe"):
            pensum_service.add_prerequisite(self.pensum_id, valid, self.session)
        with self.assertRaisesRegex(ValueError, "malla"):
            pensum_service.add_prerequisite(
                self.pensum_id,
                {"id_curso_objetivo": 999, "id_curso_requerido": self.course_ids[0]},
                self.session,
            )

    def test_database_rejects_self_prerequisite_with_foreign_keys_enabled(self):
        self._assign_all_courses()
        with self.assertRaises(IntegrityError):
            self.session.execute(
                text(
                    "INSERT INTO PRERREQUISITO "
                    "(id_pensum, id_curso_objetivo, id_curso_requerido) "
                    "VALUES (:p, :c, :c)"
                ),
                {"p": self.pensum_id, "c": self.course_ids[0]},
            )
        self.session.rollback()

    def test_prerequisite_rejects_two_and_three_course_cycles(self):
        self._assign_all_courses()
        add = pensum_service.add_prerequisite
        add(
            self.pensum_id,
            {"id_curso_objetivo": self.course_ids[1], "id_curso_requerido": self.course_ids[0]},
            self.session,
        )
        with self.assertRaisesRegex(ValueError, "ciclo"):
            add(
                self.pensum_id,
                {"id_curso_objetivo": self.course_ids[0], "id_curso_requerido": self.course_ids[1]},
                self.session,
            )
        add(
            self.pensum_id,
            {"id_curso_objetivo": self.course_ids[2], "id_curso_requerido": self.course_ids[1]},
            self.session,
        )
        with self.assertRaisesRegex(ValueError, "ciclo"):
            add(
                self.pensum_id,
                {"id_curso_objetivo": self.course_ids[0], "id_curso_requerido": self.course_ids[2]},
                self.session,
            )

    def test_prerequisite_rejects_cycle_of_four_courses(self):
        self._assign_all_courses()
        add = pensum_service.add_prerequisite
        for objective, required in zip(
            self.course_ids[1:], self.course_ids[:3]
        ):
            add(
                self.pensum_id,
                {
                    "id_curso_objetivo": objective,
                    "id_curso_requerido": required,
                },
                self.session,
            )
        with self.assertRaisesRegex(ValueError, "ciclo"):
            add(
                self.pensum_id,
                {
                    "id_curso_objetivo": self.course_ids[0],
                    "id_curso_requerido": self.course_ids[3],
                },
                self.session,
            )

    def test_prerequisite_rejects_course_from_another_pensum(self):
        other_pensum = Pensum(
            id_programa=self.session.get(Pensum, self.pensum_id).id_programa,
            version="OTRO-PENSUM",
            anio_vigencia=2099,
            estado="VIGENTE",
        )
        self.session.add(other_pensum)
        self.session.flush()
        other_course = Curso(
            codigo="OTRO-101",
            nombre="Curso de otro Pensum",
            creditos=3,
            horas_teoricas=30,
            horas_practicas=10,
        )
        self.session.add(other_course)
        self.session.flush()
        pensum_service.add_pensum_course(
            other_pensum.id_pensum,
            {
                "id_curso": other_course.id_curso,
                "nivel_ciclo_sugerido": 1,
                "obligatorio": "S",
            },
            self.session,
        )
        pensum_service.add_pensum_course(
            self.pensum_id,
            {
                "id_curso": self.course_ids[0],
                "nivel_ciclo_sugerido": 1,
                "obligatorio": "S",
            },
            self.session,
        )
        with self.assertRaisesRegex(ValueError, "malla"):
            pensum_service.add_prerequisite(
                self.pensum_id,
                {
                    "id_curso_objetivo": self.course_ids[0],
                    "id_curso_requerido": other_course.id_curso,
                },
                self.session,
            )

    def test_prerequisite_edit_and_delete_keep_course_assignments(self):
        self._assign_all_courses()
        relation = pensum_service.add_prerequisite(
            self.pensum_id,
            {"id_curso_objetivo": self.course_ids[2], "id_curso_requerido": self.course_ids[0]},
            self.session,
        )
        updated = pensum_service.update_prerequisite(
            self.pensum_id,
            relation.id_curso_objetivo,
            relation.id_curso_requerido,
            {"id_curso_requerido": self.course_ids[1]},
            self.session,
        )
        self.assertEqual(updated.id_curso_requerido, self.course_ids[1])
        pensum_service.delete_prerequisite(
            self.pensum_id,
            relation.id_curso_objetivo,
            self.course_ids[1],
            self.session,
        )
        self.assertIsNotNone(
            self.session.get(PensumCurso, (self.pensum_id, self.course_ids[2]))
        )

    def test_prerequisite_edit_rejects_cycle_and_missing_pensum(self):
        self._assign_all_courses()
        relation = pensum_service.add_prerequisite(
            self.pensum_id,
            {"id_curso_objetivo": self.course_ids[1], "id_curso_requerido": self.course_ids[0]},
            self.session,
        )
        pensum_service.add_prerequisite(
            self.pensum_id,
            {"id_curso_objetivo": self.course_ids[2], "id_curso_requerido": self.course_ids[1]},
            self.session,
        )
        with self.assertRaisesRegex(ValueError, "ciclo"):
            pensum_service.update_prerequisite(
                self.pensum_id,
                relation.id_curso_objetivo,
                relation.id_curso_requerido,
                {"id_curso_requerido": self.course_ids[2]},
                self.session,
            )
        with self.assertRaises(ValueError):
            pensum_service.add_prerequisite(
                99999,
                {"id_curso_objetivo": self.course_ids[0], "id_curso_requerido": self.course_ids[1]},
                self.session,
            )


if __name__ == "__main__":
    unittest.main()
