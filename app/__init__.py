from flask import Flask
from flask_wtf.csrf import CSRFProtect

from app.config import Config
from app.database import init_db

# Instancia global de protección CSRF
csrf = CSRFProtect()


def create_app(config_class=Config):
    """Application Factory para EducaGuate."""
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Inicializar la base de datos (engine y session factory)
    init_db(app)

    # Inicializar protección CSRF global para solicitudes mutativas
    csrf.init_app(app)

    # Registrar manejadores centralizados de error
    from app.errors import register_error_handlers
    register_error_handlers(app)

    # Registrar Blueprints
    from app.routes.main import main_bp
    app.register_blueprint(main_bp)

    return app
