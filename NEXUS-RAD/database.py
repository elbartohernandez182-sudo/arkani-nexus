"""
database.py — NEXUS-RAD
Configuracion de SQLite + SQLAlchemy.
Base de datos vive en ~/NEXUS/NEXUS-RAD/nexus_rad.db,
separada por completo de la memoria de Arkani.
"""
import os
from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

NEXUS_RAD_DIR = os.path.expanduser("~/NEXUS/NEXUS-RAD")
os.makedirs(NEXUS_RAD_DIR, exist_ok=True)

DB_PATH = os.path.join(NEXUS_RAD_DIR, "nexus_rad.db")
SQLALCHEMY_DATABASE_URL = f"sqlite:///{DB_PATH}"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
