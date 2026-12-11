"""
Tools the investigator agent can call.

In agentic AI, a "tool" is just a function the model is allowed to use.
The model decides WHICH tool to call and with WHAT inputs; your code runs it
and hands the result back. Each tool here is a read-only SQL query, so the
agent can look at data but can never change it.
"""

from datetime import date
from pathlib import Path

import duckdb

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "aml.duckdb"


def _query(sql: str, params: list | None = None) -> list[dict]:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        cur = con.execute(sql, params or [])
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]
    finally:
        con.close()


def _clean(rows: list[dict]) -> list[dict]:
    """Make values JSON-friendly (dates to strings, numbers to float/int)."""
    out = []
    for r in rows:
        out.append({k: (str(v) if not isinstance(v, (int, float, bool, type(None))) else v) for k, v in r.items()})
    return out


def list_anomalies() -> list[dict]:
    """All days and scenarios flagged as a spike or a drop."""
    return _clean(_query(
        """
        select alert_date, scenario, alert_count, baseline_avg, upper_band, lower_band, z_score, anomaly_status
        from fct_alert_anomalies
        where anomaly_status in ('spike', 'drop')
        order by alert_date, scenario
        """
    ))


def get_spike_details(alert_date: str) -> list[dict]:
    """Every scenario's count, baseline and status on one day."""
    return _clean(_query(
        """
        select scenario, alert_count, baseline_avg, upper_band, z_score, anomaly_status
        from fct_alert_anomalies where alert_date = ?
        order by scenario
        """,
        [alert_date],
    ))


def get_feed_health(alert_date: str) -> list[dict]:
    """Each feed on that day compared with its usual (28-day average) row count."""
    return _clean(_query(
        """
        with hist as (
            select feed_name, avg(row_count) as usual_rows
            from stg_feed_log
            where load_date between cast(? as date) - interval 28 day and cast(? as date) - interval 1 day
              and load_status = 'success'
            group by 1
        )
        select f.feed_name, f.load_status, f.is_late, f.duplicate_file_flag,
               f.row_count, round(h.usual_rows) as usual_rows,
               round(f.row_count / nullif(h.usual_rows, 0), 2) as row_ratio
        from stg_feed_log f left join hist h using (feed_name)
        where f.load_date = cast(? as date)
        order by f.feed_name
        """,
        [alert_date, alert_date, alert_date],
    ))


def get_business_unit_breakdown(alert_date: str, scenario: str) -> list[dict]:
    """Alert counts by business unit for one scenario on one day."""
    return _clean(_query(
        """
        select business_unit, alert_count from stg_alerts
        where alert_date = cast(? as date) and scenario = ?
        order by alert_count desc
        """,
        [alert_date, scenario],
    ))


def get_calendar_context(alert_date: str) -> dict:
    """Weekend and month-end flags, which explain many normal swings."""
    d = date.fromisoformat(alert_date)
    return {
        "date": alert_date,
        "weekday": d.strftime("%A"),
        "is_weekend": d.weekday() >= 5,
        "is_month_end_window": d.day >= 28,
    }


# Descriptions the AI model sees, so it knows what each tool does.
TOOL_SPECS = [
    {
        "name": "get_spike_details",
        "description": "Get every scenario's alert count, rolling baseline, upper band, z-score and anomaly status for one date.",
        "input_schema": {"type": "object", "properties": {"alert_date": {"type": "string", "description": "YYYY-MM-DD"}}, "required": ["alert_date"]},
    },
    {
        "name": "get_feed_health",
        "description": "Get each source feed's load status, lateness, duplicate-file flag and row count versus its usual row count for one date.",
        "input_schema": {"type": "object", "properties": {"alert_date": {"type": "string", "description": "YYYY-MM-DD"}}, "required": ["alert_date"]},
    },
    {
        "name": "get_business_unit_breakdown",
        "description": "Get alert counts by business unit for one scenario on one date.",
        "input_schema": {
            "type": "object",
            "properties": {"alert_date": {"type": "string"}, "scenario": {"type": "string"}},
            "required": ["alert_date", "scenario"],
        },
    },
    {
        "name": "get_calendar_context",
        "description": "Get weekday, weekend and month-end flags for a date.",
        "input_schema": {"type": "object", "properties": {"alert_date": {"type": "string"}}, "required": ["alert_date"]},
    },
]

TOOL_FUNCTIONS = {
    "get_spike_details": get_spike_details,
    "get_feed_health": get_feed_health,
    "get_business_unit_breakdown": get_business_unit_breakdown,
    "get_calendar_context": get_calendar_context,
}
