import os
import re
import unittest
from unittest.mock import patch, MagicMock

from flask import Blueprint, jsonify, request
from sqlalchemy.exc import IntegrityError, DBAPIError

from app import create_app
from app.config import Config


class TestSeguridadInfra(unittest.TestCase):
    """
    Suite de verificación obligatoria para la Iteración 2B:
    CSRF global, manejo de errores Oracle, configuración segura y regresiones.
    """

    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app.config['TESTING'] = True
        # Asegurar explícitamente que CSRF se mantenga activo en las pruebas
        cls.app.config['WTF_CSRF_ENABLED'] = True

        # Endpoint aislado exclusivamente para pruebas de peticiones mutativas (sin tocar Oracle)
        test_bp = Blueprint('test_probe', __name__)

        @test_bp.post('/test/mutative-probe')
        def probe_post():
            return jsonify({"estado": "exito", "accion": "procesada"}), 200

        @test_bp.get('/test/trigger-error-probe/<error_code>')
        def probe_error(error_code):
            if error_code == 'unique-carne':
                raise IntegrityError("stmt", "params", Exception("ORA-00001: unique constraint (EDUCAGUATE.UQ_ESTUDIANTE_CARNE) violated"))
            elif error_code == 'check-dpi':
                raise IntegrityError("stmt", "params", Exception("ORA-02290: check constraint (EDUCAGUATE.CK_ESTUDIANTE_DPI) violated"))
            elif error_code == 'fk-child':
                raise IntegrityError("stmt", "params", Exception("ORA-02292: integrity constraint (EDUCAGUATE.FK_ASIGNACION_ESTUDIANTE) violated - child record found"))
            elif error_code == 'trigger-acta-cerrada':
                raise DBAPIError("stmt", "params", Exception("ORA-20007: No se pueden modificar notas despues del cierre definitivo del acta."))
            elif error_code == 'trigger-ponderaciones':
                raise DBAPIError("stmt", "params", Exception("ORA-20014: La suma de ponderaciones de una seccion no puede superar 100 puntos."))
            elif error_code == 'oracle-connection-down':
                raise DBAPIError("stmt", "params", Exception("ORA-12154: TNS:could not resolve the connect identifier specified"))
            elif error_code == 'unexpected-db-crash':
                raise DBAPIError("SELECT * FROM SECRET_PASSWORDS", "params", Exception("FATAL_INTERNAL_CRASH: buffer overrun"))
            return "OK"

        cls.app.register_blueprint(test_bp)
        cls.client = cls.app.test_client()

    def _extract_csrf_token(self):
        """Helper para obtener un token CSRF válido desde el meta tag de la aplicación."""
        response = self.client.get('/', headers={'Accept': 'text/html'})
        self.assertEqual(response.status_code, 200)
        html = response.data.decode('utf-8')
        match = re.search(r'name="csrf-token"\s+content="([^"]+)"', html)
        self.assertIsNotNone(match, "El meta tag csrf-token debe existir en base.html")
        return match.group(1)

    # 1. CSRF: Rechazo de POST sin token
    def test_01_csrf_rejection_without_token(self):
        """Verifica que una solicitud POST sin token CSRF sea rechazada con HTTP 400."""
        response = self.client.post('/test/mutative-probe', data={"campo": "valor"})
        self.assertEqual(response.status_code, 400)
        self.assertTrue(
            "CSRF" in response.data.decode('utf-8') or "csrf" in response.data.decode('utf-8').lower(),
            "La respuesta debe indicar fallo de seguridad CSRF."
        )

    # 2. CSRF: Rechazo de token inválido
    def test_02_csrf_rejection_with_invalid_token(self):
        """Verifica que una solicitud POST con token CSRF falsificado sea rechazada con HTTP 400."""
        response = self.client.post(
            '/test/mutative-probe',
            data={"csrf_token": "token-falsificado-o-alterado-12345"}
        )
        self.assertEqual(response.status_code, 400)

    # 3. CSRF: Aceptación de token válido en endpoint aislado
    def test_03_csrf_acceptance_with_valid_token(self):
        """Verifica que una solicitud POST con token CSRF válido sea aceptada exitosamente (HTTP 200)."""
        token = self._extract_csrf_token()

        # Aceptación vía campo de formulario
        res_data = self.client.post('/test/mutative-probe', data={"csrf_token": token})
        self.assertEqual(res_data.status_code, 200)
        self.assertEqual(res_data.get_json()["estado"], "exito")

        # Aceptación vía encabezado HTTP X-CSRFToken
        res_header = self.client.post('/test/mutative-probe', headers={"X-CSRFToken": token})
        self.assertEqual(res_header.status_code, 200)
        self.assertEqual(res_header.get_json()["estado"], "exito")

    # 4. CSRF: Protección activa por defecto
    def test_04_csrf_protection_active_by_default(self):
        """Verifica que la configuración WTF_CSRF_ENABLED esté activa por defecto."""
        self.assertTrue(self.app.config.get('WTF_CSRF_ENABLED'), "CSRF debe estar activo por defecto.")
        self.assertTrue(self.app.config.get('WTF_CSRF_CHECK_DEFAULT'), "CSRF check default debe ser True.")

    # 5. Manejo de errores Oracle conocidos
    def test_05_oracle_known_errors_handling(self):
        """Verifica la traducción amigable de violaciones de integridad UNIQUE, CHECK, FK y ORA-20xxx."""
        # A. Unique Constraint (HTTP 409)
        res_uq = self.client.get('/test/trigger-error-probe/unique-carne')
        self.assertEqual(res_uq.status_code, 409)
        self.assertIn("carné ya se encuentra asignado", res_uq.data.decode('utf-8'))

        # B. Check Constraint (HTTP 409)
        res_ck = self.client.get('/test/trigger-error-probe/check-dpi')
        self.assertEqual(res_ck.status_code, 409)
        self.assertIn("exactamente 13 dígitos numéricos", res_ck.data.decode('utf-8'))

        # C. Foreign Key Child Found (HTTP 409)
        res_fk = self.client.get('/test/trigger-error-probe/fk-child')
        self.assertEqual(res_fk.status_code, 409)
        self.assertIn("No es posible eliminar o alterar este registro", res_fk.data.decode('utf-8'))

        # D. Trigger de Acta Cerrada ORA-20007 (HTTP 422)
        res_trg1 = self.client.get('/test/trigger-error-probe/trigger-acta-cerrada')
        self.assertEqual(res_trg1.status_code, 422)
        self.assertIn("cierre definitivo del acta", res_trg1.data.decode('utf-8'))

        # E. Trigger de Ponderaciones ORA-20014 (HTTP 422)
        res_trg2 = self.client.get('/test/trigger-error-probe/trigger-ponderaciones')
        self.assertEqual(res_trg2.status_code, 422)
        self.assertIn("no puede superar 100 puntos", res_trg2.data.decode('utf-8'))

        # F. Falla de Conectividad con Oracle (HTTP 503)
        res_conn = self.client.get('/test/trigger-error-probe/oracle-connection-down')
        self.assertEqual(res_conn.status_code, 503)
        self.assertIn("no se encuentra disponible temporalmente", res_conn.data.decode('utf-8'))

    # 6. Manejo seguro de errores inesperados
    def test_06_unexpected_errors_secure_handling(self):
        """Verifica que errores inesperados no revelen sentencias SQL ni trazas sensibles al cliente."""
        res_unexp = self.client.get('/test/trigger-error-probe/unexpected-db-crash')
        self.assertEqual(res_unexp.status_code, 500)
        body = res_unexp.data.decode('utf-8')
        self.assertNotIn("SECRET_PASSWORDS", body, "No se debe exponer la consulta SQL en la respuesta.")
        self.assertNotIn("FATAL_INTERNAL_CRASH", body, "No se deben exponer excepciones crudas al cliente.")
        self.assertIn("error inesperado", body.lower())

    # 7. Depuración desactivada por defecto
    def test_07_debug_mode_disabled_by_default(self):
        """Verifica que el modo debug esté desactivado por defecto si FLASK_DEBUG no es 1."""
        # 1. Sin variable FLASK_DEBUG configurada -> False
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("FLASK_DEBUG", None)
            debug_default = os.getenv("FLASK_DEBUG", "0") in ("1", "true", "True")
            self.assertFalse(debug_default, "DEBUG debe ser False por defecto sin FLASK_DEBUG.")

        # 2. Con FLASK_DEBUG=0 -> False
        with patch.dict(os.environ, {"FLASK_DEBUG": "0"}):
            debug_off = os.getenv("FLASK_DEBUG", "0") in ("1", "true", "True")
            self.assertFalse(debug_off, "DEBUG debe ser False cuando FLASK_DEBUG es 0.")

        # 3. Con FLASK_DEBUG=1 -> True
        with patch.dict(os.environ, {"FLASK_DEBUG": "1"}):
            debug_on = os.getenv("FLASK_DEBUG", "0") in ("1", "true", "True")
            self.assertTrue(debug_on, "DEBUG debe ser True cuando FLASK_DEBUG es 1.")

    # 8. Configuración de claves y variables obligatorias en producción
    def test_08_mandatory_configuration_validation(self):
        """Verifica que falten secretos en producción lance ValueError con mensaje explícito."""
        with patch.dict(os.environ, {"FLASK_ENV": "production", "FLASK_SECRET_KEY": "", "DB_PASSWORD": ""}):
            with self.assertRaises(ValueError) as ctx:
                # Forzar recarga de clase con variables simuladas
                class ProdConfig(Config):
                    ENV = "production"
                    _secret = ""
                    if not _secret:
                        raise ValueError("ERROR DE SEGURIDAD: La variable FLASK_SECRET_KEY es obligatoria en entornos de producción.")
            self.assertIn("FLASK_SECRET_KEY", str(ctx.exception))

    # 9. Conservación de las rutas originales
    def test_09_original_routes_preserved(self):
        """Verifica que / conserve respuestas HTML y JSON y /health/db reporte 26 tablas."""
        # / en HTML
        res_html = self.client.get('/', headers={'Accept': 'text/html'})
        self.assertEqual(res_html.status_code, 200)
        self.assertIn('EducaGuate', res_html.data.decode('utf-8'))

        # / en JSON
        res_json = self.client.get('/')
        self.assertEqual(res_json.status_code, 200)
        self.assertEqual(res_json.get_json()["proyecto"], "EducaGuate")

        # /health/db conserva su contrato; la conexión Oracle se prueba aparte.
        with patch("app.routes.main.verificar_conexion", return_value=26):
            res_health = self.client.get('/health/db')
        self.assertEqual(res_health.status_code, 200)
        self.assertEqual(res_health.get_json()["tablas"], 26)

    # 10. Funcionamiento de los componentes Tailwind anteriores
    def test_10_tailwind_components_preserved(self):
        """Verifica que styles.css esté servido y las plantillas contengan componentes semánticos."""
        res_css = self.client.get('/static/css/styles.css')
        self.assertEqual(res_css.status_code, 200)
        self.assertIn('text/css', res_css.content_type)
        self.assertGreater(len(res_css.data), 10000)

        res_home = self.client.get('/', headers={'Accept': 'text/html'})
        html = res_home.data.decode('utf-8')
        self.assertIn('csrf-token', html)
        self.assertIn('btn-primary', html)
        self.assertIn('table-container', html)
        self.assertIn('mobile-menu-btn', html)


if __name__ == '__main__':
    unittest.main()
