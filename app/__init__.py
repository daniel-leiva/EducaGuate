from flask import Flask

from app.config import Config
from app.database import init_db


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    # Inicializar la base de datos (engine y session factory)
    init_db(app)

    # Registrar Blueprints
    from app.routes.main import main_bp
    app.register_blueprint(main_bp)

    return app
