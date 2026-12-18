"""Workflow 2: turn the analyst-reviewed workbook into backup files and next month's notes log.

Reads the original draft and the final reviewed workbook. Never changes either.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Font

from . import config as C
import re

from .engine import similarity, strip_location
from .workbook import summary_figures

KEY = ["Claim Distributor", "Matched Source"]


def _sheet(path, name) -> pd.DataFrame:
    try:
        return pd.read_excel(path, sheet_name=name)
    except ValueError:
        return pd.DataFrame()


def compare_matches(draft: pd.DataFrame, final: pd.DataFrame) -> tuple[pd.DataFrame, list[dict]]:
    """Every match added, changed or removed by the analyst. Removed becomes 'Do not match'."""
    d = draft.set_index(KEY)
    f = final.set_index(KEY)
    changes, rows = [], []
    for k in f.index.difference(d.index):
        r = f.loc[k]
        rows.append({**dict(zip(KEY, k)), "Matched Name": r["Matched Name"], "Matched City": r["Matched City"],
                     "Matched State": r["Matched State"], "Decision": "Match"})
        changes.append({"Type": "Match added", "Detail": f"{k[0]} -> {k[1]} '{r['Matched Name']}' ({r['Matched City']}, {r['Matched State']})"})
    for k in d.index.intersection(f.index):
        a, b = d.loc[k], f.loc[k]
        if (a["Matched Name"], a["Matched City"]) != (b["Matched Name"], b["Matched City"]):
            rows.append({**dict(zip(KEY, k)), "Matched Name": b["Matched Name"], "Matched City": b["Matched City"],
                         "Matched State": b["Matched State"], "Decision": "Match"})
            changes.append({"Type": "Match changed", "Detail": f"{k[0]}: '{a['Matched Name']}' -> '{b['Matched Name']}'"})
    for k in d.index.difference(f.index):
        r = d.loc[k]
        rows.append({**dict(zip(KEY, k)), "Matched Name": r["Matched Name"], "Matched City": r["Matched City"],
                     "Matched State": r["Matched State"], "Decision": "Do not match"})
        changes.append({"Type": "Match removed", "Detail": f"{k[0]} -> '{r['Matched Name']}' recorded as Do not match"})
    return pd.DataFrame(rows), changes


def _same_branch(a: str, b: str) -> bool:
    """'Parent - City, ST' identities refer to the same branch when city and state agree and the parent names are close."""
    ma, mb = (re.match(r"(.+?) - (.+), (\w\w)$", str(x)) for x in (a, b))
    if not (ma and mb):
        return a == b
    return (ma.group(2).lower(), ma.group(3)) == (mb.group(2).lower(), mb.group(3)) and similarity(ma.group(1), mb.group(1)) >= 0.85


def classify_flags(final_flagged: pd.DataFrame, prior: pd.DataFrame, period: str) -> tuple[pd.DataFrame, list[dict], dict]:
    prior = prior.copy() if not prior.empty else pd.DataFrame(columns=["Distributor", "First Flagged", "Months Flagged", "Last Note"])
    out, changes, counts = [], [], {"new": 0, "recurring": 0, "resolved": 0}
    seen = set()
    for rr in final_flagged.to_dict("records"):
        name, city, state = rr["Distributor (as claimed)"], rr["City"], rr["State"]
        ident = f"{strip_location(name, city, state)} - {city}, {state}"
        parts = [rr.get("Decision (analyst)"), rr.get("Explanation (analyst)")]
        note = ": ".join(str(x) for x in parts if isinstance(x, str) and x.strip()) or "Flagged; no analyst note"
        hit = next((i for i, p in prior["Distributor"].items() if _same_branch(ident, p)), None)
        if hit is not None:
            seen.add(hit)
            p = prior.loc[hit]
            out.append({"Distributor": p["Distributor"], "First Flagged": p["First Flagged"],
                        "Months Flagged": int(p["Months Flagged"]) + 1, "Last Note": note})
            counts["recurring"] += 1
            changes.append({"Type": "Flag recurring", "Detail": f"{p['Distributor']} (claimed as '{name}'): {note}"})
        else:
            out.append({"Distributor": ident, "First Flagged": period, "Months Flagged": 1, "Last Note": note})
            counts["new"] += 1
            changes.append({"Type": "Flag new", "Detail": f"{ident}: {note}"})
    for i, p in prior.iterrows():
        if i not in seen:
            counts["resolved"] += 1
            changes.append({"Type": "Flag resolved", "Detail": f"{p['Distributor']} was not flagged this period"})
    return pd.DataFrame(out), changes, counts


def inclusion_backup(final_path: Path, out_dir: Path, period: str) -> tuple[Path, bool, str]:
    """Copy of the Inclusion-Exclusion Status tab with an INCLUSIONS-ONLY totals block, checked against the report."""
    status = pd.read_excel(final_path, sheet_name="Inclusion-Exclusion Status")
    inc = status[status["Status"] == C.LABEL_INCLUDED]
    total_sales, total_va = round(inc[C.CLAIM["sales"]].sum(), 2), round(inc[C.CLAIM["rebate"]].sum(), 2)
    reported = summary_figures(final_path).get("Rebate after exclusions")
    ok = reported is not None and abs(float(reported) - total_va) < 0.01
    path = out_dir / f"{period.replace(' ', '_')}_Inclusion-Exclusion_List.xlsx"
    status.to_excel(path, index=False, sheet_name="Inclusion-Exclusion List")
    wb = load_workbook(path)
    ws = wb.active
    n = ws.max_row + 2
    ws.cell(n, 1, "INCLUSIONS ONLY").font = Font(bold=True)
    ws.cell(n + 1, 1, "Total Sales"); ws.cell(n + 1, 2, total_sales).number_format = '"$"#,##0.00'
    ws.cell(n + 2, 1, "Total Rebate"); ws.cell(n + 2, 2, total_va).number_format = '"$"#,##0.00'
    ws.cell(n + 3, 1, "Included lines"); ws.cell(n + 3, 2, len(inc))
    wb.save(path)
    return path, ok, f"Inclusions-only rebate {total_va:,.2f} on {len(inc):,} lines; report says {float(reported or 0):,.2f}"


def run(draft_path, final_path, period: str, out_dir: Path, prior_log=None, next_notes: str = "") -> tuple[Path, Path, list[str]]:
    out_dir.mkdir(exist_ok=True)
    prior = {k: _sheet(prior_log, k) for k in ("Manual Matches", "Recurring Flags", "Process Notes", "Change History")} if prior_log else {}

    new_matches, match_changes = compare_matches(_sheet(draft_path, "Notes Log"), _sheet(final_path, "Notes Log"))
    manual = prior.get("Manual Matches", pd.DataFrame())
    if not new_matches.empty:
        new_matches["First Confirmed"] = period
        keep = manual[~manual.set_index(KEY).index.isin(new_matches.set_index(KEY).index)] if not manual.empty else manual
        manual = pd.concat([keep, new_matches], ignore_index=True)

    flags, flag_changes, counts = classify_flags(_sheet(final_path, "Flagged Distributors"), prior.get("Recurring Flags", pd.DataFrame()), period)
    excluded = _sheet(final_path, "Excluded Distributors")
    status = _sheet(final_path, "Inclusion-Exclusion Status")
    excl_cust = status[status["Status"] == C.LABEL_PROGRAM_CUST].groupby(C.CLAIM["customer"], as_index=False) \
        .agg(Lines=(C.CLAIM["rebate"], "size"), Rebate=(C.CLAIM["rebate"], "sum"))
    notes = prior.get("Process Notes", pd.DataFrame(columns=["Note", "Added"]))
    extra = [{"Note": n.strip(), "Added": period} for n in next_notes.split("\n") if n.strip()]
    notes = pd.concat([notes, pd.DataFrame(extra)], ignore_index=True)

    backup_path, backup_ok, backup_detail = inclusion_backup(Path(final_path), out_dir, period)
    history = pd.concat([prior.get("Change History", pd.DataFrame()),
                         pd.DataFrame([{"Period": period, **c} for c in match_changes + flag_changes])], ignore_index=True)

    period_summary = pd.DataFrame(list(summary_figures(final_path).items()), columns=["Figure", "Value"])
    period_summary = pd.concat([period_summary, pd.DataFrame([
        {"Figure": "Matches added or changed", "Value": sum(c["Type"] != "Match removed" for c in match_changes)},
        {"Figure": "Matches removed (Do not match)", "Value": sum(c["Type"] == "Match removed" for c in match_changes)},
        {"Figure": "New flags", "Value": counts["new"]}, {"Figure": "Recurring flags", "Value": counts["recurring"]},
        {"Figure": "Resolved flags", "Value": counts["resolved"]}, {"Figure": "Rebate check", "Value": "PASS" if backup_ok else "FAIL"},
    ])], ignore_index=True)

    log_path = out_dir / f"{period.replace(' ', '_')}_Rebate_Validation_Notes_Log.xlsx"
    with pd.ExcelWriter(log_path) as xw:
        for name, df in [("Manual Matches", manual), ("Recurring Flags", flags), ("Excluded Distributors", excluded),
                         ("Excluded Customers", excl_cust), ("Process Notes", notes), ("Change History", history),
                         ("Period Summary", period_summary)]:
            df.to_excel(xw, sheet_name=name, index=False)

    summary = [
        f"Notes log for {period} written. Upload it as the prior notes log in next month's Workflow 1.",
        f"Matches: {len(match_changes)} analyst changes carried forward ({manual.shape[0]} saved matches in total).",
        f"Flags: {counts['new']} new, {counts['recurring']} recurring, {counts['resolved']} resolved.",
        f"Exclusions: {len(excluded)} excluded distributors, {len(excl_cust)} excluded end customers.",
        f"Rebate check: {'PASS' if backup_ok else 'FAIL'}. {backup_detail}.",
        "Next steps for a person: confirm totals, complete the payment request, and submit for approval.",
    ]
    return log_path, backup_path, summary
