import datetime
import unittest
from collections import namedtuple
from unittest.mock import MagicMock, patch

from app import create_app
from app.models.academic import (
    CarreraPrograma,
    Estudiante,
    EstudiantePensum,
    Pensum,
)
from app.models.base import Base
from app.services import career_service, student_service


class TestAcademicIsolated(unittest.TestCase):
    """Pruebas reproducibles de Carreras, Estudiantes y Certificación sobre SQLite."""

    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
        Base.metadata.create_all(cls.app.extensions["db_engine"])

        with cls.app.app_context():
            session = cls.app.extensions["db_session_factory"]()
            try:
                carrera = CarreraPrograma(
                    codigo="TEC-SIS",
                    nombre="Tecnico en Desarrollo de Software",
                    tipo="CARRERA_TECNICA",
                    estado="ACTIVO",
                )
                inactiva = CarreraPrograma(
                    codigo="DIP-BD",
                    nombre="Diplomado en Bases de Datos",
                    tipo="DIPLOMADO",
                    estado="INACTIVO",
                )
                session.add_all([carrera, inactiva])
                session.flush()
                pensum = Pensum(
                    id_programa=carrera.id_programa,
                    version="2025.1",
                    anio_vigencia=2025,
                    estado="VIGENTE",
                )
                session.add(pensum)
                session.flush()
                estudiante = Estudiante(
                    carne="EG2025001",
                    dpi="3000000000001",
                    nombres="Ana Lucia",
                    apellidos="Lopez Perez",
                    correo_institucional="ana@educaguate.edu.gt",
                )
                session.add(estudiante)
                session.flush()
                session.add(
                    EstudiantePensum(
                        id_estudiante=estudiante.id_estudiante,
                        id_pensum=pensum.id_pensum,
                        fecha_ingreso=datetime.date(2025, 1, 1),
                        estado="ACTIVO",
                    )
                )
                session.commit()
                cls.student_id = estudiante.id_estudiante
                cls.career_id = carrera.id_programa
            finally:
                session.close()

        cls.client = cls.app.test_client()

    @classmethod
    def tearDownClass(cls):
        cls.app.extensions["db_engine"].dispose()

    def test_careers_are_listed_and_filtered_from_sqlite_fixture(self):
        with self.app.app_context():
            result = career_service.list_careers(search="software")
            self.assertEqual(result["total"], 1)
            self.assertEqual(result["items"][0].codigo, "TEC-SIS")

            active = career_service.get_active_careers_with_valid_curricula()
            self.assertEqual([career.codigo for career in active], ["TEC-SIS"])

    def test_student_lookup_normalizes_carne_and_loads_enrollment(self):
        with self.app.app_context():
            student = student_service.get_student_by_carne("  eg2025001 ")
            self.assertIsNotNone(student)
            self.assertEqual(student.nombre_completo, "Ana Lucia Lopez Perez")
            self.assertEqual(student.matricula_activa.estado, "ACTIVO")
            self.assertEqual(student.matricula_activa.pensum.programa.codigo, "TEC-SIS")

            self.assertIsNone(student_service.get_student_by_carne("NO-EXISTE"))

    def test_student_list_filters_by_program_and_enrollment_state(self):
        with self.app.app_context():
            result = student_service.list_students(
                search="ana",
                id_programa=self.career_id,
                estado_matricula="ACTIVO",
            )
            self.assertEqual(result["total"], 1)
            self.assertEqual(result["items"][0].carne, "EG2025001")

            empty = student_service.list_students(estado_matricula="RETIRADO")
            self.assertEqual(empty["total"], 0)

    def test_student_detail_and_missing_student_routes(self):
        summary = {
            "estado_solvencia": "SOLVENTE",
            "promedio_ponderado": None,
            "total_aprobados": 0,
            "creditos_aprobados": 0,
            "total_reprobados": 0,
            "cursos_aprobados": [],
            "cursos_reprobados": [],
            "equivalencias": [],
            "creditos_equivalencias": 0,
            "deuda_vencida": 0,
            "saldo_total_pendiente": 0,
            "cuotas_vencidas_count": 0,
        }
        with patch(
            "app.routes.students.student_service.get_student_academic_summary",
            return_value=summary,
        ), patch(
            "app.routes.students.student_service.check_student_deletability",
            return_value=(True, []),
        ):
            response = self.client.get(f"/estudiantes/{self.student_id}")
        self.assertEqual(response.status_code, 200)
        self.assertIn("EG2025001", response.get_data(as_text=True))
        self.assertEqual(self.client.get("/estudiantes/999999").status_code, 404)

    def test_certification_service_handles_missing_student_without_sql(self):
        session = MagicMock()
        with patch(
            "app.services.student_service.get_student_by_carne",
            return_value=None,
        ):
            result = student_service.get_student_study_certification(
                " missing ", db_session=session
            )

        self.assertFalse(result["encontrado"])
        self.assertEqual(result["carne_buscado"], "MISSING")
        session.execute.assert_not_called()

    def test_certification_service_maps_closed_act_rows_and_zero_grade(self):
        row = namedtuple(
            "CertificationRow",
            "codigo_asignatura nombre_curso anio ciclo nota_final estado_resultado",
        )("MAT1", "Matemática", 2025, "I", 0, "REPROBADO")
        student = MagicMock(carne="EG2025001")
        session = MagicMock()
        session.execute.return_value.fetchall.return_value = [row]

        with patch(
            "app.services.student_service.get_student_by_carne",
            return_value=student,
        ):
            result = student_service.get_student_study_certification(
                "eg2025001", db_session=session
            )

        self.assertTrue(result["encontrado"])
        self.assertEqual(result["total_cursos"], 1)
        self.assertEqual(result["total_reprobados"], 1)
        self.assertEqual(result["cursos"][0]["nota_final"], 0.0)
        self.assertEqual(result["cursos"][0]["estado_resultado"], "REPROBADO")

    def test_certification_route_escapes_search_and_renders_result(self):
        result = {
            "encontrado": True,
            "carne_buscado": "EG2025001",
            "estudiante": MagicMock(
                nombres="Ana Lucia",
                apellidos="Lopez Perez",
                carne="EG2025001",
            ),
            "cursos": [
                {
                    "codigo_asignatura": "MAT1",
                    "nombre_curso": "Matemática",
                    "anio": 2025,
                    "ciclo": "I",
                    "periodo_display": "2025 - Ciclo I",
                    "nota_final": 85.0,
                    "estado_resultado": "APROBADO",
                }
            ],
            "total_cursos": 1,
            "total_aprobados": 1,
            "total_reprobados": 0,
        }
        with patch(
            "app.routes.students.student_service.get_student_study_certification",
            return_value=result,
        ):
            response = self.client.get(
                "/estudiantes/certificacion?carne=%3Cscript%3Ealert(1)%3C/script%3E"
            )

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;", html.lower())
        self.assertIn("overflow-x-auto", html)


if __name__ == "__main__":
    unittest.main()
