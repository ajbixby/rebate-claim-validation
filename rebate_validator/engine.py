"""Workflow 1, steps 1 and 2: exclusions, matching, coverage and verdicts.

Arithmetic is plain pandas so totals are exact and identical on every run.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher

import pandas as pd

from . import config as C

TOKEN_MAP = {
    "food service": "foodservice", "&": " and ",
}
WORD_MAP = {
    "dist": "distributors", "distribution": "distributors", "distributing": "distributors",
    "sply": "supply", "fs": "foodservice", "company": "", "co": "", "inc": "", "llc": "", "corp": "",
}


def norm(name: str) -> str:
    """Lowercase, drop punctuation, store numbers and legal suffixes."""
    s = str(name).lower()
    for a, b in TOKEN_MAP.items():
        s = s.replace(a, b)
    s = re.sub(r"\s+-\s+.*$", "", s)          # "Parent - City"
    s = re.sub(r"#\s*\d+", " ", s)             # store numbers
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    words = [WORD_MAP.get(w, w) for w in s.split()]
    return " ".join(w for w in words if w and not w.isdigit())


def similarity(a: str, b: str) -> float:
    """Best of character similarity and word containment, 0 to 1."""
    na, nb = norm(a), norm(b)
    if not na or not nb:
        return 0.0
    ratio = SequenceMatcher(None, na, nb).ratio()
    wa, wb = set(na.split()), set(nb.split())
    contain = len(wa & wb) / min(len(wa), len(wb))
    contain = contain if contain == 1 and min(len(wa), len(wb)) >= 2 else contain * 0.8
    return max(ratio, contain)


GENERIC = {"distributors", "supply", "foods", "food", "foodservice", "provisions", "wholesale", "restaurant",
           "group", "culinary", "and", "the", "partners", "pantry", "street", "state"}


def shares_distinctive_word(a: str, b: str) -> bool:
    """Guard against matches that only share words like 'Foods' or 'Supply'."""
    return bool((set(norm(a).split()) - GENERIC) & (set(norm(b).split()) - GENERIC))


def rename(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    return df.rename(columns={v: k for k, v in cfg.items()})


@dataclass
class Inputs:
    period: str
    claim: pd.DataFrame
    redist: pd.DataFrame
    erp: pd.DataFrame
    excl_dist: pd.DataFrame
    excl_cust: pd.DataFrame
    manual_matches: pd.DataFrame = field(default_factory=pd.DataFrame)
    recurring_flags: pd.DataFrame = field(default_factory=pd.DataFrame)
    new_exclusions: list[str] = field(default_factory=list)


@dataclass
class Result:
    lines: pd.DataFrame          # every claim line with its status
    distributors: pd.DataFrame   # one row per included distributor, with verdict
    detail: pd.DataFrame         # distributor x product coverage
    matches: pd.DataFrame        # how each distributor was matched
    questions: list[str]
    metrics: dict


# ---------- step 0: where is each distributor branch? ----------

def locate_distributors(lines: pd.DataFrame, inp: Inputs) -> pd.DataFrame:
    """The claim names the distributor but not its location.

    Use a city named in the distributor field when there is one. Otherwise use the city
    where most of that distributor's end customers are, since branches ship locally.
    """
    known = pd.concat([inp.redist[["city", "state"]], inp.erp[["city", "state"]]])
    known = known.assign(city=known["city"].astype(str).str.title()).drop_duplicates()
    cities = sorted(known.itertuples(index=False), key=lambda r: -len(r.city))
    loc = {}
    for name, g in lines.groupby("distributor"):
        text = f" {re.sub(r'[^a-z ]', ' ', str(name).lower())} "
        top = g.groupby(["cust_city", "cust_state"]).size().idxmax()
        hits = [c for c in cities if f" {c.city.lower()} " in text]
        if hits:
            hit = next((c for c in hits if c.state == top[1]), hits[0])
            loc[name] = (hit.city, hit.state, "City named in distributor field")
        else:
            loc[name] = (str(top[0]).title(), top[1], "Inferred from end-customer locations")
    lines = lines.copy()
    lines["dist_city"] = lines["distributor"].map(lambda n: loc[n][0])
    lines["dist_state"] = lines["distributor"].map(lambda n: loc[n][1])
    lines["location_basis"] = lines["distributor"].map(lambda n: loc[n][2])
    return lines


def strip_location(name: str, city: str, state: str) -> str:
    """'Northwind Foodservice - Harrisburg PA' -> 'Northwind Foodservice' for name comparison."""
    s = re.sub(rf"\b{re.escape(str(city))}\b", " ", str(name), flags=re.I)
    s = re.sub(rf"\b{re.escape(str(state))}\b\s*$", " ", s.strip(" -,"), flags=re.I)
    return s.strip(" -,") or str(name)


# ---------- step 1: two-pass exclusion ----------

def distributor_key(df: pd.DataFrame) -> pd.Series:
    return df["distributor"].astype(str) + " | " + df["dist_city"].astype(str) + ", " + df["dist_state"].astype(str)


def apply_exclusions(inp: Inputs, questions: list[str]) -> pd.DataFrame:
    lines = locate_distributors(inp.claim, inp)
    lines["dist_key"] = distributor_key(lines)
    ed = inp.excl_dist.copy()
    parents = ed[ed["match"].str.lower() == "parent"]
    branch_rows = ed[ed["match"].str.lower() == "branch"]
    branch_list = []
    for _, r in branch_rows.iterrows():
        m = re.match(r"(.+?) - (.+), (\w\w)$", str(r["name"]))
        if m:
            branch_list.append((m.group(1), m.group(2).strip().lower(), m.group(3), r["reason"]))
    for extra in inp.new_exclusions:   # free-text new exclusions this period, treated as parent names
        parents = pd.concat([parents, pd.DataFrame([{"name": extra, "match": "Parent", "reason": "New exclusion this period"}])])

    decisions = {}
    for key, g in lines.groupby("dist_key"):
        city, state = str(g["dist_city"].iat[0]).lower(), g["dist_state"].iat[0]
        name = strip_location(g["distributor"].iat[0], g["dist_city"].iat[0], state)
        label = C.LABEL_INCLUDED
        for _, p in parents.iterrows():
            if similarity(name, p["name"]) >= 0.85:
                label = C.LABEL_DIRECT if "direct" in str(p["reason"]).lower() else C.LABEL_PROGRAM_DIST
                break
        if label == C.LABEL_INCLUDED:
            same_parent = [b for b in branch_list if similarity(name, b[0]) >= 0.85]
            if same_parent:
                if any(b[1] == city and b[2] == state for b in same_parent):
                    label = C.LABEL_PROGRAM_DIST
                else:
                    label = C.LABEL_PROVISIONAL
                    questions.append(
                        f"New branch '{g['distributor'].iat[0]}' in {g['dist_city'].iat[0]}, {state} belongs to a program listed branch by branch "
                        f"but is not on the list. Excluded for now: {len(g):,} lines, ${g['rebate'].sum():,.2f} rebate. Confirm.")
        decisions[key] = label
    lines["status"] = lines["dist_key"].map(decisions)

    # pass 2: end customers, only on lines still included
    chains = [(norm(r["name"]), r["reason"]) for _, r in inp.excl_cust.iterrows()]
    inc = lines["status"] == C.LABEL_INCLUDED
    cust_norm = lines.loc[inc, "customer"].map(norm)
    hit = cust_norm.map(lambda c: any(ch in c for ch, _ in chains))
    lines.loc[hit[hit].index, "status"] = C.LABEL_PROGRAM_CUST
    lines["included"] = lines["status"] == C.LABEL_INCLUDED
    return lines


# ---------- step 2: matching ----------

def account_table(df: pd.DataFrame, source: str) -> pd.DataFrame:
    t = df.groupby(["account", "account_name", "city", "state"], as_index=False)["cases"].sum()
    t["source"] = source
    t["city_l"] = t["city"].str.lower()
    return t


def match_distributors(lines: pd.DataFrame, inp: Inputs, questions: list[str]) -> pd.DataFrame:
    accounts = pd.concat([account_table(inp.redist, "Redistributor"), account_table(inp.erp, "ERP")], ignore_index=True)
    accounts["city"] = accounts["city"].astype(str).str.title()
    manual = inp.manual_matches
    rows = []
    for key, g in lines[lines["included"]].groupby("dist_key"):
        raw, city, state = g["distributor"].iat[0], g["dist_city"].iat[0], g["dist_state"].iat[0]
        name = strip_location(raw, city, state)
        local = accounts[(accounts["city_l"] == str(city).lower()) & (accounts["state"] == state)]
        for source in ("Redistributor", "ERP"):
            cand = local[local["source"] == source]
            found, method, score = None, None, 0.0
            if not manual.empty:
                m = manual[(manual["Claim Distributor"] == raw) & (manual["Matched Source"] == source)]
                if not m.empty:
                    if m["Decision"].iat[0] == "Match":
                        acct = f"{m['Matched Name'].iat[0]}|{str(m['Matched City'].iat[0]).title()}|{m['Matched State'].iat[0]}"
                        hit = accounts[(accounts["source"] == source) & (accounts["account"] == acct)]
                        if not hit.empty:
                            found, method, score = hit.iloc[0], "Notes log (confirmed by analyst)", 1.0
                    else:
                        rows.append({"dist_key": key, "source": source, "account": None, "account_name": None,
                                     "method": "Notes log: do not match", "score": None})
                        continue
            if found is None and not cand.empty:
                scored = cand.assign(score=cand["account_name"].map(lambda a: similarity(name, a))).sort_values("score", ascending=False)
                best = scored.iloc[0]
                if norm(best["account_name"]) == norm(name):
                    found, method, score = best, "Exact name + city/state", 1.0
                elif best["score"] >= C.FUZZY_CONFIRM and shares_distinctive_word(name, best["account_name"]):
                    found, method, score = best, "Fuzzy name, confirmed by city/state", best["score"]
                elif best["score"] >= C.FUZZY_SUGGEST and shares_distinctive_word(name, best["account_name"]):
                    questions.append(f"Possible match to confirm: claim '{raw}' (location {city}, {state}, {g['location_basis'].iat[0].lower()}) "
                                     f"and {source} customer '{best['account_name']}' in {best['city']}, {best['state']} "
                                     f"(similarity {best['score']:.0%}). Not used until confirmed.")
            if found is not None:
                rows.append({"dist_key": key, "source": source, "account": found["account"],
                             "account_name": found["account_name"], "method": method, "score": round(float(score), 2)})
    return pd.DataFrame(rows, columns=["dist_key", "source", "account", "account_name", "method", "score"])


# ---------- step 2: coverage and verdicts ----------

def coverage(lines: pd.DataFrame, matches: pd.DataFrame, inp: Inputs) -> pd.DataFrame:
    inc = lines[lines["included"]]
    claimed = inc.groupby(["dist_key", "product"], as_index=False).agg(
        claimed_cases=("cases", "sum"), claimed_sales=("sales", "sum"), claimed_rebate=("rebate", "sum"))

    def source_cases(df, source):
        m = matches[(matches["source"] == source) & matches["account"].notna()][["dist_key", "account"]]
        m = m.assign(account=m["account"].astype(str))
        s = df.assign(account=df["account"].astype(str)).groupby(["account", "product"], as_index=False)["cases"].sum()
        return m.merge(s, on="account").groupby(["dist_key", "product"], as_index=False)["cases"].sum()

    d = claimed.merge(source_cases(inp.redist, "Redistributor").rename(columns={"cases": "redist_cases"}), how="left", on=["dist_key", "product"])
    d = d.merge(source_cases(inp.erp, "ERP").rename(columns={"cases": "erp_cases"}), how="left", on=["dist_key", "product"])
    d[["redist_cases", "erp_cases"]] = d[["redist_cases", "erp_cases"]].fillna(0).astype(int)

    # redistributor first; ERP only tops up what the redistributor leaves short
    d["redist_used"] = d[["claimed_cases", "redist_cases"]].min(axis=1)
    d["erp_used"] = (d["claimed_cases"] - d["redist_used"]).clip(lower=0).combine(d["erp_cases"], min)
    d["supported_cases"] = d["redist_used"] + d["erp_used"]   # = min(claimed, redist + ERP), per product
    d["short_cases"] = d["claimed_cases"] - d["supported_cases"]
    d["short_rebate"] = (d["short_cases"] / d["claimed_cases"] * d["claimed_rebate"]).round(2)

    def src(r):
        if r.supported_cases == 0:
            return "Not found"
        if r.erp_used == 0:
            return "Redistributor"
        return "ERP" if r.redist_used == 0 else "Redistributor + ERP top-up"
    d["evidence"] = d.apply(src, axis=1)
    return d


def sister_suggestions(detail: pd.DataFrame, lines: pd.DataFrame, inp: Inputs) -> dict:
    """For each short product, sister branches of the same parent with spare volume, closest first."""
    accts = pd.concat([inp.redist.assign(source="Redistributor"), inp.erp.assign(source="ERP")])
    accts["parent_norm"] = accts["account_name"].map(norm)
    inc = lines[lines["included"]]
    claimed_by_city = inc.assign(parent_norm=[norm(strip_location(d, c, s)) for d, c, s in zip(inc["distributor"], inc["dist_city"], inc["dist_state"])],
                                 city_l=inc["dist_city"].str.lower()) \
        .groupby(["parent_norm", "city_l", "product"])["cases"].sum()
    parent_names = accts["parent_norm"].unique()
    same_parent: dict[str, set] = {}
    out = {}
    for _, r in detail[detail["short_cases"] > 0].iterrows():
        g = inc[inc["dist_key"] == r["dist_key"]]
        city, state = str(g["dist_city"].iat[0]).lower(), g["dist_state"].iat[0]
        pn = norm(strip_location(g["distributor"].iat[0], g["dist_city"].iat[0], state))
        sis = accts[(accts["product"] == r["product"]) & (accts["city"].str.lower() != city)]
        if r["supported_cases"] == 0 and detail.loc[detail["dist_key"] == r["dist_key"], "supported_cases"].sum() == 0:
            continue  # nothing matched at all: a missing account, not a short item
        if pn not in same_parent:
            same_parent[pn] = {u for u in parent_names if similarity(u, pn) >= C.FUZZY_CONFIRM and shares_distinctive_word(u, pn)}
        sis = sis[sis["parent_norm"].isin(same_parent[pn])]
        if sis.empty:
            continue
        t = sis.groupby(["city", "state"], as_index=False)["cases"].sum()
        t["claimed_there"] = [claimed_by_city.get((pn, c.lower(), r["product"]), 0) for c in t["city"]]
        t["spare"] = t["cases"] - t["claimed_there"]
        t = t[t["spare"] > 0]
        if t.empty:
            continue
        t["same_state"] = t["state"] == state
        t = t.sort_values(["same_state", "spare"], ascending=[False, False]).head(2)
        out[(r["dist_key"], r["product"])] = [
            f"{row.city.title()}, {row.state}: {int(row.spare)} spare" + (" (covers it)" if row.spare >= r["short_cases"] else "")
            for row in t.itertuples()]
    return out


def verdicts(detail: pd.DataFrame, lines: pd.DataFrame, matches: pd.DataFrame, sisters: dict, inp: Inputs) -> pd.DataFrame:
    inc = lines[lines["included"]]
    base = inc.groupby("dist_key", as_index=False).agg(
        distributor=("distributor", "first"), city=("dist_city", "first"), state=("dist_state", "first"),
        location_basis=("location_basis", "first"),
        lines=("cases", "size"), claimed_cases=("cases", "sum"), claimed_sales=("sales", "sum"), claimed_rebate=("rebate", "sum"))
    agg = detail.groupby("dist_key", as_index=False).agg(
        supported_cases=("supported_cases", "sum"), short_cases=("short_cases", "sum"), short_rebate=("short_rebate", "sum"))
    v = base.merge(agg, on="dist_key", how="left")
    v["pct_supported"] = (v["supported_cases"] / v["claimed_cases"]).round(4)
    v["verdict"] = v["short_cases"].map(lambda s: "Flagged" if s > 0 else "Supported")

    m = matches[matches["account"].notna()].groupby("dist_key").apply(
        lambda g: "; ".join(f"{r.source}: {r.account_name}, {r.account.split('|')[1]} ({r.method})" for r in g.itertuples()),
        include_groups=False)
    v["matched_to"] = v["dist_key"].map(m).fillna("No match found")

    recurring = set()  # (parent, city, state) flagged in earlier months
    if not inp.recurring_flags.empty:
        for x in inp.recurring_flags["Distributor"]:
            m = re.match(r"(.+?) - (.+), (\w\w)$", str(x))
            if m:
                recurring.add((norm(m.group(1)), m.group(2).strip().lower(), m.group(3)))

    def short_items(k):
        s = detail[(detail["dist_key"] == k) & (detail["short_cases"] > 0)]
        if s["supported_cases"].sum() == 0 and detail.loc[detail["dist_key"] == k, "supported_cases"].sum() == 0:
            return f"All {len(s)} products: no matching sales found"
        return "; ".join(f"{r.product}: claimed {r.claimed_cases}, found {r.supported_cases}, short {r.short_cases}" for r in s.itertuples())

    def sister_text(k):
        s = detail[(detail["dist_key"] == k) & (detail["short_cases"] > 0)]
        parts = [f"{r.product} -> " + ", ".join(sisters[(k, r.product)]) for r in s.itertuples() if (k, r.product) in sisters]
        return " | ".join(parts)

    def action(r):
        if r.verdict == "Supported":
            return ""
        if r.matched_to == "No match found":
            return ("No sales found under this name and city. Check the Review Checklist for a possible match, "
                    "then look for a new account or a name change.")
        a = []
        if r.sister_evidence:
            a.append("Review sister locations listed and confirm with Sales")
        a.append("Check earlier months this fiscal year for surplus of the short items (earlier purchases can cover later sales)")
        return "; ".join(a)

    def reason(r):
        """One line for the executive summary: why this distributor is flagged."""
        if r.verdict == "Supported":
            return ""
        if r.matched_to == "No match found":
            return "No sales found under this name and location"
        s = detail[(detail["dist_key"] == r.dist_key) & (detail["short_cases"] > 0)]
        items = ", ".join(f"{x.product} ({x.short_cases})" for x in s.itertuples())
        covered = all(any("covers it" in t for t in sisters.get((r.dist_key, x.product), [])) for x in s.itertuples())
        return f"Short on {items}; " + ("a sister location has enough spare volume" if covered
                                         else "check sister locations and earlier months")

    v["short_items"] = v["dist_key"].map(short_items)
    v["sister_evidence"] = v["dist_key"].map(sister_text)
    v["suggested_action"] = v.apply(action, axis=1)
    v["reason"] = v.apply(reason, axis=1)
    def flag_status(r):
        was = any(similarity(strip_location(r.distributor, r.city, r.state), p) >= C.FUZZY_CONFIRM and c == str(r.city).lower() and s == r.state
                  for p, c, s in recurring)
        if r.verdict == "Flagged":
            return "Recurring" if was else "New flag"
        return "Resolved" if was else ""
    v["flag_status"] = [flag_status(r) for r in v.itertuples()]
    return v.sort_values(["verdict", "short_rebate"], ascending=[True, False]).reset_index(drop=True)


def run(inp: Inputs) -> Result:
    questions: list[str] = []
    lines = apply_exclusions(inp, questions)
    matches = match_distributors(lines, inp, questions)
    detail = coverage(lines, matches, inp)
    sisters = sister_suggestions(detail, lines, inp)
    dist = verdicts(detail, lines, matches, sisters, inp)

    claim_rebate = round(lines["rebate"].sum(), 2)
    inc = lines[lines["included"]]
    metrics = {
        "period": inp.period,
        "claim_lines": len(lines),
        "claim_rebate": claim_rebate,
        "claim_sales": round(lines["sales"].sum(), 2),
        "excluded_lines": int((~lines["included"]).sum()),
        "excluded_rebate": round(lines.loc[~lines["included"], "rebate"].sum(), 2),
        "included_lines": len(inc),
        "rebate_after_exclusions": round(inc["rebate"].sum(), 2),
        "included_cases": int(inc["cases"].sum()),
        "supported_cases": int(detail["supported_cases"].sum()),
        "short_cases": int(detail["short_cases"].sum()),
        "unvalidated_rebate": round(detail["short_rebate"].sum(), 2),
        "distributors": len(dist),
        "supported_distributors": int((dist["verdict"] == "Supported").sum()),
        "flagged_distributors": int((dist["verdict"] == "Flagged").sum()),
        "excluded_by_label": lines.loc[~lines["included"]].groupby("status")["rebate"].agg(["size", "sum"]).round(2).to_dict("index"),
    }
    metrics["validated_rebate"] = round(metrics["rebate_after_exclusions"] - metrics["unvalidated_rebate"], 2)
    metrics["pct_cases_supported"] = round(metrics["supported_cases"] / metrics["included_cases"], 4) if metrics["included_cases"] else 0
    return Result(lines, dist, detail, matches, questions, metrics)
