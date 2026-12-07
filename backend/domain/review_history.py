"""Historical endorsement and overturn records used as review prior evidence.

Reviewers bring records from prior batches. Recent proxy-submitted receipts
have been overturning more often, while a brand-new submitter has no track
record at all and must be flagged rather than silently pooled with everyone.
"""
from enum import StrEnum

from pydantic import BaseModel, Field

from core.errors import DomainError
from domain.roster import Ref


class EntryKind(StrEnum):
    DIRECT = "direct"
    PROXY = "proxy"


class ReviewResult(StrEnum):
    UPHELD = "upheld"
    OVERTURNED = "overturned"


class HistoryCaseInput(BaseModel):
    era_ref: Ref
    entry_kind: EntryKind
    result: ReviewResult
    submitter_ref: Ref | None = None
    submitter_name: str | None = Field(default=None, max_length=96)


def register_case(conn, body):
    if body.entry_kind == EntryKind.PROXY and not (body.submitter_ref and body.submitter_name):
        raise DomainError(422, "Proxy history cases must identify the submitter")
    if body.entry_kind == EntryKind.DIRECT and body.submitter_ref is not None:
        raise DomainError(422, "Direct door-to-door history is not attributed to a submitter")
    return conn.execute(
        "INSERT INTO review_history_cases (era_ref,entry_kind,submitter_ref,submitter_name,result) "
        "VALUES (%s,%s,%s,%s,%s) RETURNING *",
        (body.era_ref, body.entry_kind.value, body.submitter_ref, body.submitter_name, body.result.value),
    ).fetchone()
