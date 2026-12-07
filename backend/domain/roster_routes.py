"""Expose canvass setup, restricted roster and independent eligibility."""
from fastapi import APIRouter, Depends, Query

from core.access import allow
from core.db import transaction
from domain.roster import CanvassInput, UnitInput, VerifyInput, canvass, mark_eligible, open_canvass, register_unit

router = APIRouter(tags=["Residential roster"])


@router.post("/canvasses", status_code=201)
def create(body: CanvassInput, _actor=Depends(allow("admin"))):
    with transaction() as conn:
        return open_canvass(conn, body)


@router.get("/canvasses/{code}")
def header(code: str, _actor=Depends(allow())):
    with transaction() as conn:
        return canvass(conn, code)


@router.post("/canvasses/{code}/units", status_code=201)
def add_unit(code: str, body: UnitInput, _actor=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        return register_unit(conn, code, body)


@router.get("/canvasses/{code}/units")
def roster(code: str, limit: int = Query(30, ge=1, le=100), _actor=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        canvass(conn, code)
        return {"units": conn.execute(
            "SELECT * FROM residential_units WHERE canvass_code=%s ORDER BY floor_no,unit_ref LIMIT %s",
            (code, limit),
        ).fetchall()}


@router.post("/canvasses/{code}/units/{unit_ref}/eligibility")
def verify_unit(code: str, unit_ref: str, body: VerifyInput, actor=Depends(allow("admin"))):
    with transaction() as conn:
        return mark_eligible(conn, code, unit_ref, body, actor["username"])
