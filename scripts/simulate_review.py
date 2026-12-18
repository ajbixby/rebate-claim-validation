"""Play the analyst: copy the draft and make the edits a reviewer would, so Workflow 2 has something to log.

Run after Workflow 1:  python scripts/simulate_review.py
"""

import shutil
import sys
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
draft = ROOT / "output" / "Broker_Rebate_November_2026_DRAFT.xlsx"
final = ROOT / "output" / "Broker_Rebate_November_2026_FINAL.xlsx"
if not draft.exists():
    sys.exit("Run python run_workflow1.py first.")
shutil.copy(draft, final)
wb = load_workbook(final)

# 1. confirm the match the draft asked about
q = [r[2] for r in wb["Review Checklist"].iter_rows(values_only=True) if r[2] and str(r[2]).startswith("Possible match")]
if q:
    claim = q[0].split("claim '")[1].split("'")[0]
    name = q[0].split("customer '")[1].split("'")[0]
    city, state = q[0].split(f"'{name}' in ")[1].split(" (")[0].split(", ")
    wb["Notes Log"].append([claim, "Redistributor", name, city.upper(), state, "Added by analyst", "Match"])

# 2. explain and decide each flag
ws = wb["Flagged Distributors"]
head = [c.value for c in ws[1]]
col = {h: i for i, h in enumerate(head)}
for row in ws.iter_rows(min_row=2):
    sister, basis = row[col["Sister-Location Evidence"]].value, row[col["Matched To"]].value
    if basis == "No match found" and "GRANITE" in str(row[0].value):
        e, d = "Same branch under the broker's shorthand; match confirmed in Notes Log.", "Supported after match"
    elif basis == "No match found":
        e, d = "No sales under this name. Asked the broker for the branch's account details.", "Hold"
    elif (row[col["Rebate Under Review"]].value or 0) < 20:
        e, d = "A few dollars of rebate. Sales approved paying as claimed.", "Pay as claimed"
    elif sister and "covers it" in sister:
        e, d = "Sister location had spare volume of the short item. Confirmed with Sales.", "Covered by sister location"
    else:
        e, d = "Surplus found in an earlier month this fiscal year.", "Covered by earlier surplus"
    row[col["Explanation (analyst)"]].value = e
    row[col["Decision (analyst)"]].value = d
wb.save(final)
print(f"Wrote {final}")
print(pd.read_excel(final, sheet_name="Flagged Distributors")[["Distributor (as claimed)", "Decision (analyst)"]].to_string(index=False))
