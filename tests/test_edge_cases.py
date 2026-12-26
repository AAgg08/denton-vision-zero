"""Edge-case and validation tests for Denton Vision Zero analytics and API endpoints."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import api as api_module
from ingest import ingest_csv_text, init_db
from model import (
    build_corridors_payload,
    build_summary_payload,
    generate_policy_brief,
    summarize_risk,
)


def test_empty_database_payloads(tmp_path: Path) -> None:
    db_path = tmp_path / "empty.db"
    conn = init_db(db_path)
    conn.close()

    summary = build_summary_payload(db_path)
    assert summary["kpis"]["total_citations"] == 0
    assert summary["kpis"]["total_crashes"] == 0
    assert summary["kpis"]["moving_violations"] == 0

    corridors = build_corridors_payload(query="", db_path=db_path)
    assert corridors["total_corridors"] == 0
    assert corridors["corridors"] == []

    md, media_type, filename = generate_policy_brief(fmt="md", db_path=db_path)
    assert "Denton Vision Zero" in md
    assert "text/markdown" in media_type
    assert filename.endswith(".md")


def test_summarize_risk_empty() -> None:
    result = summarize_risk([])
    assert result["by_category"] == []
    assert result["by_zip"] == []
    assert result["by_corridor"] == []


def test_api_brief_csv_and_invalid_format(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "brief_test.db"
    conn = init_db(db_path)
    ingest_csv_text(
        conn,
        "sample.csv",
        "viol_docket_no,cod_desc1,ct_viol_date,nam_r_zip1,address\n"
        "D1,SPEEDING,08/15/2026 02:15PM,76201,1000 W UNIVERSITY DR\n",
    )
    conn.close()

    monkeypatch.setattr(api_module, "DB_PATH", db_path)
    client = TestClient(api_module.app)

    res_csv = client.get("/api/brief?format=csv")
    assert res_csv.status_code == 200
    assert "text/csv" in res_csv.headers["content-type"]
    assert "US-380 / University Dr" in res_csv.text

    res_invalid = client.get("/api/brief?format=xml")
    assert res_invalid.status_code == 422


def test_api_corridors_no_match(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "nomatch.db"
    conn = init_db(db_path)
    ingest_csv_text(
        conn,
        "sample.csv",
        "viol_docket_no,cod_desc1,ct_viol_date,nam_r_zip1,address\n"
        "D1,SPEEDING,08/15/2026 02:15PM,76201,1000 W UNIVERSITY DR\n",
    )
    conn.close()

    monkeypatch.setattr(api_module, "DB_PATH", db_path)
    client = TestClient(api_module.app)

    res = client.get("/api/corridors?q=nonexistent_corridor_xyz")
    assert res.status_code == 200
    assert res.json()["total_corridors"] == 0
    assert res.json()["corridors"] == []


def test_api_refresh_orchestration(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "refresh.db"
    conn = init_db(db_path)
    conn.close()

    monkeypatch.setattr(api_module, "DB_PATH", db_path)
    monkeypatch.setattr(
        api_module,
        "run_ingest_detailed",
        lambda limit, db_path: {
            "citations_count": 10,
            "crashes_count": 2,
            "total_count": 12,
            "sources": ["2026-11.csv", "2026-12.csv"],
        },
    )
    client = TestClient(api_module.app)

    res = client.post("/api/refresh?limit=2")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["citations_count"] == 10
    assert data["crashes_count"] == 2
    assert data["sources_loaded"] == 2
