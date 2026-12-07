"""Household-level adjudication of contradictory signed receipts.

Both the door-to-door receipt and any relative-submitted receipts stay on
file. A reviewer chooses which one becomes the household's single effective
opinion and records the evidence basis (including the overturn-risk snapshot).
Review submissions are idempotent on ``request_ref``; concurrent submissions
for the same household are serialized with a row lock so only one decision
survives. Pending households never contribute to support/oppose/abstain.
"""
from pydantic import BaseModel, Field
from psycopg.types.json import Jsonb

from core.errors import DomainError
from domain import overturn_risk
from domain.roster import Ref, advance, canvass, mutable, unit


class ReviewInput(BaseModel):
    request_ref: Ref
    chosen_claim_ref: Ref
    basis_note: str = Field(min_length=4, max_length=512)


def _lock_review_slot(conn, code, unit_ref):
    """Lock (or create) the household's single review slot."""
    conn.execute(
        "INSERT INTO household_reviews(canvass_code,unit_ref) VALUES (%s,%s) ON CONFLICT DO NOTHING",
        (code, unit_ref),
    )
    slot = conn.execute(
        "SELECT * FROM household_reviews WHERE canvass_code=%s AND unit_ref=%s FOR UPDATE",
        (code, unit_ref),
    ).fetchone()
    return slot


def _receipts(conn, code, unit_ref):
    return conn.execute(
        "SELECT * FROM canvass_receipts WHERE canvass_code=%s AND unit_ref=%s ORDER BY id",
        (code, unit_ref),
    ).fetchall()


def submit_review(conn, code, unit_ref, body, actor):
    mutable(conn, code)
    unit(conn, code, unit_ref)  # 404 if the household is unknown
    slot = _lock_review_slot(conn, code, unit_ref)

    # Idempotent retry: the exact same request_ref returns the stored decision.
    existing = conn.execute(
        "SELECT * FROM household_review_ledger "
        "WHERE canvass_code=%s AND unit_ref=%s AND request_ref=%s",
        (code, unit_ref, body.request_ref),
    ).fetchone()
    if existing is not None:
        return {"status": slot["status"], "ledger": existing, "idempotent": True}

    # A different request arriving while another reviewer holds the decision
    # is a conflict; the first committed adjudication remains the only one.
    if slot["status"] == "confirmed":
        raise DomainError(409, "Another reviewer already confirmed this household's effective opinion")

    receipts = _receipts(conn, code, unit_ref)
    if not receipts:
        raise DomainError(409, "No receipts have been filed for this household yet")
    chosen = next((row for row in receipts if row["claim_ref"] == body.chosen_claim_ref), None)
    if chosen is None:
        raise DomainError(404, "The chosen claim_ref is not among this household's receipts")

    risk = overturn_risk.assess(
        conn, entry_kind=chosen["entry_kind"], submitter_ref=chosen["submitter_ref"]
    )
    ledger = conn.execute(
        "INSERT INTO household_review_ledger (canvass_code,unit_ref,request_ref,chosen_receipt_id,"
        "chosen_claim_ref,entry_kind,sentiment,basis_note,risk_snapshot,reviewed_by) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
        (code, unit_ref, body.request_ref, chosen["id"], chosen["claim_ref"], chosen["entry_kind"],
         chosen["sentiment"], body.basis_note, Jsonb(risk), actor),
    ).fetchone()
    # Any earlier adjudication for this household is preserved but superseded.
    conn.execute(
        "UPDATE household_review_ledger SET superseded=true "
        "WHERE canvass_code=%s AND unit_ref=%s AND id<>%s",
        (code, unit_ref, ledger["id"]),
    )
    conn.execute(
        "UPDATE household_reviews SET status='confirmed',ledger_id=%s,review_count=review_count+1,"
        "updated_at=now() WHERE canvass_code=%s AND unit_ref=%s",
        (ledger["id"], code, unit_ref),
    )
    advance(conn, code)
    refreshed = conn.execute(
        "SELECT * FROM household_reviews WHERE canvass_code=%s AND unit_ref=%s",
        (code, unit_ref),
    ).fetchone()
    return {"status": refreshed["status"], "ledger": ledger, "idempotent": False}


