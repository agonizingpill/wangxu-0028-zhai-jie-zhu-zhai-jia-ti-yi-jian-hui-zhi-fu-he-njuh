"""Versioned documentary proxy authorization per household.

Each proxy event records who submitted it so historical endorsement/overturn
records can be attributed to a specific relative/agent over time.
"""
from pydantic import BaseModel, Field

from core.errors import DomainError
from domain.roster import Ref, advance, mutable, unit


class ProxyInput(BaseModel):
    authorization_ref: Ref
    revoked: bool = False
    submitter_ref: Ref | None = None
    submitter_name: str | None = Field(default=None, max_length=96)
    relationship: str | None = Field(default=None, max_length=48)


def proxy(conn, code, unit_ref):
    return conn.execute(
        "SELECT * FROM proxy_events WHERE canvass_code=%s AND unit_ref=%s ORDER BY id DESC LIMIT 1",
        (code, unit_ref),
    ).fetchone()


def register(conn, code, unit_ref, body):
    mutable(conn, code)
    if not unit(conn, code, unit_ref)["eligible"]:
        raise DomainError(409, "Proxy authorizations require a verified eligible unit")
    prior = proxy(conn, code, unit_ref)
    if body.revoked and (prior is None or prior["revoked"]):
        raise DomainError(409, "There is no current proxy to revoke")
    if not body.revoked and not (body.submitter_ref and body.submitter_name):
        raise DomainError(422, "A new proxy authorization must identify the submitting relative")
    created = conn.execute(
        "INSERT INTO proxy_events (canvass_code,unit_ref,authorization_ref,revoked,"
        "submitter_ref,submitter_name,relationship) VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *",
        (code, unit_ref, body.authorization_ref, body.revoked,
         body.submitter_ref, body.submitter_name, body.relationship),
    ).fetchone()
    advance(conn, code)
    return created
