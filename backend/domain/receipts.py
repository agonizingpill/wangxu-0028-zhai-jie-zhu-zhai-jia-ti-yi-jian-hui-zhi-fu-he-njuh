"""Accept only proxy receipts bound to the current authority."""
from enum import StrEnum

from pydantic import BaseModel

from core.errors import DomainError
from domain.proxies import proxy
from domain.roster import Ref, advance, mutable, unit


class Sentiment(StrEnum):
    SUPPORT = "support"
    OPPOSE = "oppose"
    ABSTAIN = "abstain"


class ReceiptInput(BaseModel):
    claim_ref: Ref
    sentiment: Sentiment
    authorization_ref: Ref | None = None


def file_receipt(conn, code, unit_ref, body, actor):
    mutable(conn, code)
    if not unit(conn, code, unit_ref)["eligible"]:
        raise DomainError(409, "Only verified eligible units contribute a receipt")
    proxy_event = None
    if body.authorization_ref:
        authorization = proxy(conn, code, unit_ref)
        if not authorization or authorization["revoked"] or authorization["authorization_ref"] != body.authorization_ref:
            raise DomainError(409, "This proxy authorization has been revoked or superseded")
        direct = conn.execute(
            "SELECT 1 FROM canvass_receipts WHERE canvass_code=%s AND unit_ref=%s AND proxy_event IS NULL LIMIT 1",
            (code, unit_ref),
        ).fetchone()
        if direct:
            raise DomainError(409, "An owner receipt already takes precedence over the proxy")
        proxy_event = authorization["id"]
    result = conn.execute(
        "INSERT INTO canvass_receipts (canvass_code,unit_ref,claim_ref,sentiment,proxy_event,recorded_by) "
        "VALUES (%s,%s,%s,%s,%s,%s) RETURNING *",
        (code, unit_ref, body.claim_ref, body.sentiment.value, proxy_event, actor),
    ).fetchone()
    advance(conn, code)
    return result
