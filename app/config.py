import os
from urllib.parse import quote_plus
from dotenv import load_dotenv

load_dotenv()


class Config:
    """Configuración base y de seguridad para la aplicación EducaGuate."""

    ENV = os.getenv("FLASK_ENV", "development").lower()

    # El depurador interactivo de Werkzeug sólo puede habilitarse fuera de
    # producción. En producción/entorno accesible a terceros se ignora
    # FLASK_DEBUG para no exponer el depurador remoto (ejecución de código).
    _debug_requested = os.getenv("FLASK_DEBUG", "0") in ("1", "true", "True")
    DEBUG = _debug_requested and ENV not in ("production", "prod")
    if _debug_requested and ENV in ("production", "prod"):
        import warnings

        warnings.warn(
            "FLASK_DEBUG fue ignorado porque FLASK_ENV=production: el depurador "
            "interactivo de Werkzeug nunca se habilita en producción.",
            stacklevel=2,
        )

    # Gestión segura de SECRET_KEY
    _secret = os.getenv("FLASK_SECRET_KEY")
    if not _secret:
        if ENV in ("production", "prod"):
            raise ValueError(
                "ERROR DE SEGURIDAD: La variable FLASK_SECRET_KEY es obligatoria en entornos de producción."
            )
        _secret = "dev-insecure-secret-key-educaguate-local"
    SECRET_KEY = _secret

    # Configuración de Oracle Database
    DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
    DB_PORT = os.getenv("DB_PORT", "1521")
    DB_SERVICE = os.getenv("DB_SERVICE", "FREEPDB1")
    DB_USER = os.getenv("DB_USER", "EDUCAGUATE")

    _db_password = os.getenv("DB_PASSWORD")
    if not _db_password and ENV in ("production", "prod"):
        raise ValueError(
            "ERROR DE SEGURIDAD: La variable DB_PASSWORD es obligatoria en entornos de producción."
        )
    DB_PASSWORD = _db_password or ""

    if DB_PASSWORD:
        SQLALCHEMY_DATABASE_URI = (
            f"oracle+oracledb://{quote_plus(DB_USER)}:"
            f"{quote_plus(DB_PASSWORD)}@{DB_HOST}:{DB_PORT}"
            f"?service_name={DB_SERVICE}"
        )
    else:
        # Fallback a SQLite en memoria solo para pruebas unitarias sin base de datos activa
        SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Configuración global de protección CSRF (Flask-WTF)
    WTF_CSRF_ENABLED = True
    WTF_CSRF_CHECK_DEFAULT = True
    WTF_CSRF_TIME_LIMIT = int(os.getenv("WTF_CSRF_TIME_LIMIT", "3600"))
