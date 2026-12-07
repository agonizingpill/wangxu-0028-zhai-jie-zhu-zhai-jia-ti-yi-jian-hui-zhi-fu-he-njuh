"""Dispatch worker-backed beta-binomial participation estimates."""
from core.errors import DomainError
from domain.estimates import calculate


def run(conn, kind, payload):
    if kind == "measure_completeness":
        return calculate(conn, payload["code"], payload["revision"])
    raise DomainError(422, "Unknown community canvass task")
