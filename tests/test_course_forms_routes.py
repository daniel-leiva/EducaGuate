import re
import unittest
from decimal import Decimal
from unittest.mock import MagicMock, patch

from werkzeug.datastructures import MultiDict

from app import create_app
from app.forms import CourseCreateForm, CourseEditForm

VALID_DATA = {
    "codigo": "CUR-010",
    "nombre": "Curso de Prueba",
    "creditos": "3",
    "horas_teoricas": "2",
    "horas_practicas": "1",
}


class TestCourseFormValidation(unittest.TestCase):
    """Validación de formularios con CSRF desactivado (unitario, sin rutas)."""

    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app.config["TESTING"] = True

    def _form(self, cls_form=CourseCreateForm, **overrides):
        data = {**VALID_DATA, **overrides}
        with self.app.app_context():
            with patch("app.services.course_service.is_course_code_available", return_value=True):
                form = cls_form(MultiDict(data), meta={"csrf": False})
                form.validate()
        return form

    def test_valid_form(self):
        form = self._form()
        self.assertEqual(form.errors, {})

    def test_creditos_required_and_range(self):
        self.assertIn("creditos", self._form(creditos="").errors)
        self.assertIn("creditos", self._form(creditos="0").errors)
        self.assertIn("creditos", self._form(creditos="-1").errors)
        self.assertIn("creditos", self._form(creditos="1000").errors)
        self.assertIn("creditos", self._form(creditos="abc").errors)

    def test_horas_allow_zero_but_require_input(self):
        # InputRequired: el campo vacío falla, pero 0 es un valor válido.
        self.assertIn("horas_teoricas", self._form(horas_teoricas="", horas_practicas="2").errors)
        form = self._form(horas_teoricas="0", horas_practicas="2")
        self.assertEqual(form.errors, {})

    def test_horas_negative_rejected(self):
        self.assertIn("horas_teoricas", self._form(horas_teoricas="-1", horas_practicas="2").errors)
        self.assertIn("horas_practicas", self._form(horas_practicas="-5", horas_teoricas="2").errors)

    def test_horas_sum_must_be_positive(self):
        form = self._form(horas_teoricas="0", horas_practicas="0")
        self.assertTrue(form.errors)
        self.assertTrue(
            any("suma" in msg.lower() for msgs in form.errors.values() for msg in msgs)
        )

    def test_codigo_and_nombre_limits(self):
        self.assertIn("codigo", self._form(codigo="").errors)
        self.assertIn("codigo", self._form(codigo="X" * 21).errors)
        self.assertIn("nombre", self._form(nombre="").errors)
        self.assertIn("nombre", self._form(nombre="N" * 121).errors)

    def test_duplicate_codigo(self):
        with self.app.app_context():
            with patch("app.services.course_service.is_course_code_available", return_value=False):
                form = CourseCreateForm(MultiDict(VALID_DATA), meta={"csrf": False})
                form.validate()
        self.assertIn("codigo", form.errors)

    def test_edit_form_allows_same_code(self):
        with self.app.app_context():
            with patch("app.services.course_service.is_course_code_available", return_value=True) as m:
                form = CourseEditForm(MultiDict(VALID_DATA), meta={"csrf": False}, id_curso=7)
                form.validate()
        self.assertEqual(form.errors, {})
        m.assert_called_once_with("CUR-010", exclude_id=7)


