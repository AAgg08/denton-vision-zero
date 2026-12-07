"""FastAPI backend serving Denton Vision Zero Explorer UI and live analytics endpoints."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, Response

try:
    from src.ingest import DB_PATH, run_ingest_detailed
    from src.model import (
        build_corridors_payload,
        build_summary_payload,
        generate_policy_brief,
    )
except ImportError:
    from ingest import DB_PATH, run_ingest_detailed
    from model import (
        build_corridors_payload,
        build_summary_payload,
        generate_policy_brief,
    )

ROOT_DIR = Path(__file__).resolve().parent.parent
WEB_INDEX_PATH = ROOT_DIR / "web" / "index.html"

app = FastAPI(
    title="Denton Vision Zero Explorer API",
    version="0.2.0",
    description="Live traffic safety analytics and High-Injury Network corridor API for Denton, TX.",
)


@app.get("/", include_in_schema=False)
def serve_index() -> FileResponse:
    """Serve the Midnight Explorer dashboard HTML with zero build step."""
    if not WEB_INDEX_PATH.exists():
        raise HTTPException(status_code=404, detail="web/index.html not found")
    return FileResponse(
        WEB_INDEX_PATH,
        media_type="text/html; charset=utf-8",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/summary")
def get_summary() -> dict[str, Any]:
    """Return real KPIs, risk-category counts, monthly trends, and peak hour distribution."""
    return build_summary_payload(DB_PATH)


@app.get("/api/corridors")
def get_corridors(
    q: str = Query(default="", description="Filter by corridor, ZIP 762xx, or violation"),
) -> dict[str, Any]:
    """Return real Top Corridor Leaderboard rows filtered by optional query `q`."""
    return build_corridors_payload(query=q, db_path=DB_PATH)


@app.get("/api/brief")
def get_brief(
    format: str = Query(default="md", pattern="^(md|csv)$", description="Export format: md or csv"),
) -> Response:
    """Generate and download a live Markdown or CSV Vision Zero Policy Brief."""
    content, media_type, filename = generate_policy_brief(fmt=format, db_path=DB_PATH)
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@app.post("/api/refresh")
def post_refresh(
    limit: int = Query(default=12, ge=1, le=36, description="Number of recent CKAN monthly files to load"),
) -> dict[str, Any]:
    """Trigger live ingestion from City of Denton CKAN + optional TxDOT CRIS CSV."""
    result = run_ingest_detailed(limit=limit, db_path=DB_PATH)
    summary = build_summary_payload(DB_PATH)
    return {
        "status": "ok",
        "citations_count": result["citations_count"],
        "crashes_count": result["crashes_count"],
        "total_count": result["total_count"],
        "sources_loaded": len(result["sources"]),
        "kpis": summary["kpis"],
    }
