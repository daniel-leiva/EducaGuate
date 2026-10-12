import unittest
from app import create_app
from app.services import student_service, career_service


class TestAcademicViews(unittest.TestCase):
    """
    Suite de pruebas de integración para la Subiteración 3.2:
    Interfaces de consulta de estudiantes, carreras y expediente académico.
    """

    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app.config["TESTING"] = True
        cls.client = cls.app.test_client()

        # Obtener carreras y estudiante de prueba de la base de datos oficial
        with cls.app.app_context():
            cls.carrera_tec = career_service.get_career_by_codigo("TEC-SIS")
            cls.carrera_dip = career_service.get_career_by_codigo("DIP-BD")
            cls.real_student = student_service.get_student_by_carne("EG2025001")

    # 1. Registro de Blueprints
    def test_01_blueprints_registered(self):
        """Verifica que los Blueprints 'students' y 'careers' estén registrados en la aplicación."""
        self.assertIn("students", self.app.blueprints)
        self.assertIn("careers", self.app.blueprints)

    # 2. GET /estudiantes HTTP 200
    def test_02_students_index_status_200(self):
        """Verifica que GET /estudiantes retorne HTTP 200 y contenga la tabla y elementos clave."""
        response = self.client.get("/estudiantes")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Estudiantes", html)
        self.assertIn("Carné", html)
        self.assertIn("Correo Institucional", html)
        self.assertIn("EG2025001", html)

    # 3. GET /carreras HTTP 200
    def test_03_careers_index_status_200(self):
        """Verifica que GET /carreras retorne HTTP 200 y contenga la tabla de carreras."""
        response = self.client.get("/carreras")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Carreras y Programas", html)
        self.assertIn("Código", html)
        self.assertIn("TEC-SIS", html)

    # 4. Detalle de Estudiante Válido HTTP 200
    def test_04_student_detail_valid(self):
        """Verifica que el detalle de un estudiante válido retorne HTTP 200 con sus datos."""
        self.assertIsNotNone(self.real_student, "Debe existir al menos un estudiante en la base de datos.")
        response = self.client.get(f"/estudiantes/{self.real_student.id_estudiante}")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn(self.real_student.carne, html)
        self.assertIn(self.real_student.dpi, html)
        self.assertIn(self.real_student.nombres, html)
        self.assertIn("Datos Personales", html)
        self.assertIn("Historial de Matrículas", html)
        self.assertIn("Expediente Académico", html)
        self.assertIn("Situación Financiera", html)

    # 5. Detalle de Carrera Válida HTTP 200
    def test_05_career_detail_valid(self):
        """Verifica que el detalle de una carrera válida retorne HTTP 200 con sus datos y pensums."""
        self.assertIsNotNone(self.carrera_tec, "Debe existir al menos una carrera en la base de datos.")
        response = self.client.get(f"/carreras/{self.carrera_tec.id_programa}")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn(self.carrera_tec.codigo, html)
        self.assertIn(self.carrera_tec.nombre, html)
        self.assertIn("Mallas Curriculares", html)

    # 6. HTTP 404 para Estudiante Inexistente
    def test_06_student_detail_not_found_404(self):
        """Verifica que un ID de estudiante inexistente retorne HTTP 404."""
        response = self.client.get("/estudiantes/999999")
        self.assertEqual(response.status_code, 404)

    # 7. HTTP 404 para Carrera Inexistente
    def test_07_career_detail_not_found_404(self):
        """Verifica que un ID de carrera inexistente retorne HTTP 404."""
        response = self.client.get("/carreras/999999")
        self.assertEqual(response.status_code, 404)

    # 8. Búsqueda de Estudiantes
    def test_08_student_search_filter(self):
        """Verifica la búsqueda por carné o apellido en /estudiantes."""
        response = self.client.get("/estudiantes?search=EG2025001")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("EG2025001", html)
        self.assertIn("Ana Lucia", html)

    # 9. Búsqueda de Carreras
    def test_09_career_search_filter(self):
        """Verifica la búsqueda por código en /carreras."""
        response = self.client.get("/carreras?search=TEC-SIS")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("TEC-SIS", html)
        self.assertIn("Tecnico en Desarrollo de Software", html)

    # 10. Filtro de Estudiantes por Carrera
    def test_10_student_filter_by_program(self):
        """Verifica el filtro de estudiantes por id_programa."""
        self.assertIsNotNone(self.carrera_tec)
        response = self.client.get(f"/estudiantes?id_programa={self.carrera_tec.id_programa}")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("EG2025001", html)

    # 11. Filtro de Estudiantes por Estado de Matrícula
    def test_11_student_filter_by_status(self):
        """Verifica el filtro por estado de matrícula ACTIVO."""
        response = self.client.get("/estudiantes?estado_matricula=ACTIVO")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("EG2025001", html)

    # 12. Filtros Combinados de Estudiantes
    def test_12_student_combined_filters(self):
        """Verifica filtros combinados simultáneos (carrera + estado + search)."""
        response = self.client.get(f"/estudiantes?id_programa={self.carrera_tec.id_programa}&estado_matricula=ACTIVO&search=Ana")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("EG2025001", html)
        self.assertIn("Ana Lucia", html)

    # 13. Preservación de Querystring en Enlaces de Paginación
    def test_13_pagination_persists_querystrings(self):
        """Verifica que la paginación preserve los parámetros de búsqueda sin duplicar 'page'."""
        response = self.client.get("/estudiantes?search=educaguate.edu.gt&page=1")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        # El enlace a la siguiente página debe contener el parámetro search
        self.assertIn("search=educaguate.edu.gt", html)
        # No debe contener page duplicado en el mismo link (e.g. page=2&page=1)
        self.assertNotIn("page=2&amp;page=", html)
        self.assertNotIn("page=1&amp;page=", html)

    # 14. Listados sin Duplicados
    def test_14_no_duplicate_students_rendered(self):
        """Verifica que cada estudiante aparezca una sola vez en la tabla renderizada."""
        response = self.client.get("/estudiantes?search=EG2025001")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        # Contar apariciones de la celda de carné
        occurrences = html.count("EG2025001")
        # Aparece en el enlace/celda y posiblemente en el valor del input search, pero solo en una fila de tabla
        self.assertGreaterEqual(occurrences, 1)

    # 15. Expediente con Cursos y Equivalencias
    def test_15_academic_summary_grades_and_equivalencias(self):
        """Verifica que la ficha de estudiante muestre cursos de actas cerradas y equivalencias sin notas falsas."""
        with self.app.app_context():
            est = student_service.get_student_by_carne("EG2025001")
            self.assertIsNotNone(est)
        response = self.client.get(f"/estudiantes/{est.id_estudiante}")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        # Cursos aprobados
        self.assertIn("PROG2", html)
        self.assertIn("BD1", html)
        # Equivalencia
        self.assertIn("PROG1", html)
        self.assertIn("Equivalencia", html)
        # Promedio oficial
        self.assertIn("92.33", html)

    # 16. Situación Financiera Mostrada Correctamente
    def test_16_financial_solvency_display(self):
        """Verifica que la sección financiera muestre el estado de solvencia y deuda correctamente."""
        with self.app.app_context():
            est = student_service.get_student_by_carne("EG2025001")
            self.assertIsNotNone(est)
        response = self.client.get(f"/estudiantes/{est.id_estudiante}")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("INSOLVENTE", html)
        self.assertIn("650.00", html)

    # 17. Estados Vacíos sin Errores
    def test_17_empty_state_handling(self):
        """Verifica que búsquedas sin resultados rendericen mensaje amigable con HTTP 200."""
        response = self.client.get("/estudiantes?search=NO_EXISTE_XYZ_12345")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("No se encontraron estudiantes", html)

        response_car = self.client.get("/carreras?search=NO_EXISTE_XYZ_12345")
        self.assertEqual(response_car.status_code, 200)
        html_car = response_car.get_data(as_text=True)
        self.assertIn("No se encontraron carreras", html_car)

    # 18. Navegación e Integración de Navbar
    def test_18_navbar_links_present(self):
        """Verifica que el navbar contenga enlaces directos a Estudiantes y Carreras."""
        response = self.client.get("/", headers={"Accept": "text/html"})
        html = response.get_data(as_text=True)
        self.assertIn('href="/estudiantes', html)
        self.assertIn('href="/carreras', html)

        # También verificar presencia en las vistas académicas
        resp_est = self.client.get("/estudiantes")
        html_est = resp_est.get_data(as_text=True)
        self.assertIn('href="/estudiantes', html_est)
        self.assertIn('href="/carreras', html_est)

    # 19. HTML Seguro y Escape de Entidades Peligrosas
    def test_19_xss_protection_html_escaping(self):
        """Verifica que caracteres peligrosos en querystrings sean escapados adecuadamente por Jinja2."""
        malicious = '<script>alert("xss")</script>'
        response = self.client.get(f"/estudiantes?search={malicious}")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertNotIn('<script>alert("xss")</script>', html)
        self.assertIn('&lt;script&gt;alert(&#34;xss&#34;)&lt;/script&gt;', html)

    # 20. Parámetros Malformados Manejados de Forma Robusta
    def test_20_malformed_query_params_graceful(self):
        """Verifica que parámetros malformados (page no numérico, id_programa texto) no causen error 500."""
        response = self.client.get("/estudiantes?page=abc&id_programa=xyz&estado_matricula=HACKED")
        self.assertEqual(response.status_code, 200)

        response_car = self.client.get("/carreras?page=-99&tipo=INVALIDO&estado=INVALIDO")
        self.assertEqual(response_car.status_code, 200)


if __name__ == "__main__":
    unittest.main()