class TestCourseRoutes(unittest.TestCase):
    """Rutas con servicios mockeados (cliente Flask, sin base de datos)."""

    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app.config["TESTING"] = True
        cls.client = cls.app.test_client()

    def _csrf(self):
        resp = self.client.get("/", headers={"Accept": "text/html"})
        match = re.search(r'name="csrf-token"\s+content="([^"]+)"', resp.data.decode("utf-8"))
        self.assertIsNotNone(match, "base.html debe exponer el meta csrf-token")
        return match.group(1)

    @staticmethod
    def _fake_course():
        c = MagicMock()
        c.id_curso = 5
        c.codigo = "CUR-005"
        c.nombre = "Curso Demo"
        c.creditos = 3
        c.horas_teoricas = Decimal("2.00")
        c.horas_practicas = Decimal("1.00")
        return c

    @staticmethod
    def _deps():
        return [
            {"key": "pensum_curso", "label": "Cursos en mallas (pensum-curso)", "count": 0},
            {"key": "modulo_tematico", "label": "Módulos temáticos", "count": 0},
            {"key": "equivalencia", "label": "Equivalencias reconocidas", "count": 0},
            {"key": "seccion", "label": "Secciones programadas", "count": 0},
        ]

    # Listado ----------------------------------------------------------------
    def test_list_renders(self):
        payload = {"items": [], "total": 0, "page": 1, "per_page": 10, "total_pages": 1}
        with patch("app.services.course_service.list_courses", return_value=payload):
            resp = self.client.get("/cursos")
        self.assertEqual(resp.status_code, 200)

    def test_list_handles_bad_page(self):
        payload = {"items": [], "total": 0, "page": 1, "per_page": 10, "total_pages": 1}
        with patch("app.services.course_service.list_courses", return_value=payload):
            resp = self.client.get("/cursos?page=abc&search=cur")
        self.assertEqual(resp.status_code, 200)

    # Detalle ----------------------------------------------------------------
    def test_detail_ok(self):
        with patch("app.services.course_service.get_course_by_id", return_value=self._fake_course()), \
             patch("app.services.course_service.get_course_dependencies", return_value=self._deps()), \
             patch("app.services.course_service.check_course_deletability", return_value=(True, None)):
            resp = self.client.get("/cursos/5")
        self.assertEqual(resp.status_code, 200)

    def test_detail_not_found(self):
        with patch("app.services.course_service.get_course_by_id", return_value=None):
            resp = self.client.get("/cursos/999")
        self.assertEqual(resp.status_code, 404)

    # Creación ---------------------------------------------------------------
    def test_create_form_renders(self):
        resp = self.client.get("/cursos/nuevo")
        self.assertEqual(resp.status_code, 200)

    def test_create_success_redirects(self):
        with patch("app.services.course_service.is_course_code_available", return_value=True), \
             patch("app.services.course_service.create_course", return_value=42):
            resp = self.client.post("/cursos/nuevo", data={**VALID_DATA, "csrf_token": self._csrf()})
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/cursos/42", resp.headers["Location"])

    def test_create_invalid_returns_422(self):
        resp = self.client.post("/cursos/nuevo", data={"csrf_token": self._csrf()})
        self.assertEqual(resp.status_code, 422)

    def test_create_duplicate_returns_422(self):
        with patch("app.services.course_service.is_course_code_available", return_value=False):
            resp = self.client.post("/cursos/nuevo", data={**VALID_DATA, "csrf_token": self._csrf()})
        self.assertEqual(resp.status_code, 422)

    def test_create_without_csrf_rejected(self):
        resp = self.client.post("/cursos/nuevo", data=VALID_DATA)
        self.assertEqual(resp.status_code, 400)

    # Edición ----------------------------------------------------------------
    def test_edit_form_renders(self):
        with patch("app.services.course_service.get_course_by_id", return_value=self._fake_course()):
            resp = self.client.get("/cursos/5/editar")
        self.assertEqual(resp.status_code, 200)

    def test_edit_success_redirects(self):
        with patch("app.services.course_service.get_course_by_id", return_value=self._fake_course()), \
             patch("app.services.course_service.is_course_code_available", return_value=True), \
             patch("app.services.course_service.update_course", return_value=5):
            resp = self.client.post("/cursos/5/editar", data={**VALID_DATA, "csrf_token": self._csrf()})
        self.assertEqual(resp.status_code, 302)

    def test_edit_not_found(self):
        with patch("app.services.course_service.get_course_by_id", return_value=None):
            resp = self.client.get("/cursos/999/editar")
        self.assertEqual(resp.status_code, 404)

    # Eliminación ------------------------------------------------------------
    def test_delete_success_redirects_to_list(self):
        with patch("app.routes.courses.course_service.get_course_by_id", return_value=self._fake_course()), \
             patch("app.services.course_service.check_course_deletability", return_value=(True, None)), \
             patch("app.services.course_service.delete_course_exceptional", return_value=None):
            resp = self.client.post(
                "/cursos/5/eliminar",
                data={"csrf_token": self._csrf(), "confirmar_eliminacion": "y"},
            )
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/cursos", resp.headers["Location"])

    def test_delete_without_confirmation_returns_422(self):
        with patch("app.services.course_service.get_course_by_id", return_value=self._fake_course()), \
             patch("app.services.course_service.get_course_dependencies", return_value=self._deps()), \
             patch("app.services.course_service.check_course_deletability", return_value=(True, None)):
            resp = self.client.post("/cursos/5/eliminar", data={"csrf_token": self._csrf()})
        self.assertEqual(resp.status_code, 422)

    def test_delete_blocked_redirects_to_detail(self):
        with patch("app.routes.courses.course_service.get_course_by_id", return_value=self._fake_course()), \
             patch("app.services.course_service.check_course_deletability", return_value=(True, None)), \
             patch("app.services.course_service.delete_course_exceptional",
                   side_effect=ValueError("El curso posee dependencias.")):
            resp = self.client.post(
                "/cursos/5/eliminar",
                data={"csrf_token": self._csrf(), "confirmar_eliminacion": "y"},
            )
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/cursos/5", resp.headers["Location"])

    def test_delete_without_csrf_rejected(self):
        resp = self.client.post("/cursos/5/eliminar", data={"confirmar_eliminacion": "y"})
        self.assertEqual(resp.status_code, 400)


if __name__ == "__main__":
    unittest.main()
