"""Workflow 1, step 3: write the draft validation workbook."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from . import config as C
from .engine import Inputs, Result

NAVY, GREY = "1F3A5F", "5F6B7A"
HEADER_FILL = PatternFill("solid", fgColor=NAVY)
TILE_FILL = PatternFill("solid", fgColor="EEF3F8")
FLAG_FILL = PatternFill("solid", fgColor="FCE4E4")
OK_FILL = PatternFill("solid", fgColor="E6F4EA")
NOTE_FILL = PatternFill("solid", fgColor="FFF4D6")
MONEY, PCT, INT = '"$"#,##0.00', "0.0%", "#,##0"
THIN = Side(style="thin", color="C9D3DE")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP = Alignment(wrap_text=True, vertical="top")
RECOMMENDATION_CELL = "A10"
DERIVED = {"dist_city": "Distributor City (derived)", "dist_state": "Distributor State (derived)", "location_basis": "Location Basis"}


def money(x: float) -> str:
    return f"${x:,.2f}"


# ---------- tables ----------

def _match_check(m) -> str:
    if m is None:
        return ""
    if m["method"].startswith("Notes log"):
        return "Confirmed by analyst (notes log)"
    if m["method"].startswith("Exact"):
        return "Exact name, same city/state"
    if m["score"] >= 0.999:
        return "Shortened name, same city/state"
    return f"Close name ({m['score']:.0%}), same city/state"


def dig_deeper(r: Result, questions: list[str]) -> pd.DataFrame:
    """One line per distributor: broker name and cases beside each sales source's name, cases and location."""
    det = r.detail.groupby("dist_key").agg(redist=("redist_cases", "sum"), erp_used=("erp_used", "sum"))
    mt = r.matches[r.matches["account"].notna()]
    shorts = r.detail[r.detail["short_cases"] > 0]
    rows = []
    for v in r.distributors.itertuples():
        def src(s):
            x = mt[(mt["dist_key"] == v.dist_key) & (mt["source"] == s)]
            return x.iloc[0] if len(x) else None
        rd, er = src("Redistributor"), src("ERP")
        erp_used = int(det.at[v.dist_key, "erp_used"])
        show_erp = er is not None and (erp_used > 0 or rd is None)
        used = [m for m in (rd, er if show_erp else None) if m is not None]
        if not used:
            confirmed = "No match"
        elif any(m["method"].startswith("Fuzzy") and m["score"] < 0.999 for m in used):
            confirmed = "Review"
        else:
            confirmed = "Yes"

        s = shorts[shorts["dist_key"] == v.dist_key]
        if not used:
            hint = " A possible match is listed in the Review Checklist." if any(v.distributor in q for q in questions) else ""
            comment = "No matching sales found under this name and location." + hint
        elif s.empty:
            comment = "Fully supported."
        else:
            comment = "Short on " + ", ".join(f"{x.product} ({x.short_cases} of {x.claimed_cases})" for x in s.itertuples()) + \
                      ". Check sister locations and earlier months for these products."
        rows.append({
            "Broker Distributor": v.distributor,
            "Broker Cases": v.claimed_cases,
            "Redistributor Name": rd["account_name"] if rd is not None else "",
            "Redistributor Cases": int(det.at[v.dist_key, "redist"]) if rd is not None else None,
            "Redistributor City, State": ", ".join(rd["account"].split("|")[1:]) if rd is not None else "",
            "ERP Name": er["account_name"] if show_erp else "",
            "ERP Cases Used": erp_used if show_erp else None,
            "ERP City, State": ", ".join(er["account"].split("|")[1:]) if show_erp else "",
            "Redistributor Match": _match_check(rd),
            "ERP Match": _match_check(er) if show_erp else "",
            "Names Confirmed": confirmed,
            "Supported Cases": v.supported_cases,
            "Short Cases": v.short_cases,
            "Verdict": v.verdict,
            "Comments": comment,
        })
    out = pd.DataFrame(rows)
    for c in ("Redistributor Cases", "ERP Cases Used"):
        out[c] = out[c].astype("Int64")
    out["_o"] = out["Verdict"].map({"Flagged": 0, "Supported": 1})
    return out.sort_values(["_o", "Broker Distributor"]).drop(columns="_o")


