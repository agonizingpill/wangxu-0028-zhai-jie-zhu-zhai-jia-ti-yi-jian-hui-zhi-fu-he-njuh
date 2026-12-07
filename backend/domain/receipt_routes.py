"""Provide restricted receipt and proxy desk actions."""
from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain.proxies import ProxyInput, proxy, register
from domain.receipts import ReceiptInput, file_receipt
from domain.roster import unit

router = APIRouter(tags=["Household evidence"])


@router.post("/canvasses/{code}/units/{unit_ref}/proxy", status_code=201)
def witness(code: str, unit_ref: str, body: ProxyInput, _actor=Depends(allow("admin"))):
    with transaction() as conn:
        return register(conn, code, unit_ref, body)


@router.get("/canvasses/{code}/units/{unit_ref}/proxy")
def current_authority(code: str, unit_ref: str, _actor=Depends(allow("admin", "operator", "reviewer"))):
    with transaction() as conn:
        unit(conn, code, unit_ref)
        return {"authorization": proxy(conn, code, unit_ref)}


@router.post("/canvasses/{code}/units/{unit_ref}/receipts", status_code=201)
def receive(code: str, unit_ref: str, body: ReceiptInput, actor=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        return file_receipt(conn, code, unit_ref, body, actor["username"])


@router.get("/canvasses/{code}/units/{unit_ref}/receipts")
def receipts(code: str, unit_ref: str, _actor=Depends(allow("admin", "operator", "reviewer"))):
    with transaction() as conn:
        unit(conn, code, unit_ref)
        return {"receipts": conn.execute(
            "SELECT id,claim_ref,entry_kind,sentiment,signer_name,proxy_event,submitter_ref,"
            "submitter_name,relationship,recorded_by,recorded_at "
            "FROM canvass_receipts WHERE canvass_code=%s AND unit_ref=%s ORDER BY id",
            (code, unit_ref),
        ).fetchall()}
