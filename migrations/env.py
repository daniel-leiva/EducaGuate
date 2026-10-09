from logging.config import fileConfig

from sqlalchemy import create_engine
from sqlalchemy import pool

from alembic import context
from app.config import Config
from app.models.base import Base

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# target_metadata apunta a nuestra Base declarativa
target_metadata = Base.metadata

# --- PROTECCIÓN ESTRICTA DATABASE FIRST ---
# Bloqueo absoluto de operaciones de autogeneración.
# Se evalúa la bandera desde la API oficial de Alembic (cmd_opts).
autogen_requested = getattr(config.cmd_opts, 'autogenerate', False)
if autogen_requested:
    raise RuntimeError(
        "PROTECCION ESTRICTA DATABASE FIRST: Autogeneracion RECHAZADA.\n"
        "El esquema oficial del sistema EducaGuate se administra a través del DDL Oracle aprobado.\n"
        "Está prohibido utilizar 'alembic revision --autogenerate' para crear o modificar el esquema.\n"
        "Las migraciones de Alembic se mantienen deshabilitadas para autogeneración independientemente "
        "del número de modelos definidos.\n"
    )

def run_migrations_offline() -> None:
    # Se inyecta la URL directamente desde la configuración de Flask,
    # sin pasar por ConfigParser de Alembic (evita fallos con '%').
    context.configure(
        url=Config.SQLALCHEMY_DATABASE_URI,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    # Se crea el engine utilizando la URL de Flask directamente, ignorando engine_from_config.
    connectable = create_engine(
        Config.SQLALCHEMY_DATABASE_URI,
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
