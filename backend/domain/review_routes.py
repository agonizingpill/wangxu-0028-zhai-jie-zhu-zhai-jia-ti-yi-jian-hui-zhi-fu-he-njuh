"""Review desk APIs: historical cases, overturn risk, adjudication and lookup."""
from fastapi import APIRouter, Depends, Query

from core.access import allow
from core.db import transaction
from domain.review_history import HistoryCaseInput, register_case
from domain.reviews import (
    ReviewInput, household_detail, pending_queue, progress, risk_preview, submit_review,
)

router = APIRouter(tags=["Receipt review"])


@router.post("/review-history", status_code=201)
def add_history_case(body: HistoryCaseInput, _actor=Depends(allow("admin", "reviewer"))):
    with transaction() as conn:
        return register_case(conn, body)


@router.get("/canvasses/{code}/review-progress")
def review_progress(code: str, _actor=Depends(allow("admin", "reviewer", "operator"))):
    with transaction() as conn:
        return progress(conn, code)


@router.get("/canvasses/{code}/review-queue")
def queue(code: str, limit: int = Query(30, ge=1, le=100),
          _actor=Depends(allow("admin", "reviewer", "operator"))):
    with transaction() as conn:
        return pending_queue(conn, code, limit)


@router.get("/canvasses/{code}/units/{unit_ref}/review-risk")
def preview(code: str, unit_ref: str, _actor=Depends(allow("admin", "reviewer", "operator"))):
    with transaction() as conn:
        return risk_preview(conn, code, unit_ref)


@router.post("/canvasses/{code}/units/{unit_ref}/reviews", status_code=201)
def decide(code: str, unit_ref: str, body: ReviewInput, actor=Depends(allow("reviewer", "admin"))):
    with transaction() as conn:
        return submit_review(conn, code, unit_ref, body, actor["username"])


@router.get("/canvasses/{code}/units/{unit_ref}/reviews")
def detail(code: str, unit_ref: str, _actor=Depends(allow("admin", "reviewer", "operator"))):
    with transaction() as conn:
        return household_detail(conn, code, unit_ref)
