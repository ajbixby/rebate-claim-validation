# Rebate Claim Validation

A two-step workflow that checks a broker's monthly rebate claim against actual sales, product by product, and hands a person a draft report to review.

I built the original at work in my employer's AI platform. It cut a monthly process from several weeks to one day, and it saves thousands of dollars a month by catching sales already covered by other agreements. This repo is a rebuild with **invented data**: every company, customer, product, rate and figure is made up, and any resemblance to a real business is coincidental.

## The problem

A broker sells our product to food distributors and claims a rebate (5% in this demo, an invented rate) on those sales each month. The claim backup lists every sale to an end customer (restaurants, hospitals, stadiums), often more than 10,000 lines. Before paying, we have to:

1. **Exclude** sales already covered by another agreement: direct distributors, distributors in an established rebate program, and end customers in a program, even when they are new to the claim.
2. **Validate** what is left against our own sales reports (tens of thousands of lines from a redistributor and from our ERP), down to the product number.
3. **Flag** any distributor whose purchases don't cover what the broker claims, even by one case, and work out where the missing volume might be.

## How it works

```mermaid
flowchart LR
    subgraph In[Monthly uploads]
        A[Broker claim backup]
        B[Redistributor sales]
        C[ERP direct sales]
        D[Inclusion/exclusion list]
        E[Last month's notes log]
    end
    In --> W1[Workflow 1<br/>exclude, match,<br/>validate, check]
    W1 --> R[Draft workbook<br/>+ questions]
    R --> P{{Analyst reviews<br/>and decides}}
    P --> W2[Workflow 2<br/>finalize and log]
    W2 --> F[Payment backup]
    W2 --> N[Next month's notes log]
    N -. feeds .-> E
```

**Workflow 1: build the draft** ([instructions](workflows/workflow_1_build_draft.md))
- Works out which file is which from its columns, and where each distributor branch is. The claim gives no distributor location, so it uses a city in the name or where that distributor's customers are.
- Two exclusion passes (distributors, then end customers), with the totals tied out.
- Matches distributors to sales: analyst-confirmed matches from last month first, then exact, then close names confirmed by city and state. Weaker matches become **questions, never guesses**.
- Checks the redistributor first and lets the ERP top up only what's short. `supported = min(claimed, redistributor + ERP)` per product, so a surplus on one product never hides a shortage on another.
- For each shortfall, names sister locations of the same parent with spare volume, closest first.
- Writes a 14-tab workbook: a one-page executive summary with a recommendation, and a Dig Deeper tab with one line per distributor showing the broker's name and cases beside each sales source's name, cases and location, so a reviewer can confirm every name match at a glance.
- Reopens the workbook and runs seven read-only checks. Failures are reported, not fixed, and a failed check replaces the recommendation with "Do not approve yet".

**Workflow 2: finalize and log** ([instructions](workflows/workflow_2_finalize_and_log.md))
- Compares the analyst's edited report with the original draft and records every match added, changed or removed.
- Classifies flags as new, recurring or resolved, and writes a notes log that next month's run reads first. The workflow remembers each decision a person made.

## Sample run

| | |
|---|---|
| Claim lines | 11,533 |
| Sales lines checked | about 27,400 |
| Distributors validated | 161 |
| Rebate claimed | $92,967.22 |
| Excluded before matching | $8,432.63 |
| Cases supported by sales | 98.2% |
| Distributors flagged | 16 of 161 |
| Questions for the analyst | 2 |
| Checks passed | 7 of 7 |

## Design choices

- **A person makes the call.** The workflow never deducts a short case or trusts an uncertain match. It flags, explains and suggests, then the analyst and Sales decide.
- **Same answer every run.** The steps are written out as instructions, and the arithmetic runs as code, so a coworker can upload the same files and get the same report.
- **It learns month to month.** Confirmed matches, "do not match" decisions and recurring flags carry forward through the notes log.
- **Messy on purpose.** The invented data includes inconsistent distributor names, program customers spelled several ways, a new branch of a program distributor, a distributor with no matching sales, and one short by a single case.

**See the output without running anything:** [draft workbook](examples/Broker_Rebate_November_2026_DRAFT.xlsx) and [notes log](examples/November_2026_Rebate_Validation_Notes_Log.xlsx).

## Run it

```bash
pip install -r requirements.txt
python scripts/generate_sample_data.py   # invented month of data
python run_workflow1.py                  # draft workbook in output/
python scripts/simulate_review.py        # plays the analyst
python run_workflow2.py                  # notes log and backup
streamlit run app.py                     # or do it all in the browser
```

Column names for every input live in one file, [`rebate_validator/config.py`](rebate_validator/config.py).

## Layout

```
workflows/          the instructions each workflow follows
rebate_validator/   engine.py (steps 1-2), workbook.py (step 3), checks.py (step 4), finalize.py (workflow 2)
scripts/            invented-data generator and a simulated analyst review
sample_data/        one invented month
tests/              checks against the generator's answer key
examples/           the draft workbook and notes log from the sample run
app.py              upload screen
```

Built with Claude Code from my own description of the process.
