import datetime
import unittest
from unittest.mock import MagicMock, patch

from app import create_app
from app.models.academic import Curso, Estudiante
from app.models.base import Base
from app.models.evaluation import ActividadEvaluativa, Asistencia, NotaActividad
from app.models.operations import (
    Asignacion,
    IntentoAsignacion,
    PeriodoAcademico,
    Seccion,
)
from app.services import evaluation_service


class TestEvaluationIsolated(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
        Base.metadata.create_all(cls.app.extensions["db_engine"])
        with cls.app.app_context():
            session = cls.app.extensions["db_session_factory"]()
            course = Curso(
                codigo="EVAL-01", nombre="Evaluación", creditos=3,
                horas_teoricas=3, horas_practicas=0,
            )
            period = PeriodoAcademico(
                anio=2026, ciclo="EVAL",
                fecha_inicio=datetime.date(2026, 1, 1),
                fecha_fin=datetime.date(2026, 12, 31),
                estado="ACTIVO",
            )
            student = Estudiante(
                carne="EVAL-ST-1", dpi="1234567890123",
                nombres="Eva", apellidos="Estudiante",
                correo_institucional="eval.student@example.com",
            )
            session.add_all([course, period, student])
            session.flush()
            section = Seccion(
                id_curso=course.id_curso, id_periodo=period.id_periodo,
                codigo="EVAL-A", modalidad="PRESENCIAL",
                cupo_maximo=10, cupo_disponible=10, estado="PLANIFICADA",
            )
            session.add(section)
            session.flush()
            attempt = IntentoAsignacion(
                id_estudiante=student.id_estudiante, id_seccion=section.id_seccion,
                fecha_hora=datetime.datetime(2026, 1, 2),
                resultado="ACEPTADO",
            )
            session.add(attempt)
            session.flush()
            assignment = Asignacion(
                id_estudiante=student.id_estudiante, id_seccion=section.id_seccion,
                id_intento=attempt.id_intento,
                fecha_asignacion=datetime.datetime(2026, 1, 2),
                estado="ACTIVA",
            )
            session.add(assignment)
            session.commit()
            cls.section_id = section.id_seccion
            cls.assignment_id = assignment.id_asignacion
        cls.client = cls.app.test_client()

    @classmethod
    def tearDownClass(cls):
        cls.app.extensions["db_engine"].dispose()

    def test_activity_crud_and_weight_limit(self):
        with self.app.app_context():
            first = evaluation_service.create_activity(self.section_id, {
                "tipo": "TAREA", "nombre": "Tarea 1", "ponderacion": 60,
                "fecha_entrega": "2026-11-01T10:00",
            })
            second = evaluation_service.create_activity(self.section_id, {
                "tipo": "EXAMEN_PARCIAL", "nombre": "Parcial", "ponderacion": 40,
                "fecha_entrega": "2026-11-15T10:00",
            })
            with self.assertRaises(ValueError):
                evaluation_service.create_activity(self.section_id, {
                    "tipo": "FORO", "nombre": "Exceso", "ponderacion": 1,
                    "fecha_entrega": "2026-11-20T10:00",
                })
            evaluation_service.update_activity(first, {
                "tipo": "TAREA", "nombre": "Tarea actualizada", "ponderacion": 50,
                "fecha_entrega": "2026-11-02T10:00",
            })
            self.assertEqual(len(evaluation_service.list_activities(self.section_id)), 2)
            evaluation_service.delete_activity(second)
            self.assertEqual(len(evaluation_service.list_activities(self.section_id)), 1)

    def test_grades_are_validated_and_updated(self):
        with self.app.app_context():
            activity_id = evaluation_service.create_activity(self.section_id, {
                "tipo": "LABORATORIO", "nombre": "Lab", "ponderacion": 20,
                "fecha_entrega": "2026-12-01T10:00",
            })
            evaluation_service.save_grade(self.assignment_id, activity_id, 20)
            evaluation_service.save_grade(self.assignment_id, activity_id, 19)
            with self.assertRaises(ValueError):
                evaluation_service.save_grade(self.assignment_id, activity_id, 101)
            session = self.app.extensions["db_session_factory"]()
            try:
                grade = session.get(NotaActividad, {
                    "id_asignacion": self.assignment_id, "id_actividad": activity_id
                })
                self.assertEqual(float(grade.nota_obtenida), 19)
            finally:
                session.close()

    def test_grade_rows_calculate_accumulated_zone(self):
        with self.app.app_context():
            first = evaluation_service.create_activity(self.section_id, {
                "tipo": "TAREA", "nombre": "Zona 1", "ponderacion": 5,
                "fecha_entrega": "2026-12-02T10:00",
            })
            second = evaluation_service.create_activity(self.section_id, {
                "tipo": "FORO", "nombre": "Zona 2", "ponderacion": 5,
                "fecha_entrega": "2026-12-03T10:00",
            })
            evaluation_service.save_grade(self.assignment_id, first, 4)
            evaluation_service.save_grade(self.assignment_id, second, 5)
            rows = [
                row for row in evaluation_service.section_grade_rows(self.section_id)
                if row["id_actividad"] in {first, second}
            ]
            self.assertEqual(float(rows[-1]["zona_acumulada"]), 9)

    def test_grade_rejects_unassigned_and_cross_section_activity(self):
        with self.app.app_context():
            activity_id = evaluation_service.create_activity(self.section_id, {
                "tipo": "TAREA", "nombre": "Validación", "ponderacion": 5,
                "fecha_entrega": "2026-12-04T10:00",
            })
            with self.assertRaises(ValueError):
                evaluation_service.save_grade(999999, activity_id, 10)
            other_course = Curso(
                codigo="EVAL-02", nombre="Otro", creditos=3,
                horas_teoricas=3, horas_practicas=0,
            )
            session = self.app.extensions["db_session_factory"]()
            try:
                session.add(other_course)
                session.flush()
                other_section = Seccion(
                    id_curso=other_course.id_curso,
                    id_periodo=self._period_id(session),
                    codigo="EVAL-B", modalidad="PRESENCIAL",
                    cupo_maximo=10, cupo_disponible=10, estado="PLANIFICADA",
                )
                session.add(other_section)
                session.flush()
                other_activity = evaluation_service.create_activity(
                    other_section.id_seccion, {
                        "tipo": "TAREA", "nombre": "Otra sección",
                        "ponderacion": 30, "fecha_entrega": "2026-12-05T10:00",
                    }, db_session=session
                )
                with self.assertRaises(ValueError):
                    evaluation_service.save_grade(
                        self.assignment_id, other_activity, 10, db_session=session
                    )
                session.rollback()
            finally:
                session.close()

    def _period_id(self, session):
        return session.query(PeriodoAcademico.id_periodo).filter_by(
            ciclo="EVAL"
        ).scalar()

    def test_attendance_updates_and_summary(self):
        with self.app.app_context():
            first = evaluation_service.create_class_session(self.section_id, {
                "fecha": "2026-05-01T08:00", "tema": "Introducción",
            })
            second = evaluation_service.create_class_session(self.section_id, {
                "fecha": "2026-05-08T08:00", "tema": "Práctica",
            })
            evaluation_service.save_attendance(
                self.assignment_id, first, "PRESENTE"
            )
            evaluation_service.save_attendance(
                self.assignment_id, second, "AUSENTE"
            )
            evaluation_service.save_attendance(
                self.assignment_id, second, "TARDE"
            )
            summary = evaluation_service.attendance_summary(self.section_id)
            self.assertEqual(len(summary), 1)
            self.assertEqual(summary[0]["asistidas"], 2)
            self.assertEqual(summary[0]["porcentaje"], 100)
            self.assertTrue(summary[0]["cumple_minimo"])

    def test_attendance_without_sessions_is_zero(self):
        with self.app.app_context():
            session = self.app.extensions["db_session_factory"]()
            course_id = session.get(Asignacion, self.assignment_id).id_seccion
            source_section = session.get(Seccion, course_id)
            attempt = IntentoAsignacion(
                id_estudiante=session.get(
                    Asignacion, self.assignment_id
                ).id_estudiante,
                id_seccion=source_section.id_seccion,
                fecha_hora=datetime.datetime(2026, 6, 1),
                resultado="ACEPTADO",
            )
            session.add(attempt)
            session.flush()
            new_section = Seccion(
                id_curso=source_section.id_curso,
                id_periodo=source_section.id_periodo,
                codigo="EVAL-NO-SESSION", modalidad="PRESENCIAL",
                cupo_maximo=10, cupo_disponible=10, estado="PLANIFICADA",
            )
            session.add(new_section)
            session.flush()
            attempt.id_seccion = new_section.id_seccion
            session.flush()
            assignment = Asignacion(
                id_estudiante=attempt.id_estudiante,
                id_seccion=new_section.id_seccion,
                id_intento=attempt.id_intento,
                fecha_asignacion=datetime.datetime(2026, 6, 1),
                estado="ACTIVA",
            )
            session.add(assignment)
            session.commit()
            try:
                summary = evaluation_service.attendance_summary(
                    new_section.id_seccion
                )
            finally:
                session.close()
            self.assertTrue(summary)
            self.assertEqual(summary[0]["porcentaje"], 0)
            self.assertFalse(summary[0]["cumple_minimo"])

    def test_report_7_uses_official_sql_and_filter(self):
        row = MagicMock()
        row._mapping = {
            "CARNE": "EVAL-ST-1",
            "NOMBRE_ESTUDIANTE": "Eva Estudiante",
            "PROMEDIO": 90,
            "DEUDA_VENCIDA": 100,
        }
        session = MagicMock()
        session.execute.return_value.fetchall.return_value = [row]
        from app.services import report_service
        rows = report_service.high_average_insolvent_students(
            "eval-st", db_session=session
        )
        self.assertEqual(rows[0]["PROMEDIO"], 90)
        self.assertIn("promedio", str(session.execute.call_args.args[0]).lower())

    def test_csrf_protects_grade_mutation(self):
        self.app.config["WTF_CSRF_ENABLED"] = True
        try:
            response = self.client.post(
                f"/operaciones/asignaciones/{self.assignment_id}/actividades/1/nota",
                data={"nota_obtenida": "90"},
            )
            self.assertEqual(response.status_code, 400)
        finally:
            self.app.config["WTF_CSRF_ENABLED"] = False

    def _new_section(self, codigo: str, session):
        """Crea una sección independiente para no contaminar la sección
        compartida de setUpClass (las ponderaciones deben sumar <= 100)."""
        course = Curso(
            codigo=f"EVAL-{codigo}", nombre=f"Curso {codigo}", creditos=3,
            horas_teoricas=3, horas_practicas=0,
        )
        session.add(course)
        session.flush()
        section = Seccion(
            id_curso=course.id_curso, id_periodo=self._period_id(session),
            codigo=f"EVAL-{codigo}-A", modalidad="PRESENCIAL",
            cupo_maximo=10, cupo_disponible=10, estado="PLANIFICADA",
        )
        session.add(section)
        session.flush()
        return section

    def _new_assignment(self, section, session):
        student = Estudiante(
            carne=f"EVAL-{section.codigo}", dpi=f"999{section.id_seccion:010d}",
            nombres="Nuevo", apellidos="Asignado",
            correo_institucional=f"nuevo.{section.id_seccion}@example.com",
        )
        session.add(student)
        session.flush()
        attempt = IntentoAsignacion(
            id_estudiante=student.id_estudiante, id_seccion=section.id_seccion,
            fecha_hora=datetime.datetime(2026, 2, 1), resultado="ACEPTADO",
        )
        session.add(attempt)
        session.flush()
        assignment = Asignacion(
            id_estudiante=student.id_estudiante, id_seccion=section.id_seccion,
            id_intento=attempt.id_intento,
            fecha_asignacion=datetime.datetime(2026, 2, 1), estado="ACTIVA",
        )
        session.add(assignment)
        return assignment

    def test_activities_http_renders_real_data_without_detached_error(self):
        """Ruta -> servicio -> plantilla con datos reales: la consulta devolvía
        instancias ORM cuya sesión se cerraba antes de renderizar, provocando
        DetachedInstanceError (HTTP 500)."""
        with self.app.app_context():
            with self.app.extensions["db_session_factory"]() as session:
                section = self._new_section("ACT", session)
                section_id = section.id_seccion
                session.commit()
            evaluation_service.create_activity(section_id, {
                "tipo": "EXAMEN_PARCIAL", "nombre": "Primer parcial",
                "ponderacion": 25, "fecha_entrega": "2026-04-15T14:30",
            })
            evaluation_service.create_activity(section_id, {
                "tipo": "PROYECTO_FINAL", "nombre": "Proyecto final",
                "ponderacion": 35, "fecha_entrega": "2026-05-20T09:00",
            })
            with self.app.extensions["db_session_factory"]() as probe:
                before = probe.query(ActividadEvaluativa).filter_by(
                    id_seccion=section_id
                ).count()

        response = self.client.get(
            f"/operaciones/secciones/{section_id}/actividades"
        )
        self.assertEqual(response.status_code, 200)
        html = response.data.decode("utf-8")
        self.assertNotIn("DetachedInstanceError", html)
        self.assertNotIn("not bound to a Session", html)
        # Valores reales visibles, no sólo el 200.
        self.assertIn("EXAMEN_PARCIAL", html)
        self.assertIn("Primer parcial", html)
        self.assertIn("25.00%", html)
        self.assertIn("PROYECTO_FINAL", html)
        self.assertIn("Proyecto final", html)
        self.assertIn("35.00%", html)
        self.assertIn("2026-04-15 14:30:00", html)

        with self.app.app_context():
            with self.app.extensions["db_session_factory"]() as probe:
                self.assertEqual(
                    probe.query(ActividadEvaluativa).filter_by(
                        id_seccion=section_id
                    ).count(),
                    before,
                    "Un GET no debe escribir actividades.",
                )

    def test_activities_http_renders_empty_state(self):
        with self.app.app_context():
            with self.app.extensions["db_session_factory"]() as session:
                empty_section = self._new_section("EMPTY", session)
                session.commit()
                empty_id = empty_section.id_seccion

        response = self.client.get(
            f"/operaciones/secciones/{empty_id}/actividades"
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(
            "No hay actividades registradas.", response.data.decode("utf-8")
        )

    def test_grades_http_shows_carne_and_full_name(self):
        with self.app.app_context():
            with self.app.extensions["db_session_factory"]() as session:
                section = self._new_section("GRA", session)
                assignment = self._new_assignment(section, session)
                session.commit()
                section_id = section.id_seccion
                assignment_id = assignment.id_asignacion
            activity_id = evaluation_service.create_activity(section_id, {
                "tipo": "TAREA", "nombre": "Nota visible",
                "ponderacion": 10, "fecha_entrega": "2026-06-01T10:00",
            })
            evaluation_service.save_grade(assignment_id, activity_id, 8)

        response = self.client.get(f"/operaciones/secciones/{section_id}/notas")
        self.assertEqual(response.status_code, 200)
        html = response.data.decode("utf-8")
        self.assertIn(f"EVAL-EVAL-GRA-A", html)
        self.assertIn("Nuevo Asignado", html)
        self.assertIn("Nota visible", html)

    def test_attendance_http_shows_carne_and_distinguishes_no_sessions(self):
        with self.app.app_context():
            with self.app.extensions["db_session_factory"]() as session:
                section = self._new_section("ATT0", session)
                self._new_assignment(section, session)
                session.commit()
                section_id = section.id_seccion

        response = self.client.get(
            f"/operaciones/secciones/{section_id}/asistencia"
        )
        self.assertEqual(response.status_code, 200)
        html = response.data.decode("utf-8")
        self.assertIn("EVAL-EVAL-ATT0-A", html)
        self.assertIn("Nuevo Asignado", html)
        self.assertIn("Sin sesiones", html)

    def test_attendance_http_with_sessions_shows_percentage(self):
        with self.app.app_context():
            with self.app.extensions["db_session_factory"]() as session:
                section = self._new_section("ATT1", session)
                assignment = self._new_assignment(section, session)
                session.commit()
                section_id = section.id_seccion
                assignment_id = assignment.id_asignacion
            session_id = evaluation_service.create_class_session(
                section_id, {"fecha": "2026-07-01T08:00", "tema": "Clase"}
            )
            evaluation_service.save_attendance(assignment_id, session_id, "PRESENTE")
        response = self.client.get(
            f"/operaciones/secciones/{section_id}/asistencia"
        )
        self.assertEqual(response.status_code, 200)
        html = response.data.decode("utf-8")
        self.assertIn("100.00%", html)
        self.assertNotIn("Sin sesiones", html)

    def test_activity_edit_and_delete_http_after_detached_fix(self):
        """edit/delete acceden a la actividad después de que el servicio cerró
        la sesión, por lo mismo deben recibir una instancia ya separada."""
        with self.app.app_context():
            with self.app.extensions["db_session_factory"]() as session:
                section = self._new_section("EDIT", session)
                session.commit()
                section_id = section.id_seccion
            activity_id = evaluation_service.create_activity(section_id, {
                "tipo": "FORO", "nombre": "Foro borrable",
                "ponderacion": 5, "fecha_entrega": "2026-08-01T10:00",
            })
        editing = self.client.get(
            f"/operaciones/actividades/{activity_id}/editar"
        )
        self.assertEqual(editing.status_code, 200)
        self.assertIn("Foro borrable", editing.data.decode("utf-8"))

        deleted = self.client.post(
            f"/operaciones/actividades/{activity_id}/eliminar"
        )
        self.assertEqual(deleted.status_code, 302)


if __name__ == "__main__":
    unittest.main()
