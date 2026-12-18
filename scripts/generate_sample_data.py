"""Generate a month of invented rebate data.

Every company, customer, product, price and figure here is made up.
Run:  python scripts/generate_sample_data.py
"""

import random
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from rebate_validator.config import CLAIM, ERP, EXCL_CUST, EXCL_DIST, REBATE_RATE, REDIST  # noqa: E402

OUT = ROOT / "sample_data"
PERIOD = "2026-11"
PERIOD_LABEL = "Nov 2026"
PRIOR = "2026-10"
rng = random.Random(42)

PRODUCTS = [
    ("P-1012", "Frozen Cut Corn 12ct", 31.50),
    ("P-1024", "Frozen Cut Corn 24ct", 54.00),
    ("P-2008", "Frozen Green Peas 8ct", 28.75),
    ("P-2016", "Frozen Green Peas 16ct", 47.25),
    ("P-3010", "Frozen Diced Carrots 10ct", 33.00),
    ("P-3020", "Frozen Broccoli Florets 10ct", 36.40),
    ("P-4012", "Frozen Chopped Spinach 12ct", 26.80),
    ("P-5006", "Frozen Mixed Berries 6ct", 39.90),
    ("P-6012", "Frozen Green Beans 12ct", 29.60),
    ("P-7010", "Frozen Mango Chunks 10ct", 44.50),
]
PRICE = {p: price for p, _, price in PRODUCTS}
DESC = {p: d for p, d, _ in PRODUCTS}

CITIES = [
    ("Harrisburg", "PA"), ("Allentown", "PA"), ("Scranton", "PA"), ("Erie", "PA"), ("Lancaster", "PA"), ("Reading", "PA"),
    ("Pittsburgh", "PA"), ("Altoona", "PA"), ("Baltimore", "MD"), ("Frederick", "MD"), ("Hagerstown", "MD"), ("Salisbury", "MD"),
    ("Richmond", "VA"), ("Roanoke", "VA"), ("Norfolk", "VA"), ("Lynchburg", "VA"), ("Fredericksburg", "VA"), ("Columbus", "OH"),
    ("Dayton", "OH"), ("Toledo", "OH"), ("Akron", "OH"), ("Cincinnati", "OH"), ("Cleveland", "OH"), ("Charlotte", "NC"),
    ("Raleigh", "NC"), ("Greensboro", "NC"), ("Asheville", "NC"), ("Wilmington", "NC"), ("Durham", "NC"), ("Atlanta", "GA"),
    ("Savannah", "GA"), ("Macon", "GA"), ("Augusta", "GA"), ("Nashville", "TN"), ("Knoxville", "TN"), ("Memphis", "TN"),
    ("Chattanooga", "TN"), ("Louisville", "KY"), ("Lexington", "KY"), ("Bowling Green", "KY"), ("Indianapolis", "IN"),
    ("Fort Wayne", "IN"), ("Evansville", "IN"), ("Albany", "NY"), ("Syracuse", "NY"), ("Buffalo", "NY"), ("Rochester", "NY"),
    ("Binghamton", "NY"), ("Hartford", "CT"), ("New Haven", "CT"), ("Newark", "NJ"), ("Trenton", "NJ"), ("Camden", "NJ"),
    ("Dover", "DE"), ("Charleston", "WV"), ("Morgantown", "WV"), ("Columbia", "SC"), ("Greenville", "SC"), ("Spartanburg", "SC"),
    ("Birmingham", "AL"), ("Huntsville", "AL"), ("Jacksonville", "FL"), ("Orlando", "FL"), ("Tampa", "FL"), ("Detroit", "MI"),
    ("Grand Rapids", "MI"), ("Lansing", "MI"), ("Springfield", "MA"), ("Worcester", "MA"), ("Providence", "RI"),
]

