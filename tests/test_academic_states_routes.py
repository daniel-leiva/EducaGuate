import re
import unittest
from unittest.mock import patch, MagicMock
from flask import Flask
from app import create_app
from app.services import student_service, career_service
from app.forms import (
    CareerStatusForm,
    CareerDeleteForm,
    StudentEnrollmentWithdrawForm,
    StudentDeleteForm,
)
from app.models.academic import CarreraPrograma, Pensum, Estudiante, EstudiantePensum


class TestAcademicStatesRoutes(unittest.TestCase):
    """
    Suite de pruebas automatizadas para la Subiteración 3.4 (Fases 1 a 5):
    - Servicios de transición de estado académico (ACTIVO -> RETIRADO).
    - Idempotencia y rechazo de transiciones prohibidas.
    - Servicios de cambio de estado de carreras (ACTIVO <-> INACTIVO).
    - Reglas de negocio de eliminación física excepcional (estudiantes y carreras).
    - Formularios Flask-WTF con protección CSRF y casillas obligatorias.
    - Rutas POST seguras, manejo de errores y redirecciones semánticas.
    - CERO operaciones mutativas en la base de datos Oracle oficial.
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
    # 1. PRUEBAS UNITARIAS DE SERVICIOS: ESTADOS ACADÉMICOS Y RETIROS
    # =========================================================================

    def test_01_withdraw_student_enrollment_success(self):
        """Verifica la transición exitosa ACTIVO -> RETIRADO en una matrícula."""
        mock_session = MagicMock()
        mock_ep = MagicMock()
        mock_ep.estado = "ACTIVO"
        mock_session.scalar.return_value = mock_ep

        student_service.withdraw_student_enrollment(
            id_estudiante=1, id_pensum=1, db_session=mock_session
        )

        self.assertEqual(mock_ep.estado, "RETIRADO")
        mock_session.flush.assert_called_once()
        # Verificar que el servicio respeta el patrón y NO hace commit cuando recibe db_session
        mock_session.commit.assert_not_called()

    def test_02_withdraw_repeated_rejection_idempotency(self):
        """Verifica el rechazo controlado con ValueError ante retiro repetido (RETIRADO -> RETIRADO)."""
        mock_session = MagicMock()
        mock_ep = MagicMock()
        mock_ep.estado = "RETIRADO"
        mock_session.scalar.return_value = mock_ep

        with self.assertRaises(ValueError) as ctx:
            student_service.withdraw_student_enrollment(
                id_estudiante=1, id_pensum=1, db_session=mock_session
            )

        self.assertIn("ya se encuentra en estado RETIRADO", str(ctx.exception))
        self.assertEqual(mock_ep.estado, "RETIRADO")

    def test_03_withdraw_nonexistent_enrollment_raises_value_error(self):
        """Verifica que intentar retirar una matrícula inexistente lance ValueError."""
        mock_session = MagicMock()
        mock_session.scalar.return_value = None

        with self.assertRaises(ValueError) as ctx:
            student_service.withdraw_student_enrollment(
                id_estudiante=999, id_pensum=999, db_session=mock_session
            )

        self.assertIn("No existe matrícula registrada", str(ctx.exception))

    def test_04_career_deactivate_and_activate_lifecycle(self):
        """Verifica el ciclo completo de inactivación y reactivación de una carrera."""
        mock_session = MagicMock()
        mock_career = MagicMock()
        mock_career.codigo = "TEC-SIS"
        mock_career.estado = "ACTIVO"
        mock_session.scalar.return_value = mock_career

        # Inactivar
        career_service.deactivate_career(id_programa=1, db_session=mock_session)
        self.assertEqual(mock_career.estado, "INACTIVO")

        # Intentar inactivar de nuevo -> ValueError (Idempotencia)
        with self.assertRaises(ValueError) as ctx:
            career_service.deactivate_career(id_programa=1, db_session=mock_session)
        self.assertIn("ya se encuentra inactiva", str(ctx.exception).lower())

        # Reactivar
        career_service.activate_career(id_programa=1, db_session=mock_session)
        self.assertEqual(mock_career.estado, "ACTIVO")

        # Intentar reactivar de nuevo -> ValueError (Idempotencia)
        with self.assertRaises(ValueError) as ctx:
            career_service.activate_career(id_programa=1, db_session=mock_session)
        self.assertIn("ya se encuentra activa", str(ctx.exception).lower())

    # =========================================================================
    # 2. PRUEBAS UNITARIAS DE ELIMINACIÓN EXCEPCIONAL Y AUDITORÍA DE HISTORIAL
    # =========================================================================

    def test_05_check_student_deletability_eligible_when_empty_history(self):
        """Verifica que un estudiante sin historial académico ni financiero sea apto para eliminación."""
        mock_session = MagicMock()
        mock_student = MagicMock()
        mock_session.get.return_value = mock_student

        mock_ep = MagicMock(estado="ACTIVO")
        mock_session.scalars.return_value.all.return_value = [mock_ep]
        mock_session.scalar.return_value = 0

        can_delete, reasons = student_service.check_student_deletability(
            id_estudiante=100, db_session=mock_session
        )
        self.assertTrue(can_delete)
        self.assertEqual(len(reasons), 0)

    def test_06_check_student_deletability_blocked_by_academic_history(self):
        """Verifica que historial en asignaciones, cuotas o certificaciones bloquee la eliminación."""
        mock_session = MagicMock()
        mock_student = MagicMock()
        mock_session.get.return_value = mock_student

        mock_ep = MagicMock(estado="ACTIVO")
        mock_session.scalars.return_value.all.return_value = [mock_ep]
        # 5 consultas session.scalar(): equiv=0, intento=1, asig=3, cuota=2, cert=0
        mock_session.scalar.side_effect = [0, 1, 3, 2, 0]

        can_delete, reasons = student_service.check_student_deletability(
            id_estudiante=100, db_session=mock_session
        )
        self.assertFalse(can_delete)
        self.assertGreaterEqual(len(reasons), 3)
        reasons_text = " ".join(reasons)
        self.assertIn("asignación", reasons_text)
        self.assertIn("cuota", reasons_text)

    def test_07_delete_student_exceptional_atomicity(self):
        """Verifica la eliminación atómica de ESTUDIANTE_PENSUM y ESTUDIANTE bajo bloqueo selectivo."""
        mock_session = MagicMock()
        mock_student = MagicMock()
        mock_student.id_estudiante = 200
        mock_student.carne = "EG2026TEST"

        mock_ep = MagicMock()
        mock_session.scalar.return_value = mock_student
        mock_session.scalars.return_value.all.return_value = [mock_ep]

        with patch("app.services.student_service.check_student_deletability", return_value=(True, [])):
            student_service.delete_student_exceptional(
                id_estudiante=200, db_session=mock_session
            )
            # Debe ejecutar la eliminación de la matrícula en ESTUDIANTE_PENSUM y el delete del estudiante
            mock_session.execute.assert_called()
            mock_session.delete.assert_called_once_with(mock_student)
            mock_session.flush.assert_called_once()
            mock_session.commit.assert_not_called()

    def test_08_delete_student_exceptional_rejected_when_not_deletable(self):
        """Verifica que delete_student_exceptional falle si el estudiante no es eliminable."""
        mock_session = MagicMock()
        mock_student = MagicMock()
        mock_student.carne = "EG2025001"
        mock_session.scalar.return_value = mock_student

        with patch("app.services.student_service.check_student_deletability", return_value=(False, ["Tiene historial"])):
            with self.assertRaises(ValueError) as ctx:
                student_service.delete_student_exceptional(
                    id_estudiante=200, db_session=mock_session
                )
            self.assertIn("No es posible eliminar al estudiante", str(ctx.exception))
            mock_session.delete.assert_not_called()

    def test_09_career_deletability_checks_pensums(self):
        """Verifica que una carrera con pensums no sea eliminable y una sin pensums sí lo sea."""
        mock_session = MagicMock()
        mock_career = MagicMock()
        mock_career.codigo = "TEC-SIS"
        mock_session.get.return_value = mock_career

        # Caso 1: Carrera con 1 pensum asociado
        mock_session.scalar.return_value = 1
        can_delete, reason = career_service.check_career_deletability(id_programa=1, db_session=mock_session)
        self.assertFalse(can_delete)
        self.assertIn("pensum", reason)

        # Caso 2: Carrera sin pensums (0)
        mock_session.scalar.return_value = 0
        can_delete_empty, reason_empty = career_service.check_career_deletability(id_programa=2, db_session=mock_session)
        self.assertTrue(can_delete_empty)
        self.assertIsNone(reason_empty)

    def test_10_delete_career_exceptional_execution_and_guard(self):
        """Verifica que delete_career_exceptional elimine bajo lock si es apta y falle si tiene pensums."""
        mock_session = MagicMock()
        mock_career = MagicMock()
        mock_career.id_programa = 5

        # Caso rechazado
        with patch("app.services.career_service.check_career_deletability", return_value=(False, "Posee pensums")):
            with self.assertRaises(ValueError) as ctx:
                career_service.delete_career_exceptional(id_programa=5, db_session=mock_session)
            self.assertIn("Posee pensums", str(ctx.exception))
            mock_session.delete.assert_not_called()

        # Caso aprobado
        with patch("app.services.career_service.check_career_deletability", return_value=(True, None)):
            mock_session.scalar.return_value = mock_career
            career_service.delete_career_exceptional(id_programa=5, db_session=mock_session)
            mock_session.delete.assert_called_with(mock_career)

    # =========================================================================
    # 3. PRUEBAS UNITARIAS DE FORMULARIOS FLASK-WTF
    # =========================================================================

    def test_11_career_delete_form_validation(self):
        """Verifica que CareerDeleteForm requiera confirmación explícita mediante casilla."""
        with self.app.test_request_context():
            # Sin confirmación
            form_unconfirmed = CareerDeleteForm(meta={"csrf": False}, data={"confirmar_eliminacion": False})
            self.assertFalse(form_unconfirmed.validate())
            self.assertIn("confirmar_eliminacion", form_unconfirmed.errors)

            # Con confirmación
            form_confirmed = CareerDeleteForm(meta={"csrf": False}, data={"confirmar_eliminacion": True})
            self.assertTrue(form_confirmed.validate())

    def test_12_student_delete_form_validation(self):
        """Verifica que StudentDeleteForm requiera confirmación explícita mediante casilla."""
        with self.app.test_request_context():
            # Sin confirmación
            form_unconfirmed = StudentDeleteForm(meta={"csrf": False}, data={"confirmar_eliminacion": False})
            self.assertFalse(form_unconfirmed.validate())
            self.assertIn("confirmar_eliminacion", form_unconfirmed.errors)

            # Con confirmación
            form_confirmed = StudentDeleteForm(meta={"csrf": False}, data={"confirmar_eliminacion": True})
            self.assertTrue(form_confirmed.validate())

    # =========================================================================
    # 4. PRUEBAS DE INTEGRACIÓN HTTP: RUTAS POST, CSRF Y REDIRECCIONES
    # =========================================================================

    def test_13_post_career_inactivate_without_csrf_rejected_400(self):
        """Verifica que POST /carreras/<id>/inactivar sin token CSRF retorne HTTP 400."""
        res = self.client.post(f"/carreras/{self.real_career.id_programa}/inactivar")
        self.assertEqual(res.status_code, 400)

    def test_14_post_career_inactivate_with_csrf_success(self):
        """Verifica que POST /carreras/<id>/inactivar con CSRF desactive y redirija 302."""
        self.app.config["WTF_CSRF_ENABLED"] = False
        try:
            with patch("app.services.career_service.deactivate_career", return_value=None):
                res = self.client.post(f"/carreras/{self.real_career.id_programa}/inactivar")
                self.assertEqual(res.status_code, 302)
                self.assertIn(f"/carreras/{self.real_career.id_programa}", res.headers["Location"])
        finally:
            self.app.config["WTF_CSRF_ENABLED"] = True

    def test_15_post_career_inactivate_already_inactive_flashes_error(self):
        """Verifica que POST /carreras/<id>/inactivar capture ValueError y redirija con mensaje amigable."""
        self.app.config["WTF_CSRF_ENABLED"] = False
        try:
            with patch("app.services.career_service.deactivate_career", side_effect=ValueError("La carrera ya se encuentra INACTIVA")):
                res = self.client.post(f"/carreras/{self.real_career.id_programa}/inactivar")
                self.assertEqual(res.status_code, 302)
                self.assertIn(f"/carreras/{self.real_career.id_programa}", res.headers["Location"])
        finally:
            self.app.config["WTF_CSRF_ENABLED"] = True

    def test_16_post_career_reactivate_with_csrf_success(self):
        """Verifica que POST /carreras/<id>/reactivar con CSRF reactive y redirija 302."""
        self.app.config["WTF_CSRF_ENABLED"] = False
        try:
            with patch("app.services.career_service.activate_career", return_value=None):
                res = self.client.post(f"/carreras/{self.real_career.id_programa}/reactivar")
                self.assertEqual(res.status_code, 302)
                self.assertIn(f"/carreras/{self.real_career.id_programa}", res.headers["Location"])
        finally:
            self.app.config["WTF_CSRF_ENABLED"] = True

    def test_17_post_career_delete_without_confirmation_rejected_422(self):
        """Verifica que POST /carreras/<id>/eliminar sin marcar la casilla sea rechazado con HTTP 422."""
        self.app.config["WTF_CSRF_ENABLED"] = False
        try:
            res = self.client.post(f"/carreras/{self.real_career.id_programa}/eliminar", data={})
            self.assertEqual(res.status_code, 422)
            html = res.get_data(as_text=True)
            self.assertIn("confirmación", html.lower())
        finally:
            self.app.config["WTF_CSRF_ENABLED"] = True

    def test_18_post_career_delete_eligible_redirects_to_index_302(self):
        """Verifica que POST /carreras/<id>/eliminar confirmado y apto redirija al listado con HTTP 302."""
        self.app.config["WTF_CSRF_ENABLED"] = False
        try:
            with patch("app.services.career_service.delete_career_exceptional", return_value=None):
                res = self.client.post(
                    f"/carreras/{self.real_career.id_programa}/eliminar",
                    data={"confirmar_eliminacion": "y"}
                )
                self.assertEqual(res.status_code, 302)
                self.assertIn("/carreras", res.headers["Location"])
        finally:
            self.app.config["WTF_CSRF_ENABLED"] = True

    def test_19_post_career_delete_blocked_redirects_to_detail_302(self):
        """Verifica que POST /carreras/<id>/eliminar con pensums capture ValueError y redirija al detalle."""
        self.app.config["WTF_CSRF_ENABLED"] = False
        try:
            with patch("app.services.career_service.delete_career_exceptional", side_effect=ValueError("Posee pensums")):
                res = self.client.post(
                    f"/carreras/{self.real_career.id_programa}/eliminar",
                    data={"confirmar_eliminacion": "y"}
                )
                self.assertEqual(res.status_code, 302)
                self.assertIn(f"/carreras/{self.real_career.id_programa}", res.headers["Location"])
        finally:
            self.app.config["WTF_CSRF_ENABLED"] = True

    def test_20_post_student_withdraw_without_csrf_rejected_400(self):
        """Verifica que POST /estudiantes/<id>/matriculas/<id_pensum>/retirar sin CSRF retorne HTTP 400."""
        res = self.client.post(f"/estudiantes/{self.real_student.id_estudiante}/matriculas/1/retirar")
        self.assertEqual(res.status_code, 400)

    def test_21_post_student_withdraw_with_csrf_success(self):
        """Verifica que POST /estudiantes/<id>/matriculas/<id_pensum>/retirar retire y redirija 302."""
        self.app.config["WTF_CSRF_ENABLED"] = False
        try:
            with patch("app.services.student_service.withdraw_student_enrollment", return_value=None):
                res = self.client.post(
                    f"/estudiantes/{self.real_student.id_estudiante}/matriculas/1/retirar"
                )
                self.assertEqual(res.status_code, 302)
                self.assertIn(f"/estudiantes/{self.real_student.id_estudiante}", res.headers["Location"])
        finally:
            self.app.config["WTF_CSRF_ENABLED"] = True

    def test_22_post_student_withdraw_already_withdrawn_flashes_error(self):
        """Verifica que POST de retiro sobre matrícula ya RETIRADA capture ValueError y redirija 302."""
        self.app.config["WTF_CSRF_ENABLED"] = False
        try:
            with patch("app.services.student_service.withdraw_student_enrollment", side_effect=ValueError("La matrícula ya se encuentra en estado RETIRADO")):
                res = self.client.post(
                    f"/estudiantes/{self.real_student.id_estudiante}/matriculas/1/retirar"
                )
                self.assertEqual(res.status_code, 302)
                self.assertIn(f"/estudiantes/{self.real_student.id_estudiante}", res.headers["Location"])
        finally:
            self.app.config["WTF_CSRF_ENABLED"] = True

    def test_23_post_student_delete_without_confirmation_rejected_422(self):
        """Verifica que POST /estudiantes/<id>/eliminar sin confirmación explícita retorne HTTP 422."""
        self.app.config["WTF_CSRF_ENABLED"] = False
        try:
            res = self.client.post(f"/estudiantes/{self.real_student.id_estudiante}/eliminar", data={})
            self.assertEqual(res.status_code, 422)
            html = res.get_data(as_text=True)
            self.assertIn("confirmar", html.lower())
        finally:
            self.app.config["WTF_CSRF_ENABLED"] = True

    def test_24_post_student_delete_eligible_redirects_to_index_302(self):
        """Verifica que POST /estudiantes/<id>/eliminar confirmado y apto redirija al listado con HTTP 302."""
        self.app.config["WTF_CSRF_ENABLED"] = False
        try:
            with patch("app.services.student_service.delete_student_exceptional", return_value=None):
                res = self.client.post(
                    f"/estudiantes/{self.real_student.id_estudiante}/eliminar",
                    data={"confirmar_eliminacion": "y"}
                )
                self.assertEqual(res.status_code, 302)
                self.assertIn("/estudiantes", res.headers["Location"])
        finally:
            self.app.config["WTF_CSRF_ENABLED"] = True

    def test_25_post_student_delete_blocked_redirects_to_detail_302(self):
        """Verifica que POST /estudiantes/<id>/eliminar bloqueado capture ValueError y redirija al detalle."""
        self.app.config["WTF_CSRF_ENABLED"] = False
        try:
            with patch("app.services.student_service.delete_student_exceptional", side_effect=ValueError("Tiene asignaciones")):
                res = self.client.post(
                    f"/estudiantes/{self.real_student.id_estudiante}/eliminar",
                    data={"confirmar_eliminacion": "y"}
                )
                self.assertEqual(res.status_code, 302)
                self.assertIn(f"/estudiantes/{self.real_student.id_estudiante}", res.headers["Location"])
        finally:
            self.app.config["WTF_CSRF_ENABLED"] = True

    # =========================================================================
    # 5. PRUEBAS DE VISTAS DETALLE Y RENDERIZADO CONDICIONAL DE ACCIONES
    # =========================================================================

    def test_26_career_detail_renders_status_actions_and_deletion_dialog(self):
        """Verifica que el detalle de carrera renderice los botones de estado y el diálogo de eliminación."""
        res = self.client.get(f"/carreras/{self.real_career.id_programa}")
        self.assertEqual(res.status_code, 200)
        html = res.get_data(as_text=True)

        # Si está activa, debe ofrecer botón de inactivar
        if self.real_career.estado == "ACTIVO":
            self.assertIn("Inactivar Carrera", html)
            self.assertIn("inactivar", html)
        else:
            self.assertIn("Reactivar Carrera", html)
            self.assertIn("reactivar", html)

    def test_27_student_detail_renders_withdraw_button_for_active_enrollment(self):
        """Verifica que la ficha de estudiante renderice 'Retirar Matrícula' para matrículas activas."""
        res = self.client.get(f"/estudiantes/{self.real_student.id_estudiante}")
        self.assertEqual(res.status_code, 200)
        html = res.get_data(as_text=True)

        # Estudiante 1 tiene matrícula activa -> debe renderizar acción de retiro
        self.assertIn("Retirar Matrícula", html)
        self.assertIn("retirar", html)

    def test_28_not_found_routes_return_404(self):
        """Verifica que peticiones a IDs inexistentes retornen HTTP 404."""
        self.app.config["WTF_CSRF_ENABLED"] = False
        try:
            res_car_inact = self.client.post("/carreras/999999/inactivar")
            self.assertEqual(res_car_inact.status_code, 404)

            res_car_del = self.client.post("/carreras/999999/eliminar")
            self.assertEqual(res_car_del.status_code, 404)

            res_est_with = self.client.post("/estudiantes/999999/matriculas/1/retirar")
            self.assertEqual(res_est_with.status_code, 404)

            res_est_del = self.client.post("/estudiantes/999999/eliminar")
            self.assertEqual(res_est_del.status_code, 404)
        finally:
            self.app.config["WTF_CSRF_ENABLED"] = True

    def test_29_student_detail_renders_blocked_deletion_panel_when_has_dependencies(self):
        """Verifica que si can_delete es False y hay delete_reasons, se renderice el panel informativo y se oculte el botón."""
        with patch("app.services.student_service.check_student_deletability", return_value=(False, ["Posee 1 intento(s) de asignación de cursos.", "Posee 1 cuota(s) o movimientos financieros registrados."])):
            res = self.client.get(f"/estudiantes/{self.real_student.id_estudiante}")
            self.assertEqual(res.status_code, 200)
            html = res.get_data(as_text=True)
            self.assertIn("panel-eliminacion-bloqueada", html)
            self.assertIn("Eliminación Excepcional No Disponible", html)
            self.assertIn("Posee 1 intento(s) de asignación de cursos.", html)
            self.assertIn("Posee 1 cuota(s) o movimientos financieros registrados.", html)
            self.assertNotIn("modal-delete-student", html)

    def test_30_career_detail_renders_blocked_deletion_panel_when_has_pensums(self):
        """Verifica que si can_delete es False y hay delete_reason, se renderice el panel informativo de carrera y se oculte el botón de eliminación."""
        reason_msg = "La carrera 'TEC-SIS' posee 1 versión(es) de pensum asociada(s). Para suspender nuevas admisiones, utilice la opción Inactivar Carrera."
        with patch("app.services.career_service.check_career_deletability", return_value=(False, reason_msg)):
            res = self.client.get(f"/carreras/{self.real_career.id_programa}")
            self.assertEqual(res.status_code, 200)
            html = res.get_data(as_text=True)
            self.assertIn("panel-eliminacion-bloqueada", html)
            self.assertIn("Eliminación Excepcional No Disponible", html)
            self.assertIn("Integridad Curricular Protegida", html)
            self.assertIn("posee 1 versión(es) de pensum asociada(s)", html)
            self.assertIn("Inactivar Carrera", html)
            self.assertNotIn("modal-delete-career", html)


if __name__ == "__main__":
    unittest.main()
