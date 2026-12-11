# AML Alert Volume Monitor with an AI Investigator Agent

A small, end-to-end project that monitors daily AML alert volumes, flags unusual spikes and drops, and uses an AI agent to draft a likely root cause for an analyst to review.

> **All data is synthetic**, generated with Python and Faker. Scenario names, thresholds and feeds are generic examples, not taken from any real institution.

## Why this matters

In transaction monitoring, a sudden jump in alerts is often not new risk. It can be a data problem: a file loaded twice, a feed that failed, or a late load. Analysts lose hours working out which. This project shows how to:

1. **Detect** unusual alert volumes with a simple, explainable statistical method.
2. **Reconcile** customer data between a source and a target system.
3. **Investigate** each anomaly with an AI agent that gathers facts with tools and drafts a root cause.
4. **Keep a human in the loop**: every AI draft is a ticket marked `pending_review`. The agent never closes alerts or changes thresholds.

## Architecture

```
Python + Faker          dbt (SQL on DuckDB)                 AI agent                 Streamlit
synthetic data   -->    staging -> marts + tests   -->     tools + reasoning  -->   dashboard
(alerts, feeds,         - rolling 3-SD anomaly bands        - drafts root cause      - charts
 customers)             - source-to-target recon            - human review           - tickets
```

| Layer | Tool | What it does |
|---|---|---|
| Data | Python, Faker, DuckDB | 180 days of alerts across 4 scenarios and 3 business units, feed load logs, 5,000 customers, with planted data incidents |
| Transform | dbt (7 models, 12 data tests) | Cleans raw tables, computes a rolling 28-day average and 3-standard-deviation band with SQL window functions, reconciles customers |
| Agent | Claude API (tool use), offline rule-based fallback | Calls read-only SQL tools (spike details, feed health, business-unit breakdown, calendar) and drafts a root cause with evidence and confidence |
| App | Streamlit | Shows alert trends against the band, flagged anomalies, AI-drafted tickets, reconciliation breaks |

## Results on the synthetic data

The monitor flags anomalies on 5 days and the agent identifies the cause of each:

| Date | What happened | Agent's draft |
|---|---|---|
| 2026-07-16 | Transaction file loaded twice | Duplicate load, high confidence |
| 2026-09-05 | Normal weekend dip | Calendar effect, medium confidence |
| 2026-09-08 | Customer file loaded twice | Duplicate load, high confidence |
| 2026-10-29 | Transaction feed failed | Failed load, high confidence |
| 2026-11-15 | Real surge in wire activity | Possible genuine increase, sent for analyst review |

Reconciliation finds 40 customers missing in the target, 15 duplicates and 24 risk-rating mismatches.

## Run it

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

./run_all.sh                     # data -> dbt build -> agent (offline mode, free)
streamlit run app/streamlit_app.py
```

To let Claude run the investigation instead of the rule-based fallback:

```bash
export ANTHROPIC_API_KEY=your-key       # never commit this
python agent/investigator.py --mode claude
```

## Project structure

```
data/generate_data.py      synthetic data generator (seeded, repeatable)
transform/                 dbt project: staging and mart models, tests
agent/tools.py             read-only SQL tools the agent can call
agent/investigator.py      agent loop, offline fallback, ticket output
app/streamlit_app.py       dashboard
LEARNING.md                notes on the concepts behind each step
```

## What I would add next

- Adjust the baseline for weekends and month-end so normal calendar swings aren't flagged
- Run the pipeline on a schedule with GitHub Actions
- Score the agent's drafts against known causes to measure accuracy