# (parent, number of branches)
_NAMES = [
    "Northwind Foodservice", "Keystone Provisions", "Blue Ridge Food Co", "Harborline Distributors", "Prairie Fresh Supply",
    "Summit Restaurant Supply", "Lakeshore Foods", "Redwood Culinary", "Canal Street Provisions", "Granite State Foodservice",
    "Pinecrest Distribution", "Coastal Plains Food Group", "Iron Valley Supply", "Mesa Verde Foods", "Twin Oaks Foodservice",
    "Stonebridge Foods", "Evergreen Food Partners", "Bluewater Provisions", "Heartland Restaurant Supply", "Liberty Bell Foodservice",
    "Magnolia Food Co", "Old Dominion Provisions", "Tri-County Foods", "Allegheny Food Supply", "Seaboard Culinary",
    "Crossroads Foodservice", "Shenandoah Supply", "Patriot Food Group", "Golden Harvest Distributors", "Silver Creek Foods",
    "Black Rock Provisions", "Sycamore Foodservice", "Hudson Valley Food Co", "Chesapeake Food Partners", "Piedmont Restaurant Supply",
    "Buckeye Provisions", "Bluegrass Foodservice", "Gulfstream Supply", "Cumberland Foods", "Fairview Distribution",
]
_counts = random.Random(7)
PARENTS = [(n, _counts.randint(2, 7)) for n in _NAMES] + [
    ("Riverbend Wholesale", 4), ("Copperline Distributing", 4), ("Bayfront Supply Co", 4)]
DIRECT_PARENT = "Copperline Distributing"      # delivers direct under its own agreement
PROGRAM_PARENT = "Bayfront Supply Co"          # already in an established rebate program
BRANCH_LISTED_PARENT = "Riverbend Wholesale"   # program listed branch by branch; one new branch is not listed

NOISE_PARENTS = [
    "Orchard Hill Foods", "Silverline Provisions", "Ashford Supply", "Westgate Foodservice",
    "Meridian Food Partners", "Foxglove Distribution", "Highland Pantry Supply", "Cobalt Bay Foods",
    "Hearthstone Wholesale", "Tidewater Restaurant Supply", "Cedar Point Provisions", "Juniper Food Co",
]

CUST_FIRST = ["Copper", "Golden", "Rusty", "Blue", "Maple", "Oak", "River", "Harbor", "Lucky", "Old Town",
              "Sunset", "Corner", "Iron", "Main Street", "Hilltop", "Lakeside", "Union", "Station",
              "Brick", "Twin", "Liberty", "Northside", "Pioneer", "Red Barn", "Cardinal", "Willow"]
CUST_SECOND = ["Kettle", "Spoon", "Anchor", "Fork", "Lantern", "Table", "Plate", "Skillet", "Hearth",
               "Barrel", "Mill", "Porch", "Pantry", "Garden", "Crossing", "Tavern", "Kitchen"]
CUST_TYPE = ["Grill", "Diner", "Cafe", "Pub", "Bistro", "Burger Bar", "Deli", "Smokehouse", "Eatery",
             "Taproom", "Sandwich Shop", "Hot Dog Stand"]
INSTITUTIONS = ["Regional Medical Center", "Community Hospital", "University Dining", "Ballpark",
                "Arena Concessions", "Senior Living", "School District Cafeterias", "Conference Center"]
PROGRAM_CHAINS = ["Sunny Side Diner", "Big Sky Burger Co"]  # end customers already in a program
STREETS = ["Main St", "Market St", "Oak Ave", "Union Blvd", "Front St", "Park Ave", "Church St",
           "Mill Rd", "High St", "Elm St", "Bridge St", "Lincoln Hwy"]


