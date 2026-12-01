from datetime import datetime, timezone


def utc(value: datetime | None):
    return value.replace(tzinfo=timezone.utc).isoformat() if value else None


def dataset_view(dataset, include_rows=False):
    item = {
        "id": dataset.id, "name": dataset.name, "count": len(dataset.rows),
        "checksum": dataset.checksum, "author": dataset.author, "created_at": utc(dataset.created_at),
    }
    if include_rows:
        item["rows"] = dataset.rows
    return item


def run_view(run, include_result=False):
    item = {
        "id": run.id, "dataset_id": run.dataset_id, "calibration_id": run.calibration_id,
        "label": run.label, "parameter": run.parameter,
        "status": run.status, "error": run.error, "actor": run.actor,
        "created_at": utc(run.created_at), "started_at": utc(run.started_at),
        "finished_at": utc(run.finished_at),
    }
    if include_result:
        item["result"] = run.result
    return item


def calibration_view(calibration, include_rows=False):
    item = {
        "id": calibration.id, "name": calibration.name, "checksum": calibration.checksum,
        "status": calibration.status, "pairs": len(calibration.rows),
        "lots": len({row["lot_id"] for row in calibration.rows}),
        "validation": calibration.validation, "reason": calibration.reason,
        "author": calibration.author, "created_at": utc(calibration.created_at),
        "withdrawn_at": utc(calibration.withdrawn_at),
    }
    if include_rows:
        item["rows"] = calibration.rows
    return item


def review_view(review, valid=None):
    item = {
        "id": review.id, "run_id": review.run_id, "decision": review.decision,
        "samples": review.samples, "note": review.note, "reviewer": review.reviewer,
        "created_at": utc(review.created_at),
    }
    if valid is not None:
        item["valid"] = valid
    return item


def audit_view(event):
    return {"actor": event.actor, "action": event.action, "subject": event.subject, "created_at": utc(event.created_at)}
