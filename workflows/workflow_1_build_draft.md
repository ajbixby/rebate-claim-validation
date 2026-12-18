# Workflow 1: Build Draft Validation

These are the instructions the workflow follows, written in my own words for this demo. The code in `rebate_validator/` carries out each step exactly as described here.

**Purpose:** test the broker's monthly rebate claim against actual sales and produce a draft workbook for an analyst to review. A person reviews and approves every figure before any payment or deduction.

## Inputs

| Input | Required | Notes |
|---|---|---|
| Period label | Yes | e.g. November 2026 |
| Broker claim backup | Yes | One row per sale to an end customer. Names the distributor but not its location. May have one sheet per month. |
| Redistributor sales report | Yes | What each distributor branch received from the redistributor |
| ERP direct sales report | Yes | The company's own sales to distributor branches, with parent company |
| Inclusion/exclusion list | Yes | Distributors and end customers already covered by another agreement |
| Prior month notes log | No | Blank in the first month |
| New exclusions this period | No | Free text |

## Step 1: Read the files and apply exclusions

1. Identify each file by its columns, not its filename.
2. Work out where each distributor branch is. Use a city named in the distributor field when there is one. Otherwise use the city where most of that distributor's end customers are.
3. **Pass 1, distributors.** Exclude direct distributors and distributors already in an established rebate program, plus any new exclusions given this period. If a program is listed branch by branch and a new branch of that distributor appears, exclude it provisionally and raise it as a question.
4. **Pass 2, end customers.** From what is left, exclude end customers already in an established rebate program. Names vary ("Big Sky Burger Co #32"), so match on the program name appearing anywhere in the customer name.
5. Everything left is an inclusion. Totals must tie: included + excluded = claim.

## Step 2: Match and give verdicts

1. Match each included distributor to the sales reports in this order:
   1. matches confirmed by an analyst in the notes log (including "Do not match")
   2. exact name and same city and state
   3. close name, confirmed by the same city and state, sharing a distinctive word (not just "Foods" or "Supply")
2. A weaker possible match is **never used**. List it as a question for the analyst.
3. Test coverage product by product. Check the redistributor first. The ERP report tops up only what the redistributor leaves short:
   `supported = min(claimed, redistributor + ERP)` for each product. A surplus on one product never covers a shortage on another.
4. Any shortfall flags the distributor, even one case of one product.
5. For each short product, look for sister locations of the same parent with spare volume, same state first. Say whether one covers the full shortfall. Always suggest checking earlier months this fiscal year for surplus (the product keeps, so earlier purchases can cover later sales).
6. Mark each flag new, recurring (flagged last month too) or resolved.
7. Short cases are not deducted. They are reported as "rebate under review" until a person validates them or Sales approves paying as claimed.

## Step 3: Build the workbook

**Executive Summary**, one page an executive can read first:
- a box of four figures: rebate amount after exclusions, % of cases supported, unsupported cases, flagged distributors
- a recommendation that explains those figures and, when the checks pass, recommends approving the rebate amount
- tables of rebate and cases (claimed, supported, unsupported) and of what was excluded
- each flagged distributor with its location, short cases, rebate under review and why it was flagged

**Dig Deeper**, one line per distributor: the broker's name and cases, the redistributor's name, cases and city/state, the ERP's name, cases and city/state when it was needed to cover the claim, how each name was matched, whether the names are confirmed, and a comment naming the short products.

Other tabs: Read Me First, Review Checklist, Flagged Distributors, All Distributors, Product Comparison, Supported Claims, Inclusion-Exclusion Status, Excluded Distributors, plain copies of the claim and both sales reports, and Notes Log. Use the standard exclusion labels. Flagged Distributors has blank Explanation and Decision columns for the analyst.

## Step 4: Check the workbook

Reopen the saved workbook and run seven read-only checks:

1. Rebate tie-out: included + excluded = claim, and every line's total rebate = quantity x rebate per case = 5% of sales
2. Row counts
3. Totals
4. Distributor counts
5. Flagged list agrees between tabs
6. No blank statuses
7. Summary figures agree with the tabs

Report failures. Do not fix them.

## Outputs

- `Broker_Rebate_<period>_DRAFT.xlsx` with the tabs above
- Review Checklist: PASS/FAIL results, headline figures, matches to confirm and questions for the analyst

**Hand-off:** the analyst reviews the draft, fills in Explanation and Decision, confirms or removes matches in the Notes Log tab, and saves it as the final validation report.