def claim_name_variant(parent: str, city: str, state: str) -> str:
    """How the broker writes a distributor: inconsistent on purpose, and with no location column."""
    words = parent.split()
    base = rng.choice([
        parent, parent.upper(), re.sub(r"\bCo\b", "Company", parent.replace("Foodservice", "Food Service")), f"{parent} Inc.",
        parent.replace("Distributors", "Dist.").replace("Distribution", "Dist.").replace("Supply", "Sply"),
        " ".join(words[:2]) if len(words) > 2 else parent,
    ])
    return rng.choice([f"{base} - {city}", f"{base} {city.upper()} {state}", f"{base} ({city})", f"{base} #{rng.randint(10, 99)}"])


def build_branches():
    cities = CITIES[:]
    branches = []
    acct = 40100
    for parent, n in PARENTS:
        picks = rng.sample(cities, n)
        for i, (city, state) in enumerate(picks):
            acct += rng.randint(3, 40)
            branches.append({
                "parent": parent,
                "branch": f"{parent} - {city}",
                "city": city,
                "state": state,
                "claim_name": claim_name_variant(parent, city, state),
                "zip": f"{rng.randint(10000, 49999)}",
                "redist_name": f"{parent.upper()} #{rng.randint(100, 999)}",
                "erp_name": f"{parent} Inc",
                "is_hub": i == 0,
            })
    return branches


def assign_scenarios(branches):
    """Decide how each branch's claim will be supported."""
    eligible = [b for b in branches if b["parent"] not in (DIRECT_PARENT, PROGRAM_PARENT)]
    for b in branches:
        b["scenario"] = "redist_full"
    rng.shuffle(eligible)
    plan = (["erp_topup"] * 30) + (["erp_only"] * 20) + (["short_sister"] * 10) + (["short_none"] * 6) + (["unmatched"] * 1)
    for b, s in zip(eligible, plan):
        b["scenario"] = s
    # the sister-surplus cases need a sister branch that is fully covered
    for b in branches:
        if b["scenario"] == "short_sister":
            sisters = [s for s in branches if s["parent"] == b["parent"] and s is not b]
            if not sisters:
                b["scenario"] = "short_none"
            for s in sisters:
                if s["scenario"] in ("short_sister", "short_none", "unmatched"):
                    s["scenario"] = "redist_full"


def build_customers(branches):
    customers = []
    used = set()
    for b in branches:
        n = rng.randint(12, 26) if not b["is_hub"] else rng.randint(24, 44)
        for _ in range(n):
            if rng.random() < 0.12:
                name = f"{b['city']} {rng.choice(INSTITUTIONS)}"
            else:
                name = f"{rng.choice(CUST_FIRST)} {rng.choice(CUST_SECOND)} {rng.choice(CUST_TYPE)}"
            if (name, b["city"]) in used:
                continue
            used.add((name, b["city"]))
            customers.append({"name": name, "branch": b["branch"], "city": b["city"], "state": b["state"],
                              "address": f"{rng.randint(10, 9999)} {rng.choice(STREETS)}", "zip": b["zip"]})
    # program chain locations spread across branches, written inconsistently
    for chain in PROGRAM_CHAINS:
        for b in rng.sample([x for x in branches if x["parent"] not in (DIRECT_PARENT,)], 40):
            label = rng.choice([chain, chain.upper(), f"{chain} #{rng.randint(10, 99)}", f"{chain} - {b['city']}"])
            customers.append({"name": label, "branch": b["branch"], "city": b["city"], "state": b["state"],
                              "address": f"{rng.randint(10, 9999)} {rng.choice(STREETS)}", "zip": b["zip"]})
    return customers


