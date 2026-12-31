from sqlalchemy import create_engine, event, inspect
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

from config import Config


# Keep echo off by default: SQL logs go to stdout, where export_csv.py writes its CSV.
# No pool: opening a SQLite file is cheap, and requests waiting for a pooled connection would
# occupy all the worker threads needed by the requests holding one.
engine = create_engine(Config.DATABASE_URI, echo=Config.SQL_ECHO, poolclass=NullPool)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

if engine.dialect.name == "sqlite":

    @event.listens_for(engine, "connect")
    def _enable_foreign_keys(dbapi_connection, _record):
        dbapi_connection.execute("PRAGMA foreign_keys=ON")


def add_missing_columns(metadata, engine=engine) -> None:
    """Add to existing tables the columns the models gained since: create_all only creates tables.

    Only columns that can be null: SQLite could not fill the others.
    """
    inspector = inspect(engine)
    with engine.begin() as connection:
        for table in metadata.sorted_tables:
            existing = {column["name"] for column in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name not in existing:
                    if not column.nullable:
                        raise RuntimeError(f"{table.name}.{column.name}: add this column by hand")
                    kind = column.type.compile(engine.dialect)
                    connection.exec_driver_sql(f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" {kind}')


def get_db():
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()