def build_tables(inp: Inputs, r: Result) -> dict[str, pd.DataFrame]:
    d = r.distributors
    flagged = d[d["verdict"] == "Flagged"]
    dist_cols = {
        "distributor": "Distributor (as claimed)", "city": "City", "state": "State", "location_basis": "Location Basis",
        "verdict": "Verdict", "flag_status": "Flag Status", "lines": "Lines", "claimed_cases": "Claimed Cases",
        "supported_cases": "Supported Cases", "short_cases": "Short Cases", "pct_supported": "% Supported",
        "claimed_rebate": "Claimed Rebate", "short_rebate": "Rebate Under Review", "matched_to": "Matched To",
    }
    all_dist = d[list(dist_cols)].rename(columns=dist_cols)
    flag_tab = flagged[list(dist_cols) + ["short_items", "sister_evidence", "suggested_action"]].rename(
        columns={**dist_cols, "short_items": "Short Items", "sister_evidence": "Sister-Location Evidence",
                 "suggested_action": "Suggested Action"})
    flag_tab["Explanation (analyst)"] = ""
    flag_tab["Decision (analyst)"] = ""

    det_cols = {"dist_key": "Distributor | Location", "product": "Product", "claimed_cases": "Claimed Cases",
                "redist_cases": "Redistributor Cases", "erp_cases": "ERP Cases", "redist_used": "Used: Redistributor",
                "erp_used": "Used: ERP Top-Up", "supported_cases": "Supported Cases", "short_cases": "Short Cases",
                "evidence": "Evidence", "claimed_rebate": "Claimed Rebate", "short_rebate": "Rebate Under Review"}
    detail = r.detail[list(det_cols)].rename(columns=det_cols)

    status = r.lines.rename(columns={v: C.CLAIM[v] for v in C.CLAIM if v in r.lines.columns})
    status = status.rename(columns={"status": "Status", **DERIVED}).drop(columns=["dist_key", "included"])
    supported_keys = set(d.loc[d["verdict"] == "Supported", "dist_key"])
    supported_lines = r.lines[r.lines["included"] & r.lines["dist_key"].isin(supported_keys)] \
        .drop(columns=["dist_key", "included", "status"]).rename(columns={**C.CLAIM, **DERIVED})

    excl = r.lines[~r.lines["included"]].groupby(["distributor", "dist_city", "dist_state", "status"], as_index=False) \
        .agg(lines=("rebate", "size"), cases=("cases", "sum"), rebate=("rebate", "sum")) \
        .rename(columns={"distributor": "Distributor (as claimed)", "dist_city": "City", "dist_state": "State",
                         "status": "Exclusion", "lines": "Lines", "cases": "Cases", "rebate": "Rebate Excluded"}) \
        .sort_values("Rebate Excluded", ascending=False)

    used = r.matches[r.matches["account"].notna()].merge(r.lines.drop_duplicates("dist_key")[["dist_key", "distributor"]], on="dist_key")
    notes = pd.DataFrame({
        "Claim Distributor": used["distributor"], "Matched Source": used["source"], "Matched Name": used["account_name"],
        "Matched City": used["account"].str.split("|").str[1], "Matched State": used["account"].str.split("|").str[2],
        "Method": used["method"], "Decision": "Match",
    })

    return {
        "Flagged Distributors": flag_tab,
        "Dig Deeper": dig_deeper(r, r.questions),
        "All Distributors": all_dist,
        "Product Comparison": detail,
        "Supported Claims": supported_lines,
        "Inclusion-Exclusion Status": status,
        "Excluded Distributors": excl,
        "Claim (copy)": inp.claim.rename(columns=C.CLAIM),
        "Redistributor Sales (copy)": inp.redist.drop(columns="account").rename(columns=C.REDIST),
        "ERP Sales (copy)": inp.erp.drop(columns="account").rename(columns=C.ERP),
        "Notes Log": notes,
    }


