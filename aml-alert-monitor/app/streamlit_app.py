"""
AML Alert Monitor dashboard. Run:  streamlit run app/streamlit_app.py
All data is synthetic.
"""
from pathlib import Path

import duckdb
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "aml.duckdb"
TICKETS = ROOT / "outputs" / "tickets.csv"

st.set_page_config(page_title="AML Alert Monitor", layout="wide")
st.title("AML Alert Volume Monitor")
st.caption("Synthetic data only. Statistical anomaly detection (rolling 28-day average, 3 standard deviations) with AI-drafted root causes for analyst review.")


@st.cache_data
def q(sql: str) -> pd.DataFrame:
    con = duckdb.connect(str(DB), read_only=True)
    try:
        return con.sql(sql).df()
    finally:
        con.close()


anoms = q("select * from fct_alert_anomalies order by alert_date")
recon = q("select recon_status, count(*) as customers from recon_customers group by 1 order by 2 desc")

c1, c2, c3 = st.columns(3)
c1.metric("Days monitored", anoms["alert_date"].nunique())
c2.metric("Anomalies flagged", int(anoms["anomaly_status"].isin(["spike", "drop"]).sum()))
c3.metric("Customer recon breaks", int(recon.loc[recon["recon_status"] != "match", "customers"].sum()))

st.subheader("Daily alerts against the 3-standard-deviation band")
scenario = st.selectbox("Scenario", sorted(anoms["scenario"].unique()))
view = anoms[anoms["scenario"] == scenario].set_index("alert_date")
st.line_chart(view[["alert_count", "baseline_avg", "upper_band", "lower_band"]])
st.dataframe(view[view["anomaly_status"].isin(["spike", "drop"])].reset_index(), width="stretch")

st.subheader("AI-drafted investigations (pending analyst review)")
if TICKETS.exists():
    tickets = pd.read_csv(TICKETS)
    st.dataframe(tickets[["ticket_id", "alert_date", "likely_cause", "confidence", "recommended_next_step", "status"]], width="stretch")
else:
    st.info("Run `python agent/investigator.py` to create draft tickets.")

st.subheader("Customer source-to-target reconciliation")
st.dataframe(recon, width="stretch")
