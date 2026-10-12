from contextlib import contextmanager
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from flask import current_app

def init_db(app):
    """
    Inicializa la base de datos configurando el engine y la fábrica de sesiones.
    Se evita el uso de variables globales y se asocian a las extensiones de Flask.
    """
    engine = create_engine(
        app.config["SQLALCHEMY_DATABASE_URI"],
        pool_pre_ping=True
    )

    app.extensions["db_engine"] = engine
    app.extensions["db_session_factory"] = sessionmaker(
        bind=engine,
        autocommit=False,
        autoflush=False
    )

@contextmanager
def get_db_session():
    """
    Proporciona una sesión transaccional para el bloque actual.
    Garantiza el commit si todo sale bien, rollback en caso de error,
    y siempre cierra la sesión de forma segura.
    """
    factory = current_app.extensions["db_session_factory"]
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

@contextmanager
def get_db_read_session():
    """
    Proporciona una sesión de solo lectura para consultas.
    Garantiza que no se realicen commits y siempre cierra la sesión de forma segura.
    """
    factory = current_app.extensions.get("db_session_factory")
    if not factory:
        raise RuntimeError("db_session_factory no está inicializado en la aplicación Flask actual.")
    session = factory()
    try:
        yield session
    finally:
        session.close()

def verificar_conexion():
    """
    Verifica la conexión a Oracle ejecutando una consulta a USER_TABLES.
    """
    with get_db_read_session() as session:
        resultado = session.execute(text("SELECT COUNT(*) FROM USER_TABLES"))
        return resultado.scalar_one()
