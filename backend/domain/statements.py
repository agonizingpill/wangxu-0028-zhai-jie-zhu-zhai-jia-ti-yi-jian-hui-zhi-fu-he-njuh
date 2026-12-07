"""Freeze an anonymized statement from current, confirmed receipts."""
from pydantic import BaseModel, Field
from psycopg.types.json import Jsonb

from core.errors import DomainError
from domain.counting import grouped_counts, totals
from domain.estimates import read
from domain.roster import Ref, mutable


class StatementInput(BaseModel):
    statement_ref: Ref
    estimate_id: int = Field(gt=0)


def statement(conn, code):
    row = conn.execute("SELECT * FROM released_canvass_statements WHERE canvass_code=%s", (code,)).fetchone()
    if row is None:
        raise DomainError(404, "Anonymous canvass statement has not been frozen")
    return row


def freeze(conn, code, body, actor):
    current = mutable(conn, code)
    assessment = read(conn, code, body.estimate_id)
    if current["revision"] != assessment["revision"]:
        raise DomainError(409, "The estimate predates a roster or receipt change")
    actual = totals(grouped_counts(conn, code))
    if not actual["eligible"] or actual["confirmed"] * 100 < actual["eligible"] * current["quorum_pct"]:
        raise DomainError(409, "Confirmed eligible responses do not meet this exercise's quorum")
    return conn.execute(
        "INSERT INTO released_canvass_statements (canvass_code,statement_ref,estimate_id,revision,totals,issued_by) "
        "VALUES (%s,%s,%s,%s,%s,%s) RETURNING *",
        (code, body.statement_ref, body.estimate_id, current["revision"], Jsonb(actual), actor),
    ).fetchone()
