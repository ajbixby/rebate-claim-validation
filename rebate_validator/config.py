"""Settings and column names, in one place.

Every input file is read through these maps, so a report with different
headers only needs this file changed.
"""

REBATE_RATE = 0.05  # invented rate: 5% of sales on every claim line

# Broker claim backup: one row per sale to an end customer.
# It names the distributor but not the distributor's location.
CLAIM = {
    "period": "Period",
    "customer": "Location",
    "cust_address": "Address",
    "cust_city": "City",
    "cust_state": "State",
    "cust_zip": "Zip",
    "distributor": "Distributor",
    "invoice_date": "Transaction Date",
    "invoice_no": "Invoice #",
    "product": "Product #",
    "description": "Product Description",
    "cases": "Quantity",
    "sales": "Sales $",
    "va_unit": "Rebate Per Case",
    "rebate": "Total Rebate",
}

# Redistributor report: what each distributor branch received from the redistributor
REDIST = {
    "account_name": "Customer Name",
    "city": "Shipping City",
    "state": "State",
    "zip": "Zip",
    "description": "Item Description",
    "product": "Item #",
    "cases": "Quantity Received",
    "sales": "Dollars",
}

# ERP direct sales (BI report): the company's own sales to distributor branches
ERP = {
    "fiscal_year": "Fiscal Year",
    "period": "Period",
    "date": "Transaction Date",
    "txn": "Transaction #",
    "po": "PO #",
    "parent": "Parent Company",
    "account_name": "Account Name",
    "product": "Product #",
    "description": "Product Description",
    "state": "Ship State",
    "city": "Ship City",
    "cases": "Cases Sold",
    "sales": "Net Sales Dollars",
}

# Inclusion/exclusion list: one sheet each for distributors and end customers
EXCL_DIST = {"name": "Distributor", "match": "Match On", "reason": "Reason", "since": "Since"}
EXCL_CUST = {"name": "End Customer", "match": "Match On", "reason": "Reason", "since": "Since"}

# Standard exclusion labels
LABEL_DIRECT = "Excluded: direct distributor"
LABEL_PROGRAM_DIST = "Excluded: distributor in established program"
LABEL_PROGRAM_CUST = "Excluded: end customer in established program"
LABEL_PROVISIONAL = "Excluded (provisional): new branch of excluded parent, confirm"
LABEL_INCLUDED = "Included"

# Fuzzy name match: score needed before a city/state check is allowed to confirm it
FUZZY_CONFIRM = 0.85
FUZZY_SUGGEST = 0.65