def build_claim(branches, customers, new_branch):
    by_branch = {}
    for c in customers:
        by_branch.setdefault(c["branch"], []).append(c)
    rows = []
    inv = 7_300_000
    lookup = {b["branch"]: b for b in branches + [new_branch]}
    for branch, custs in by_branch.items():
        b = lookup[branch]
        for c in custs:
            for _ in range(rng.randint(2, 4)):
                inv += rng.randint(1, 9)
                p = rng.choices([p for p, _, _ in PRODUCTS], weights=[9, 4, 8, 5, 6, 3, 7, 4, 6, 1])[0]
                cases = rng.choice([1, 1, 2, 2, 2, 3, 3, 4, 5, 6, 8, 10, 12])
                va_unit = round(PRICE[p] * REBATE_RATE, 4)
                rows.append({
                    CLAIM["period"]: PERIOD_LABEL,
                    CLAIM["customer"]: c["name"],
                    CLAIM["cust_address"]: c["address"],
                    CLAIM["cust_city"]: c["city"],
                    CLAIM["cust_state"]: c["state"],
                    CLAIM["cust_zip"]: c["zip"],
                    CLAIM["distributor"]: b["claim_name"],
                    CLAIM["invoice_date"]: f"{PERIOD}-{rng.randint(1, 30):02d}",
                    CLAIM["invoice_no"]: f"INV{inv}",
                    CLAIM["product"]: p,
                    CLAIM["description"]: DESC[p],
                    CLAIM["cases"]: cases,
                    CLAIM["sales"]: round(cases * PRICE[p], 2),
                    CLAIM["va_unit"]: va_unit,
                    CLAIM["rebate"]: round(cases * va_unit, 2),
                })
    rng.shuffle(rows)
    return pd.DataFrame(rows)


def split_into_invoices(total_cases: int) -> list[int]:
    """Break a monthly total into invoice-sized lines."""
    parts = []
    while total_cases > 0:
        q = min(total_cases, rng.randint(4, 40))
        parts.append(q)
        total_cases -= q
    return parts


