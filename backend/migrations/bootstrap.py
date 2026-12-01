"""Initial schema for a fresh Compose volume."""
from sqlalchemy import inspect, text

from src.models.account import Account
from src.models.audit import Event
from src.models.calibration import Calibration
from src.models.dataset import Dataset
from src.models.review import Review
from src.models.run import Run

SCHEMA = (Account, Dataset, Calibration, Run, Review, Event)


def migrate(engine):
    tables = [model.__table__ for model in SCHEMA]
    Account.metadata.create_all(engine, tables=tables)
    with engine.begin() as connection:
        inspector = inspect(connection)
        if "runs" not in inspector.get_table_names():
            return
        columns = {column["name"] for column in inspector.get_columns("runs")}
        if "calibration_id" not in columns:
            connection.execute(text(
                "ALTER TABLE runs ADD COLUMN calibration_id VARCHAR(36) REFERENCES calibrations(id)"
            ))
