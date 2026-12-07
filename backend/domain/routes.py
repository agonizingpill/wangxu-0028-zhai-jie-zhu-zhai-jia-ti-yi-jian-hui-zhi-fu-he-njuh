"""Mount roster, proxy, aggregate model and statement APIs."""
from fastapi import APIRouter

from domain import estimate_routes, receipt_routes, roster_routes, statement_routes

router = APIRouter()
for section in (roster_routes, receipt_routes, estimate_routes, statement_routes):
    router.include_router(section.router)
