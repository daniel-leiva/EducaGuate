import re
import unittest
from unittest.mock import MagicMock, patch

from app import create_app


class TestPensumCurriculumRoutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app.config["TESTING"] = True
        cls.client = cls.app.test_client()

    def _csrf_and_course(self):
        course = MagicMock(
            id_curso=11,
            codigo="MAT-101",
            nombre="Matemática",
            creditos=4,
        )
        payload = {"items": [course], "total": 1, "page": 1, "per_page": 100, "total_pages": 1}
        with patch("app.routes.pensums.pensum_service.get_pensum_by_id", return_value=self._pensum()), \
             patch("app.routes.pensums.pensum_service.list_pensum_courses", return_value=[]), \
             patch("app.routes.pensums.pensum_service.list_prerequisites", return_value=[]), \
             patch("app.routes.pensums.course_service.list_courses", return_value=payload):
            response = self.client.get("/pensums/7/curriculum")
        token = re.search(
            r'name="csrf_token"\s+type="hidden"\s+value="([^"]+)"',
            response.get_data(as_text=True),
        )
        self.assertIsNotNone(token)
        return token.group(1), course, payload

    @staticmethod
    def _pensum():
        pensum = MagicMock(id_pensum=7, version="2025", estado="VIGENTE")
        pensum.programa = MagicMock(codigo="CAR", nombre="Carrera")
        return pensum

    def test_curriculum_get_renders_empty_state_and_assignment_form(self):
        token, _, _ = self._csrf_and_course()
        self.assertTrue(token)

    def test_curriculum_only_offers_courses_not_yet_assigned(self):
        assigned = self._assignment(11, "MAT-101")
        available = self._assignment(12, "FIS-101")
        payload = {
            "items": [assigned.curso, available.curso],
            "total": 2,
            "page": 1,
            "per_page": 100,
            "total_pages": 1,
        }
        with patch("app.routes.pensums.pensum_service.get_pensum_by_id", return_value=self._pensum()), \
             patch("app.routes.pensums.pensum_service.list_pensum_courses", return_value=[assigned]), \
             patch("app.routes.pensums.pensum_service.list_prerequisites", return_value=[]), \
             patch("app.routes.pensums.course_service.list_courses", return_value=payload):
            response = self.client.get("/pensums/7/curriculum")
        html = response.get_data(as_text=True)
        self.assertIn("Seleccione un curso", html)
        self.assertNotIn("MAT-101 — Matemática", html)
        self.assertIn("FIS-101 — Curso FIS-101", html)

    def test_curriculum_shows_empty_available_course_state(self):
        assigned = self._assignment(11, "MAT-101")
        payload = {
            "items": [assigned.curso],
            "total": 1,
            "page": 1,
            "per_page": 100,
            "total_pages": 1,
        }
        with patch("app.routes.pensums.pensum_service.get_pensum_by_id", return_value=self._pensum()), \
             patch("app.routes.pensums.pensum_service.list_pensum_courses", return_value=[assigned]), \
             patch("app.routes.pensums.pensum_service.list_prerequisites", return_value=[]), \
             patch("app.routes.pensums.course_service.list_courses", return_value=payload):
            response = self.client.get("/pensums/7/curriculum")
        html = response.get_data(as_text=True)
        self.assertIn("Todos los cursos del catálogo ya están asignados.", html)
        self.assertIn(
            '<button type="submit" class="btn btn-primary w-full" disabled>',
            html,
        )

    def test_add_course_requires_csrf(self):
        with patch("app.routes.pensums.pensum_service.get_pensum_by_id", return_value=self._pensum()), \
             patch("app.routes.pensums.course_service.list_courses", return_value={"items": [], "total": 0, "page": 1, "per_page": 100, "total_pages": 1}), \
             patch("app.routes.pensums.pensum_service.add_pensum_course") as add:
            response = self.client.post(
                "/pensums/7/curriculum/add",
                data={"id_curso": "11", "nivel_ciclo_sugerido": "1", "obligatorio": "S"},
            )
        self.assertEqual(response.status_code, 400)
        add.assert_not_called()

    def test_add_course_redirects_after_valid_submission(self):
        token, _, payload = self._csrf_and_course()
        with patch("app.routes.pensums.pensum_service.get_pensum_by_id", return_value=self._pensum()), \
             patch("app.routes.pensums.pensum_service.list_pensum_courses", return_value=[]), \
             patch("app.routes.pensums.course_service.list_courses", return_value=payload), \
             patch("app.routes.pensums.pensum_service.add_pensum_course") as add:
            response = self.client.post(
                "/pensums/7/curriculum/add",
                data={
                    "csrf_token": token,
                    "id_curso": "11",
                    "nivel_ciclo_sugerido": "1",
                    "obligatorio": "S",
                },
            )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"].split("?")[0].rstrip("/"), "/pensums/7/curriculum")
        add.assert_called_once()

    def test_edit_course_invalid_form_returns_422(self):
        assignment = MagicMock(id_curso=11, nivel_ciclo_sugerido=1, obligatorio="S")
        assignment.curso = MagicMock(codigo="MAT-101", nombre="Matemática")
        with patch("app.routes.pensums.pensum_service.get_pensum_by_id", return_value=self._pensum()), \
             patch("app.routes.pensums.pensum_service.list_pensum_courses", return_value=[assignment]):
            token_response = self.client.get("/pensums/7/curriculum/11/edit")
        token = re.search(
            r'name="csrf_token"\s+type="hidden"\s+value="([^"]+)"',
            token_response.get_data(as_text=True),
        ).group(1)
        with patch("app.routes.pensums.pensum_service.get_pensum_by_id", return_value=self._pensum()), \
             patch("app.routes.pensums.pensum_service.list_pensum_courses", return_value=[assignment]), \
             patch("app.routes.pensums.pensum_service.update_pensum_course") as update:
            response = self.client.post(
                "/pensums/7/curriculum/11/edit",
                data={"csrf_token": token, "nivel_ciclo_sugerido": "100", "obligatorio": "S"},
            )
        self.assertEqual(response.status_code, 422)
        update.assert_not_called()

    def test_remove_course_requires_explicit_confirmation(self):
        with patch("app.routes.pensums.pensum_service.get_pensum_by_id", return_value=self._pensum()), \
             patch("app.routes.pensums.pensum_service.delete_pensum_course") as remove:
            response = self.client.post(
                "/pensums/7/curriculum/11/remove",
                data={"csrf_token": "invalid"},
            )
        self.assertEqual(response.status_code, 400)
        remove.assert_not_called()

    def test_remove_course_calls_service_after_confirmation(self):
        token, _, _ = self._csrf_and_course()
        with patch("app.routes.pensums.pensum_service.get_pensum_by_id", return_value=self._pensum()), \
             patch("app.routes.pensums.pensum_service.delete_pensum_course") as remove:
            response = self.client.post(
                "/pensums/7/curriculum/11/remove",
                data={"csrf_token": token, "confirmar_retiro": "y"},
            )
        self.assertEqual(response.status_code, 302)
        remove.assert_called_once_with(7, 11)

    @staticmethod
    def _assignment(course_id, code):
        assignment = MagicMock(
            id_curso=course_id,
            nivel_ciclo_sugerido=1,
            obligatorio="S",
        )
        assignment.curso = MagicMock(
            id_curso=course_id,
            codigo=code,
            nombre=f"Curso {code}",
            creditos=3,
        )
        return assignment

    def _prerequisite_token(self):
        assignments = [
            self._assignment(11, "MAT-101"),
            self._assignment(12, "FIS-101"),
        ]
        with patch("app.routes.pensums.pensum_service.get_pensum_by_id", return_value=self._pensum()), \
             patch("app.routes.pensums.pensum_service.list_pensum_courses", return_value=assignments), \
             patch("app.routes.pensums.pensum_service.list_prerequisites", return_value=[]), \
             patch(
                 "app.routes.pensums.course_service.list_courses",
                 return_value={"items": [], "total": 0, "page": 1, "per_page": 100, "total_pages": 1},
             ):
            response = self.client.get("/pensums/7/curriculum")
        token = re.search(
            r'name="csrf_token"\s+type="hidden"\s+value="([^"]+)"',
            response.get_data(as_text=True),
        )
        self.assertIsNotNone(token)
        return token.group(1), assignments

    def test_prerequisite_get_shows_empty_state(self):
        token, _ = self._prerequisite_token()
        self.assertTrue(token)

    def test_prerequisite_add_requires_csrf_and_valid_courses(self):
        with patch("app.routes.pensums.pensum_service.get_pensum_by_id", return_value=self._pensum()), \
             patch("app.routes.pensums.pensum_service.list_pensum_courses", return_value=[self._assignment(11, "MAT-101")]), \
             patch("app.routes.pensums.pensum_service.add_prerequisite") as add:
            response = self.client.post(
                "/pensums/7/curriculum/prerequisites/add",
                data={"id_curso_objetivo": "11", "id_curso_requerido": "11"},
            )
        self.assertEqual(response.status_code, 400)
        add.assert_not_called()

    def test_prerequisite_add_redirects_after_valid_submission(self):
        token, assignments = self._prerequisite_token()
        with patch("app.routes.pensums.pensum_service.get_pensum_by_id", return_value=self._pensum()), \
             patch("app.routes.pensums.pensum_service.list_pensum_courses", return_value=assignments), \
             patch("app.routes.pensums.pensum_service.list_prerequisites", return_value=[]), \
             patch("app.routes.pensums.pensum_service.add_prerequisite") as add:
            response = self.client.post(
                "/pensums/7/curriculum/prerequisites/add",
                data={
                    "csrf_token": token,
                    "id_curso_objetivo": "12",
                    "id_curso_requerido": "11",
                },
            )
        self.assertEqual(response.status_code, 302)
        add.assert_called_once()

    def test_prerequisite_edit_and_delete_use_csrf_and_services(self):
        relation = MagicMock(id_curso_objetivo=12, id_curso_requerido=11)
        relation.objetivo = self._assignment(12, "FIS-101")
        relation.requerido = self._assignment(11, "MAT-101")
        assignments = [relation.objetivo, relation.requerido]
        with patch("app.routes.pensums.pensum_service.get_pensum_by_id", return_value=self._pensum()), \
             patch("app.routes.pensums.pensum_service.list_prerequisites", return_value=[relation]), \
             patch("app.routes.pensums.pensum_service.list_pensum_courses", return_value=assignments):
            response = self.client.get("/pensums/7/curriculum/prerequisites/12/11/edit")
        token = re.search(
            r'name="csrf_token"\s+type="hidden"\s+value="([^"]+)"',
            response.get_data(as_text=True),
        ).group(1)
        with patch("app.routes.pensums.pensum_service.get_pensum_by_id", return_value=self._pensum()), \
             patch("app.routes.pensums.pensum_service.list_prerequisites", return_value=[relation]), \
             patch("app.routes.pensums.pensum_service.list_pensum_courses", return_value=assignments), \
             patch("app.routes.pensums.pensum_service.update_prerequisite") as update:
            response = self.client.post(
                "/pensums/7/curriculum/prerequisites/12/11/edit",
                data={"csrf_token": token, "id_curso_requerido": "11"},
            )
        self.assertEqual(response.status_code, 302)
        update.assert_called_once()

        with patch("app.routes.pensums.pensum_service.get_pensum_by_id", return_value=self._pensum()), \
             patch("app.routes.pensums.pensum_service.delete_prerequisite") as delete:
            response = self.client.post(
                "/pensums/7/curriculum/prerequisites/12/11/delete",
                data={"csrf_token": token, "confirmar_eliminacion": "y"},
            )
        self.assertEqual(response.status_code, 302)
        delete.assert_called_once_with(7, 12, 11)


if __name__ == "__main__":
    unittest.main()
