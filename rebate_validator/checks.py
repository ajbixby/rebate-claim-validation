"""Workflow 1, step 4: one read-only pass of seven checks over the saved workbook.

Failures are reported, not fixed.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import PatternFill

from . import config as C
from .engine import Result
from .workbook import RECOMMENDATION_CELL, summary_figures

TOL = 0.01


def run_checks(path: Path, r: Result) -> list[tuple[str, bool, str]]:
    x = pd.read_excel(path, sheet_name=None)
    m = r.metrics
    status, claim = x["Inclusion-Exclusion Status"], x["Claim (copy)"]
    alld, flagged, dig = x["All Distributors"], x["Flagged Distributors"], x["Dig Deeper"]
    reb = C.CLAIM["rebate"]
    out = []

    inc = status.loc[status["Status"] == C.LABEL_INCLUDED, reb].sum()
    exc = status.loc[status["Status"] != C.LABEL_INCLUDED, reb].sum()
    line_va = max((claim[reb] - claim[C.CLAIM["cases"]] * claim[C.CLAIM["va_unit"]]).abs().max(),
                  (claim[reb] - claim[C.CLAIM["sales"]] * C.REBATE_RATE).abs().max())
    out.append(("1. Rebate tie-out", abs(inc + exc - claim[reb].sum()) < TOL and line_va <= 0.02,
                f"Included {inc:,.2f} + excluded {exc:,.2f} = {inc + exc:,.2f}; claim {claim[reb].sum():,.2f}. "
                f"Every line's total rebate = quantity x rebate per case = {C.REBATE_RATE:.1%} of sales (largest difference {line_va:.2f})."))

    out.append(("2. Row counts", len(status) == len(claim) == m["claim_lines"],
                f"Status tab {len(status):,} rows, claim copy {len(claim):,}, input {m['claim_lines']:,}."))

    ok = (alld["Claimed Cases"].sum() == dig["Broker Cases"].sum() == m["included_cases"]
          and abs(alld["Claimed Rebate"].sum() - m["rebate_after_exclusions"]) < TOL)
    out.append(("3. Totals", ok,
                f"All Distributors {alld['Claimed Cases'].sum():,} cases, Dig Deeper {dig['Broker Cases'].sum():,}, "
                f"included lines {m['included_cases']:,}; rebate {alld['Claimed Rebate'].sum():,.2f} vs {m['rebate_after_exclusions']:,.2f}."))

    n_keys = status.loc[status["Status"] == C.LABEL_INCLUDED, C.CLAIM["distributor"]].nunique()
    ok = len(alld) == len(dig) == n_keys == (alld["Verdict"] == "Supported").sum() + (alld["Verdict"] == "Flagged").sum()
    out.append(("4. Distributor counts", ok, f"{len(alld)} on All Distributors, {len(dig)} on Dig Deeper, {n_keys} distinct included distributors."))

    a = set(alld.loc[alld["Verdict"] == "Flagged", "Distributor (as claimed)"])
    b = set(flagged["Distributor (as claimed)"])
    c = set(dig.loc[dig["Verdict"] == "Flagged", "Broker Distributor"])
    out.append(("5. Flagged list", a == b == c, f"{len(b)} on Flagged Distributors, {len(a)} on All Distributors, {len(c)} on Dig Deeper."))

    blanks = int(status["Status"].isna().sum() + alld["Verdict"].isna().sum() + dig["Names Confirmed"].isna().sum())
    out.append(("6. No blank statuses", blanks == 0, f"{blanks} blank statuses, verdicts or match confirmations."))

    fig = summary_figures(path)
    expect = {"Rebate claimed": claim[reb].sum(), "Rebate after exclusions": inc, "Cases supported": alld["Supported Cases"].sum(),
              "Cases unsupported": alld["Short Cases"].sum(), "Rebate under review": alld["Rebate Under Review"].sum()}
    bad = [k for k, v in expect.items() if k not in fig or abs(float(fig[k]) - float(v)) > TOL]
    n_rows = sum(1 for _ in [f for f in flagged["Distributor (as claimed)"]])
    out.append(("7. Summary agreement", not bad,
                f"Executive Summary figures match the tabs ({n_rows} flagged distributors listed)." if not bad else f"Mismatch: {', '.join(bad)}"))
    return out


def write_checks(path: Path, checks: list[tuple[str, bool, str]]) -> None:
    wb = load_workbook(path)
    ws = wb["Review Checklist"]
    for i, (name, ok, detail) in enumerate(checks, start=2):
        ws.insert_rows(i)
        ws.cell(i, 1, name)
        c = ws.cell(i, 2, "PASS" if ok else "FAIL")
        c.fill = PatternFill("solid", fgColor="E6F4EA" if ok else "FCE4E4")
        ws.cell(i, 3, detail)
    failed = [n for n, ok, _ in checks if not ok]
    cell = wb["Executive Summary"][RECOMMENDATION_CELL]
    if failed:
        cell.value = f"Do not approve yet: {len(failed)} workbook check(s) failed ({', '.join(failed)}). See Review Checklist."
    else:
        cell.value = f"{cell.value} All seven workbook checks passed."
    wb.save(path)