def household_detail(conn, code, unit_ref):
    """Reviewer-facing view: every receipt, the chosen one and its basis."""
    unit(conn, code, unit_ref)
    slot = conn.execute(
        "SELECT * FROM household_reviews WHERE canvass_code=%s AND unit_ref=%s",
        (code, unit_ref),
    ).fetchone()
    receipts = _receipts(conn, code, unit_ref)
    chosen_id = slot["ledger_id"] if slot else None
    ledger = None
    history = conn.execute(
        "SELECT id,request_ref,chosen_claim_ref,entry_kind,sentiment,basis_note,risk_snapshot,"
        "reviewed_by,superseded,created_at FROM household_review_ledger "
        "WHERE canvass_code=%s AND unit_ref=%s ORDER BY id",
        (code, unit_ref),
    ).fetchall()
    if chosen_id is not None:
        ledger = conn.execute(
            "SELECT * FROM household_review_ledger WHERE id=%s", (chosen_id,)
        ).fetchone()
    return {
        "canvass_code": code,
        "unit_ref": unit_ref,
        "review_status": slot["status"] if slot else "pending",
        "review_count": slot["review_count"] if slot else 0,
        "receipts": receipts,
        "effective": ledger,
        "ledger_history": history,
    }


def pending_queue(conn, code, limit):
    canvass(conn, code)
    rows = conn.execute(
        "SELECT u.unit_ref,u.floor_no,count(r.id) AS receipt_count,"
        "max(r.recorded_at) AS last_receipt_at "
        "FROM residential_units u "
        "LEFT JOIN household_reviews h ON h.canvass_code=u.canvass_code AND h.unit_ref=u.unit_ref "
        "LEFT JOIN canvass_receipts r ON r.canvass_code=u.canvass_code AND r.unit_ref=u.unit_ref "
        "WHERE u.canvass_code=%s AND u.eligible "
        "AND COALESCE(h.status,'pending')='pending' "
        "GROUP BY u.unit_ref,u.floor_no ORDER BY receipt_count DESC,u.floor_no,u.unit_ref LIMIT %s",
        (code, limit),
    ).fetchall()
    return {"pending": rows}


def progress(conn, code):
    """Household-count review progress; no per-household opinion detail."""
    canvass(conn, code)
    row = conn.execute(
        "SELECT count(*) FILTER (WHERE u.eligible) AS eligible,"
        "count(*) FILTER (WHERE u.eligible AND COALESCE(h.status,'pending')='confirmed') AS confirmed,"
        "count(*) FILTER (WHERE u.eligible AND COALESCE(h.status,'pending')='pending') AS pending,"
        "coalesce(sum(h.review_count) FILTER (WHERE u.eligible),0) AS adjudications "
        "FROM residential_units u LEFT JOIN household_reviews h "
        "ON h.canvass_code=u.canvass_code AND h.unit_ref=u.unit_ref WHERE u.canvass_code=%s",
        (code,),
    ).fetchone()
    return {"canvass_code": code, **row}


def risk_preview(conn, code, unit_ref):
    """Per-receipt overturn-risk estimate before a decision is recorded."""
    unit(conn, code, unit_ref)
    receipts = _receipts(conn, code, unit_ref)
    if not receipts:
        raise DomainError(409, "No receipts have been filed for this household yet")
    items = []
    for receipt in receipts:
        items.append({
            "claim_ref": receipt["claim_ref"],
            "entry_kind": receipt["entry_kind"],
            "sentiment": receipt["sentiment"],
            "signer_name": receipt["signer_name"],
            "submitter_ref": receipt["submitter_ref"],
            "risk": overturn_risk.assess(
                conn, entry_kind=receipt["entry_kind"], submitter_ref=receipt["submitter_ref"]
            ),
        })
    return {"canvass_code": code, "unit_ref": unit_ref, "assessments": items}
