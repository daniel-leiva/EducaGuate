import unittest
from unittest.mock import patch, MagicMock
from app import create_app
from sqlalchemy import text
from app.database import get_db_session

class TestFase1(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        # For testing exceptions, we might want to disable testing mode or catch errors
        cls.app.config['TESTING'] = True
        cls.client = cls.app.test_client()

    def test_inicio(self):
        """Prueba HTTP 200 de /"""
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["proyecto"], "EducaGuate")

    def test_health_db(self):
        """Prueba HTTP 200 de /health/db y conteo de 26 tablas"""
        response = self.client.get('/health/db')
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["estado"], "ok")
        self.assertEqual(data["base_de_datos"], "Oracle")
        self.assertEqual(data["tablas"], 26)

    @patch('app.routes.main.verificar_conexion')
    def test_health_db_failure(self, mock_verificar):
        """Prueba manejo de falla de conexión simulada"""
        mock_verificar.side_effect = Exception("Falla simulada")
        response = self.client.get('/health/db')
        self.assertEqual(response.status_code, 503)
        data = response.get_json()
        self.assertEqual(data["estado"], "error")

    def test_session_lifecycle_and_rollback(self):
        """Prueba de creación, uso, cierre de sesión y rollback ante error"""
        with self.app.app_context():
            # Prueba normal
            with get_db_session() as session:
                resultado = session.execute(text("SELECT 1 FROM DUAL"))
                self.assertEqual(resultado.scalar_one(), 1)

            # Prueba con error simulado para gatillar rollback
            # We wrap it in a try-except because the context manager will re-raise the exception
            with self.assertRaises(ValueError):
                with get_db_session() as session:
                    session.execute(text("SELECT 1 FROM DUAL"))
                    raise ValueError("Simulando un error transaccional")

            # Confirm that the session is closed and we can still connect
            with get_db_session() as session:
                resultado = session.execute(text("SELECT 2 FROM DUAL"))
                self.assertEqual(resultado.scalar_one(), 2)

if __name__ == '__main__':
    unittest.main()
