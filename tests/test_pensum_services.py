import unittest
import datetime

from flask import Flask
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import sessionmaker

from app.models.academic import (
    CarreraPrograma,
    Curso,
    Estudiante,
    EstudiantePensum,
    Pensum,
)
from app.models.base import Base
from app.services import pensum_service


class TestPensumServices(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(cls.engine)
        with cls.engine.begin() as connection:
            connection.execute(text("PRAGMA foreign_keys = ON"))
            connection.execute(
                text(
                    """
                    CREATE TABLE PENSUM_CURSO (
                        id_pensum INTEGER NOT NULL,
                        id_curso INTEGER NOT NULL,
                        PRIMARY KEY (id_pensum, id_curso),
                        FOREIGN KEY (id_pensum) REFERENCES PENSUM (id_pensum),
                        FOREIGN KEY (id_curso) REFERENCES CURSO (id_curso)
                    )
                    """
                )
            )
        cls.Session = sessionmaker(bind=cls.engine, autoflush=False, autocommit=False)

        with cls.Session() as session:
            carrera_a = CarreraPrograma(
                codigo="CAR-A",
                nombre="Carrera A",
                tipo="CARRERA_TECNICA",
                estado="ACTIVO",
            )
            carrera_b = CarreraPrograma(
                codigo="CAR-B",
                nombre="Carrera B",
                tipo="DIPLOMADO",
                estado="ACTIVO",
            )
            session.add_all([carrera_a, carrera_b])
            session.flush()

            session.add_all(
                [
                    Pensum(
                        id_programa=carrera_a.id_programa,
                        version="2025-A",
                        anio_vigencia=2025,
                        estado="VIGENTE",
                    ),
                    Pensum(
                        id_programa=carrera_a.id_programa,
                        version="2020",
                        anio_vigencia=2020,
                        estado="INACTIVO",
                    ),
                    Pensum(
                        id_programa=carrera_b.id_programa,
                        version="2025-A",
                        anio_vigencia=2025,
                        estado="VIGENTE",
                    ),
                ]
            )
            session.commit()

            cls.carrera_a_id = carrera_a.id_programa
            cls.carrera_b_id = carrera_b.id_programa

    def setUp(self):
        self.session = self.Session()

    def tearDown(self):
        self.session.rollback()
        self.session.close()

    def _pensum_id(self, version, id_programa=None):
        query = self.session.query(Pensum).filter(Pensum.version == version)
        if id_programa is not None:
            query = query.filter(Pensum.id_programa == id_programa)
        return query.one().id_pensum

    def _new_pensum_data(self, **overrides):
        data = {
            "id_programa": self.carrera_a_id,
            "version": "2030",
            "anio_vigencia": 2030,
        }
        data.update(overrides)
        return data

    def test_get_existing_pensum_by_id(self):
        pensum_id = self._pensum_id("2025-A", self.carrera_a_id)

        pensum = pensum_service.get_pensum_by_id(pensum_id, db_session=self.session)

        self.assertIsNotNone(pensum)
        self.assertEqual(pensum.id_pensum, pensum_id)
        self.assertEqual(pensum.version, "2025-A")

    def test_get_missing_pensum_returns_none(self):
        self.assertIsNone(
            pensum_service.get_pensum_by_id(999999, db_session=self.session)
        )

    def test_get_pensum_includes_related_career(self):
        pensum_id = self._pensum_id("2025-A", self.carrera_a_id)

        pensum = pensum_service.get_pensum_by_id(pensum_id, db_session=self.session)

        self.assertEqual(pensum.programa.id_programa, self.carrera_a_id)
        self.assertEqual(pensum.programa.codigo, "CAR-A")

    def test_list_pensums_paginates(self):
        result = pensum_service.list_pensums(
            page=1, per_page=2, db_session=self.session
        )

        self.assertEqual(result["total"], 3)
        self.assertEqual(result["page"], 1)
        self.assertEqual(result["per_page"], 2)
        self.assertEqual(result["total_pages"], 2)
        self.assertEqual(len(result["items"]), 2)

    def test_list_pensums_searches_version_case_insensitively(self):
        result = pensum_service.list_pensums(
            search="2025-a", db_session=self.session
        )

        self.assertEqual(result["total"], 2)
        self.assertTrue(all(item.version == "2025-A" for item in result["items"]))

    def test_list_pensums_filters_by_career(self):
        result = pensum_service.list_pensums(
            id_programa=self.carrera_b_id, db_session=self.session
        )

        self.assertEqual(result["total"], 1)
        self.assertEqual(result["items"][0].id_programa, self.carrera_b_id)

    def test_list_pensums_filters_by_state(self):
        result = pensum_service.list_pensums(
            estado="INACTIVO", db_session=self.session
        )

        self.assertEqual(result["total"], 1)
        self.assertEqual(result["items"][0].estado, "INACTIVO")

    def test_existing_version_is_unavailable_within_same_career(self):
        self.assertFalse(
            pensum_service.is_pensum_version_available(
                self.carrera_a_id, "2025-A", db_session=self.session
            )
        )

    def test_same_version_is_available_in_another_career(self):
        self.assertTrue(
            pensum_service.is_pensum_version_available(
                self.carrera_b_id, "2020", db_session=self.session
            )
        )

    def test_exclude_id_allows_editing_own_version(self):
        pensum_id = self._pensum_id("2025-A", self.carrera_a_id)

        self.assertTrue(
            pensum_service.is_pensum_version_available(
                self.carrera_a_id,
                "2025-A",
                exclude_id=pensum_id,
                db_session=self.session,
            )
        )

    def test_related_career_remains_accessible_after_service_closes_session(self):
        app = Flask(__name__)
        app.extensions["db_session_factory"] = self.Session
        pensum_id = self._pensum_id("2025-A", self.carrera_a_id)

        with app.app_context():
            pensum = pensum_service.get_pensum_by_id(pensum_id)

        self.assertEqual(pensum.programa.codigo, "CAR-A")

    # Creación ---------------------------------------------------------------
    def test_create_pensum_sets_initial_vigente_state(self):
        pensum_id = pensum_service.create_pensum(
            self._new_pensum_data(version="2031", anio_vigencia=2031),
            db_session=self.session,
        )

        pensum = self.session.get(Pensum, pensum_id)
        self.assertIsNotNone(pensum)
        self.assertEqual(pensum.estado, "VIGENTE")
        self.assertEqual(pensum.id_programa, self.carrera_a_id)

    def test_create_rejects_missing_career(self):
        with self.assertRaises(ValueError):
            pensum_service.create_pensum(
                self._new_pensum_data(id_programa=999999),
                db_session=self.session,
            )

    def test_create_rejects_empty_or_whitespace_version(self):
        for version in ("", "   "):
            with self.subTest(version=repr(version)):
                with self.assertRaises(ValueError):
                    pensum_service.create_pensum(
                        self._new_pensum_data(version=version),
                        db_session=self.session,
                    )

    def test_create_rejects_version_over_30_characters(self):
        with self.assertRaises(ValueError):
            pensum_service.create_pensum(
                self._new_pensum_data(version="V" * 31),
                db_session=self.session,
            )

    def test_create_rejects_year_outside_allowed_range(self):
        for year in (1999, 2101):
            with self.subTest(year=year):
                with self.assertRaises(ValueError):
                    pensum_service.create_pensum(
                        self._new_pensum_data(anio_vigencia=year),
                        db_session=self.session,
                    )

    def test_create_rejects_duplicate_version_case_insensitively(self):
        with self.assertRaises(ValueError):
            pensum_service.create_pensum(
                self._new_pensum_data(version="2025-a"),
                db_session=self.session,
            )

    def test_create_allows_same_version_for_different_career(self):
        pensum_id = pensum_service.create_pensum(
            self._new_pensum_data(
                id_programa=self.carrera_b_id,
                version="2020",
                anio_vigencia=2030,
            ),
            db_session=self.session,
        )

        self.assertEqual(self.session.get(Pensum, pensum_id).id_programa, self.carrera_b_id)

    # Edición ----------------------------------------------------------------
    def test_update_pensum_changes_version_and_year(self):
        pensum_id = self._pensum_id("2020", self.carrera_a_id)

        updated_id = pensum_service.update_pensum(
            pensum_id,
            {"version": "2022-EDIT", "anio_vigencia": 2022},
            db_session=self.session,
        )

        pensum = self.session.get(Pensum, updated_id)
        self.assertEqual(pensum.version, "2022-EDIT")
        self.assertEqual(pensum.anio_vigencia, 2022)

    def test_update_rejects_missing_pensum(self):
        with self.assertRaises(ValueError):
            pensum_service.update_pensum(
                999999,
                {"version": "2032", "anio_vigencia": 2032},
                db_session=self.session,
            )

    def test_update_rejects_duplicate_version_in_same_career(self):
        pensum_id = self._pensum_id("2020", self.carrera_a_id)

        with self.assertRaises(ValueError):
            pensum_service.update_pensum(
                pensum_id,
                {"version": "2025-a", "anio_vigencia": 2025},
                db_session=self.session,
            )

    def test_update_allows_keeping_own_version(self):
        pensum_id = self._pensum_id("2025-A", self.carrera_a_id)

        updated_id = pensum_service.update_pensum(
            pensum_id,
            {"version": "2025-A", "anio_vigencia": 2026},
            db_session=self.session,
        )

        self.assertEqual(updated_id, pensum_id)
        self.assertEqual(self.session.get(Pensum, pensum_id).anio_vigencia, 2026)

    def test_update_does_not_change_career_from_payload(self):
        pensum_id = self._pensum_id("2020", self.carrera_a_id)

        pensum_service.update_pensum(
            pensum_id,
            {
                "id_programa": self.carrera_b_id,
                "version": "2020-EDIT",
                "anio_vigencia": 2021,
            },
            db_session=self.session,
        )

        self.assertEqual(self.session.get(Pensum, pensum_id).id_programa, self.carrera_a_id)

    # Transacciones ----------------------------------------------------------
    def test_injected_session_requires_caller_rollback(self):
        pensum_id = pensum_service.create_pensum(
            self._new_pensum_data(version="2033", anio_vigencia=2033),
            db_session=self.session,
        )
        self.assertIsNotNone(self.session.get(Pensum, pensum_id))

        self.session.rollback()

        with self.Session() as verification_session:
            self.assertIsNone(verification_session.get(Pensum, pensum_id))

    def test_rejected_operations_leave_no_partial_changes(self):
        pensum_id = self._pensum_id("2020", self.carrera_a_id)
        original = self.session.get(Pensum, pensum_id)
        original_values = (original.version, original.anio_vigencia, original.id_programa)

        with self.assertRaises(ValueError):
            pensum_service.update_pensum(
                pensum_id,
                {"version": "2025-A", "anio_vigencia": 2099},
                db_session=self.session,
            )

        current = self.session.get(Pensum, pensum_id)
        self.assertEqual(
            (current.version, current.anio_vigencia, current.id_programa),
            original_values,
        )

    def _create_isolated_pensum(self, version="2040", anio_vigencia=2040):
        return pensum_service.create_pensum(
            self._new_pensum_data(
                version=version,
                anio_vigencia=anio_vigencia,
            ),
            db_session=self.session,
        )

    def _add_student_dependency(self, id_pensum):
        student = Estudiante(
            carne="TEST-PENSUM",
            dpi="9999999999999",
            nombres="Estudiante",
            apellidos="Pensum",
            correo_institucional="estudiante.pensum@test.local",
        )
        self.session.add(student)
        self.session.flush()
        self.session.add(
            EstudiantePensum(
                id_estudiante=student.id_estudiante,
                id_pensum=id_pensum,
                fecha_ingreso=datetime.date(2025, 1, 1),
                estado="ACTIVO",
            )
        )
        self.session.flush()

    def _add_course_dependency(self, id_pensum):
        course = Curso(
            codigo="TEST-PENSUM",
            nombre="Curso de dependencia",
            creditos=1,
            horas_teoricas=1,
            horas_practicas=0,
        )
        self.session.add(course)
        self.session.flush()
        self.session.execute(
            text(
                "INSERT INTO PENSUM_CURSO (id_pensum, id_curso) "
                "VALUES (:id_pensum, :id_curso)"
            ),
            {"id_pensum": id_pensum, "id_curso": course.id_curso},
        )
        self.session.flush()

    # Eliminación excepcional -----------------------------------------------
    def test_pensum_without_dependencies_is_deletable(self):
        pensum_id = self._create_isolated_pensum()

        can_delete, reason = pensum_service.check_pensum_deletability(
            pensum_id, db_session=self.session
        )

        self.assertTrue(can_delete)
        self.assertIsNone(reason)

    def test_delete_pensum_without_dependencies(self):
        pensum_id = self._create_isolated_pensum(version="2041", anio_vigencia=2041)

        pensum_service.delete_pensum_exceptional(
            pensum_id, db_session=self.session
        )

        self.assertIsNone(self.session.get(Pensum, pensum_id))

    def test_deletability_rejects_missing_pensum(self):
        with self.assertRaisesRegex(ValueError, "no existe"):
            pensum_service.check_pensum_deletability(
                999999, db_session=self.session
            )

    def test_delete_rejects_missing_pensum(self):
        with self.assertRaisesRegex(ValueError, "no existe"):
            pensum_service.delete_pensum_exceptional(
                999999, db_session=self.session
            )

    def test_delete_blocked_by_student_dependency(self):
        pensum_id = self._create_isolated_pensum(version="2042", anio_vigencia=2042)
        self._add_student_dependency(pensum_id)

        with self.assertRaisesRegex(ValueError, "estudiante"):
            pensum_service.delete_pensum_exceptional(
                pensum_id, db_session=self.session
            )

        self.assertIsNotNone(self.session.get(Pensum, pensum_id))

    def test_delete_blocked_by_course_dependency(self):
        pensum_id = self._create_isolated_pensum(version="2043", anio_vigencia=2043)
        self._add_course_dependency(pensum_id)

        with self.assertRaisesRegex(ValueError, "curso"):
            pensum_service.delete_pensum_exceptional(
                pensum_id, db_session=self.session
            )

        self.assertIsNotNone(self.session.get(Pensum, pensum_id))

    def test_delete_reason_identifies_both_dependencies(self):
        pensum_id = self._create_isolated_pensum(version="2044", anio_vigencia=2044)
        self._add_student_dependency(pensum_id)
        self._add_course_dependency(pensum_id)

        can_delete, reason = pensum_service.check_pensum_deletability(
            pensum_id, db_session=self.session
        )

        self.assertFalse(can_delete)
        self.assertIn("estudiante", reason.lower())
        self.assertIn("curso", reason.lower())

    def test_rejected_delete_preserves_related_records(self):
        pensum_id = self._create_isolated_pensum(version="2045", anio_vigencia=2045)
        self._add_student_dependency(pensum_id)
        self._add_course_dependency(pensum_id)

        with self.assertRaises(ValueError):
            pensum_service.delete_pensum_exceptional(
                pensum_id, db_session=self.session
            )

        student_count = self.session.scalar(
            select(func.count(EstudiantePensum.id_pensum)).where(
                EstudiantePensum.id_pensum == pensum_id
            )
        )
        course_count = self.session.scalar(
            text(
                "SELECT COUNT(*) FROM PENSUM_CURSO "
                "WHERE id_pensum = :id_pensum"
            ),
            {"id_pensum": pensum_id},
        )
        self.assertEqual(student_count, 1)
        self.assertEqual(course_count, 1)

    def test_injected_delete_can_be_rolled_back(self):
        isolated_engine = create_engine("sqlite:///:memory:")
        isolated_session = None
        delete_session = None
        verification_session = None
        try:
            Base.metadata.create_all(
                isolated_engine,
                tables=[
                    CarreraPrograma.__table__,
                    Pensum.__table__,
                    Estudiante.__table__,
                    EstudiantePensum.__table__,
                ],
            )
            with isolated_engine.begin() as connection:
                connection.execute(text("PRAGMA foreign_keys = ON"))
                connection.execute(
                    text(
                        """
                        CREATE TABLE PENSUM_CURSO (
                            id_pensum INTEGER NOT NULL,
                            id_curso INTEGER NOT NULL,
                            PRIMARY KEY (id_pensum, id_curso),
                            FOREIGN KEY (id_pensum) REFERENCES PENSUM (id_pensum)
                        )
                        """
                    )
                )

            IsolatedSession = sessionmaker(
                bind=isolated_engine, autoflush=False, autocommit=False
            )
            isolated_session = IsolatedSession()
            carrera = CarreraPrograma(
                codigo="CAR-ROLLBACK",
                nombre="Carrera Rollback",
                tipo="CARRERA_TECNICA",
                estado="ACTIVO",
            )
            isolated_session.add(carrera)
            isolated_session.flush()
            pensum = Pensum(
                id_programa=carrera.id_programa,
                version="2046",
                anio_vigencia=2046,
                estado="VIGENTE",
            )
            isolated_session.add(pensum)
            isolated_session.commit()
            pensum_id = pensum.id_pensum
            isolated_session.close()
            isolated_session = None

            delete_session = IsolatedSession()
            pensum_service.delete_pensum_exceptional(
                pensum_id, db_session=delete_session
            )
            self.assertIsNone(delete_session.get(Pensum, pensum_id))
            delete_session.rollback()
            delete_session.close()
            delete_session = None

            verification_session = IsolatedSession()
            self.assertIsNotNone(verification_session.get(Pensum, pensum_id))
        finally:
            if verification_session is not None:
                verification_session.close()
            if delete_session is not None:
                delete_session.close()
            if isolated_session is not None:
                isolated_session.close()
            isolated_engine.dispose()

    # Activación y desactivación --------------------------------------------
    def test_deactivate_vigente_pensum(self):
        pensum_id = self._pensum_id("2025-A", self.carrera_a_id)

        pensum_service.deactivate_pensum(pensum_id, db_session=self.session)

        self.assertEqual(self.session.get(Pensum, pensum_id).estado, "INACTIVO")

    def test_activate_inactive_pensum(self):
        pensum_id = self._pensum_id("2020", self.carrera_a_id)

        pensum_service.activate_pensum(pensum_id, db_session=self.session)

        self.assertEqual(self.session.get(Pensum, pensum_id).estado, "VIGENTE")

    def test_deactivate_is_idempotent(self):
        pensum_id = self._pensum_id("2025-A", self.carrera_a_id)

        pensum_service.deactivate_pensum(pensum_id, db_session=self.session)
        pensum_service.deactivate_pensum(pensum_id, db_session=self.session)

        self.assertEqual(self.session.get(Pensum, pensum_id).estado, "INACTIVO")

    def test_activate_is_idempotent(self):
        pensum_id = self._pensum_id("2020", self.carrera_a_id)

        pensum_service.activate_pensum(pensum_id, db_session=self.session)
        pensum_service.activate_pensum(pensum_id, db_session=self.session)

        self.assertEqual(self.session.get(Pensum, pensum_id).estado, "VIGENTE")

    def test_deactivate_rejects_missing_pensum(self):
        with self.assertRaisesRegex(ValueError, "no existe"):
            pensum_service.deactivate_pensum(999999, db_session=self.session)

    def test_activate_rejects_missing_pensum(self):
        with self.assertRaisesRegex(ValueError, "no existe"):
            pensum_service.activate_pensum(999999, db_session=self.session)

    def test_state_changes_preserve_pensum_identity_and_academic_data(self):
        pensum_id = self._pensum_id("2025-A", self.carrera_a_id)
        pensum = self.session.get(Pensum, pensum_id)
        original_values = (
            pensum.id_programa,
            pensum.version,
            pensum.anio_vigencia,
        )

        pensum_service.deactivate_pensum(pensum_id, db_session=self.session)
        pensum_service.activate_pensum(pensum_id, db_session=self.session)

        pensum = self.session.get(Pensum, pensum_id)
        self.assertEqual(
            (pensum.id_programa, pensum.version, pensum.anio_vigencia),
            original_values,
        )

    def test_injected_state_change_session_can_be_rolled_back(self):
        pensum_id = self._pensum_id("2025-A", self.carrera_a_id)

        pensum_service.deactivate_pensum(pensum_id, db_session=self.session)
        self.assertEqual(self.session.get(Pensum, pensum_id).estado, "INACTIVO")
        self.session.rollback()

        with self.Session() as verification_session:
            self.assertEqual(
                verification_session.get(Pensum, pensum_id).estado,
                "VIGENTE",
            )


if __name__ == "__main__":
    unittest.main()
