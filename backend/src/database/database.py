from sqlalchemy import create_engine, event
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


def get_db():
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()