def build_reports(branches, claim):
    # plant shortfalls against the lines that survive exclusion, or a program customer's volume could hide them
    chain = claim[CLAIM["customer"]].str.lower().str.contains("|".join(c.lower() for c in PROGRAM_CHAINS))
    claimed = claim[~chain].groupby([CLAIM["distributor"], CLAIM["product"]])[CLAIM["cases"]].sum()
    claimed_all = claim.groupby([CLAIM["distributor"], CLAIM["product"]])[CLAIM["cases"]].sum()
    redist, erp = [], []
    nonlocal_txn = [5_100_000]

    def add(rows, cfg, b, product, cases, source):
        if cases <= 0:
            return
        nonlocal_txn[0] += 1
        for q in split_into_invoices(int(cases)):
            sales = round(q * PRICE[product] * rng.uniform(0.97, 1.0), 2)
            if source == "redist":
                rows.append({REDIST["account_name"]: b["redist_name"], REDIST["city"]: b["city"].upper(), REDIST["state"]: b["state"],
                             REDIST["zip"]: b["zip"], REDIST["description"]: DESC[product].upper(), REDIST["product"]: product,
                             REDIST["cases"]: q, REDIST["sales"]: sales})
            else:
                nonlocal_txn[0] += rng.randint(1, 7)
                rows.append({ERP["fiscal_year"]: 2027, ERP["period"]: 11, ERP["date"]: f"{PERIOD}-{rng.randint(1, 30):02d}",
                             ERP["txn"]: nonlocal_txn[0], ERP["po"]: f"PO{rng.randint(100000, 999999)}", ERP["parent"]: b["parent"].upper(),
                             ERP["account_name"]: f"{b['erp_name']} - {b['city']}", ERP["product"]: product, ERP["description"]: DESC[product],
                             ERP["state"]: b["state"], ERP["city"]: b["city"], ERP["cases"]: q, ERP["sales"]: sales})

    sister_surplus_needed = {}
    for b in branches:
        s = b["scenario"]
        prods = {p: int(claimed.get((b["claim_name"], p), 0)) for p, _, _ in PRODUCTS}
        if s not in ("short_sister", "short_none"):  # covered branches buy for every customer
            prods = {p: int(claimed_all.get((b["claim_name"], p), 0)) for p, _, _ in PRODUCTS}
        short_products = []
        if s in ("short_sister", "short_none"):
            have = [p for p, c in prods.items() if c > 0]
            short_products = rng.sample(have, k=min(len(have), rng.choice([1, 1, 2])))
        for p, c in prods.items():
            surplus = rng.randint(0, max(1, c // 6)) if c else rng.choice([0, 0, 0, rng.randint(4, 20)])
            if s == "unmatched":
                continue
            if s == "redist_full":
                add(redist, REDIST, b, p, c + surplus, "redist")
            elif s == "erp_only":
                add(erp, ERP, b, p, c + surplus, "erp")
            elif s == "erp_topup":
                part = int(c * rng.uniform(0.5, 0.85))
                add(redist, REDIST, b, p, part, "redist")
                add(erp, ERP, b, p, c - part + surplus, "erp")
            elif p in short_products:
                gap = 1 if s == "short_none" and rng.random() < 0.5 else rng.randint(2, max(3, c // 4))
                add(redist, REDIST, b, p, max(c - gap, 0), "redist")
                if s == "short_sister":
                    sister_surplus_needed[(b["parent"], p)] = sister_surplus_needed.get((b["parent"], p), 0) + gap
            else:
                add(redist, REDIST, b, p, c + surplus, "redist")

    # give a sister branch enough spare volume of the short product
    for (parent, p), gap in sister_surplus_needed.items():
        sisters = [b for b in branches if b["parent"] == parent and b["scenario"] == "redist_full"]
        if sisters:
            add(redist, REDIST, rng.choice(sisters), p, gap + rng.randint(2, 10), "redist")

    # sales to distributors the broker does not serve, so the reports are full-size
    acct = 90000
    for parent in NOISE_PARENTS:
        for city, state in rng.sample(CITIES, rng.randint(4, 8)):
            acct += rng.randint(5, 50)
            nb = {"parent": parent, "city": city, "state": state, "zip": f"{rng.randint(10000, 49999)}",
                  "redist_name": f"{parent.upper()} #{rng.randint(100, 999)}", "erp_name": f"{parent} Inc"}
            for p, _, _ in PRODUCTS:
                add(redist, REDIST, nb, p, rng.randint(80, 900), "redist")
                if rng.random() < 0.6:
                    add(erp, ERP, nb, p, rng.randint(60, 700), "erp")
    rd, ep = pd.DataFrame(redist), pd.DataFrame(erp)
    return rd.sample(frac=1, random_state=1).reset_index(drop=True), ep.sample(frac=1, random_state=2).reset_index(drop=True)


def build_exclusions(branches, new_branch):
    dist_rows = [
        {EXCL_DIST["name"]: DIRECT_PARENT, EXCL_DIST["match"]: "Parent", EXCL_DIST["reason"]: "Direct distributor", EXCL_DIST["since"]: "2025-03"},
        {EXCL_DIST["name"]: PROGRAM_PARENT, EXCL_DIST["match"]: "Parent", EXCL_DIST["reason"]: "Established rebate program", EXCL_DIST["since"]: "2024-07"},
    ]
    for b in branches:
        if b["parent"] == BRANCH_LISTED_PARENT:
            dist_rows.append({EXCL_DIST["name"]: f"{b['parent']} - {b['city']}, {b['state']}", EXCL_DIST["match"]: "Branch",
                              EXCL_DIST["reason"]: "Established rebate program", EXCL_DIST["since"]: "2025-11"})
    cust_rows = [{EXCL_CUST["name"]: c, EXCL_CUST["match"]: "Name contains", EXCL_CUST["reason"]: "Established rebate program",
                  EXCL_CUST["since"]: "2025-01"} for c in PROGRAM_CHAINS]
    return pd.DataFrame(dist_rows), pd.DataFrame(cust_rows)


def build_prior_notes_log(branches):
    """Last month's log: one hard-to-match name a person already confirmed, and recurring flags."""
    hard = next(b for b in branches if b["scenario"] == "redist_full" and b["parent"] == "Keystone Provisions")
    hard["claim_name"] = "KSP FOOD DIST #14"  # broker's shorthand, no fuzzy match would trust this
    manual = pd.DataFrame([{
        "Claim Distributor": hard["claim_name"], "Matched Source": "Redistributor", "Matched Name": hard["redist_name"],
        "Matched City": hard["city"].upper(), "Matched State": hard["state"], "Decision": "Match", "First Confirmed": "2026-08",
    }])
    flagged = [b for b in branches if b["scenario"] in ("short_sister", "short_none")][:2]
    recurring = pd.DataFrame([{
        "Distributor": f"{b['parent']} - {b['city']}, {b['state']}", "First Flagged": "2026-09",
        "Months Flagged": 2, "Last Note": "Short on one item; sister location checked with Sales",
    } for b in flagged])
    notes = pd.DataFrame([{"Note": "Riverbend Wholesale program is listed branch by branch; raise any new Riverbend branch as a question.",
                           "Added": "2026-10"}])
    return manual, recurring, notes


def main():
    OUT.mkdir(exist_ok=True)
    branches = build_branches()
    assign_scenarios(branches)
    manual, recurring, notes = build_prior_notes_log(branches)
    # two more naming problems: a typo the matcher can safely confirm, and a shorthand a person must confirm
    next(b for b in branches if b["parent"] == "Lakeshore Foods" and b["scenario"] == "redist_full")["claim_name"] = "Lakeshore Fds #31"
    g = next(b for b in branches if b["parent"] == "Granite State Foodservice" and b["scenario"] == "redist_full")
    g["claim_name"] = f"GRANITE ST FOOD SVC {g['city'].upper()}"

    # a branch of the branch-listed program parent that is not on the list yet
    city, state = next(c for c in CITIES if c not in {(b["city"], b["state"]) for b in branches if b["parent"] == BRANCH_LISTED_PARENT})
    new_branch = {"parent": BRANCH_LISTED_PARENT, "branch": f"{BRANCH_LISTED_PARENT} - {city}", "city": city, "state": state,
                  "claim_name": f"{BRANCH_LISTED_PARENT} - {city}", "is_hub": False, "scenario": "unmatched",
                  "zip": f"{rng.randint(10000, 49999)}", "redist_name": "", "erp_name": ""}

    customers = build_customers(branches + [new_branch])
    claim = build_claim(branches, customers, new_branch)
    redist, erp = build_reports(branches, claim)
    excl_dist, excl_cust = build_exclusions(branches, new_branch)

    claim.to_excel(OUT / f"broker_claim_{PERIOD}.xlsx", index=False)
    redist.to_csv(OUT / f"redistributor_sales_{PERIOD}.csv", index=False)
    erp.to_csv(OUT / f"erp_direct_sales_{PERIOD}.csv", index=False)
    with pd.ExcelWriter(OUT / "inclusion_exclusion_list.xlsx") as xw:
        excl_dist.to_excel(xw, sheet_name="Distributors", index=False)
        excl_cust.to_excel(xw, sheet_name="End Customers", index=False)
    with pd.ExcelWriter(OUT / f"notes_log_{PRIOR}.xlsx") as xw:
        manual.to_excel(xw, sheet_name="Manual Matches", index=False)
        recurring.to_excel(xw, sheet_name="Recurring Flags", index=False)
        notes.to_excel(xw, sheet_name="Process Notes", index=False)

    # answer key for tests, not an input to the workflow
    pd.DataFrame([{k: b[k] for k in ("parent", "city", "state", "claim_name", "scenario")} for b in branches + [new_branch]]) \
        .to_csv(ROOT / "tests" / "answer_key.csv", index=False)

    print(f"claim lines: {len(claim):,}  rebate claimed: ${claim[CLAIM['rebate']].sum():,.2f}")
    print(f"redistributor lines: {len(redist):,}  ERP lines: {len(erp):,}")


if __name__ == "__main__":
    main()
