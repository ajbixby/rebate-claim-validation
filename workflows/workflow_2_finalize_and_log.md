# Workflow 2: Finalize and Log

**Purpose:** turn the analyst-reviewed validation into payment backup and a notes log for next month's run. Run it with the same period label as the draft.

## Inputs

| Input | Required | Notes |
|---|---|---|
| Period label | Yes | Must match the draft |
| Original, unedited draft from Workflow 1 | Yes | |
| Final reviewed validation report | Yes | Read only, never changed |
| Prior month notes log | No | |
| Notes for next month | No | Specific details, rules or changes |

## Step 1: Inclusion/exclusion backup

Copy the Inclusion-Exclusion Status tab into its own workbook with an **INCLUSIONS ONLY** totals block (Total Sales and Total Rebate). Check that the inclusions-only rebate equals the report's rebate after exclusions.

## Step 2: Notes log

1. Compare the original draft with the final report and capture every match the analyst added, changed or removed. A removed match becomes "Do not match", so it is never suggested again.
2. Classify each flag as new, recurring or resolved, and carry the analyst's decision and explanation forward.
3. Merge everything with the prior log. No analyst names are recorded.

## Outputs

- `<period>_Inclusion-Exclusion_List.xlsx`
- `<period>_Rebate_Validation_Notes_Log.xlsx`: Manual Matches, Recurring Flags, Excluded Distributors, Excluded Customers, Process Notes, Change History, Period Summary
- Plain-language summary: counts of matches, flags and exclusions, and the rebate check result

## Manual follow-up

A person confirms totals, completes the payment request and submits it for approval. Next month, upload the new notes log as the prior month notes log in Workflow 1.

*Left out of this demo: coding each line to a general ledger account and the customer-facing PDF backup.*
