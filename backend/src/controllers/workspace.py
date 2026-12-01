from fastapi import Response

from src.business.profile import PROFILE
from src.config.settings import Session
from src.schemas.resources import calibration_view, dataset_view, review_view, run_view
from src.services import calibrations, datasets, reviews, runs
from src.utils.csv_data import render_csv


def dataset_details(dataset_id):
    with Session() as db:
        return dataset_view(datasets.require(db, dataset_id), include_rows=True)


def dataset_csv(dataset_id):
    with Session() as db:
        dataset = datasets.require(db, dataset_id)
        contents = render_csv(dataset.rows, [field["key"] for field in PROFILE["columns"]])
        return Response(contents, media_type="text/csv", headers={
            "Content-Disposition": f'attachment; filename="{dataset_id}-input.csv"',
        })


def calibration_details(calibration_id):
    with Session() as db:
        return calibration_view(calibrations.require(db, calibration_id), include_rows=True)


def run_details(run_id):
    with Session() as db:
        run = runs.require(db, run_id)
        result = run_view(run, include_result=True)
        review = reviews.lookup(db, run_id)
        result["review"] = review_view(review, reviews.release_valid(db, run)) if review else None
        return result
