"""Unit and API tests for Denton Vision Zero ingestion, modeling, and FastAPI endpoints."""

from __future__ import annotations

import sys
import urllib.error
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import api as api_module
from ingest import (
    categorize_violation,
    fetch_resource_records,
    ingest_csv_text,
    ingest_txdot_cris,
    init_db,
)
from model import (
    build_corridors_payload,
    build_summary_payload,
    generate_policy_brief,
    tag_corridor,
)


def test_categorize_violation() -> None:
    assert categorize_violation("SPEEDING INTERSTATE HWY 35") == "Speeding"
    assert categorize_violation("FAIL TO YIELD ROW TURNING LEFT") == "Right-of-Way / Failure to Yield"
    assert categorize_violation("DISREGARD OFFICIAL TRAFFIC CONTROL DEVIC") == "Traffic Control / Red Light"
    assert categorize_violation("CHANGED LANE WHEN UNSAFE") == "Unsafe Lane / Driving"
    assert categorize_violation("EXPIRED REGISTRATION") == "Other"


def test_tag_corridor() -> None:
    assert tag_corridor("3619 E UNIVERSITY DR") == "US-380 / University Dr"
    assert tag_corridor("", "SPEEDING INTERSTATE HWY 35") == "I-35E / I-35"
    assert tag_corridor("821 N RUDDELL ST") == "Other Local Streets"
    assert tag_corridor("2400 E MCKINNEY ST") == "McKinney St / Sherman Dr"


def test_datastore_fallback_on_403(monkeypatch) -> None:
    def fake_urlopen(req, timeout=30):
        raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, None)

    monkeypatch.setattr("ingest.urllib.request.urlopen", fake_urlopen)
    monkeypatch.setattr(
        "ingest.fetch_datastore_records",
        lambda resource_id: [{"_id": 1, "cod_desc1": "SPEEDING", "nam_r_zip1": "76201 "}],
    )
    records, method = fetch_resource_records(
        {"id": "abc-123", "name": "test.csv", "url": "https://example.com/test.csv"}
    )
    assert method == "datastore_search"
    assert len(records) == 1
    assert records[0]["cod_desc1"] == "SPEEDING"


def test_analytics_and_txdot_cris(tmp_path: Path) -> None:
    db_path = tmp_path / "test_safety.db"
    cris_path = tmp_path / "txdot_cris_denton.csv"
    cris_path.write_text(
        "Crash_ID,Crash_Date,Crash_Time,Severity,Street_Name,Zip_Code,Latitude,Longitude,Factor\n"
        "C1,05/10/2026,17:15,Suspected Serious Injury,E UNIVERSITY DR,76209,33.231,-97.133,SPEEDING\n",
        encoding="utf-8",
    )

    conn = init_db(db_path)
    sample_csv = (
        "viol_docket_no,cod_desc1,ct_viol_date,nam_r_zip1,address\n"
        "D1,SPEEDING,05/12/2026 05:10PM,76201   ,1500 I-35E\n"
        "D2,RAN RED LIGHT,05/14/2026 04:20PM,76209 ,3619 E UNIVERSITY DR\n"
        "D3,EXPIRED REGISTRATION,06/01/2026 09:00AM,76205 ,821 N RUDDELL ST\n"
    )
    inserted = ingest_csv_text(conn, "sample.csv", sample_csv)
    crashes = ingest_txdot_cris(conn, cris_path=cris_path)
    conn.close()

    assert inserted == 3
    assert crashes == 1

    summary = build_summary_payload(db_path)
    assert summary["kpis"]["total_citations"] == 3
    assert summary["kpis"]["total_crashes"] == 1
    assert summary["kpis"]["moving_violations"] == 2
    assert summary["kpis"]["active_762_zips"] == 3

    corridors = build_corridors_payload(query="university", db_path=db_path)
    assert corridors["total_corridors"] == 1
    assert corridors["corridors"][0]["corridor"] == "US-380 / University Dr"
    assert corridors["corridors"][0]["crash_count"] == 1

    md, md_type, md_name = generate_policy_brief("md", db_path)
    assert "Denton Vision Zero" in md
    assert "text/markdown" in md_type
    assert md_name.endswith(".md")

    csv_text, csv_type, csv_name = generate_policy_brief("csv", db_path)
    assert "Corridor,ZIP Codes" in csv_text
    assert "text/csv" in csv_type
    assert csv_name.endswith(".csv")


def test_fastapi_endpoints(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "api_test.db"
    conn = init_db(db_path)
    ingest_csv_text(
        conn,
        "api.csv",
        "viol_docket_no,cod_desc1,ct_viol_date,nam_r_zip1,address\n"
        "D1,SPEEDING,11/10/2026 05:30PM,76201,100 E MCKINNEY ST\n",
    )
    conn.close()

    monkeypatch.setattr(api_module, "DB_PATH", db_path)
    client = TestClient(api_module.app)

    res_html = client.get("/")
    assert res_html.status_code == 200
    assert "Denton Vision Zero Explorer" in res_html.text

    res_summary = client.get("/api/summary")
    assert res_summary.status_code == 200
    assert res_summary.json()["kpis"]["total_citations"] == 1

    res_corr = client.get("/api/corridors?q=mckinney")
    assert res_corr.status_code == 200
    assert res_corr.json()["total_corridors"] == 1

    res_brief = client.get("/api/brief")
    assert res_brief.status_code == 200
    assert "attachment;" in res_brief.headers["content-disposition"]
    assert "McKinney St / Sherman Dr" in res_brief.text
