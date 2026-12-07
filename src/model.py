"""Analytics, corridor/ZIP risk aggregation, and policy brief generation for Denton Vision Zero."""

from __future__ import annotations

import csv
import io
import re
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "denton_safety.db"

# Vision Zero Action Plan baseline benchmark (City of Denton 2019–2023)
HIN_ROADWAY_SHARE_PCT = 9.4
HIN_INJURY_SHARE_PCT = 66.9

MONTH_LABELS = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]

HOUR_BUCKETS = [0, 3, 6, 9, 12, 15, 18, 21]

CORRIDOR_SPECS: list[dict[str, Any]] = [
    {
        "name": "I-35E / I-35",
        "patterns": (
            r"\bI-?35E?\b",
            r"\bIH-?35E?\b",
            r"\bINTERSTATE\s+(?:HWY\s+)?35\b",
            r"\bSTEMMONS\b",
        ),
        "center": [33.2145, -97.1520],
        "coordinates": [
            [33.2520, -97.1790],
            [33.2310, -97.1630],
            [33.2145, -97.1520],
            [33.1950, -97.1380],
            [33.1730, -97.1180],
        ],
        "color": "#2CD9FF",
    },
    {
        "name": "US-380 / University Dr",
        "patterns": (r"\bUNIVERSITY\b", r"\bUS[\s-]*380\b"),
        "center": [33.2310, -97.1330],
        "coordinates": [
            [33.2312, -97.1920],
            [33.2310, -97.1520],
            [33.2310, -97.1330],
            [33.2310, -97.0950],
        ],
        "color": "#0075FF",
    },
    {
        "name": "Loop 288",
        "patterns": (r"\bLOOP\s*288\b", r"\bL-?288\b", r"\bLILLIAN\s+MILLER\b"),
        "center": [33.2120, -97.0980],
        "coordinates": [
            [33.2460, -97.1250],
            [33.2310, -97.0980],
            [33.2050, -97.0970],
            [33.1850, -97.1150],
            [33.1840, -97.1450],
        ],
        "color": "#05CD99",
    },
    {
        "name": "UNT / Fry St / Hickory",
        "patterns": (
            r"\bHICKORY\b",
            r"\bFRY\b",
            r"\bOAK\b",
            r"\bAVENUE\s+[A-H]\b",
            r"\bEAGLE\b",
            r"\bWELCH\b",
            r"\bSYCAMORE\b",
        ),
        "center": [33.2125, -97.1450],
        "coordinates": [
            [33.2145, -97.1530],
            [33.2145, -97.1330],
            [33.2125, -97.1450],
            [33.2070, -97.1480],
        ],
        "color": "#2CD9FF",
    },
    {
        "name": "US-377 / Fort Worth Dr",
        "patterns": (r"\bFORT\s+WORTH\b", r"\bUS[\s-]*377\b", r"\bCARROLL\b"),
        "center": [33.1950, -97.1450],
        "coordinates": [
            [33.2140, -97.1330],
            [33.2010, -97.1410],
            [33.1850, -97.1520],
            [33.1660, -97.1630],
        ],
        "color": "#0075FF",
    },
    {
        "name": "Teasley Ln / Swisher Rd",
        "patterns": (r"\bTEASLEY\b", r"\bSWISHER\b", r"\bFM\s*2181\b"),
        "center": [33.1750, -97.1230],
        "coordinates": [
            [33.1960, -97.1390],
            [33.1820, -97.1280],
            [33.1650, -97.1180],
            [33.1480, -97.1080],
        ],
        "color": "#05CD99",
    },
    {
        "name": "McKinney St / Sherman Dr",
        "patterns": (r"\bMCKINNEY\b", r"\bSHERMAN\b", r"\bAUDRA\b"),
        "center": [33.2165, -97.1120],
        "coordinates": [
            [33.2148, -97.1310],
            [33.2165, -97.1150],
            [33.2190, -97.0950],
            [33.2310, -97.1160],
        ],
        "color": "#2CD9FF",
    },
    {
        "name": "Elm / Locust / Bonnie Brae",
        "patterns": (r"\bELM\b", r"\bLOCUST\b", r"\bBONNIE\s+BRAE\b", r"\bMALONE\b"),
        "center": [33.2180, -97.1340],
        "coordinates": [
            [33.2320, -97.1340],
            [33.2150, -97.1340],
            [33.2020, -97.1340],
        ],
        "color": "#0075FF",
    },
]

