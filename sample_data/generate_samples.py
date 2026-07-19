"""
Generates two sample Excel files (bank_statement_sample.xlsx and
bank_book_sample.xlsx) so you can test-drive the reconciliation system
before using real PTV data.
"""
import pandas as pd
from datetime import datetime, timedelta
import random

random.seed(42)
start_date = datetime(2026, 6, 1)

# Base set of "real" transactions
base_txns = []
for i in range(1, 41):
    d = start_date + timedelta(days=random.randint(0, 28))
    amount = round(random.choice([-1, 1]) * random.uniform(5000, 500000), 2)
    ref = f"CHQ{1000+i}"
    desc = random.choice([
        "Salary Payment", "Vendor Payment - Office Supplies", "Electricity Bill Payment",
        "Advertisement Revenue", "Ticket Sales Deposit", "Fuel Reimbursement",
        "Rent Payment - PTV Building", "Government Grant Deposit", "Equipment Purchase",
        "Consultancy Fee", "Utility Bill", "Freight Charges"
    ])
    base_txns.append({"date": d, "desc": desc, "ref": ref, "amount": amount})

bank_rows, book_rows = [], []

for t in base_txns:
    # Most match exactly
    bank_rows.append({
        "Date": t["date"].strftime("%d/%m/%Y"), "Particulars": t["desc"],
        "Cheque No": t["ref"], "Amount": t["amount"]
    })
    book_rows.append({
        "Date": t["date"].strftime("%d/%m/%Y"), "Description": t["desc"],
        "Reference": t["ref"], "Amount": t["amount"]
    })

# A few with slightly different clearing dates (bank clears later) -> should still match (date tolerance)
for i in range(3):
    t = base_txns[i]
    bank_rows[i]["Date"] = (datetime.strptime(t["date"].strftime("%d/%m/%Y"), "%d/%m/%Y") + timedelta(days=2)).strftime("%d/%m/%Y")

# A couple of disputed (same ref, different amount)
for i in range(38, 40):
    bank_rows[i]["Amount"] = round(bank_rows[i]["Amount"] + 500, 2)

# Add a few transactions only in bank statement (bank charges, etc - not yet booked)
for i in range(5):
    d = start_date + timedelta(days=random.randint(0, 28))
    bank_rows.append({
        "Date": d.strftime("%d/%m/%Y"), "Particulars": f"Bank Service Charges {i+1}",
        "Cheque No": f"BC{i+1}", "Amount": -round(random.uniform(50, 1500), 2)
    })

# Add a few transactions only in bank book (cheques issued but not yet cleared)
for i in range(5):
    d = start_date + timedelta(days=random.randint(0, 28))
    book_rows.append({
        "Date": d.strftime("%d/%m/%Y"), "Description": f"Cheque Issued - Not Yet Cleared {i+1}",
        "Reference": f"CHQU{i+1}", "Amount": -round(random.uniform(10000, 100000), 2)
    })

random.shuffle(bank_rows)
random.shuffle(book_rows)

bank_df = pd.DataFrame(bank_rows)
book_df = pd.DataFrame(book_rows)

# Simulate a real bank statement having a title/logo rows before the actual header
with pd.ExcelWriter("sample_data/bank_statement_sample.xlsx", engine="xlsxwriter") as writer:
    workbook = writer.book
    ws = workbook.add_worksheet("Statement")
    ws.write(0, 0, "XYZ BANK LIMITED - ACCOUNT STATEMENT")
    ws.write(1, 0, "Account Title: Pakistan Television Corporation Ltd")
    ws.write(2, 0, "")
    headers = list(bank_df.columns)
    for c, h in enumerate(headers):
        ws.write(3, c, h)
    for r, row in enumerate(bank_df.itertuples(index=False), start=4):
        for c, val in enumerate(row):
            ws.write(r, c, val)

book_df.to_excel("sample_data/bank_book_sample.xlsx", index=False, sheet_name="Bank Book")

print("Sample files created:")
print(" - sample_data/bank_statement_sample.xlsx")
print(" - sample_data/bank_book_sample.xlsx")
