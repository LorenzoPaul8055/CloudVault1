
from logging.config import fileConfig

from alembic import context

from app.database.database import Base, engine

# Register all CloudVault database models
from app.models.user import User
from app.models.file import File
from app.models.folder import Folder
from app.models.share import FileShare


config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)


# SQLAlchemy metadata for schema comparison
target_metadata = Base.metadata


# ---------------------------------
# OFFLINE MIGRATION CONFIGURATION
# ---------------------------------

def run_migrations_offline():

    database_url = (
        engine.url.render_as_string(
            hide_password=False
        )
    )

    context.configure(
        url=database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={
            "paramstyle": "named"
        },
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


# ---------------------------------
# ONLINE MIGRATION CONFIGURATION
# ---------------------------------

def run_migrations_online():

    with engine.connect() as connection:

        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


# ---------------------------------
# RUN SELECTED MIGRATION MODE
# ---------------------------------

if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
