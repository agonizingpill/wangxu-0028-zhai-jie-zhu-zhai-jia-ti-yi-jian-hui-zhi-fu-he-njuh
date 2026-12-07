"""Bind estimates to a consistent canvass revision and aggregate evidence."""
from psycopg.types.json import Jsonb

from core.errors import DomainError
from core.jobs import enqueue
from domain.beta_binomial import completeness
from domain.counting import grouped_counts
from domain.response_history import history
from domain.roster import mutable


def queue(conn, code):
    current = mutable(conn, code)
    return enqueue(conn, "measure_completeness", {"code": code, "revision": current["revision"]})


def read(conn, code, estimate_id):
    row = conn.execute(
        "SELECT * FROM participation_estimates WHERE canvass_code=%s AND id=%s", (code, estimate_id),
    ).fetchone()
    if row is None:
        raise DomainError(404, "Completeness estimate not found")
    return row


def calculate(conn, code, revision):
    current = mutable(conn, code)
    if current["revision"] != revision:
        raise DomainError(409, "Roster evidence changed while the estimate was queued")
    counts = grouped_counts(conn, code)
    if not counts:
        raise DomainError(409, "Completeness requires a verified eligible roster")
    records, digest = history(conn)
    result = completeness(records, counts)
    return conn.execute(
        "INSERT INTO participation_estimates (canvass_code,revision,training_digest,model) "
        "VALUES (%s,%s,%s,%s) RETURNING id,canvass_code,revision,training_digest,model",
        (code, revision, digest, Jsonb(result)),
    ).fetchone()