READ_ME = [
    ("What this is", "A draft validation of the broker's monthly rebate claim. Nothing here is final until an analyst reviews it."),
    ("Start here", "Executive Summary, then Review Checklist (checks, questions, matches to confirm), then Flagged Distributors."),
    ("Flagged Distributors", "Any distributor short on any product, even one case. Fill in Explanation and Decision."),
    ("Dig Deeper", "One line per distributor: the broker's name and cases beside the redistributor's and ERP's name, cases and "
                   "location, how each name was matched, and which products are short."),
    ("All Distributors", "Every included distributor, its verdict and what it was matched to."),
    ("Product Comparison", "Claim side by side with redistributor and ERP sales, for every distributor and product."),
    ("Supported Claims", "Claim lines for fully supported distributors."),
    ("Inclusion-Exclusion Status", "Every claim line with its status. Included + excluded = the full claim."),
    ("Excluded Distributors", "What was excluded and why, before any matching."),
    ("Copies", "Plain copies of the claim and both sales reports, for manual checking."),
    ("Notes Log", "Matches used this month. Workflow 2 compares this with your edits to build next month's log."),
    ("How coverage works", "Redistributor sales first; ERP direct sales top up only what is still short. "
                           "Supported = min(claimed, redistributor + ERP) per product, so a surplus on one product never covers a shortage on another."),
    ("Matching order", "Notes-log matches, then exact name + city/state, then close name confirmed by city/state. "
                       "Weaker matches are listed as questions and not used until a person confirms them."),
]


# ---------- executive summary ----------

def recommendation(m: dict, n_questions: int) -> str:
    share = m["unvalidated_rebate"] / m["rebate_after_exclusions"] if m["rebate_after_exclusions"] else 0
    text = (
        f"The broker claimed {money(m['claim_rebate'])}. After excluding {money(m['excluded_rebate'])} for distributors and end "
        f"customers already covered by other programs, the rebate is {money(m['rebate_after_exclusions'])}. "
        f"{m['pct_cases_supported']:.1%} of claimed cases are supported by redistributor and ERP sales, checked product by product. "
        f"{m['short_cases']:,} cases ({money(m['unvalidated_rebate'])}, {share:.1%} of the rebate) are not yet supported, across "
        f"{m['flagged_distributors']} distributors listed below with next steps. "
        f"Recommendation: approve {money(m['rebate_after_exclusions'])}. Short cases are resolved through sister locations or "
        "earlier-month surplus, or paid as claimed with Sales approval when the amount is small."
    )
    if n_questions:
        text += f" Answer the {n_questions} open question{'s' if n_questions > 1 else ''} in the Review Checklist first."
    return text


def _put(ws, ref, value, *, bold=False, size=11, color=None, fill=None, fmt=None, align=None, border=False):
    c = ws[ref]
    c.value = value
    c.font = Font(bold=bold, size=size, color=color)
    if fill:
        c.fill = fill
    if fmt:
        c.number_format = fmt
    if align:
        c.alignment = align
    if border:
        c.border = BOX
    return c


def _section(ws, row, title):
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=8)
    c = ws.cell(row, 1, title)
    c.font = Font(bold=True, size=12, color="FFFFFF")
    c.fill = HEADER_FILL
    c.alignment = Alignment(vertical="center", indent=1)
    ws.row_dimensions[row].height = 20


def _merge_put(ws, row, c1, c2, value, **kw):
    if c2 > c1:
        ws.merge_cells(start_row=row, start_column=c1, end_row=row, end_column=c2)
    for col in range(c1, c2 + 1):
        ws.cell(row, col).border = BOX
        if kw.get("fill"):
            ws.cell(row, col).fill = kw["fill"]
    return _put(ws, f"{get_column_letter(c1)}{row}", value, **kw)


