"""Interactive Streamlit dashboard for Denton Vision Zero traffic safety."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from ingest import run_ingest
from model import load_cases, summarize_risk

st.set_page_config(page_title="Denton Vision Zero Explorer", layout="wide")
st.title("Denton Vision Zero — Traffic Safety & Corridor Explorer")
st.caption(
    "Benchmark: Denton's High-Injury Network covers 9.4% of roadway miles yet "
    "accounts for 66.9% of fatal and injury crashes (2019–2023 Vision Zero Action Plan)."
)

if st.sidebar.button("Refresh Latest Denton CSVs"):
    with st.spinner("Downloading latest City of Denton Traffic Closed Cases..."):
        total = run_ingest(limit=2)
    st.sidebar.success(f"Loaded {total:,} records.")

rows = load_cases()
if not rows:
    st.info("No local data loaded yet. Click 'Refresh Latest Denton CSVs' in the sidebar.")
    st.stop()

all_cats = sorted({r["risk_category"] for r in rows})
selected_cats = st.sidebar.multiselect(
    "Risk Categories",
    options=all_cats,
    default=all_cats,
)
filtered = [r for r in rows if r["risk_category"] in selected_cats]
summary = summarize_risk(filtered)

col1, col2, col3 = st.columns(3)
col1.metric("Total Records", f"{len(filtered):,}")
col2.metric(
    "High-Risk Moving Violations",
    f"{sum(1 for r in filtered if r['risk_category'] != 'Other'):,}",
)
col3.metric("Denton ZIP Codes (762xx)", f"{len(summary['by_zip'])}")

c1, c2 = st.columns(2)
with c1:
    st.subheader("Violations by Risk Category")
    fig_cat = px.bar(
        pd.DataFrame(summary["by_category"]),
        x="risk_category",
        y="count",
        color="risk_category",
    )
    st.plotly_chart(fig_cat, use_container_width=True)

with c2:
    st.subheader("Top Denton ZIP Codes (762xx)")
    fig_zip = px.bar(
        pd.DataFrame(summary["by_zip"][:10]),
        x="zip_code",
        y="count",
    )
    st.plotly_chart(fig_zip, use_container_width=True)

st.subheader("Corridor Breakdown")
corridor_df = pd.DataFrame(summary["by_corridor"])
st.dataframe(corridor_df, use_container_width=True)

st.download_button(
    "Download Filtered Summary (CSV)",
    data=corridor_df.to_csv(index=False),
    file_name="denton_vision_zero_summary.csv",
    mime="text/csv",
)
