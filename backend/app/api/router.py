from fastapi import APIRouter

from app.api.routers import (
    analysis,
    cases,
    correlations,
    evidence,
    graph_reports,
    health,
    research,
    timeline_findings,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(cases.router)
api_router.include_router(evidence.router)
api_router.include_router(analysis.router)
api_router.include_router(correlations.router)
api_router.include_router(timeline_findings.router)
api_router.include_router(graph_reports.router)
api_router.include_router(research.router)
