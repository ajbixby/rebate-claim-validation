"""Workflow 1: build the draft validation workbook.

    python run_workflow1.py                       # uses sample_data/
    python run_workflow1.py --period "November 2026" claim.xlsx redist.csv erp.csv exclusions.xlsx [notes_log.xlsx]
"""

import argparse
from pathlib import Path

from rebate_validator.checks import run_checks, write_checks
from rebate_validator.engine import run
from rebate_validator.loader import load
from rebate_validator.workbook import write

ROOT = Path(__file__).parent


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="*", help="input files in any order; defaults to sample_data/")
    ap.add_argument("--period", default="November 2026")
    ap.add_argument("--new-exclusions", default="", help="new distributor exclusions this period, one per line")
    ap.add_argument("--out", default=str(ROOT / "output"))
    a = ap.parse_args()

    files = a.files or sorted(str(p) for p in (ROOT / "sample_data").iterdir() if p.suffix in (".csv", ".xlsx"))
    inp, log = load(files, a.period, a.new_exclusions)
    print("\n".join(log))
    result = run(inp)
    out = Path(a.out)
    out.mkdir(exist_ok=True)
    path = out / f"Broker_Rebate_{a.period.replace(' ', '_')}_DRAFT.xlsx"
    write(inp, result, path)
    checks = run_checks(path, result)
    write_checks(path, checks)

    m = result.metrics
    print(f"\nWrote {path}")
    print(f"Rebate claimed {m['claim_rebate']:,.2f} | after exclusions {m['rebate_after_exclusions']:,.2f} | "
          f"validated {m['validated_rebate']:,.2f} | under review {m['unvalidated_rebate']:,.2f}")
    print(f"{m['pct_cases_supported']:.1%} of cases supported | {m['flagged_distributors']} of {m['distributors']} distributors flagged")
    for name, ok, detail in checks:
        print(f"  {'PASS' if ok else 'FAIL'}  {name}")
    print(f"{len(result.questions)} questions for the analyst")


if __name__ == "__main__":
    main()
