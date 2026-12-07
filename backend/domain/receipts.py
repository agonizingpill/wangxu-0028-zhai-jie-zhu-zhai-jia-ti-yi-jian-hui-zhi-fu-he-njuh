"""Accept both door-to-door and relative-submitted receipts for the same household.

Both signed receipts are kept; only the review desk decides which one becomes
the household's single effective opinion. A household may therefore hold one
direct receipt and multiple proxy receipts without any mutual exclusion.
"""
from enum import StrEnum

from pydantic import BaseModel, Field

from core.errors import DomainError
from domain.proxies import proxy
from domain.roster import Ref, advance, mutable, unit


class Sentiment(StrEnum):
    SUPPORT = "support"
    OPPOSE = "oppose"
    ABSTAIN = "abstain"


class EntryKind(StrEnum):
    DIRECT = "direct"
    PROXY = "proxy"


class ReceiptInput(BaseModel):
    claim_ref: Ref
    sentiment: Sentiment
    entry_kind: EntryKind = EntryKind.DIRECT
    signer_name: str = Field(min_length=1, max_length=96)
    authorization_ref: Ref | None = None
    submitter_ref: Ref | None = None
    submitter_name: str | None = Field(default=None, max_length=96)
    relationship: str | None = Field(default=None, max_length=48)


def ensure_review_slot(conn, code, unit_ref):
    """Make sure the household has a review slot; new evidence leaves it pending."""
    conn.execute(
        "INSERT INTO household_reviews(canvass_code,unit_ref) VALUES (%s,%s) ON CONFLICT DO NOTHING",
        (code, unit_ref),
    )
    conn.execute(
        "UPDATE household_reviews SET status='pending', updated_at=now() "
        "WHERE canvass_code=%s AND unit_ref=%s AND status='confirmed'",
        (code, unit_ref),
    )


def file_receipt(conn, code, unit_ref, body, actor):
    mutable(conn, code)
    if not unit(conn, code, unit_ref)["eligible"]:
        raise DomainError(409, "Only verified eligible units contribute a receipt")
    proxy_event = None
    submitter_ref = body.submitter_ref
    submitter_name = body.submitter_name
    relationship = body.relationship
    if body.entry_kind == EntryKind.PROXY:
        if not body.authorization_ref:
            raise DomainError(422, "A proxy receipt must reference an authorization")
        authorization = proxy(conn, code, unit_ref)
        if not authorization or authorization["revoked"] \
                or authorization["authorization_ref"] != body.authorization_ref:
            raise DomainError(409, "This proxy authorization has been revoked or superseded")
        proxy_event = authorization["id"]
        submitter_ref = submitter_ref or authorization["submitter_ref"]
        submitter_name = submitter_name or authorization["submitter_name"]
        relationship = relationship or authorization["relationship"]
    elif body.authorization_ref:
        raise DomainError(422, "Direct door-to-door receipts cannot reference a proxy authorization")
    result = conn.execute(
        "INSERT INTO canvass_receipts (canvass_code,unit_ref,claim_ref,sentiment,entry_kind,signer_name,"
        "proxy_event,submitter_ref,submitter_name,relationship,recorded_by) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
        (code, unit_ref, body.claim_ref, body.sentiment.value, body.entry_kind.value, body.signer_name,
         proxy_event, submitter_ref, submitter_name, relationship, actor),
    ).fetchone()
    ensure_review_slot(conn, code, unit_ref)
    advance(conn, code)
    return result
