"""
Spike investigator agent.

For each anomaly day, the agent investigates with tools and writes a DRAFT
root cause for a human analyst to review. It never closes tickets or changes
thresholds: a person always makes the final call (human in the loop).

Two modes:
  offline (default, free): a rule-based investigator that calls the same tools
                           in a fixed order. Good for learning and demos.
  claude  (needs an API key): Claude decides which tools to call, in what order,
                           and writes the draft. This is the agentic version.

Run:
  python agent/investigator.py               # offline mode
  python agent/investigator.py --mode claude # needs ANTHROPIC_API_KEY set
"""

import argparse
import csv
import json
import os
from pathlib import Path

from tools import TOOL_FUNCTIONS, TOOL_SPECS, get_calendar_context, get_feed_health, get_spike_details, list_anomalies

OUT_DIR = Path(__file__).resolve().parent.parent / "outputs"
MAX_STEPS = 8  # guardrail: the agent can't loop forever

SYSTEM_PROMPT = """You are an AML operations analyst assistant investigating a spike or drop in daily alert volumes.
Use the tools to gather facts. Rules:
- Use only facts returned by the tools. Never guess or invent data.
- Check feed health and calendar context before blaming a real change in customer activity.
- Give the single most likely cause with the facts that support it, plus one alternative.
- State confidence as high, medium or low. Say "unknown" if the facts don't point to a cause.
- You draft; a human analyst decides. Never recommend closing alerts or changing thresholds without review.
When finished, reply with ONLY a JSON object with keys:
likely_cause, evidence (list of short strings), alternative_cause, confidence, recommended_next_step."""


def investigate_offline(alert_date: str) -> dict:
    """Deterministic 'agent': same tools, fixed plan, simple rules."""
    spikes = get_spike_details(alert_date)
    feeds = get_feed_health(alert_date)
    cal = get_calendar_context(alert_date)
    flagged = [s for s in spikes if s["anomaly_status"] in ("spike", "drop")]
    evidence = [f"{s['scenario']}: {s['alert_count']} alerts vs baseline {s['baseline_avg']} ({s['anomaly_status']})" for s in flagged]

    dup = [f for f in feeds if f["duplicate_file_flag"] or (f["row_ratio"] or 0) > 1.6]
    failed = [f for f in feeds if f["load_status"] == "failed"]
    late = [f for f in feeds if f["is_late"]]

    if dup:
        f = dup[0]
        evidence.append(f"{f['feed_name']} loaded {f['row_count']:,} rows vs usual {f['usual_rows']:,.0f} (ratio {f['row_ratio']})")
        return {
            "likely_cause": f"Duplicate load of {f['feed_name']} inflated alert volumes",
            "evidence": evidence,
            "alternative_cause": "Genuine increase in customer activity",
            "confidence": "high",
            "recommended_next_step": f"Confirm the duplicate file for {f['feed_name']}, remove it, and re-run the alert job",
        }
    if failed:
        f = failed[0]
        evidence.append(f"{f['feed_name']} load status: failed (0 rows)")
        return {
            "likely_cause": f"Failed load of {f['feed_name']} suppressed alerts",
            "evidence": evidence,
            "alternative_cause": "Genuine drop in activity",
            "confidence": "high",
            "recommended_next_step": f"Fetch the {f['feed_name']} file from the source if available and re-trigger the load",
        }
    is_spike = any(s["anomaly_status"] == "spike" for s in flagged)
    if is_spike and not late:
        evidence.append("All feeds loaded on time with usual row counts")
        return {
            "likely_cause": "Possible genuine increase in activity; no data problem found",
            "evidence": evidence,
            "alternative_cause": "Scenario or reference-data change not visible in feed logs",
            "confidence": "medium",
            "recommended_next_step": "Analyst to review a sample of the alerts to confirm the activity is real",
        }
    if cal["is_weekend"] or cal["is_month_end_window"]:
        evidence.append(f"Calendar: {cal['weekday']}, weekend={cal['is_weekend']}, month-end={cal['is_month_end_window']}")
        return {
            "likely_cause": "Normal calendar effect (weekend or month-end), no data problem found",
            "evidence": evidence + ["All feeds loaded successfully with usual row counts"],
            "alternative_cause": "Real change in customer behavior",
            "confidence": "medium",
            "recommended_next_step": "Review a sample of alerts; consider adding calendar adjustments to the baseline",
        }
    if late:
        evidence.append(f"Late feed: {late[0]['feed_name']}")
    return {
        "likely_cause": "unknown",
        "evidence": evidence + ["No feed failures, duplicates or calendar effects found"],
        "alternative_cause": "Real change in customer activity or a scenario configuration change",
        "confidence": "low",
        "recommended_next_step": "Escalate to an analyst for manual review",
    }


def investigate_with_claude(alert_date: str) -> dict:
    """Agentic loop: Claude picks tools until it has enough facts, then answers."""
    import anthropic  # imported here so offline mode needs no API key

    client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment
    model = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5")
    messages = [{"role": "user", "content": f"Investigate the alert anomaly on {alert_date}."}]

    for _ in range(MAX_STEPS):
        resp = client.messages.create(model=model, max_tokens=1500, system=SYSTEM_PROMPT, tools=TOOL_SPECS, messages=messages)
        messages.append({"role": "assistant", "content": resp.content})

        if resp.stop_reason != "tool_use":
            text = "".join(b.text for b in resp.content if b.type == "text").strip()
            start, end = text.find("{"), text.rfind("}")
            return json.loads(text[start : end + 1])

        results = []
        for block in resp.content:
            if block.type == "tool_use":
                fn = TOOL_FUNCTIONS[block.name]
                output = fn(**block.input)
                print(f"  agent called {block.name}({block.input})")
                results.append({"type": "tool_result", "tool_use_id": block.id, "content": json.dumps(output)})
        messages.append({"role": "user", "content": results})

    return {"likely_cause": "unknown", "evidence": ["Agent hit the step limit"], "alternative_cause": "", "confidence": "low",
            "recommended_next_step": "Escalate to an analyst"}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["offline", "claude"], default="offline")
    args = parser.parse_args()

    dates = sorted({a["alert_date"] for a in list_anomalies()})
    OUT_DIR.mkdir(exist_ok=True)
    tickets = []
    report = ["# Spike investigations (AI drafts, pending analyst review)\n"]

    for i, d in enumerate(dates, start=1):
        print(f"Investigating {d} ({args.mode} mode)")
        draft = investigate_offline(d) if args.mode == "offline" else investigate_with_claude(d)
        ticket_id = f"INC{1000 + i}"
        tickets.append({"ticket_id": ticket_id, "alert_date": d, "status": "pending_review", **{k: (json.dumps(v) if isinstance(v, list) else v) for k, v in draft.items()}})
        report.append(f"## {ticket_id} | {d}\n")
        report.append(f"**Likely cause:** {draft['likely_cause']}  \n**Confidence:** {draft['confidence']}  \n**Alternative:** {draft['alternative_cause']}  \n**Next step:** {draft['recommended_next_step']}\n")
        report.append("**Evidence:**\n" + "\n".join(f"- {e}" for e in draft["evidence"]) + "\n")

    with open(OUT_DIR / "tickets.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(tickets[0].keys()))
        writer.writeheader()
        writer.writerows(tickets)
    (OUT_DIR / "investigations.md").write_text("\n".join(report))
    print(f"Wrote {len(tickets)} draft tickets to {OUT_DIR}")


if __name__ == "__main__":
    main()
