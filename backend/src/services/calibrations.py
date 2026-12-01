from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from src.business.calibration import calibrate
from src.business.profile import PROFILE
from src.config.settings import Session
from src.constants.workflow import CalibrationStatus
from src.models.base import utcnow
from src.models.calibration import Calibration
from src.schemas.resources import calibration_view
from src.services.audit import record
from src.utils.csv_data import digest, parse_csv


def require(db, calibration_id):
    calibration = db.get(Calibration, calibration_id)
    if calibration is None:
        raise HTTPException(404, "同链双拍标定不存在。")
    return calibration


def list_calibrations():
    with Session() as db:
        rows = db.scalars(select(Calibration).order_by(Calibration.created_at.desc(), Calibration.id.desc()))
        return [calibration_view(row) for row in rows]


def save_in(db, name, rows, author, audit=True):
    checksum = digest(rows)
    existing = db.scalar(select(Calibration).where(Calibration.checksum == checksum))
    if existing is not None:
        return existing, False
    mapping, validation = calibrate(rows)
    status = CalibrationStatus.ACTIVE.value if validation["passed"] else CalibrationStatus.FAILED.value
    item = Calibration(
        name=name, checksum=checksum, rows=rows, mapping=mapping.payload(),
        validation=validation, status=status, author=author,
    )
    try:
        with db.begin_nested():
            db.add(item)
            db.flush()
    except IntegrityError:
        existing = db.scalar(select(Calibration).where(Calibration.checksum == checksum).with_for_update())
        if existing is None:
            raise
        return existing, False
    if audit:
        record(db, author, "calibration_imported", item.id)
    return item, True


def register(name, contents, author):
    try:
        rows = parse_csv(contents, PROFILE["calibration_columns"])
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    try:
        with Session.begin() as db:
            item, created = save_in(db, name, rows, author)
            return {**calibration_view(item), "created": created}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def withdraw(calibration_id, reason, actor):
    with Session.begin() as db:
        calibration = db.scalar(
            select(Calibration).where(Calibration.id == calibration_id).with_for_update()
        )
        if calibration is None:
            raise HTTPException(404, "同链双拍标定不存在。")
        if calibration.status == CalibrationStatus.WITHDRAWN.value:
            raise HTTPException(409, "该标定已经撤回。")
        calibration.status = CalibrationStatus.WITHDRAWN.value
        calibration.reason = reason
        calibration.withdrawn_at = utcnow()
        record(db, actor, "calibration_withdrawn", calibration.id)
        return calibration_view(calibration)
