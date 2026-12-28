"""Describe a database error without showing connection details or query values."""

from sqlalchemy.exc import SQLAlchemyError


def describe_database_error(error: SQLAlchemyError) -> str:
    """The type and the error code of PostgreSQL. The message itself is never safe to log."""
    problem = type(error).__name__
    sqlstate = getattr(getattr(error, "orig", None), "sqlstate", None)
    return f"{problem}, SQLSTATE {sqlstate}" if sqlstate else problem
