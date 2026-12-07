"""Expose historical cohorts and privacy-preserving coverage estimates."""
from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain.estimates import queue, read
from domain.response_history import HistoryInput, register

router = APIRouter(tags=["Completeness estimates"])


@router.post("/response-history", status_code=201)
def prior_summary(body: HistoryInput, _actor=Depends(allow("admin"))):
    with transaction() as conn:
        return register(conn, body)


@router.post("/canvasses/{code}/estimates", status_code=202)
def fit(code: str, _actor=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        return {"job": queue(conn, code)}


@router.get("/canvasses/{code}/estimates/{estimate_id}")
def estimate(code: str, estimate_id: int, _actor=Depends(allow())):
    with transaction() as conn:
        return read(conn, code, estimate_id)
