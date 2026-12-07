"""Record aggregate historical floor-band response summaries."""
from hashlib import sha256
import json

from pydantic import BaseModel, Field

from core.errors import DomainError
from domain.counting import Band
from domain.roster import Ref


class HistoryInput(BaseModel):
    code: Ref
    floor_band: Band
    eligible: int = Field(ge=1, le=300)
    confirmed: int = Field(ge=0, le=300)


def register(conn, body):
    if body.confirmed > body.eligible:
        raise DomainError(422, "Confirmed response counts cannot exceed eligible households")
    return conn.execute(
        "INSERT INTO previous_canvass_counts (code,floor_band,eligible,confirmed) VALUES (%s,%s,%s,%s) RETURNING *",
        (body.code, body.floor_band.value, body.eligible, body.confirmed),
    ).fetchone()


def history(conn):
    rows = conn.execute("SELECT * FROM previous_canvass_counts ORDER BY code").fetchall()
    if len(rows) < 6:
        raise DomainError(409, "Six aggregate historical canvass summaries are required")
    return rows, sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()
