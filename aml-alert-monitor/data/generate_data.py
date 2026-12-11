"""
Generate synthetic AML monitoring data.

Everything here is fake. No real customers, transactions, systems or thresholds.

Creates a DuckDB database (data/aml.duckdb) with four raw tables:
  raw_alerts            daily alert counts by scenario and business unit
  raw_feed_log          daily file arrivals: arrival time, row count, load status
  raw_customers_source  customer records in the "old" source system
  raw_customers_target  customer records in the "new" target system

Planted problems (so the monitor and the agent have something to find):
  - a few alert spikes, some caused by a duplicate file load, one by a real
    genuine activity surge with no data problem
  - late and failed feed loads
  - customers that are missing, duplicated or mismatched between source and target
"""

from datetime import date, datetime, timedelta
from pathlib import Path
import random

import duckdb
import numpy as np
import pandas as pd
from faker import Faker

SEED = 42
DAYS = 180
START = date(2026, 6, 1)
DB_PATH = Path(__file__).parent / "aml.duckdb"

SCENARIOS = {
    "High-Value Wire": 60,
    "Rapid Movement of Funds": 40,
    "Structuring Below Threshold": 25,
    "Watchlist Name Match": 120,
}
BUSINESS_UNITS = ["Retail", "Wealth", "Institutional"]
FEEDS = ["customer_feed", "transaction_feed", "account_feed"]

random.seed(SEED)
np.random.seed(SEED)
fake = Faker()
Faker.seed(SEED)

days = [START + timedelta(days=i) for i in range(DAYS)]

# Planted incidents: (day index, feed, kind)
INCIDENTS = {
    45: ("transaction_feed", "duplicate_load"),   # causes a spike
    99: ("customer_feed", "duplicate_load"),      # causes a spike
    120: ("account_feed", "late"),                # late file, no spike
    150: ("transaction_feed", "failed"),          # failed load, alerts drop
}
REAL_SURGE_DAY = 167  # a genuine surge in wire activity, no data problem


def build_feed_log() -> pd.DataFrame:
    rows = []
    for i, d in enumerate(days):
        for feed in FEEDS:
            base_rows = {"customer_feed": 50_000, "transaction_feed": 400_000, "account_feed": 80_000}[feed]
            row_count = int(base_rows * np.random.normal(1.0, 0.03))
            arrival = datetime.combine(d, datetime.min.time()) + timedelta(hours=2, minutes=random.randint(0, 40))
            status = "success"
            duplicate = False
            if i in INCIDENTS and INCIDENTS[i][0] == feed:
                kind = INCIDENTS[i][1]
                if kind == "duplicate_load":
                    row_count *= 2
                    duplicate = True
                elif kind == "late":
                    arrival += timedelta(hours=6)
                elif kind == "failed":
                    status = "failed"
                    row_count = 0
            rows.append(
                {
                    "load_date": d,
                    "feed_name": feed,
                    "arrival_ts": arrival,
                    "row_count": row_count,
                    "load_status": status,
                    "duplicate_file_flag": duplicate,
                }
            )
    return pd.DataFrame(rows)


def build_alerts() -> pd.DataFrame:
    rows = []
    for i, d in enumerate(days):
        weekday_factor = 0.6 if d.weekday() >= 5 else 1.0
        month_end_factor = 1.15 if d.day >= 28 else 1.0
        for scenario, base in SCENARIOS.items():
            for bu in BUSINESS_UNITS:
                bu_factor = {"Retail": 1.0, "Wealth": 0.5, "Institutional": 0.3}[bu]
                expected = base * bu_factor * weekday_factor * month_end_factor
                count = max(0, int(np.random.poisson(expected)))
                if i in INCIDENTS:
                    feed, kind = INCIDENTS[i]
                    if kind == "duplicate_load":
                        count = int(count * random.uniform(1.8, 2.2))
                    elif kind == "failed" and feed == "transaction_feed" and scenario != "Watchlist Name Match":
                        count = int(count * 0.2)
                if i == REAL_SURGE_DAY and scenario == "High-Value Wire":
                    count = int(count * 2.5)
                rows.append({"alert_date": d, "scenario": scenario, "business_unit": bu, "alert_count": count})
    return pd.DataFrame(rows)


def build_customers() -> tuple[pd.DataFrame, pd.DataFrame]:
    n = 5_000
    source = pd.DataFrame(
        {
            "customer_id": [f"C{100000 + i}" for i in range(n)],
            "full_name": [fake.name() for _ in range(n)],
            "country": [fake.country_code() for _ in range(n)],
            "risk_rating": np.random.choice(["Low", "Medium", "High"], size=n, p=[0.7, 0.25, 0.05]),
            "is_active": np.random.choice([True, False], size=n, p=[0.92, 0.08]),
        }
    )
    target = source.copy()
    # Planted reconciliation issues
    missing = target.sample(40, random_state=SEED).index
    target = target.drop(missing)
    dupes = target.sample(15, random_state=SEED + 1)
    target = pd.concat([target, dupes])
    changed = target.sample(25, random_state=SEED + 2).index
    target.loc[changed, "risk_rating"] = "High"
    return source.reset_index(drop=True), target.reset_index(drop=True)


def main() -> None:
    feed_log = build_feed_log()
    alerts = build_alerts()
    cust_src, cust_tgt = build_customers()

    if DB_PATH.exists():
        DB_PATH.unlink()
    con = duckdb.connect(str(DB_PATH))
    for name, df in {
        "raw_alerts": alerts,
        "raw_feed_log": feed_log,
        "raw_customers_source": cust_src,
        "raw_customers_target": cust_tgt,
    }.items():
        con.register("df", df)
        con.execute(f"CREATE TABLE {name} AS SELECT * FROM df")
        con.unregister("df")
        print(f"{name}: {len(df):,} rows")
    con.close()
    print(f"Saved synthetic data to {DB_PATH}")


if __name__ == "__main__":
    main()
