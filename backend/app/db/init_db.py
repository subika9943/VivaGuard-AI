
from sqlalchemy import inspect, text

from app.db.database import Base, engine
from app.models import models


def init_db():
    # Create tables that do not already exist.
    Base.metadata.create_all(bind=engine)

    # Safely add the degree column to existing student_profiles table.
    inspector = inspect(engine)
    if "student_profiles" in inspector.get_table_names():
        columns = {
            column["name"]
            for column in inspector.get_columns("student_profiles")
        }

        if "degree" not in columns:
            with engine.begin() as connection:
                connection.execute(
                    text(
                        "ALTER TABLE student_profiles "
                        "ADD COLUMN degree VARCHAR(120) "
                        "NOT NULL DEFAULT 'Not specified'"
                    )
                )

    print("Database initialization completed successfully.")


if __name__ == "__main__":
    init_db()
