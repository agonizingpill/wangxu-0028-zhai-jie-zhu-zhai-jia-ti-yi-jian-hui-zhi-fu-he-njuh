"""Maintain the access proposal and verified household roster."""
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from core.errors import DomainError

Ref = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Z0-9-]{3,36}$")]


class Use(StrEnum):
    RESIDENTIAL = "residential"
    NON_RESIDENTIAL = "non_residential"


class CanvassInput(BaseModel):
    code: Ref
    building_label: str = Field(min_length=3, max_length=96)
    quorum_pct: int = Field(ge=1, le=100)


class UnitInput(BaseModel):
    unit_ref: Ref
    floor_no: int = Field(ge=1, le=45)
    use_kind: Use


class VerifyInput(BaseModel):
    eligible: bool


def canvass(conn, code, *, lock=False):
    query = "SELECT * FROM elevator_canvasses WHERE code=%s"
    row = conn.execute(query + (" FOR UPDATE" if lock else ""), (code,)).fetchone()
    if row is None:
        raise DomainError(404, "Canvass not found")
    return row


def mutable(conn, code):
    current = canvass(conn, code, lock=True)
    if conn.execute("SELECT 1 FROM released_canvass_statements WHERE canvass_code=%s", (code,)).fetchone():
        raise DomainError(409, "The canvass has a frozen anonymous statement")
    return current


def advance(conn, code):
    conn.execute("UPDATE elevator_canvasses SET revision=revision+1 WHERE code=%s", (code,))


def open_canvass(conn, body):
    return conn.execute(
        "INSERT INTO elevator_canvasses (code,building_label,quorum_pct) VALUES (%s,%s,%s) RETURNING *",
        (body.code, body.building_label, body.quorum_pct),
    ).fetchone()


def unit(conn, code, unit_ref):
    row = conn.execute(
        "SELECT * FROM residential_units WHERE canvass_code=%s AND unit_ref=%s", (code, unit_ref),
    ).fetchone()
    if row is None:
        raise DomainError(404, "Unit not found for this canvass")
    return row


def register_unit(conn, code, body):
    mutable(conn, code)
    row = conn.execute(
        "INSERT INTO residential_units(canvass_code,unit_ref,floor_no,use_kind) VALUES (%s,%s,%s,%s) RETURNING *",
        (code, body.unit_ref, body.floor_no, body.use_kind.value),
    ).fetchone()
    advance(conn, code)
    return row


def mark_eligible(conn, code, unit_ref, body, actor):
    mutable(conn, code)
    found = unit(conn, code, unit_ref)
    if body.eligible and found["use_kind"] != Use.RESIDENTIAL:
        raise DomainError(409, "Non-residential units are excluded from this household canvass")
    row = conn.execute(
        "UPDATE residential_units SET eligible=%s,verified_by=%s WHERE canvass_code=%s AND unit_ref=%s RETURNING *",
        (body.eligible, actor, code, unit_ref),
    ).fetchone()
    advance(conn, code)
    return row
