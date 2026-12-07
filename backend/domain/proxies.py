"""Version documentary proxy authorization per household."""
from pydantic import BaseModel

from core.errors import DomainError
from domain.roster import Ref, advance, mutable, unit


class ProxyInput(BaseModel):
    authorization_ref: Ref
    revoked: bool = False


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
    created = conn.execute(
        "INSERT INTO proxy_events (canvass_code,unit_ref,authorization_ref,revoked) VALUES (%s,%s,%s,%s) RETURNING *",
        (code, unit_ref, body.authorization_ref, body.revoked),
    ).fetchone()
    advance(conn, code)
    return created
