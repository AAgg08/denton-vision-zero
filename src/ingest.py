"""Ingest City of Denton Traffic Closed Cases and optional TxDOT CRIS crash data."""

from __future__ import annotations

import csv
import io
import json
import sqlite3
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

CKAN_PACKAGE_URL = (
    "https://data.cityofdenton.com/api/3/action/package_show?id=traffic-closed-cases"
)
CKAN_DATASTORE_URL = "https://data.cityofdenton.com/api/3/action/datastore_search"
DB_PATH = Path(__file__).resolve().parent.parent / "data" / "denton_safety.db"
TXDOT_CRIS_PATH = (
    Path(__file__).resolve().parent.parent / "data" / "raw" / "txdot_cris_denton.csv"
)

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/csv, */*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


def categorize_violation(description: str | None) -> str:
    """Map raw municipal violation descriptions (`cod_desc1`) to risk categories."""
    if not description:
        return "Other"
    text = description.upper()
    if "SPEED" in text:
        return "Speeding"
    if (
        "YIELD" in text
        or "RIGHT OF WAY" in text
        or "ROW" in text
        or "STOP SIGN" in text
    ):
        return "Right-of-Way / Failure to Yield"
    if (
        "TRAFFIC CONTROL" in text
        or "RED LIGHT" in text
        or "SIGNAL" in text
        or "DISREGARD" in text
    ):
        return "Traffic Control / Red Light"
    if (
        "LANE" in text
        or "WRONG SIDE" in text
        or "FOLLOWING TOO CLOSE" in text
        or "PASSING" in text
    ):
        return "Unsafe Lane / Driving"
    return "Other"


def fetch_ckan_csv_urls(limit: int = 12) -> list[dict[str, Any]]:
    """Return the most recent CSV resource metadata from City of Denton CKAN."""
    req = urllib.request.Request(CKAN_PACKAGE_URL, headers=BROWSER_HEADERS)
    with urllib.request.urlopen(req, timeout=20) as resp:
        payload: dict[str, Any] = json.loads(resp.read().decode("utf-8"))

    resources = payload.get("result", {}).get("resources", [])
    csv_resources = [
        {
            "id": r.get("id", ""),
            "name": r.get("name", "unknown.csv"),
            "url": r["url"],
            "datastore_active": bool(r.get("datastore_active")),
        }
        for r in resources
        if r.get("format", "").upper() == "CSV" and r.get("url")
    ]
    return csv_resources[:limit]


def fetch_datastore_records(
    resource_id: str, page_size: int = 1000
) -> list[dict[str, Any]]:
    """Fetch all records for a CKAN resource using the datastore_search API."""
    records: list[dict[str, Any]] = []
    offset = 0
    while True:
        params = urllib.parse.urlencode(
            {"resource_id": resource_id, "limit": page_size, "offset": offset}
        )
        req = urllib.request.Request(
            f"{CKAN_DATASTORE_URL}?{params}", headers=BROWSER_HEADERS
        )
        with urllib.request.urlopen(req, timeout=25) as resp:
            payload: dict[str, Any] = json.loads(resp.read().decode("utf-8"))
        result = payload.get("result", {})
        batch = result.get("records", [])
        if not batch:
            break
        records.extend(batch)
        total = result.get("total")
        offset += len(batch)
        if len(batch) < page_size or (isinstance(total, int) and offset >= total):
            break
    return records


def fetch_resource_records(resource: dict[str, Any]) -> tuple[list[dict[str, Any]], str]:
    """Download a CKAN CSV directly with browser headers, falling back to datastore_search."""
    try:
        req = urllib.request.Request(resource["url"], headers=BROWSER_HEADERS)
        with urllib.request.urlopen(req, timeout=30) as resp:
            text = resp.read().decode("utf-8", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        return list(reader), "csv"
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError):
        if resource.get("id"):
            records = fetch_datastore_records(resource["id"])
            return records, "datastore_search"
        raise


def _ensure_traffic_cases_schema(conn: sqlite3.Connection) -> None:
    """Create or migrate the `traffic_cases` table to the current schema."""
    existing_cols = {
        row[1]
        for row in conn.execute("PRAGMA table_info(traffic_cases)").fetchall()
    }
    if not existing_cols:
        conn.execute(
            """
            CREATE TABLE traffic_cases (
                source_file TEXT,
                case_number TEXT,
                violation_desc TEXT,
                risk_category TEXT,
                plea TEXT,
                violation_date TEXT,
                status_date TEXT,
                conviction_date TEXT,
                zip_code TEXT,
                address TEXT
            )
            """
        )
        return

    for col in ("violation_date", "status_date"):
        if col not in existing_cols:
            conn.execute(f"ALTER TABLE traffic_cases ADD COLUMN {col} TEXT")


def init_db(db_path: Path = DB_PATH) -> sqlite3.Connection:
    """Initialize SQLite database tables for citations, crashes, and ingest metadata."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    _ensure_traffic_cases_schema(conn)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS txdot_crashes (
            source_file TEXT,
            crash_id TEXT,
            crash_date TEXT,
            crash_time TEXT,
            severity TEXT,
            street_name TEXT,
            intersecting_street TEXT,
            zip_code TEXT,
            latitude REAL,
            longitude REAL,
            factor TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS ingest_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_at TEXT,
            source_name TEXT,
            record_count INTEGER,
            method TEXT
        )
        """
    )
    conn.commit()
    return conn


def _normalize_zip(raw_zip: Any) -> str:
    """Clean ZIP string (e.g. '76201   ' or '76201-1234') to a 5-char prefix."""
    text = str(raw_zip or "").strip()
    if len(text) >= 5 and text[:5].isdigit():
        return text[:5]
    return text


def _normalize_record(rec: dict[str, Any], source_name: str) -> tuple[str, ...]:
    """Normalize a raw CSV or CKAN datastore record into a `traffic_cases` tuple."""
    norm = {
        str(k).lower().strip(): ("" if v is None else str(v).strip())
        for k, v in rec.items()
        if k is not None
    }
    desc = norm.get("cod_desc1") or norm.get("violation_desc") or norm.get("violation") or ""
    case_number = (
        norm.get("viol_docket_no")
        or norm.get("cit_citation_no")
        or norm.get("case_number")
        or norm.get("case_no")
        or norm.get("_id")
        or ""
    )
    zip_code = _normalize_zip(
        norm.get("nam_r_zip1") or norm.get("zip_code") or norm.get("zip")
    )
    return (
        source_name,
        case_number,
        desc,
        categorize_violation(desc),
        norm.get("plea", ""),
        norm.get("ct_viol_date") or norm.get("violation_date") or "",
        norm.get("ct_viol_status_date") or norm.get("status_date") or "",
        norm.get("conviction_date", ""),
        zip_code,
        norm.get("address") or norm.get("street") or "",
    )


def ingest_records(
    conn: sqlite3.Connection, source_name: str, records: list[dict[str, Any]]
) -> int:
    """Normalize and insert a list of citation record dicts into SQLite."""
    rows = [_normalize_record(rec, source_name) for rec in records]
    conn.executemany(
        """
        INSERT INTO traffic_cases (
            source_file, case_number, violation_desc, risk_category,
            plea, violation_date, status_date, conviction_date, zip_code, address
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    conn.commit()
    return len(rows)


def ingest_csv_text(conn: sqlite3.Connection, source_name: str, csv_text: str) -> int:
    """Parse a Traffic Closed Cases CSV string and insert rows into SQLite."""
    reader = csv.DictReader(io.StringIO(csv_text))
    return ingest_records(conn, source_name, list(reader))


def _safe_float(val: str | None) -> float | None:
    if not val:
        return None
    try:
        return float(val)
    except ValueError:
        return None


def ingest_txdot_cris(
    conn: sqlite3.Connection, cris_path: Path = TXDOT_CRIS_PATH
) -> int:
    """Load optional local TxDOT CRIS crash CSV export into `txdot_crashes`."""
    conn.execute("DELETE FROM txdot_crashes")
    if not cris_path.exists():
        conn.commit()
        return 0

    text = cris_path.read_text(encoding="utf-8", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    rows: list[tuple[Any, ...]] = []
    for rec in reader:
        norm = {
            str(k).lower().strip(): ("" if v is None else str(v).strip())
            for k, v in rec.items()
            if k is not None
        }
        crash_id = (
            norm.get("crash_id")
            or norm.get("crash id")
            or norm.get("cris_id")
            or ""
        )
        crash_date = norm.get("crash_date") or norm.get("crash date") or ""
        crash_time = norm.get("crash_time") or norm.get("crash time") or ""
        severity = (
            norm.get("crash_severity")
            or norm.get("crash severity")
            or norm.get("crash_sev_id")
            or norm.get("severity")
            or ""
        )
        street = (
            norm.get("street_name")
            or norm.get("street name")
            or norm.get("rpt_street_name")
            or norm.get("primary_road")
            or norm.get("highway")
            or ""
        )
        sec_street = (
            norm.get("intersecting_street")
            or norm.get("intersecting street")
            or norm.get("rpt_sec_street_name")
            or ""
        )
        zip_code = _normalize_zip(
            norm.get("zip_code")
            or norm.get("zip")
            or norm.get("rpt_zip")
            or ""
        )
        lat = _safe_float(norm.get("latitude") or norm.get("lat"))
        lon = _safe_float(norm.get("longitude") or norm.get("lon") or norm.get("lng"))
        factor = (
            norm.get("contributing_factor")
            or norm.get("contributing factor")
            or norm.get("factor")
            or ""
        )
        rows.append(
            (
                cris_path.name,
                crash_id,
                crash_date,
                crash_time,
                severity,
                street,
                sec_street,
                zip_code,
                lat,
                lon,
                factor,
            )
        )

    conn.executemany(
        """
        INSERT INTO txdot_crashes (
            source_file, crash_id, crash_date, crash_time, severity,
            street_name, intersecting_street, zip_code, latitude, longitude, factor
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    conn.execute(
        "INSERT INTO ingest_runs (run_at, source_name, record_count, method) VALUES (?, ?, ?, ?)",
        (
            datetime.now(timezone.utc).isoformat(),
            cris_path.name,
            len(rows),
            "txdot_cris_csv",
        ),
    )
    conn.commit()
    return len(rows)


def run_ingest_detailed(
    limit: int = 12,
    db_path: Path = DB_PATH,
    cris_path: Path = TXDOT_CRIS_PATH,
) -> dict[str, Any]:
    """Download recent City of Denton Traffic Closed Cases and optional TxDOT CRIS data."""
    conn = init_db(db_path)
    conn.execute("DELETE FROM traffic_cases")
    conn.execute("DELETE FROM ingest_runs")
    conn.commit()

    citations_total = 0
    sources_loaded: list[dict[str, Any]] = []
    now_iso = datetime.now(timezone.utc).isoformat()

    for res in fetch_ckan_csv_urls(limit=limit):
        records, method = fetch_resource_records(res)
        inserted = ingest_records(conn, res["name"], records)
        conn.execute(
            "INSERT INTO ingest_runs (run_at, source_name, record_count, method) VALUES (?, ?, ?, ?)",
            (now_iso, res["name"], inserted, method),
        )
        print(f"Loaded {inserted:,} rows from {res['name']} via {method}")
        citations_total += inserted
        sources_loaded.append(
            {"name": res["name"], "count": inserted, "method": method}
        )

    crashes_total = ingest_txdot_cris(conn, cris_path=cris_path)
    if crashes_total:
        print(f"Loaded {crashes_total:,} TxDOT CRIS crash rows from {cris_path.name}")

    conn.commit()
    conn.close()
    return {
        "citations_count": citations_total,
        "crashes_count": crashes_total,
        "total_count": citations_total + crashes_total,
        "sources": sources_loaded,
        "db_path": str(db_path),
    }


def run_ingest(
    limit: int = 12,
    db_path: Path = DB_PATH,
    cris_path: Path = TXDOT_CRIS_PATH,
) -> int:
    """Download recent City of Denton Traffic Closed Cases CSVs into SQLite."""
    result = run_ingest_detailed(limit=limit, db_path=db_path, cris_path=cris_path)
    return int(result["citations_count"])


if __name__ == "__main__":
    summary = run_ingest_detailed(limit=12)
    print(
        f"Total citations stored in {DB_PATH}: {summary['citations_count']:,} "
        f"(TxDOT crashes: {summary['crashes_count']:,})"
    )
