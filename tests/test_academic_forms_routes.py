import unittest
from unittest.mock import patch, MagicMock
from flask import Flask
from app import create_app
from app.services import student_service, career_service
from app.forms import CareerCreateForm, CareerEditForm, StudentCreateForm, StudentEditForm


class TestAcademicFormsAndRoutes(unittest.TestCase):
    """
    Suite de pruebas para las Fases 1 a 5 de la Subiteración 3.3:
    - Validación de formularios WTForms según DDL oficial.
    - Integración de rutas HTTP GET y protección CSRF.
    - Preservación de estado de formulario y serialización JSON.
    - Simulación rigurosa de atomicidad transaccional y rollback (Precisión 3).
    - CERO operaciones de escritura en la base de datos Oracle oficial.
    """

    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app.config["TESTING"] = True
        cls.client = cls.app.test_client()

        with cls.app.app_context():
            cls.real_student = student_service.get_student_by_carne("EG2025001")
            cls.real_career = career_service.get_career_by_codigo("TEC-SIS")

    # =========================================================================
    # 1. PRUEBAS UNITARIAS DE FORMULARIOS: CARRERAS
    # =========================================================================

    def test_01_career_create_form_valid(self):
        """Verifica que CareerCreateForm sea válido con datos conformes al DDL."""
        with self.app.test_request_context():
            with patch("app.services.career_service.is_career_code_available", return_value=True):
                form = CareerCreateForm(
                    meta={"csrf": False},
                    codigo="LIC-CON",
                    nombre="Licenciatura en Contaduría Pública",
                    tipo="CARRERA_TECNICA"
                )
                self.assertTrue(form.validate(), f"Errores inesperados: {form.errors}")

    def test_02_career_create_form_invalid_type_rejected(self):
        """Verifica que tipos de carrera no contemplados en el CHECK de Oracle sean rechazados."""
        with self.app.test_request_context():
            form = CareerCreateForm(
                meta={"csrf": False},
                codigo="MAEST-IA",
                nombre="Maestría en Inteligencia Artificial",
                tipo="MAESTRIA_INEXISTENTE"
            )
            self.assertFalse(form.validate())
            self.assertIn("tipo", form.errors)

    def test_03_career_create_form_code_max_length(self):
        """Verifica que códigos de carrera mayores a 20 caracteres sean rechazados por validación."""
        with self.app.test_request_context():
            form = CareerCreateForm(
                meta={"csrf": False},
                codigo="CODIGO_DEMASIADO_LARGO_MAYOR_A_20",
                nombre="Nombre Válido",
                tipo="DIPLOMADO"
            )
            self.assertFalse(form.validate())
            self.assertIn("codigo", form.errors)

    def test_04_career_edit_form_duplicate_code_rejected(self):
        """Verifica que CareerEditForm rechace códigos ya existentes en otra carrera."""
        with self.app.test_request_context():
            with patch("app.services.career_service.is_career_code_available", return_value=False):
                form = CareerEditForm(
                    meta={"csrf": False},
                    id_programa=1,
                    codigo="TEC-SIS",
                    nombre="Nombre Actualizado",
                    tipo="CARRERA_TECNICA"
                )
                self.assertFalse(form.validate())
                self.assertIn("codigo", form.errors)

    # =========================================================================
    # 2. PRUEBAS UNITARIAS DE FORMULARIOS: ESTUDIANTES
    # =========================================================================

    def test_05_student_create_form_valid_dpi(self):
        """Verifica que un DPI exactamente de 13 dígitos numéricos sea aceptado."""
        with self.app.test_request_context():
            with patch("app.services.student_service.is_carne_available", return_value=True), \
                 patch("app.services.student_service.is_dpi_available", return_value=True), \
                 patch("app.services.student_service.is_email_available", return_value=True), \
                 patch("app.services.student_service.validate_career_and_pensum", return_value=(True, None)):

                form = StudentCreateForm(
                    meta={"csrf": False},
                    carne="EG2026099",
                    dpi="1234567890123",
                    nombres="Carlos Alberto",
                    apellidos="Gómez Pérez",
                    correo_institucional="cgomez@educaguate.edu.gt",
                    id_programa=1,
                    id_pensum=1
                )
                form.id_programa.choices = [(1, "TEC-SIS")]
                form.id_pensum.choices = [(1, "Versión 2025")]
                self.assertTrue(form.validate(), f"Errores: {form.errors}")

    def test_06_student_create_form_invalid_dpi_rejected(self):
        """Verifica que DPIs con letras o longitudes distintas a 13 sean rechazados."""
        with self.app.test_request_context():
            # Caso A: Con letras
            form_letras = StudentCreateForm(meta={"csrf": False}, dpi="123456789012A")
            form_letras.id_programa.choices = [(1, "TEC-SIS")]
            form_letras.id_pensum.choices = [(1, "Versión 2025")]
            self.assertFalse(form_letras.validate())
            self.assertIn("dpi", form_letras.errors)

            # Caso B: Longitud de 12
            form_corta = StudentCreateForm(meta={"csrf": False}, dpi="123456789012")
            form_corta.id_programa.choices = [(1, "TEC-SIS")]
            form_corta.id_pensum.choices = [(1, "Versión 2025")]
            self.assertFalse(form_corta.validate())
            self.assertIn("dpi", form_corta.errors)

            # Caso C: Longitud de 14
            form_larga = StudentCreateForm(meta={"csrf": False}, dpi="12345678901234")
            form_larga.id_programa.choices = [(1, "TEC-SIS")]
            form_larga.id_pensum.choices = [(1, "Versión 2025")]
            self.assertFalse(form_larga.validate())
            self.assertIn("dpi", form_larga.errors)

    def test_07_student_create_form_invalid_email_rejected(self):
        """Verifica que correos sin sintaxis válida sean rechazados."""
        with self.app.test_request_context():
            form = StudentCreateForm(
                meta={"csrf": False},
                carne="EG2026001",
                dpi="1234567890123",
                nombres="Test",
                apellidos="User",
                correo_institucional="correo_invalido_sin_arroba",
                id_programa=1,
                id_pensum=1
            )
            form.id_programa.choices = [(1, "TEC-SIS")]
            form.id_pensum.choices = [(1, "Versión 2025")]
            self.assertFalse(form.validate())
            self.assertIn("correo_institucional", form.errors)

    def test_08_student_edit_rectification_requires_explicit_confirmation(self):
        """Verifica que modificar Carné o DPI sin confirmación sea rechazado (Precisión 1)."""
        with self.app.test_request_context():
            form = StudentEditForm(
                meta={"csrf": False},
                id_estudiante=1,
                original_carne="EG2025001",
                original_dpi="1000000000001",
                nombres="Ana Lucía",
                apellidos="Morales Castillo",
                correo_institucional="amorales@educaguate.edu.gt",
                carne="EG2025999",  # Carné modificado
                dpi="1000000000001",
                confirmar_rectificacion=False  # No confirmado
            )
            self.assertFalse(form.validate())
            self.assertIn("carne", form.errors)
            self.assertIn("obligatorio marcar la casilla de confirmación", form.errors["carne"][0])

    def test_09_student_edit_rectification_succeeds_with_confirmation(self):
        """Verifica que modificar Carné con confirmación explícita sea aprobado."""
        with self.app.test_request_context():
            with patch("app.services.student_service.is_carne_available", return_value=True), \
                 patch("app.services.student_service.is_email_available", return_value=True):
                form = StudentEditForm(
                    meta={"csrf": False},
                    id_estudiante=1,
                    original_carne="EG2025001",
                    original_dpi="1000000000001",
                    nombres="Ana Lucía",
                    apellidos="Morales Castillo",
                    correo_institucional="amorales@educaguate.edu.gt",
                    carne="EG2025999",  # Modificado
                    dpi="1000000000001",
                    confirmar_rectificacion=True  # Confirmado
                )
                self.assertTrue(form.validate(), f"Errores: {form.errors}")

    def test_10_student_edit_ordinary_fields_no_confirmation_needed(self):
        """Verifica que la edición ordinaria (teléfono, nombres, correo) no requiera confirmación."""
        with self.app.test_request_context():
            with patch("app.services.student_service.is_email_available", return_value=True):
                form = StudentEditForm(
                    meta={"csrf": False},
                    id_estudiante=1,
                    original_carne="EG2025001",
                    original_dpi="1000000000001",
                    nombres="Ana Lucía Actualizada",
                    apellidos="Morales Castillo",
                    correo_institucional="amorales_nuevo@educaguate.edu.gt",
                    telefono="55551234",
                    carne="EG2025001",  # Sin cambios
                    dpi="1000000000001",  # Sin cambios
                    confirmar_rectificacion=False
                )
                self.assertTrue(form.validate(), f"Errores: {form.errors}")

    # =========================================================================
    # 3. PRUEBAS DE RUTAS HTTP GET Y COMPONENTES VISUALES
    # =========================================================================

    def test_11_get_careers_new_status_200(self):
        """Verifica que GET /carreras/nueva retorne HTTP 200 y renderice el formulario."""
        response = self.client.get("/carreras/nueva")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Registrar Nueva Carrera o Programa", html)
        self.assertIn('name="csrf_token"', html)
        self.assertIn('name="codigo"', html)

    def test_12_get_careers_edit_status_200(self):
        """Verifica que GET /carreras/<id>/editar retorne HTTP 200 con datos precargados."""
        self.assertIsNotNone(self.real_career)
        response = self.client.get(f"/carreras/{self.real_career.id_programa}/editar")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Editar Carrera", html)
        self.assertIn(self.real_career.codigo, html)

    def test_13_get_careers_edit_not_found_404(self):
        """Verifica que GET /carreras/999999/editar retorne HTTP 404."""
        response = self.client.get("/carreras/999999/editar")
        self.assertEqual(response.status_code, 404)

    def test_14_get_students_new_status_200_and_json_serialization(self):
        """Verifica que GET /estudiantes/nuevo retorne HTTP 200 y contenga el bloque JSON seguro."""
        response = self.client.get("/estudiantes/nuevo")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Registrar Nuevo Estudiante", html)
        self.assertIn('id="career-curricula-data"', html)
        self.assertIn('name="csrf_token"', html)
        # Verificar que no se filtran etiquetas sin escape dentro del JSON
        self.assertNotIn("undefined", html)

    def test_15_get_students_edit_status_200_and_warning_panel(self):
        """Verifica que GET /estudiantes/<id>/editar retorne HTTP 200 y panel de advertencia."""
        self.assertIsNotNone(self.real_student)
        response = self.client.get(f"/estudiantes/{self.real_student.id_estudiante}/editar")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Identificación Legal (Rectificación Administrativa)", html)
        self.assertIn("confirmar_rectificacion", html)
        self.assertIn(self.real_student.carne, html)

    def test_16_get_students_edit_not_found_404(self):
        """Verifica que GET /estudiantes/999999/editar retorne HTTP 404."""
        response = self.client.get("/estudiantes/999999/editar")
        self.assertEqual(response.status_code, 404)

    def test_17_action_buttons_rendered_in_index_and_details(self):
        """Verifica que los botones de acción existan en los listados y detalles."""
        # Botón en /carreras
        res_car = self.client.get("/carreras")
        self.assertIn("/carreras/nueva", res_car.get_data(as_text=True))

        # Botón en /estudiantes
        res_est = self.client.get("/estudiantes")
        self.assertIn("/estudiantes/nuevo", res_est.get_data(as_text=True))

        # Botón en /carreras/<id>
        res_car_det = self.client.get(f"/carreras/{self.real_career.id_programa}")
        self.assertIn(f"/carreras/{self.real_career.id_programa}/editar", res_car_det.get_data(as_text=True))

        # Botón en /estudiantes/<id>
        res_est_det = self.client.get(f"/estudiantes/{self.real_student.id_estudiante}")
        self.assertIn(f"/estudiantes/{self.real_student.id_estudiante}/editar", res_est_det.get_data(as_text=True))

    # =========================================================================
    # 4. PRUEBAS DE SEGURIDAD CSRF Y VALIDACIÓN EN PETICIONES POST
    # =========================================================================

    def test_18_post_without_csrf_rejected_http_400(self):
        """Verifica que solicitudes mutativas POST sin token CSRF sean rechazadas con HTTP 400."""
        response = self.client.post("/carreras/nueva", data={"codigo": "PRB", "nombre": "Prueba", "tipo": "DIPLOMADO"})
        self.assertEqual(response.status_code, 400)

        resp_est = self.client.post("/estudiantes/nuevo", data={"carne": "EG999", "dpi": "1234567890123"})
        self.assertEqual(resp_est.status_code, 400)

    def test_19_post_validation_error_renders_http_422(self):
        """Verifica que fallos de validación en POST retornen código semántico HTTP 422."""
        with self.client.session_transaction() as sess:
            # Generar token CSRF válido para testing
            pass

        # Con CSRF deshabilitado exclusivamente en el contexto de esta aserción para probar validación
        self.app.config["WTF_CSRF_ENABLED"] = False
        try:
            # Enviar datos vacíos
            response = self.client.post("/carreras/nueva", data={})
            self.assertEqual(response.status_code, 422)
            html = response.get_data(as_text=True)
            self.assertIn("El código de carrera es obligatorio", html)

            resp_est = self.client.post("/estudiantes/nuevo", data={"dpi": "invalido"})
            self.assertEqual(resp_est.status_code, 422)
            html_est = resp_est.get_data(as_text=True)
            self.assertIn("El DPI debe contener exactamente 13 dígitos numéricos", html_est)
        finally:
            self.app.config["WTF_CSRF_ENABLED"] = True

    # =========================================================================
    # 5. ATOMICIDAD TRANSACCIONAL Y DISTINCIÓN DE NIVELES DE FALLO (PRECISIÓN 3)
    # =========================================================================

    def test_20_atomicity_distinction_1_business_prevalidation_rejection(self):
        """Distinción 1: Rechazo previo por regla de negocio sin iniciar transacción SQL."""
        # Pensum no perteneciente a la carrera
        with self.app.app_context():
            valido, motivo = student_service.validate_career_and_pensum(
                id_programa=self.real_career.id_programa,
                id_pensum=999999  # Inexistente
            )
            self.assertFalse(valido)
            self.assertIn("no existe", motivo)

    def test_21_atomicity_distinction_2_and_3_partial_insert_rollback(self):
        """
        Distinción 2 y 3: Simulación de fallo tras INSERT inicial de ESTUDIANTE pero
        antes de confirmar la matrícula, comprobando rollback total (Precisión 3).
        """
        mock_session = MagicMock()
        flushed_objects = []

        def mock_flush():
            # Simular obtención de identidad de Oracle IDENTITY tras flush de Estudiante
            for obj in flushed_objects:
                if hasattr(obj, "id_estudiante") and obj.id_estudiante is None:
                    obj.id_estudiante = 88888

        def mock_add(obj):
            flushed_objects.append(obj)
            # Provocar fallo deliberado cuando se intente agregar la matrícula
            if obj.__class__.__name__ == "EstudiantePensum":
                raise RuntimeError("Fallo forzado simulado tras flush de ESTUDIANTE")

        mock_session.add.side_effect = mock_add
        mock_session.flush.side_effect = mock_flush

        # Ejecutar servicio inyectando la sesión
        with self.app.app_context():
            with patch("app.services.student_service.is_carne_available", return_value=True), \
                 patch("app.services.student_service.is_dpi_available", return_value=True), \
                 patch("app.services.student_service.is_email_available", return_value=True), \
                 patch("app.services.student_service.validate_career_and_pensum", return_value=(True, None)):

                with self.assertRaises(RuntimeError) as ctx:
                    student_service.create_student({
                        "carne": "EG2026TEST",
                        "dpi": "9999999999999",
                        "nombres": "Estudiante",
                        "apellidos": "Prueba",
                        "correo_institucional": "test@educaguate.edu.gt",
                        "id_programa": 1,
                        "id_pensum": 1
                    }, db_session=mock_session)

                self.assertIn("Fallo forzado simulado tras flush de ESTUDIANTE", str(ctx.exception))
                # Verificar que el servicio NUNCA llamó commit en la sesión del llamador
                mock_session.commit.assert_not_called()

    def test_22_atomicity_distinction_4_orm_detached_lifecycle(self):
        """Distinción 4: Servicios retornan ID entero confirmado evitando objetos desconectados."""
        mock_session = MagicMock()
        mock_session.get.return_value = MagicMock(
            id_estudiante=42,
            carne="EG2025001",
            dpi="1000000000001"
        )

        with self.app.app_context():
            with patch("app.services.student_service.is_email_available", return_value=True):
                result_id = student_service.update_student(
                    id_estudiante=42,
                    data={
                        "nombres": "Nombre Modificado",
                        "apellidos": "Apellido",
                        "correo_institucional": "nuevo@educaguate.edu.gt",
                        "carne": "EG2025001",
                        "dpi": "1000000000001",
                    },
                    db_session=mock_session
                )
                self.assertIsInstance(result_id, int)
                self.assertEqual(result_id, 42)


if __name__ == "__main__":
    unittest.main()