_COMPILED_CORRIDORS: list[tuple[str, tuple[re.Pattern[str], ...]]] = [
    (spec["name"], tuple(re.compile(p) for p in spec["patterns"]))
    for spec in CORRIDOR_SPECS
]
_CORRIDOR_META: dict[str, dict[str, Any]] = {
    spec["name"]: spec for spec in CORRIDOR_SPECS
}

DENTON_CORRIDORS: dict[str, tuple[str, ...]] = {
    spec["name"]: spec["patterns"] for spec in CORRIDOR_SPECS
}


def tag_corridor(address: str | None, violation_desc: str | None = None) -> str:
    """Assign a major Denton corridor label when address or violation text matches."""
    combined = f"{address or ''} {violation_desc or ''}".upper()
    for corridor, compiled_patterns in _COMPILED_CORRIDORS:
        if any(pat.search(combined) for pat in compiled_patterns):
            return corridor
    return "Other Local Streets"


def parse_dt(value: str | None) -> datetime | None:
    """Parse Denton CKAN or ISO date/datetime strings into a datetime object."""
    if not value:
        return None
    text = value.strip()
    for fmt in (
        "%m/%d/%Y %I:%M%p",
        "%m/%d/%Y %I:%M %p",
        "%m/%d/%Y %H:%M",
        "%m/%d/%Y",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d",
    ):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def _format_hour_12(hour: int) -> str:
    """Format a 0-23 hour integer as e.g. '5:00 PM'."""
    suffix = "AM" if hour < 12 else "PM"
    h12 = hour % 12 or 12
    return f"{h12}:00 {suffix}"


def _short_violation_label(category: str) -> str:
    """Map full risk_category strings to concise display labels."""
    mapping = {
        "Speeding": "Speeding",
        "Right-of-Way / Failure to Yield": "Failure to Yield",
        "Traffic Control / Red Light": "Red Light / Signal",
        "Unsafe Lane / Driving": "Unsafe Lane",
        "Other": "Administrative / Other",
    }
    return mapping.get(category, category)


def load_cases(db_path: Path = DB_PATH) -> list[dict[str, Any]]:
    """Load traffic cases from SQLite as a list of dicts with corridor tags."""
    if not db_path.exists():
        return []
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute("SELECT * FROM traffic_cases").fetchall()
    except sqlite3.OperationalError:
        conn.close()
        return []
    conn.close()
    result: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["corridor"] = tag_corridor(item.get("address"), item.get("violation_desc"))
        result.append(item)
    return result


def load_crashes(db_path: Path = DB_PATH) -> list[dict[str, Any]]:
    """Load optional TxDOT CRIS crashes from SQLite with corridor tags."""
    if not db_path.exists():
        return []
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute("SELECT * FROM txdot_crashes").fetchall()
    except sqlite3.OperationalError:
        conn.close()
        return []
    conn.close()
    result: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["corridor"] = tag_corridor(
            f"{item.get('street_name', '')} {item.get('intersecting_street', '')}",
            item.get("factor"),
        )
        result.append(item)
    return result


def load_ingest_runs(db_path: Path = DB_PATH) -> list[dict[str, Any]]:
    """Load recent ingest run logs from SQLite."""
    if not db_path.exists():
        return []
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT run_at, source_name, record_count, method FROM ingest_runs ORDER BY id ASC"
        ).fetchall()
    except sqlite3.OperationalError:
        conn.close()
        return []
    conn.close()
    return [dict(r) for r in rows]


