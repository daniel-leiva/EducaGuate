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
    from app.routes.students import students_bp
    from app.routes.careers import careers_bp
    from app.routes.courses import courses_bp
    from app.routes.pensums import pensums_bp
    from app.routes.operations import operations_bp
    from app.routes.financial import financial_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(students_bp, url_prefix="/estudiantes")
    app.register_blueprint(careers_bp, url_prefix="/carreras")
    app.register_blueprint(courses_bp, url_prefix="/cursos")
    app.register_blueprint(pensums_bp, url_prefix="/pensums")
    app.register_blueprint(operations_bp, url_prefix="/operaciones")
    app.register_blueprint(financial_bp, url_prefix="/financiero")

    return app
