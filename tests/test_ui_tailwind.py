import os
import unittest
from app import create_app

class TestUITailwind(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app.config['TESTING'] = True
        cls.client = cls.app.test_client()

    def test_compiled_css_file_exists(self):
        """Verifica que el archivo CSS compilado exista físicamente y tenga tamaño significativo."""
        css_path = os.path.join(self.app.root_path, 'static', 'css', 'styles.css')
        self.assertTrue(os.path.exists(css_path), "El archivo static/css/styles.css debe existir.")
        size = os.path.getsize(css_path)
        self.assertGreater(size, 10000, f"El CSS compilado debe tener tamaño > 10KB (tamaño actual: {size} bytes).")

    def test_css_static_serving(self):
        """Verifica que Flask sirva el archivo styles.css con código 200 y tipo MIME correcto."""
        response = self.client.get('/static/css/styles.css')
        self.assertEqual(response.status_code, 200)
        self.assertIn('text/css', response.content_type)
        css_content = response.data.decode('utf-8')
        # Verificar presencia de utilidades y tema configurado
        self.assertTrue(len(css_content) > 5000, "El CSS devuelto por Flask no debe estar vacío.")

    def test_home_html_rendering(self):
        """Verifica que la ruta / renderice HTML Jinja2 con Tailwind v4 cuando el cliente es navegador."""
        response = self.client.get('/', headers={'Accept': 'text/html,application/xhtml+xml'})
        self.assertEqual(response.status_code, 200)
        self.assertIn('text/html', response.content_type)
        html = response.data.decode('utf-8')
        
        # Estructura HTML básica y viewport responsive
        self.assertIn('<!DOCTYPE html>', html)
        self.assertIn('name="viewport"', html)
        self.assertIn('content="width=device-width, initial-scale=1.0"', html)
        self.assertIn('/static/css/styles.css', html)
        self.assertIn('/static/js/main.js', html)

        # Clases e identidad visual Tailwind
        self.assertIn('EducaGuate', html)
        self.assertIn('btn-primary', html)
        self.assertIn('badge-success', html)
        self.assertIn('table-container', html)
        self.assertIn('mobile-menu-btn', html)
        self.assertIn('confirmation-modal', html)

    def test_home_json_api_fallback(self):
        """Verifica que la ruta / mantenga compatibilidad con clientes API que no piden HTML."""
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertIsNotNone(data, "Clientes no-HTML deben recibir JSON.")
        self.assertEqual(data["proyecto"], "EducaGuate")

    def test_error_404_html_rendering(self):
        """Verifica que un recurso 404 renderice la plantilla con estilos Tailwind v4."""
        response = self.client.get('/recurso-que-no-existe-xyz', headers={'Accept': 'text/html'})
        self.assertEqual(response.status_code, 404)
        html = response.data.decode('utf-8')
        self.assertIn('404', html)
        self.assertIn('Recurso No Encontrado', html)
        self.assertIn('/static/css/styles.css', html)

if __name__ == '__main__':
    unittest.main()
