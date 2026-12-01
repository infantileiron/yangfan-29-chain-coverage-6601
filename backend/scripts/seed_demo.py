import json

from sqlalchemy import func, select

from migrations.bootstrap import migrate
from src.business.demo import demo_dual_capture_rows, demo_rows
from src.business.profile import PROFILE
from src.config.settings import Session, engine
from src.constants.workflow import Role
from src.models.account import Account
from src.models.calibration import Calibration
from src.models.dataset import Dataset
from src.services import calibrations
from src.services.datasets import save_in
from src.utils.csv_data import parse_csv, render_csv
from src.utils.passwords import hash_password

PASSWORD = "Yangfan-demo-2026"


def keys(kind):
    return [column["key"] for column in PROFILE[kind]]


def seed():
    rows = parse_csv(render_csv(demo_rows(), keys("columns")), PROFILE["columns"])
    dual_rows = parse_csv(
        render_csv(demo_dual_capture_rows(), keys("calibration_columns")),
        PROFILE["calibration_columns"],
    )
    with Session.begin() as db:
        for role in Role:
            email = f"{role.value}@demo.local"
            if db.get(Account, email) is None:
                db.add(Account(email=email, role=role.value, password_hash=hash_password(PASSWORD)))
        db.flush()
        item, created = save_in(db, PROFILE["seed_name"], rows, "seed", audit=False)
        calibration, calibration_created = calibrations.save_in(
            db, PROFILE["seed_calibration_name"], dual_rows, "seed", audit=False
        )
        return {
            "accounts": db.scalar(select(func.count()).select_from(Account)),
            "datasets": db.scalar(select(func.count()).select_from(Dataset)),
            "rows": len(item.rows), "checksum": item.checksum, "created": created,
            "calibrations": db.scalar(select(func.count()).select_from(Calibration)),
            "calibration_pairs": len(calibration.rows),
            "calibration_status": calibration.status,
            "calibration_created": calibration_created,
        }


if __name__ == "__main__":
    migrate(engine)
    print(json.dumps(seed(), ensure_ascii=False))