def summarize_risk(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Return summary lists by risk category, corridor, and ZIP code."""
    if not rows:
        return {"by_category": [], "by_corridor": [], "by_zip": []}

    cat_counts = Counter(r["risk_category"] for r in rows)
    corr_counts = Counter((r["corridor"], r["risk_category"]) for r in rows)
    zip_counts = Counter(
        (r.get("zip_code") or "").strip()[:5]
        for r in rows
        if (r.get("zip_code") or "").strip().startswith("762")
    )

    return {
        "by_category": [
            {"risk_category": k, "count": v} for k, v in cat_counts.most_common()
        ],
        "by_corridor": [
            {"corridor": k[0], "risk_category": k[1], "count": v}
            for k, v in corr_counts.most_common()
        ],
        "by_zip": [
            {"zip_code": k, "count": v} for k, v in zip_counts.most_common()
        ],
    }


def _compute_corridor_rows(
    cases: list[dict[str, Any]],
    crashes: list[dict[str, Any]],
    include_other: bool = False,
) -> list[dict[str, Any]]:
    """Aggregate per-corridor counts, ZIPs, dominant violation, peak hour, and share."""
    total_cases = len(cases) or 1
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for c in cases:
        corr = c["corridor"]
        if not include_other and corr == "Other Local Streets":
            continue
        grouped[corr].append(c)

    crash_counts = Counter(cr["corridor"] for cr in crashes)

    named_total = sum(len(v) for v in grouped.values()) or 1
    raw_rows: list[dict[str, Any]] = []
    for corr, items in grouped.items():
        zip_counter = Counter(
            (i.get("zip_code") or "").strip()[:5]
            for i in items
            if (i.get("zip_code") or "").strip().startswith("762")
        )
        top_zips = [z for z, _ in zip_counter.most_common(2)]
        zip_str = " / ".join(top_zips) if top_zips else "762xx"

        # Prefer dominant moving violation if present, otherwise overall dominant category
        moving_cats = Counter(
            i["risk_category"] for i in items if i["risk_category"] != "Other"
        )
        all_cats = Counter(i["risk_category"] for i in items)
        dom_cat = (
            moving_cats.most_common(1)[0][0]
            if moving_cats
            else all_cats.most_common(1)[0][0]
        )

        hours = Counter()
        for i in items:
            dt = parse_dt(i.get("violation_date"))
            if dt is not None:
                hours[dt.hour] += 1
        peak_hour = _format_hour_12(hours.most_common(1)[0][0]) if hours else "N/A"

        meta = _CORRIDOR_META.get(
            corr,
            {
                "center": [33.2148, -97.1331],
                "coordinates": [[33.2148, -97.1331]],
                "color": "#2CD9FF",
            },
        )
        raw_rows.append(
            {
                "corridor": corr,
                "zips": zip_str,
                "zip_list": [z for z, _ in zip_counter.most_common(5)],
                "dominant_violation": _short_violation_label(dom_cat),
                "dominant_category": dom_cat,
                "peak_hour": peak_hour,
                "count": len(items),
                "moving_count": sum(
                    1 for i in items if i["risk_category"] != "Other"
                ),
                "crash_count": crash_counts.get(corr, 0),
                "share_pct": round((len(items) / total_cases) * 100, 1),
                "named_share_pct": round((len(items) / named_total) * 100, 1),
                "center": meta["center"],
                "coordinates": meta["coordinates"],
                "color": meta["color"],
                "_search_blob": " ".join(
                    {
                        corr,
                        zip_str,
                        dom_cat,
                        _short_violation_label(dom_cat),
                        *(i.get("address") or "" for i in items[:100]),
                        *(i.get("zip_code") or "" for i in items[:100]),
                    }
                ).lower(),
            }
        )

    raw_rows.sort(key=lambda r: r["count"], reverse=True)
    max_count = raw_rows[0]["count"] if raw_rows else 1
    for r in raw_rows:
        r["severity_pct"] = max(12, round((r["count"] / max_count) * 100))
    return raw_rows


def build_corridors_payload(
    query: str = "", db_path: Path = DB_PATH
) -> dict[str, Any]:
    """Return filtered Top Corridor Leaderboard rows for `/api/corridors`."""
    cases = load_cases(db_path)
    crashes = load_crashes(db_path)
    rows = _compute_corridor_rows(cases, crashes, include_other=False)
    q = (query or "").strip().lower()
    if q:
        filtered = [r for r in rows if q in r["_search_blob"]]
    else:
        filtered = rows

    clean_rows = [
        {k: v for k, v in r.items() if not k.startswith("_")}
        for r in filtered
    ]
    return {
        "query": query,
        "total_corridors": len(clean_rows),
        "corridors": clean_rows,
    }


def build_summary_payload(db_path: Path = DB_PATH) -> dict[str, Any]:
    """Build full dashboard KPIs, risk counts, monthly trends, and peak hour stats."""
    cases = load_cases(db_path)
    crashes = load_crashes(db_path)
    runs = load_ingest_runs(db_path)

    total_citations = len(cases)
    total_crashes = len(crashes)
    moving_count = sum(1 for r in cases if r["risk_category"] != "Other")
    moving_pct = (
        round((moving_count / total_citations) * 100, 1) if total_citations else 0.0
    )

    # Risk category breakdown (ordered for the 4 mini stat bars + Other)
    cat_counter = Counter(r["risk_category"] for r in cases)
    ordered_cats = [
        ("Speeding", "Speeding"),
        ("Right-of-Way / Failure to Yield", "Yield"),
        ("Traffic Control / Red Light", "Red Light"),
        ("Unsafe Lane / Driving", "Unsafe Lane"),
        ("Other", "Other / Admin"),
    ]
    max_cat = max((cat_counter.get(c, 0) for c, _ in ordered_cats[:4]), default=1) or 1
    risk_categories = [
        {
            "category": cat,
            "short_label": label,
            "count": cat_counter.get(cat, 0),
            "pct": round((cat_counter.get(cat, 0) / (total_citations or 1)) * 100, 1),
            "bar_pct": round((cat_counter.get(cat, 0) / max_cat) * 100),
        }
        for cat, label in ordered_cats
    ]

    # Active 762xx ZIPs
    zip_counts = Counter(
        (r.get("zip_code") or "").strip()[:5]
        for r in cases
        if (r.get("zip_code") or "").strip().startswith("762")
    )
    active_zips = sorted(zip_counts.keys())
    zip_range = (
        f"{active_zips[0]}–{active_zips[-1][-2:]}"
        if len(active_zips) >= 2
        else (active_zips[0] if active_zips else "762xx")
    )

    # Named corridor leaderboard for top corridor share
    corridor_rows = _compute_corridor_rows(cases, crashes, include_other=False)
    top_corridor = corridor_rows[0] if corridor_rows else None

    # Monthly trends (Jan–Dec using violation_date, falling back to conviction_date/status_date)
    monthly_total = [0] * 12
    monthly_moving = [0] * 12
    hourly_24 = [0] * 24
    bucket_counts = {b: 0 for b in HOUR_BUCKETS}

    for r in cases:
        dt = (
            parse_dt(r.get("violation_date"))
            or parse_dt(r.get("conviction_date"))
            or parse_dt(r.get("status_date"))
        )
        is_moving = r["risk_category"] != "Other"
        if dt is not None:
            m_idx = dt.month - 1
            monthly_total[m_idx] += 1
            if is_moving:
                monthly_moving[m_idx] += 1

        # Use violation_date specifically for citation time-of-day
        vdt = parse_dt(r.get("violation_date"))
        if vdt is not None:
            hourly_24[vdt.hour] += 1
            bucket = (vdt.hour // 3) * 3
            bucket_counts[bucket] += 1

    monthly_trends = [
        {
            "month": MONTH_LABELS[i],
            "total": monthly_total[i],
            "moving": monthly_moving[i],
        }
        for i in range(12)
    ]

    max_bucket = max(bucket_counts.values(), default=1) or 1
    peak_bucket_start = max(bucket_counts, key=lambda b: bucket_counts[b])
    peak_hour_24 = max(range(24), key=lambda h: hourly_24[h]) if any(hourly_24) else 17

    peak_hours = [
        {
            "bucket": f"{b:02d}",
            "hour_start": b,
            "count": bucket_counts[b],
            "height_pct": max(8, round((bucket_counts[b] / max_bucket) * 100))
            if bucket_counts[b]
            else 8,
            "is_peak": b == peak_bucket_start and bucket_counts[b] > 0,
        }
        for b in HOUR_BUCKETS
    ]

    peak_window_end = (peak_bucket_start + 3) % 24
    peak_window_label = (
        f"{_format_hour_12(peak_bucket_start).replace(':00 ', '')}–"
        f"{_format_hour_12(peak_window_end).replace(':00 ', '')}"
    )

    # Recent updates built from real ingest_runs + computed highlights
    recent_updates: list[dict[str, str]] = []
    if runs:
        latest_run = runs[-1]
        sources_count = sum(1 for r in runs if r["method"] != "txdot_cris_csv")
        recent_updates.append(
            {
                "icon": "sync",
                "tone": "primary",
                "title": f"Denton Open Data Portal Synced ({sources_count} monthly files)",
                "subtitle": f"{total_citations:,} citations via {latest_run['method']}",
            }
        )
    if total_crashes > 0:
        recent_updates.append(
            {
                "icon": "car_crash",
                "tone": "secondary",
                "title": "TxDOT CRIS Crash Export Loaded",
                "subtitle": f"{total_crashes:,} crash records integrated from data/raw",
            }
        )
    else:
        recent_updates.append(
            {
                "icon": "upload_file",
                "tone": "secondary",
                "title": "TxDOT CRIS Optional CSV Ready",
                "subtitle": "Drop data/raw/txdot_cris_denton.csv to overlay crashes",
            }
        )
    if top_corridor:
        recent_updates.append(
            {
                "icon": "warning",
                "tone": "danger",
                "title": f"{top_corridor['corridor']} Hotspot Alert",
                "subtitle": (
                    f"{top_corridor['count']:,} records · Peak {top_corridor['peak_hour']} · "
                    f"{top_corridor['dominant_violation']}"
                ),
            }
        )
    recent_updates.append(
        {
            "icon": "verified",
            "tone": "emerald",
            "title": f"762xx ZIP Coverage Verified ({len(active_zips)} ZIPs)",
            "subtitle": f"Active range {zip_range} · Moving rate {moving_pct}%",
        }
    )

    return {
        "kpis": {
            "total_citations": total_citations,
            "total_crashes": total_crashes,
            "moving_violations": moving_count,
            "moving_violation_pct": moving_pct,
            "top_corridor": top_corridor["corridor"] if top_corridor else "N/A",
            "top_corridor_share": top_corridor["named_share_pct"] if top_corridor else 0.0,
            "top_corridor_total_share": top_corridor["share_pct"] if top_corridor else 0.0,
            "active_762_zips": len(active_zips),
            "zip_range": zip_range,
            "active_corridors_count": len(corridor_rows),
            "hin_roadway_share": HIN_ROADWAY_SHARE_PCT,
            "hin_injury_share": HIN_INJURY_SHARE_PCT,
        },
        "risk_categories": risk_categories,
        "monthly_trends": monthly_trends,
        "peak_hours": peak_hours,
        "peak_summary": {
            "peak_bucket": f"{peak_bucket_start:02d}:00",
            "peak_hour": _format_hour_12(peak_hour_24),
            "peak_window": peak_window_label,
            "peak_bucket_count": bucket_counts[peak_bucket_start],
            "hourly_24": hourly_24,
        },
        "top_zips": [
            {"zip_code": z, "count": c} for z, c in zip_counts.most_common(10)
        ],
        "recent_updates": recent_updates,
        "sources_count": len(runs),
    }


def generate_policy_brief(
    fmt: str = "md", db_path: Path = DB_PATH
) -> tuple[str, str, str]:
    """Generate a live Markdown or CSV Vision Zero Policy Brief from SQLite stats."""
    summary = build_summary_payload(db_path)
    corridors_payload = build_corridors_payload("", db_path)
    corridors = corridors_payload["corridors"]
    kpis = summary["kpis"]

    if fmt.lower() == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "Corridor",
                "ZIP Codes",
                "Dominant Violation",
                "Peak Hour",
                "Citations",
                "TxDOT Crashes",
                "HIN Corridor Share (%)",
                "Total Dataset Share (%)",
            ]
        )
        for row in corridors:
            writer.writerow(
                [
                    row["corridor"],
                    row["zips"],
                    row["dominant_violation"],
                    row["peak_hour"],
                    row["count"],
                    row["crash_count"],
                    row["named_share_pct"],
                    row["share_pct"],
                ]
            )
        return buf.getvalue(), "text/csv; charset=utf-8", "denton_vision_zero_brief.csv"

    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")
    top_lines = "\n".join(
        f"| {r['corridor']} | {r['zips']} | {r['dominant_violation']} | {r['peak_hour']} | {r['count']:,} | {r['named_share_pct']}% |"
        for r in corridors[:8]
    )
    cat_lines = "\n".join(
        f"- **{c['category']}**: {c['count']:,} ({c['pct']}%)"
        for c in summary["risk_categories"]
    )
    zip_lines = ", ".join(
        f"{z['zip_code']} ({z['count']:,})" for z in summary["top_zips"][:6]
    )

    md = f"""# City of Denton Vision Zero — Live Safety & Corridor Policy Brief

Generated: {generated_at}
Data Sources: City of Denton Open Data (`traffic-closed-cases` CKAN API){' + TxDOT CRIS Crash Export' if kpis['total_crashes'] else ''}

## 1. Executive KPIs
- **Total Analyzed Citations:** {kpis['total_citations']:,}
- **High-Risk Moving Violations:** {kpis['moving_violations']:,} ({kpis['moving_violation_pct']}%)
- **Top Corridor Concentration:** {kpis['top_corridor']} ({kpis['top_corridor_share']}% of named corridor volume)
- **Active Denton 762xx ZIP Codes:** {kpis['active_762_zips']} ({kpis['zip_range']})
- **TxDOT CRIS Crash Records Loaded:** {kpis['total_crashes']:,}
- **Vision Zero Benchmark:** Denton's High-Injury Network covers **{kpis['hin_roadway_share']}%** of roadway miles yet concentrates **{kpis['hin_injury_share']}%** of fatal and serious injury crashes.

## 2. Violation Risk Breakdown
{cat_lines}

## 3. Peak Danger Window
- **Peak Citation Window:** {summary['peak_summary']['peak_window']} (single peak hour: {summary['peak_summary']['peak_hour']})
- **Top 762xx ZIP Codes:** {zip_lines or 'N/A'}

## 4. Priority High-Injury Corridor Leaderboard
| Corridor | ZIPs | Dominant Violation | Peak Hour | Records | Named Share |
| --- | --- | --- | --- | ---: | ---: |
{top_lines}

## 5. Recommended Policy Actions
1. **Targeted Enforcement & Signal Timing ({summary['peak_summary']['peak_window']}):** Prioritize speed management and red-light/yield enforcement along **{kpis['top_corridor']}**.
2. **Corridor Complete-Streets Audits:** Focus capital safety improvements on the top 3 corridors representing the majority of named corridor citations.
3. **Ongoing TxDOT CRIS Integration:** Export updated crash CSVs to `data/raw/txdot_cris_denton.csv` for side-by-side fatal/injury validation.
"""
    return md, "text/markdown; charset=utf-8", "denton_vision_zero_policy_brief.md"
