
from sqlalchemy import inspect
from sqlalchemy.exc import SQLAlchemyError

from app.database.database import Base, engine

# Import all CloudVault models so their
# tables are registered with SQLAlchemy.
from app.models.user import User
from app.models.file import File
from app.models.folder import Folder
from app.models.share import FileShare


def audit_schema():

    print("=" * 55)
    print("CLOUDVAULT DATABASE SCHEMA AUDIT")
    print("=" * 55)

    try:
        inspector = inspect(engine)

        database_tables = set(
            inspector.get_table_names()
        )

        model_tables = set(
            Base.metadata.tables.keys()
        )

        differences_found = False

        for table_name in sorted(model_tables):

            print()
            print(f"Table: {table_name}")

            if table_name not in database_tables:

                print(
                    "  ERROR: Table is missing "
                    "from the database."
                )

                differences_found = True
                continue

            model_table = Base.metadata.tables[
                table_name
            ]

            model_columns = {
                column.name
                for column in model_table.columns
            }

            database_columns = {
                column["name"]
                for column in inspector.get_columns(
                    table_name
                )
            }

            missing_columns = (
                model_columns - database_columns
            )

            extra_columns = (
                database_columns - model_columns
            )

            if not missing_columns and not extra_columns:

                print(
                    "  OK: Model and database "
                    "column names match."
                )

            else:

                differences_found = True

                for column in sorted(missing_columns):
                    print(
                        f"  MISSING IN DB: {column}"
                    )

                for column in sorted(extra_columns):
                    print(
                        f"  EXTRA IN DB: {column}"
                    )

        print()
        print("=" * 55)

        if differences_found:
            print(
                "Schema differences detected. "
                "Review before making migrations."
            )
        else:
            print(
                "All model tables and column "
                "names match the database."
            )

        print(
            "Note: This audit does not compare "
            "all data types, indexes, constraints, "
            "or foreign-key behavior."
        )

    except SQLAlchemyError as error:

        print(
            "Database connection or inspection "
            "failed."
        )

        print(type(error).__name__)


if __name__ == "__main__":
    audit_schema()
