"""Workflow 2: finalize the reviewed validation and write next month's notes log.

    python run_workflow2.py        # uses output/ DRAFT and FINAL plus sample_data/notes_log_2026-10.xlsx
    python run_workflow2.py --draft D.xlsx --final F.xlsx --prior-log L.xlsx --period "November 2026"
"""

import argparse
from pathlib import Path

from rebate_validator.finalize import run

ROOT = Path(__file__).parent

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--period", default="November 2026")
    ap.add_argument("--draft", default=str(ROOT / "output" / "Broker_Rebate_November_2026_DRAFT.xlsx"))
    ap.add_argument("--final", default=str(ROOT / "output" / "Broker_Rebate_November_2026_FINAL.xlsx"))
    ap.add_argument("--prior-log", default=str(ROOT / "sample_data" / "notes_log_2026-10.xlsx"))
    ap.add_argument("--notes", default="Granite State Greensboro appears as 'GRANITE ST FOOD SVC'; saved as a manual match.")
    ap.add_argument("--out", default=str(ROOT / "output"))
    a = ap.parse_args()
    log, backup, summary = run(a.draft, a.final, a.period, Path(a.out), a.prior_log or None, a.notes)
    print(f"Wrote {log}\nWrote {backup}\n")
    print("\n".join(summary))
