"""Expose supervisor freeze and anonymous statement retrieval."""
from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain.statements import StatementInput, freeze, statement

router = APIRouter(tags=["Anonymous statement"])


@router.get("/canvasses/{code}/statement")
def lookup(code: str, _actor=Depends(allow())):
    with transaction() as conn:
        return statement(conn, code)


@router.post("/canvasses/{code}/statement", status_code=201)
def issue(code: str, body: StatementInput, actor=Depends(allow("admin"))):
    with transaction() as conn:
        return freeze(conn, code, body, actor["username"])
