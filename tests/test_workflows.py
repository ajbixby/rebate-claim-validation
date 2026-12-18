"""Run Workflow 1 on the sample month and compare with the generator's answer key."""

from pathlib import Path

import pandas as pd
import pytest

from rebate_validator import config as C
from rebate_validator.checks import run_checks
from rebate_validator.engine import run
from rebate_validator.loader import load
from rebate_validator.workbook import write

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def result():
    files = sorted(str(p) for p in (ROOT / "sample_data").iterdir() if p.suffix in (".csv", ".xlsx"))
    inp, _ = load(files, "November 2026")
    return inp, run(inp)


@pytest.fixture(scope="module")
def key():
    return pd.read_csv(ROOT / "tests" / "answer_key.csv")


def test_every_branch_located(result, key):
    d = result[1].distributors.merge(key, left_on="distributor", right_on="claim_name")
    assert len(d) == len(result[1].distributors)
    assert (d["city_x"] == d["city_y"]).all()


def test_exclusions_tie_out(result):
    m = result[1].metrics
    assert m["rebate_after_exclusions"] + m["excluded_rebate"] == pytest.approx(m["claim_rebate"], abs=0.01)


def test_excluded_parents_never_included(result):
    lines = result[1].lines
    for parent in ("Copperline", "Bayfront"):
        sel = lines["distributor"].str.contains(parent, case=False)
        assert sel.any() and not lines.loc[sel, "included"].any()


def test_flags_match_planted_problems(result, key):
    d = result[1].distributors.merge(key, left_on="distributor", right_on="claim_name")
    flagged = set(d.loc[d["verdict"] == "Flagged", "distributor"])
    planted = set(d.loc[d["scenario"].isin(["short_sister", "short_none", "unmatched"]), "distributor"])
    assert planted <= flagged
    extra = flagged - planted
    assert all("GRANITE ST" in x for x in extra)  # needs a person to confirm the match


def test_no_product_offsets_another(result):
    det = result[1].detail
    assert (det["supported_cases"] <= det["claimed_cases"]).all()
    assert (det["supported_cases"] <= det["redist_cases"] + det["erp_cases"]).all()


def test_workbook_checks_pass(result, tmp_path):
    inp, r = result
    path = write(inp, r, tmp_path / "draft.xlsx")
    assert all(ok for _, ok, _ in run_checks(path, r))
