import datetime
import unittest
from unittest.mock import MagicMock, patch

from sqlalchemy.exc import IntegrityError

from app import create_app
from app.models.academic import Curso
from app.models.base import Base
from app.models.operations import Aula, Docente, PeriodoAcademico, Seccion
from app.services import operations_service


class TestOperationsIsolated(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
        Base.metadata.create_all(cls.app.extensions["db_engine"])
        with cls.app.app_context():
            session = cls.app.extensions["db_session_factory"]()
            curso = Curso(
                codigo="PROG1", nombre="Programación", creditos=4,
                horas_teoricas=3, horas_practicas=2,
            )
            periodo = PeriodoAcademico(
                anio=2026, ciclo="PRIMERO",
                fecha_inicio=datetime.date(2026, 1, 1),
                fecha_fin=datetime.date(2026, 6, 30),
                estado="ACTIVO",
            )
            session.add_all([curso, periodo])
            session.commit()
            cls.curso_id = curso.id_curso
            cls.periodo_id = periodo.id_periodo
            session.close()
        cls.client = cls.app.test_client()

    @classmethod
    def tearDownClass(cls):
        cls.app.extensions["db_engine"].dispose()

    def test_docente_and_aula_creation(self):
        with self.app.app_context():
            docente_id = operations_service.create_docente({
                "codigo": "DOC-01", "nombres": "Ana", "apellidos": "Lopez",
                "correo": "ana@example.com",
            })
            aula_id = operations_service.create_aula({
                "codigo": "A-01", "nombre": "Aula 1", "tipo": "AULA", "capacidad": 30,
            })
            self.assertGreater(docente_id, 0)
            self.assertGreater(aula_id, 0)
            self.assertEqual(len(operations_service.list_docentes()), 1)
            self.assertEqual(len(operations_service.list_aulas()), 1)

    def test_docente_update_and_delete(self):
        with self.app.app_context():
            docente_id = operations_service.create_docente({
                "codigo": "DOC-UPD", "nombres": "Ana", "apellidos": "Lopez",
                "correo": "ana.update@example.com",
            })
            operations_service.update_docente(docente_id, {
                "codigo": "DOC-UPD-2", "nombres": "Ana Maria",
                "apellidos": "Lopez", "correo": "ana.update.2@example.com",
            })
            docente = next(
                item for item in operations_service.list_docentes()
                if item.id_docente == docente_id
            )
            self.assertEqual(docente.codigo, "DOC-UPD-2")
            operations_service.delete_docente(docente_id)
            self.assertNotIn(
                docente_id, [item.id_docente for item in operations_service.list_docentes()]
            )

    def test_docente_and_aula_validation_and_dependency_blocks(self):
        with self.app.app_context():
            with self.assertRaises(ValueError):
                operations_service.create_docente({
                    "codigo": "DOC-BAD", "nombres": " ", "apellidos": "Lopez",
                    "correo": "bad@example.com",
                })
            with self.assertRaises(ValueError):
                operations_service.create_aula({
                    "codigo": "A-BAD", "nombre": "Aula", "tipo": "BODEGA",
                    "capacidad": 0,
                })
            aula_id = operations_service.create_aula({
                "codigo": "A-BLOCK", "nombre": "Aula", "tipo": "AULA", "capacidad": 30,
            })
            section_id = operations_service.create_seccion({
                "id_curso": self.curso_id, "id_periodo": self.periodo_id,
                "codigo": "SEC-AULA-BLOCK", "modalidad": "PRESENCIAL", "cupo_maximo": 10,
            })
            docente_id = operations_service.create_docente({
                "codigo": "DOC-DEP", "nombres": "Ana", "apellidos": "Lopez",
                "correo": "doc.dep@example.com",
            })
            operations_service.add_docente_to_seccion(section_id, docente_id, "TITULAR")
            operations_service.add_horario(section_id, {
                "id_aula": aula_id, "dia_semana": "JUEVES",
                "hora_inicio": "08:00", "hora_fin": "10:00",
            })
            with self.assertRaisesRegex(ValueError, "docente asociado"):
                operations_service.delete_docente(docente_id)
            with self.assertRaisesRegex(ValueError, "utilizada"):
                operations_service.delete_aula(aula_id)

    def test_section_capacity_and_association_role_validation(self):
        with self.app.app_context():
            section_id = operations_service.create_seccion({
                "id_curso": self.curso_id, "id_periodo": self.periodo_id,
                "codigo": "SEC-CAP", "modalidad": "PRESENCIAL", "cupo_maximo": 10,
            })
            session = self.app.extensions["db_session_factory"]()
            try:
                section = session.get(Seccion, section_id)
                section.cupo_disponible = 7
                session.flush()
                with self.assertRaisesRegex(ValueError, "ocupados"):
                    operations_service.update_seccion(section_id, {
                        "id_curso": self.curso_id, "id_periodo": self.periodo_id,
                        "codigo": "SEC-CAP", "modalidad": "PRESENCIAL",
                        "cupo_maximo": 2,
                    }, db_session=session)
                session.rollback()
            finally:
                session.close()
            docente_id = operations_service.create_docente({
                "codigo": "DOC-ROLE", "nombres": "Rol", "apellidos": "Docente",
                "correo": "doc.role@example.com",
            })
            operations_service.add_docente_to_seccion(section_id, docente_id, "TITULAR")
            operations_service.update_docente_in_seccion(section_id, docente_id, "INSTRUCTOR")
            with self.assertRaises(ValueError):
                operations_service.update_docente_in_seccion(
                    section_id, docente_id, "INVALIDO"
                )
            operations_service.remove_docente_from_seccion(section_id, docente_id)

    def test_http_mutations_require_csrf_and_redirect_or_report_not_found(self):
        self.app.config["WTF_CSRF_ENABLED"] = True
        try:
            response = self.client.post("/operaciones/docentes/nuevo", data={
                "codigo": "DOC-CSRF", "nombres": "A", "apellidos": "B",
                "correo": "csrf@example.com",
            })
            self.assertEqual(response.status_code, 400)
            self.assertEqual(
                self.client.get("/operaciones/secciones/999999").status_code, 404
            )
        finally:
            self.app.config["WTF_CSRF_ENABLED"] = False

    def test_section_and_schedule_validation(self):
        with self.app.app_context():
            section_id = operations_service.create_seccion({
                "id_curso": self.curso_id,
                "id_periodo": self.periodo_id,
                "codigo": "PROG1-A",
                "modalidad": "PRESENCIAL",
                "cupo_maximo": 25,
            })
            with self.assertRaises(ValueError):
                operations_service.add_horario(section_id, {
                    "id_aula": None, "dia_semana": "LUNES",
                    "hora_inicio": "12:00", "hora_fin": "10:00",
                })
            horario_id = operations_service.add_horario(section_id, {
                "id_aula": None, "dia_semana": "LUNES",
                "hora_inicio": "10:00", "hora_fin": "12:00",
            })
            self.assertGreater(horario_id, 0)

    def test_virtual_section_requires_link(self):
        with self.app.app_context():
            with self.assertRaises(ValueError):
                operations_service.create_seccion({
                    "id_curso": self.curso_id, "id_periodo": self.periodo_id,
                    "codigo": "PROG1-V", "modalidad": "VIRTUAL", "cupo_maximo": 20,
                })

    def test_section_update_detail_and_delete(self):
        with self.app.app_context():
            section_id = operations_service.create_seccion({
                "id_curso": self.curso_id, "id_periodo": self.periodo_id,
                "codigo": "SEC-EDIT", "modalidad": "VIRTUAL",
                "cupo_maximo": 12, "enlace_virtual": "https://meet.example/1",
            })
            operations_service.update_seccion(section_id, {
                "id_curso": self.curso_id, "id_periodo": self.periodo_id,
                "codigo": "SEC-EDIT-2", "modalidad": "HIBRIDA",
                "cupo_maximo": 15, "enlace_virtual": None,
            })
            section = operations_service.get_seccion(section_id)
            self.assertEqual(section.codigo, "SEC-EDIT-2")
            operations_service.delete_seccion(section_id)
            self.assertIsNone(operations_service.get_seccion(section_id))

    def test_section_delete_is_blocked_by_schedule_and_association(self):
        with self.app.app_context():
            section_id = operations_service.create_seccion({
                "id_curso": self.curso_id, "id_periodo": self.periodo_id,
                "codigo": "SEC-BLOCK", "modalidad": "PRESENCIAL", "cupo_maximo": 10,
            })
            docente_id = operations_service.create_docente({
                "codigo": "DOC-BLOCK", "nombres": "Luis", "apellidos": "Perez",
                "correo": "luis.block@example.com",
            })
            operations_service.add_docente_to_seccion(section_id, docente_id, "TITULAR")
            with self.assertRaisesRegex(ValueError, "docentes asociados"):
                operations_service.delete_seccion(section_id)
            operations_service.remove_docente_from_seccion(section_id, docente_id)
            operations_service.add_horario(section_id, {
                "id_aula": None, "dia_semana": "MARTES",
                "hora_inicio": "08:00", "hora_fin": "10:00",
            })
            with self.assertRaisesRegex(ValueError, "horarios"):
                operations_service.delete_seccion(section_id)

    def test_schedule_update_and_delete(self):
        with self.app.app_context():
            section_id = operations_service.create_seccion({
                "id_curso": self.curso_id, "id_periodo": self.periodo_id,
                "codigo": "SEC-HOR", "modalidad": "PRESENCIAL", "cupo_maximo": 10,
            })
            aula_id = operations_service.create_aula({
                "codigo": "A-HOR", "nombre": "Aula Horario",
                "tipo": "AULA", "capacidad": 20,
            })
            horario_id = operations_service.add_horario(section_id, {
                "id_aula": aula_id, "dia_semana": "LUNES",
                "hora_inicio": "08:00", "hora_fin": "10:00",
            })
            operations_service.update_horario(horario_id, {
                "id_aula": aula_id, "dia_semana": "MIERCOLES",
                "hora_inicio": "09:00", "hora_fin": "11:00",
            })
            self.assertEqual(operations_service.get_horario(horario_id).dia_semana, "MIERCOLES")
            operations_service.delete_horario(horario_id)
            self.assertIsNone(operations_service.get_horario(horario_id))

    def test_assignment_contract_is_called_with_normalized_parameters(self):
        session = MagicMock()
        raw_connection = MagicMock()
        cursor = raw_connection.cursor.return_value
        output = MagicMock()
        output.getvalue.return_value = "EXITO"
        cursor.var.return_value = output
        session.connection.return_value.connection.dbapi_connection = raw_connection
        result = operations_service.assign_student(
            " eg-01 ", " sec-a ", 2026, " primero ", db_session=session
        )
        self.assertEqual(result, "EXITO")
        cursor.callproc.assert_called_once()
        params = cursor.callproc.call_args.args[1]
        # El SP compara con igualdad exacta (SECCION.codigo, PERIODO_ACADEMICO.ciclo);
        # los tres identificadores institucionales se normalizan a mayúsculas.
        self.assertEqual(params[:4], ["EG-01", "SEC-A", 2026, "PRIMERO"])

    def test_assignment_rejection_is_returned_and_cursor_is_closed(self):
        session = MagicMock()
        raw_connection = MagicMock()
        cursor = raw_connection.cursor.return_value
        output = MagicMock()
        output.getvalue.return_value = "RECHAZADO: SIN_CUPO"
        cursor.var.return_value = output
        session.connection.return_value.connection.dbapi_connection = raw_connection
        result = operations_service.assign_student(
            "EG-02", "SEC-FULL", 2026, "PRIMERO", db_session=session
        )
        self.assertEqual(result, "RECHAZADO: SIN_CUPO")
        cursor.close.assert_called_once()

    def test_assignment_error_closes_cursor_and_propagates(self):
        session = MagicMock()
        raw_connection = MagicMock()
        cursor = raw_connection.cursor.return_value
        cursor.callproc.side_effect = RuntimeError("fallo del procedimiento")
        session.connection.return_value.connection.dbapi_connection = raw_connection
        with self.assertRaisesRegex(RuntimeError, "fallo del procedimiento"):
            operations_service.assign_student(
                "EG-03", "SEC-ERR", 2026, "PRIMERO", db_session=session
            )
        cursor.close.assert_called_once()

    def test_report_routes_render_empty_state_without_oracle(self):
        with patch(
            "app.routes.operations.report_service.top_students_by_career",
            return_value=[],
        ), patch(
            "app.routes.operations.report_service.sections_over_90_percent",
            return_value=[],
        ):
            self.assertEqual(
                self.client.get("/operaciones/reportes/promedios").status_code, 200
            )
            self.assertEqual(
                self.client.get("/operaciones/reportes/ocupacion").status_code, 200
            )

    def test_assignment_callproc_keeps_four_in_and_one_out_contract(self):
        """El SP expone 4 parámetros IN y 1 OUT (5 en total); Python respeta la firma."""
        session = MagicMock()
        raw_connection = MagicMock()
        cursor = raw_connection.cursor.return_value
        output = MagicMock()
        output.getvalue.return_value = "EXITO"
        cursor.var.return_value = output
        session.connection.return_value.connection.dbapi_connection = raw_connection

        operations_service.assign_student("EG-10", "SEC-A", 2026, "PRIMERO", db_session=session)

        args = cursor.callproc.call_args.args
        self.assertEqual(args[0], "sp_ProcesarAsignacionEstudiante")
        # 4 IN (carne, seccion, anio, ciclo) + 1 OUT (resultado) = 5 argumentos.
        self.assertEqual(len(args[1]), 5)
        self.assertIs(args[1][4], output)
        # El último parámetro es el OUT: el cursor lo declara como var de salida.
        cursor.var.assert_called_once_with(str)

    def test_assignment_unwraps_fetchall_style_output_list(self):
        """algunos drivers devuelven el OUT como lista; debe tomar el primer valor."""
        session = MagicMock()
        raw_connection = MagicMock()
        cursor = raw_connection.cursor.return_value
        output = MagicMock()
        output.getvalue.return_value = ["EXITO"]
        cursor.var.return_value = output
        session.connection.return_value.connection.dbapi_connection = raw_connection

        result = operations_service.assign_student(
            "EG-11", "SEC-A", 2026, "PRIMERO", db_session=session
        )
        self.assertEqual(result, "EXITO")

    def test_business_rejection_is_not_confused_with_technical_error(self):
        """Un rechazo de negocio se devuelve como texto; no debe elevar excepción."""
        session = MagicMock()
        raw_connection = MagicMock()
        cursor = raw_connection.cursor.return_value
        output = MagicMock()
        output.getvalue.return_value = "RECHAZADO: FALTA_PRERREQUISITO"
        cursor.var.return_value = output
        session.connection.return_value.connection.dbapi_connection = raw_connection

        result = operations_service.assign_student(
            "EG-12", "SEC-B", 2026, "SEGUNDO", db_session=session
        )
        self.assertEqual(result, "RECHAZADO: FALTA_PRERREQUISITO")
        self.assertTrue(result.startswith("RECHAZADO:"))
        cursor.close.assert_called_once()

    def test_nonexistent_student_and_section_are_distinct_business_results(self):
        """Los códigos de negocio del SP no se colapsan en un rechazo genérico."""
        for sp_result in ("ESTUDIANTE_INEXISTENTE", "SECCION_INEXISTENTE", "DUPLICADO"):
            with self.subTest(sp_result=sp_result):
                session = MagicMock()
                raw_connection = MagicMock()
                cursor = raw_connection.cursor.return_value
                output = MagicMock()
                output.getvalue.return_value = sp_result
                cursor.var.return_value = output
                session.connection.return_value.connection.dbapi_connection = raw_connection
                result = operations_service.assign_student(
                    "EG-13", "SEC-C", 2026, "PRIMERO", db_session=session
                )
                self.assertEqual(result, sp_result)

    def test_report_service_uses_official_sql_and_filters_career(self):
        row = MagicMock()
        row._mapping = {
            "CARRERA": "Ingeniería",
            "CARNE": "EG-1",
            "PROMEDIO_PONDERADO": 95,
        }
        session = MagicMock()
        session.execute.return_value.fetchall.return_value = [row]
        result = operations_service  # keep service namespace explicit in test output
        self.assertIsNotNone(result)
        from app.services import report_service
        rows = report_service.top_students_by_career("ingen", db_session=session)
        self.assertEqual(rows[0]["CARNE"], "EG-1")
        session.execute.assert_called_once()
        executed_sql = str(session.execute.call_args.args[0])
        self.assertIn("PromedioEstudiante", executed_sql)

    def test_occupancy_report_uses_official_sql_and_preserves_columns(self):
        row = MagicMock()
        row._mapping = {
            "PERIODO": "2026/PRIMERO", "CODIGO_SECCION": "SEC-1",
            "CURSO": "Programación", "CUPO_MAXIMO": 10, "CUPO_DISPONIBLE": 0,
            "CUPOS_OCUPADOS": 10,
            "PORCENTAJE_OCUPACION": 100,
        }
        session = MagicMock()
        session.execute.return_value.fetchall.return_value = [row]
        from app.services import report_service
        rows = report_service.sections_over_90_percent(db_session=session)
        self.assertEqual(rows[0]["CODIGO_SECCION"], "SEC-1")
        executed_sql = str(session.execute.call_args.args[0])
        self.assertIn("porcentaje_ocupacion", executed_sql.lower())


if __name__ == "__main__":
    unittest.main()
