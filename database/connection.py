import sqlite3

from pathlib import Path
from contextlib import contextmanager

project_dir = Path(__file__).resolve().parent.parent

DB_PATH = project_dir / "data" / "sales.db"

@contextmanager
def get_connection():
    """Establish a read-only connection to the database"""

    db_uri = f"{DB_PATH.as_uri()}?mode=ro"
    connection = sqlite3.connect(db_uri, uri=True)

    try:
        # Enable foreign key constraints
        connection.execute("PRAGMA foreign_keys = ON")

        # Allow accessing columns by name
        connection.row_factory = sqlite3.Row

        # Provide the connection to the caller
        yield connection

    finally:
        connection.close()


@contextmanager
def get_write_connection():
    """Establish a read-write connection to the database."""

    db_uri = f"{DB_PATH.as_uri()}?mode=rw"
    connection = sqlite3.connect(db_uri, uri=True)

    try:
        # Configure the connection
        connection.execute("PRAGMA foreign_keys = ON")
        connection.row_factory = sqlite3.Row

        # Start a transaction
        connection.execute("BEGIN")

        # Provide the connection to the caller
        yield connection

        # Save changes if everything went well
        connection.commit()

    except Exception:
        # Undo uncommitted changes
        connection.rollback()

        # Propagate the original exception
        raise

    finally:
        connection.close()