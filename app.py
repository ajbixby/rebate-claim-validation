"""Upload screen for both workflows.  Run:  streamlit run app.py"""

import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

from rebate_validator import finalize
from rebate_validator.checks import run_checks, write_checks
from rebate_validator.engine import run
from rebate_validator.loader import load
from rebate_validator.workbook import write

ROOT = Path(__file__).parent
SAMPLE = sorted(p for p in (ROOT / "sample_data").iterdir() if p.suffix in (".csv", ".xlsx"))

st.set_page_config(page_title="Rebate Claim Validation", layout="wide")
st.title("Rebate Claim Validation")
st.caption("All data in this demo is invented. A person reviews and approves every figure before any payment.")

tab1, tab2 = st.tabs(["Workflow 1: Build draft", "Workflow 2: Finalize and log"])

with tab1:
    c1, c2 = st.columns([2, 1])
    with c1:
        uploads = st.file_uploader("Broker claim, both sales reports, inclusion/exclusion list, and last month's notes log (any order)",
                                   type=["csv", "xlsx"], accept_multiple_files=True)
        use_sample = st.checkbox("Use the sample month instead", value=not uploads)
    with c2:
        period = st.text_input("Period", "November 2026")
        new_excl = st.text_area("New exclusions this period (optional, one per line)", height=90)

    if st.button("Run Workflow 1", type="primary"):
        files = SAMPLE if use_sample else uploads
        try:
            with st.spinner("Reading files, excluding, matching and validating..."):
                inp, log = load(files, period, new_excl)
                r = run(inp)
                out = Path(tempfile.mkdtemp()) / f"Broker_Rebate_{period.replace(' ', '_')}_DRAFT.xlsx"
                write(inp, r, out)
                checks = run_checks(out, r)
                write_checks(out, checks)
            st.session_state["w1"] = (r, checks, out.read_bytes(), out.name, log)
        except ValueError as e:
            st.error(str(e))

    if "w1" in st.session_state:
        r, checks, data, name, log = st.session_state["w1"]
        m = r.metrics
        with st.expander("Files read"):
            st.write("\n".join(f"- {x}" for x in log))
        k = st.columns(5)
        k[0].metric("Rebate claimed", f"${m['claim_rebate']:,.0f}")
        k[1].metric("After exclusions", f"${m['rebate_after_exclusions']:,.0f}", f"-${m['excluded_rebate']:,.0f}", delta_color="off")
        k[2].metric("Cases supported", f"{m['pct_cases_supported']:.1%}")
        k[3].metric("Under review", f"${m['unvalidated_rebate']:,.0f}")
        k[4].metric("Flagged", f"{m['flagged_distributors']} of {m['distributors']}")

        st.download_button("Download draft workbook", data, file_name=name, type="primary")
        left, right = st.columns(2)
        with left:
            st.subheader("Checks")
            st.dataframe(pd.DataFrame([{"Check": n, "Result": "PASS" if ok else "FAIL", "Detail": d} for n, ok, d in checks]),
                         hide_index=True, use_container_width=True)
        with right:
            st.subheader("Questions for the analyst")
            for q in r.questions:
                st.info(q)
        st.subheader("Flagged distributors")
        f = r.distributors[r.distributors["verdict"] == "Flagged"]
        st.dataframe(f[["distributor", "city", "state", "flag_status", "short_cases", "short_rebate", "short_items",
                        "sister_evidence", "suggested_action"]].rename(columns=lambda c: c.replace("_", " ").title()),
                     hide_index=True, use_container_width=True)
        st.subheader("Excluded before matching")
        st.dataframe(pd.DataFrame([{"Exclusion": k2, "Lines": v["size"], "Rebate": v["sum"]} for k2, v in m["excluded_by_label"].items()]),
                     hide_index=True)

with tab2:
    st.write("Upload the original draft and the reviewed final. The final is read only.")
    d = st.file_uploader("Original draft (from Workflow 1)", type=["xlsx"], key="draft")
    f2 = st.file_uploader("Final reviewed report", type=["xlsx"], key="final")
    prior = st.file_uploader("Last month's notes log (optional)", type=["xlsx"], key="prior")
    p2 = st.text_input("Period (must match the draft)", "November 2026", key="p2")
    notes = st.text_area("Notes for next month's log (optional)")
    if st.button("Run Workflow 2", type="primary", disabled=not (d and f2)):
        tmp = Path(tempfile.mkdtemp())
        paths = {}
        for label, up in (("draft", d), ("final", f2), ("prior", prior)):
            if up:
                paths[label] = tmp / f"{label}.xlsx"
                paths[label].write_bytes(up.getvalue())
        log_path, backup_path, summary = finalize.run(paths["draft"], paths["final"], p2, tmp / "out", paths.get("prior"), notes)
        st.success("\n\n".join(summary))
        st.download_button("Download notes log", log_path.read_bytes(), file_name=log_path.name)
        st.download_button("Download inclusion/exclusion backup", backup_path.read_bytes(), file_name=backup_path.name)
