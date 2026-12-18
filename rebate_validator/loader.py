"""Read the uploads and work out which file is which from its columns, not its filename."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import config as C
from .engine import Inputs, rename

SIGNATURES = {
    "claim": {C.CLAIM["distributor"], C.CLAIM["customer"], C.CLAIM["rebate"]},
    "redist": {C.REDIST["account_name"], C.REDIST["product"], C.REDIST["cases"]},
    "erp": {C.ERP["account_name"], C.ERP["parent"], C.ERP["cases"]},
}


def _read(path) -> dict[str, pd.DataFrame]:
    """Return every sheet of a file (a CSV is one sheet)."""
    name = getattr(path, "name", str(path)).lower()
    if name.endswith(".csv"):
        return {"csv": pd.read_csv(path, dtype={C.REDIST["zip"]: str, C.CLAIM["cust_zip"]: str})}
    return pd.read_excel(path, sheet_name=None)


def identify(sheets: dict[str, pd.DataFrame]) -> str | None:
    if {"Distributors", "End Customers"} <= set(sheets):
        return "exclusions"
    if "Manual Matches" in sheets:
        return "notes_log"
    first = next(iter(sheets.values()))
    cols = set(first.columns)
    for kind, sig in SIGNATURES.items():
        if sig <= cols:
            return kind
    return None


def load(paths, period: str, new_exclusions: str = "") -> tuple[Inputs, list[str]]:
    """paths: file paths or uploaded file objects, in any order."""
    found, log = {}, []
    for p in paths:
        sheets = _read(p)
        kind = identify(sheets)
        label = getattr(p, "name", Path(str(p)).name)
        if kind is None:
            log.append(f"Could not identify {label}; skipped.")
            continue
        if kind == "claim" and len(sheets) > 1:  # one sheet per month: stack them
            found[kind] = pd.concat(sheets.values(), ignore_index=True)
        else:
            found[kind] = sheets if kind in ("exclusions", "notes_log") else next(iter(sheets.values()))
        log.append(f"{label}: read as {kind.replace('_', ' ')}")

    missing = [k for k in ("claim", "redist", "erp", "exclusions") if k not in found]
    if missing:
        raise ValueError(f"Missing required file(s): {', '.join(missing)}")

    notes = found.get("notes_log", {})
    inp = Inputs(
        period=period,
        claim=rename(found["claim"], C.CLAIM),
        redist=rename(found["redist"], C.REDIST),
        erp=rename(found["erp"], C.ERP),
        excl_dist=rename(found["exclusions"]["Distributors"], C.EXCL_DIST),
        excl_cust=rename(found["exclusions"]["End Customers"], C.EXCL_CUST),
        manual_matches=notes.get("Manual Matches", pd.DataFrame()),
        recurring_flags=notes.get("Recurring Flags", pd.DataFrame()),
        new_exclusions=[x.strip() for x in new_exclusions.split("\n") if x.strip()],
    )
    # neither sales report has an account number: a branch is its name plus ship-to city and state
    for df in (inp.redist, inp.erp):
        df["account"] = df["account_name"].astype(str) + "|" + df["city"].astype(str).str.title() + "|" + df["state"].astype(str)
    if "notes_log" not in found:
        log.append("No prior notes log: treated as the first month.")
    return inp, log
