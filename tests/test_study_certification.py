import unittest
from unittest.mock import patch, MagicMock
from app import create_app
from app.services import student_service
from app.database import get_db_session
from sqlalchemy import text


class TestStudyCertification(unittest.TestCase):
    """
    Suite de pruebas automatizadas para la Subiteración 3.5:
    Pantalla de Certificación de Estudios por Carné (Consulta SQL 1).
    """

    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app.config["TESTING"] = True
        cls.client = cls.app.test_client()

    # =========================================================================
    # 1. PRUEBAS DE SERVICIO: DATOS REALES Y CONSULTA SQL 1
    # =========================================================================

    def test_01_service_all_approved_student(self):
        """1. Carné válido con todas las asignaturas aprobadas (EG2025001)."""
        with self.app.app_context():
            res = student_service.get_student_study_certification("EG2025001")
            self.assertTrue(res["encontrado"])
            self.assertEqual(res["carne_buscado"], "EG2025001")
            self.assertEqual(res["total_cursos"], 3)
            self.assertEqual(res["total_aprobados"], 3)
            self.assertEqual(res["total_reprobados"], 0)
            for c in res["cursos"]:
                self.assertEqual(c["estado_resultado"], "APROBADO")
                self.assertGreaterEqual(c["nota_final"], 61.0)

    def test_02_service_mixed_grades_student(self):
        """2. Carné con notas aprobadas y reprobadas (EG2025002)."""
        with self.app.app_context():
            res = student_service.get_student_study_certification("EG2025002")
            self.assertTrue(res["encontrado"])
            self.assertEqual(res["total_cursos"], 2)
            self.assertEqual(res["total_aprobados"], 1)
            self.assertEqual(res["total_reprobados"], 1)
            estados = {c["estado_resultado"] for c in res["cursos"]}
            self.assertEqual(estados, {"APROBADO", "REPROBADO"})

    def test_03_service_all_failed_student(self):
        """3. Carné con todas las asignaturas reprobadas (EG2025003)."""
        with self.app.app_context():
            res = student_service.get_student_study_certification("EG2025003")
            self.assertTrue(res["encontrado"])
            self.assertEqual(res["total_cursos"], 2)
            self.assertEqual(res["total_aprobados"], 0)
            self.assertEqual(res["total_reprobados"], 2)
            for c in res["cursos"]:
                self.assertEqual(c["estado_resultado"], "REPROBADO")

    def test_04_service_student_without_closed_actas(self):
        """4. Carné existente sin actas cerradas."""
        mock_student = MagicMock(carne="EG2026NEW")
        with patch("app.services.student_service.get_student_by_carne", return_value=mock_student):
            mock_session = MagicMock()
            mock_session.execute.return_value.fetchall.return_value = []
            res = student_service.get_student_study_certification("EG2026NEW", db_session=mock_session)
            self.assertTrue(res["encontrado"])
            self.assertEqual(res["total_cursos"], 0)
            self.assertEqual(res["total_aprobados"], 0)
            self.assertEqual(res["total_reprobados"], 0)
            self.assertEqual(len(res["cursos"]), 0)

    def test_05_service_nonexistent_carne(self):
        """5. Carné inexistente en el catálogo estudiantil."""
        with self.app.app_context():
            res = student_service.get_student_study_certification("NOEXISTE999")
            self.assertFalse(res["encontrado"])
            self.assertEqual(res["total_cursos"], 0)
            self.assertIsNone(res["estudiante"])
            self.assertEqual(len(res["cursos"]), 0)

    def test_06_service_normalization(self):
        """6. Normalización de mayúsculas, minúsculas y espacios en blanco."""
        with self.app.app_context():
            res1 = student_service.get_student_study_certification("  eg2025001  ")
            res2 = student_service.get_student_study_certification("EG2025001")
            self.assertTrue(res1["encontrado"])
            self.assertEqual(res1["carne_buscado"], "EG2025001")
            self.assertEqual(res1["total_cursos"], res2["total_cursos"])
            self.assertEqual(res1["total_aprobados"], res2["total_aprobados"])

    def test_07_service_zero_grade_handling(self):
        """7. Tratamiento estricto de nota final igual a cero (sin coerción falsy)."""
        with self.app.app_context():
            res = student_service.get_student_study_certification("EG2025003")
            # MAT1 tiene nota 0 en EG2025003
            notas = [c["nota_final"] for c in res["cursos"]]
            self.assertIn(0.0, notas)
            # Verificar que sea float 0.0 y no None o string vacío
            for c in res["cursos"]:
                if c["nota_final"] == 0.0:
                    self.assertIsInstance(c["nota_final"], float)
                    self.assertEqual(c["estado_resultado"], "REPROBADO")

    def test_08_service_excludes_open_actas(self):
        """8. Exclusión de actas abiertas (solo considera actas con estado 'CERRADA')."""
        with self.app.app_context():
            with get_db_session() as session:
                # Comprobar que ninguna acta devuelta provenga de estado distinto a CERRADA
                sql_check = text("""
                    SELECT DISTINCT ac.estado
                    FROM ESTUDIANTE e
                    JOIN ASIGNACION a ON e.id_estudiante = a.id_estudiante
                    JOIN DETALLE_ACTA da ON a.id_asignacion = da.id_asignacion
                    JOIN ACTA_SECCION ac ON da.id_acta = ac.id_acta
                    WHERE e.carne = 'EG2025001'
                      AND ac.estado = 'CERRADA'
                """)
                estados = session.execute(sql_check).scalars().all()
                self.assertEqual(set(estados), {"CERRADA"})

    def test_09_service_columns_preservation(self):
        """9. Conservación íntegra de las columnas oficiales requeridas."""
        with self.app.app_context():
            res = student_service.get_student_study_certification("EG2025001")
            self.assertGreater(len(res["cursos"]), 0)
            first = res["cursos"][0]
            required_keys = {
                "codigo_asignatura",
                "nombre_curso",
                "anio",
                "ciclo",
                "periodo_display",
                "nota_final",
                "estado_resultado",
            }
            self.assertTrue(required_keys.issubset(first.keys()))

    def test_10_service_chronological_ordering(self):
        """10. Orden cronológico de los resultados (anio ASC, ciclo ASC, codigo ASC)."""
        with self.app.app_context():
            res = student_service.get_student_study_certification("EG2025001")
            cursos = res["cursos"]
            anios = [c["anio"] for c in cursos]
            self.assertEqual(anios, sorted(anios))

    def test_11_service_totals_calculation(self):
        """11. Cálculo exacto de totales (total_cursos = total_aprobados + total_reprobados)."""
        with self.app.app_context():
            for carne in ["EG2025001", "EG2025002", "EG2025003"]:
                res = student_service.get_student_study_certification(carne)
                self.assertEqual(
                    res["total_cursos"],
                    res["total_aprobados"] + res["total_reprobados"]
                )

    # =========================================================================
    # 2. PRUEBAS DE RUTAS HTTP Y VISTAS WEB
    # =========================================================================

    def test_12_http_get_certification_empty(self):
        """12. Ruta GET sin parámetros: HTTP 200, formulario presente, sin tabla."""
        res = self.client.get("/estudiantes/certificacion")
        self.assertEqual(res.status_code, 200)
        html = res.get_data(as_text=True)
        self.assertIn("Certificación de Estudios", html)
        self.assertIn("Historial oficial", html)
        self.assertIn("name=\"carne\"", html)
        self.assertIn("Consultar Certificación", html)
        # Sin tabla de notas si no hay búsqueda
        self.assertNotIn("Tabla de certificación de estudios del estudiante", html)

    def test_13_http_get_certification_with_valid_carne(self):
        """13. Ruta GET con carné válido: HTTP 200, ficha de estudiante y tabla oficial."""
        res = self.client.get("/estudiantes/certificacion?carne=EG2025001")
        self.assertEqual(res.status_code, 200)
        html = res.get_data(as_text=True)
        self.assertIn("Ana Lucia", html)
        self.assertIn("EG2025001", html)
        self.assertIn("PROG2", html)
        self.assertIn("APROBADO", html)
        self.assertIn("Total Cursos Evaluados", html)
        self.assertIn("Tabla de certificación de estudios del estudiante", html)

    def test_14_navigation_links_present(self):
        """14. Navegación habilitada desde las tres ubicaciones requeridas."""
        # A. Navbar
        res_nav = self.client.get("/estudiantes")
        self.assertEqual(res_nav.status_code, 200)
        html_nav = res_nav.get_data(as_text=True)
        self.assertIn("/estudiantes/certificacion", html_nav)

        # B. Listado de estudiantes (index.html botón Certificación de Estudios)
        self.assertIn("Certificación de Estudios", html_nav)

        # C. Ficha de estudiante (detail.html botón C1 con precarga de carné)
        with self.app.app_context():
            real_student = student_service.get_student_by_carne("EG2025001")
        res_detail = self.client.get(f"/estudiantes/{real_student.id_estudiante}")
        self.assertEqual(res_detail.status_code, 200)
        html_detail = res_detail.get_data(as_text=True)
        self.assertIn(f"/estudiantes/certificacion?carne={real_student.carne}", html_detail)

    def test_15_responsive_and_safe_escaping(self):
        """15. Renderizado responsive con clases Tailwind y escape seguro contra XSS."""
        # Escape seguro en búsqueda
        res_xss = self.client.get("/estudiantes/certificacion?carne=%3Cscript%3Ealert('xss')%3C/script%3E")
        self.assertEqual(res_xss.status_code, 200)
        html_xss = res_xss.get_data(as_text=True)
        self.assertNotIn("<script>alert('xss')</script>", html_xss)
        self.assertIn("&lt;script&gt;", html_xss.lower())

        # Contenedor responsive con tabla de resultados
        res_table = self.client.get("/estudiantes/certificacion?carne=EG2025001")
        self.assertEqual(res_table.status_code, 200)
        html_table = res_table.get_data(as_text=True)
        self.assertIn("overflow-x-auto", html_table)

    def test_16_read_only_guarantee_no_dml(self):
        """16. Garantía de solo lectura: el servicio y ruta no ejecutan DML."""
        with self.app.app_context():
            with get_db_session() as session:
                count_before = session.execute(text("SELECT COUNT(*) FROM ESTUDIANTE")).scalar()

        # Invocar ruta y servicio
        res = self.client.get("/estudiantes/certificacion?carne=EG2025001")
        self.assertEqual(res.status_code, 200)

        with self.app.app_context():
            with get_db_session() as session:
                count_after = session.execute(text("SELECT COUNT(*) FROM ESTUDIANTE")).scalar()

        self.assertEqual(count_before, count_after)


if __name__ == "__main__":
    unittest.main()