def executive_summary(ws, m: dict, r: Result) -> None:
    for col in range(1, 9):
        ws.column_dimensions[get_column_letter(col)].width = 17
    ws.sheet_view.showGridLines = False

    ws.merge_cells("A1:H1")
    _put(ws, "A1", f"Broker Rebate Validation: {m['period']}", bold=True, size=18, color=NAVY)
    ws.merge_cells("A2:H2")
    _put(ws, "A2", f"Draft for analyst review, prepared {date.today():%B %-d, %Y}. A person approves every figure before payment.",
         color=GREY, size=10)

    tiles = [
        ("Rebate amount", m["rebate_after_exclusions"], MONEY, f"after exclusions, of {money(m['claim_rebate'])} claimed"),
        ("Cases supported", m["pct_cases_supported"], PCT, f"{m['supported_cases']:,} of {m['included_cases']:,} cases"),
        ("Unsupported cases", m["short_cases"], INT, f"{money(m['unvalidated_rebate'])} under review"),
        ("Flagged distributors", m["flagged_distributors"], INT, f"of {m['distributors']} validated"),
    ]
    center = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for i, (label, value, fmt, sub) in enumerate(tiles):
        c1, c2 = 1 + 2 * i, 2 + 2 * i
        for row in (4, 5, 6):
            ws.merge_cells(start_row=row, start_column=c1, end_row=row, end_column=c2)
            for col in (c1, c2):
                ws.cell(row, col).fill = TILE_FILL
        _put(ws, f"{get_column_letter(c1)}4", label, bold=True, color=GREY, size=10, align=center)
        _put(ws, f"{get_column_letter(c1)}5", value, bold=True, size=20, color=NAVY, fmt=fmt, align=center)
        _put(ws, f"{get_column_letter(c1)}6", sub, color=GREY, size=9, align=center)
    ws.row_dimensions[5].height = 34
    ws.row_dimensions[6].height = 26

    _section(ws, 8, "Recommendation")
    ws.merge_cells("A10:H13")
    _put(ws, RECOMMENDATION_CELL, recommendation(m, len(r.questions)), align=WRAP)
    for row in range(10, 14):
        ws.row_dimensions[row].height = 22

    _section(ws, 15, "Rebate and cases")
    _merge_put(ws, 16, 1, 2, "Rebate", bold=True, fill=TILE_FILL)
    _merge_put(ws, 16, 3, 3, "Amount", bold=True, fill=TILE_FILL)
    _merge_put(ws, 16, 5, 6, "Cases", bold=True, fill=TILE_FILL)
    _merge_put(ws, 16, 7, 7, "Count", bold=True, fill=TILE_FILL)
    rebate_rows = [("Rebate claimed", m["claim_rebate"]), ("Rebate excluded", m["excluded_rebate"]),
                   ("Rebate after exclusions", m["rebate_after_exclusions"]), ("Validated rebate", m["validated_rebate"]),
                   ("Rebate under review", m["unvalidated_rebate"])]
    case_rows = [("Cases claimed (after exclusions)", m["included_cases"], INT), ("Cases supported", m["supported_cases"], INT),
                 ("Cases unsupported", m["short_cases"], INT), ("Share supported", m["pct_cases_supported"], PCT)]
    for i, (label, value) in enumerate(rebate_rows, start=17):
        key = label == "Rebate after exclusions"
        _merge_put(ws, i, 1, 2, label, bold=key)
        _merge_put(ws, i, 3, 3, value, fmt=MONEY, bold=key)
    for i, (label, value, fmt) in enumerate(case_rows, start=17):
        _merge_put(ws, i, 5, 6, label)
        _merge_put(ws, i, 7, 7, value, fmt=fmt)

    row = 23
    _section(ws, row, "Excluded before matching")
    row += 1
    _merge_put(ws, row, 1, 4, "Reason", bold=True, fill=TILE_FILL)
    _merge_put(ws, row, 5, 5, "Lines", bold=True, fill=TILE_FILL)
    _merge_put(ws, row, 6, 6, "Rebate", bold=True, fill=TILE_FILL)
    for label, v in sorted(m["excluded_by_label"].items(), key=lambda kv: -kv[1]["sum"]):
        row += 1
        nice = label.replace("Excluded (provisional): ", "Provisional: ").replace("Excluded: ", "")
        _merge_put(ws, row, 1, 4, nice[0].upper() + nice[1:])
        _merge_put(ws, row, 5, 5, v["size"], fmt=INT)
        _merge_put(ws, row, 6, 6, v["sum"], fmt=MONEY)

    row += 2
    _section(ws, row, "Flagged distributors")
    row += 1
    for c1, c2, h in ((1, 2, "Distributor"), (3, 3, "Location"), (4, 4, "Short cases"), (5, 5, "Under review"), (6, 8, "Why flagged")):
        _merge_put(ws, row, c1, c2, h, bold=True, fill=TILE_FILL)
    flagged = r.distributors[r.distributors["verdict"] == "Flagged"].sort_values("short_rebate", ascending=False)
    for f in flagged.itertuples():
        row += 1
        why = f.reason + (" (recurring)" if f.flag_status == "Recurring" else "")
        _merge_put(ws, row, 1, 2, f.distributor, align=WRAP)
        _merge_put(ws, row, 3, 3, f"{f.city}, {f.state}", align=WRAP)
        _merge_put(ws, row, 4, 4, f.short_cases, fmt=INT, align=WRAP)
        _merge_put(ws, row, 5, 5, f.short_rebate, fmt=MONEY, align=WRAP)
        _merge_put(ws, row, 6, 8, why, align=WRAP)
        ws.row_dimensions[row].height = 15 * max(1, -(-len(why) // 52), -(-len(f.distributor) // 30))

    row += 2
    ws.merge_cells(start_row=row, start_column=1, end_row=row + 1, end_column=8)
    _put(ws, f"A{row}", "Next: Review Checklist for the seven checks and open questions; Dig Deeper to confirm name matches and see "
                        "short products; Flagged Distributors to record explanations and decisions.", color=GREY, size=10, align=WRAP)
    ws.print_area = f"A1:H{row + 1}"
    ws.page_setup.fitToWidth = 1


def summary_figures(path) -> dict:
    """Read the labelled figures back from the Executive Summary: each label's first filled cell to the right."""
    ws = load_workbook(path, data_only=True)["Executive Summary"]
    out = {}
    for row in ws.iter_rows(values_only=True):
        if row[0] == "Flagged distributors":  # the list below holds names and places, not labelled figures
            break
        for i, v in enumerate(row):
            if isinstance(v, str):
                nxt = next((x for x in row[i + 1:] if x is not None), None)
                if isinstance(nxt, (int, float)) and v not in out:
                    out[v] = nxt
    return out


# ---------- styling ----------

def _style(ws, money_cols=(), pct_cols=(), widths=None, wrap_cols=()):
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = HEADER_FILL
        c.alignment = Alignment(wrap_text=True, vertical="center")
    ws.freeze_panes = "A2"
    for i, h in enumerate([c.value for c in ws[1]], 1):
        col = get_column_letter(i)
        ws.column_dimensions[col].width = (widths or {}).get(h) or min(max(len(str(h)) + 2, 12), 40)
        fmt = MONEY if h in money_cols else PCT if h in pct_cols else None
        if fmt or h in wrap_cols:
            for cell in ws[col][1:]:
                if fmt:
                    cell.number_format = fmt
                if h in wrap_cols:
                    cell.alignment = WRAP
    if ws.max_row > 1:
        ws.auto_filter.ref = ws.dimensions


def _shade(ws, column: str, test, fill):
    idx = [c.value for c in ws[1]].index(column)
    for row in ws.iter_rows(min_row=2):
        if test(row[idx].value):
            row[idx].fill = fill


def write(inp: Inputs, r: Result, path: Path) -> Path:
    tables = build_tables(inp, r)
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        pd.DataFrame().to_excel(xw, sheet_name="Executive Summary", index=False)
        pd.DataFrame(READ_ME, columns=["Tab or topic", "What it is"]).to_excel(xw, sheet_name="Read Me First", index=False)
        pd.DataFrame(columns=["Check", "Result", "Detail"]).to_excel(xw, sheet_name="Review Checklist", index=False)
        for name, df in tables.items():
            df.to_excel(xw, sheet_name=name[:31], index=False)

    wb = load_workbook(path)
    executive_summary(wb["Executive Summary"], r.metrics, r)
    _style(wb["Read Me First"], widths={"Tab or topic": 28, "What it is": 110}, wrap_cols=("What it is",))

    ws = wb["Flagged Distributors"]
    _style(ws, money_cols=("Claimed Rebate", "Rebate Under Review"), pct_cols=("% Supported",),
           widths={"Distributor (as claimed)": 32, "Short Items": 50, "Sister-Location Evidence": 50, "Suggested Action": 50,
                   "Matched To": 40, "Explanation (analyst)": 40, "Decision (analyst)": 20},
           wrap_cols=("Short Items", "Sister-Location Evidence", "Suggested Action", "Matched To"))
    for row in ws.iter_rows(min_row=2):
        for c in row[-2:]:
            c.fill = NOTE_FILL

    ws = wb["Dig Deeper"]
    _style(ws, widths={"Broker Distributor": 34, "Redistributor Name": 30, "Redistributor City, State": 20, "ERP Name": 30,
                       "ERP City, State": 18, "Redistributor Match": 26, "ERP Match": 26, "Comments": 60},
           wrap_cols=("Comments", "Broker Distributor"))
    _shade(ws, "Names Confirmed", lambda v: v == "Yes", OK_FILL)
    _shade(ws, "Names Confirmed", lambda v: v in ("Review", "No match"), FLAG_FILL)
    _shade(ws, "Verdict", lambda v: v == "Flagged", FLAG_FILL)
    _shade(ws, "Verdict", lambda v: v == "Supported", OK_FILL)

    ws = wb["All Distributors"]
    _style(ws, money_cols=("Claimed Rebate", "Rebate Under Review"), pct_cols=("% Supported",),
           widths={"Distributor (as claimed)": 32, "Matched To": 60, "Location Basis": 30})
    _shade(ws, "Verdict", lambda v: v == "Flagged", FLAG_FILL)
    _shade(ws, "Verdict", lambda v: v == "Supported", OK_FILL)

    ws = wb["Product Comparison"]
    _style(ws, money_cols=("Claimed Rebate", "Rebate Under Review"), widths={"Distributor | Location": 44})
    scol = [c.value for c in ws[1]].index("Short Cases")
    for row in ws.iter_rows(min_row=2):
        if row[scol].value:
            for c in row:
                c.fill = FLAG_FILL

    _style(wb["Excluded Distributors"], money_cols=("Rebate Excluded",), widths={"Distributor (as claimed)": 32, "Exclusion": 55})
    for name in ("Supported Claims", "Inclusion-Exclusion Status", "Claim (copy)"):
        _style(wb[name], money_cols=(C.CLAIM["sales"], C.CLAIM["rebate"]), widths={"Status": 55})
    _style(wb["Redistributor Sales (copy)"], money_cols=(C.REDIST["sales"],))
    _style(wb["ERP Sales (copy)"], money_cols=(C.ERP["sales"],))
    _style(wb["Notes Log"])

    ws = wb["Review Checklist"]
    ws.delete_rows(1, ws.max_row)
    for row in [("Check", "Result", "Detail"), ("", "", ""), ("Questions for the analyst", "", "")] + [("", "", q) for q in r.questions]:
        ws.append(row)
    _style(ws, widths={"Check": 34, "Result": 10, "Detail": 120}, wrap_cols=("Detail",))
    for row in ws.iter_rows(min_row=2):
        if row[0].value == "Questions for the analyst":
            row[0].font = Font(bold=True)

    order = ["Executive Summary", "Read Me First", "Review Checklist", "Flagged Distributors", "Dig Deeper", "All Distributors",
             "Product Comparison", "Supported Claims", "Inclusion-Exclusion Status", "Excluded Distributors",
             "Claim (copy)", "Redistributor Sales (copy)", "ERP Sales (copy)", "Notes Log"]
    wb._sheets = [wb[n] for n in order]
    wb.active = 0
    wb.save(path)
    return path
