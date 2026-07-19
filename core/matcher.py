"""
matcher.py
----------
The core reconciliation engine. Takes two standardized DataFrames
(Bank Statement side and Bank Book / Ledger side) and produces:

    - matched            : transactions confidently matched (exact / probable)
    - disputed           : same reference/date but amount mismatch (needs review)
    - unmatched_bank      : present in bank statement only
    - unmatched_book      : present in bank book only

Standardized columns expected on both sides (after mapping in the UI):
    txn_date, description, reference, debit, credit, amount

`amount` is signed: positive = credit/deposit, negative = debit/withdrawal
(we compute it from debit/credit if not directly given).
"""

import pandas as pd
import numpy as np
from rapidfuzz import fuzz


DATE_TOLERANCE_DAYS = 3   # bank clears a cheque a few days after book entry - normal
AMOUNT_TOLERANCE = 0.5    # paisa/rounding tolerance


def _prep(df, side):
    df = df.copy()
    df["txn_date"] = pd.to_datetime(df["txn_date"], errors="coerce")
    df["amount"] = pd.to_numeric(df["amount"], errors="coerce").fillna(0.0)
    df["description"] = df["description"].fillna("").astype(str).str.strip()
    df["reference"] = df.get("reference", "").fillna("").astype(str).str.strip()
    df["_row_id"] = [f"{side}_{i}" for i in range(len(df))]
    df["_matched"] = False
    return df


def reconcile(bank_df, book_df, date_tolerance=DATE_TOLERANCE_DAYS,
              amount_tolerance=AMOUNT_TOLERANCE, use_fuzzy_description=True,
              fuzzy_threshold=80, progress_callback=None):
    """
    Main entry point. Returns a dict with 4 DataFrames:
    matched, disputed, unmatched_bank, unmatched_book
    plus a summary dict of counts/totals.
    """
    bank = _prep(bank_df, "BANK")
    book = _prep(book_df, "BOOK")

    matched_pairs = []
    disputed_pairs = []

    total_steps = 3
    step = 0

    # ---------- PASS 1: exact match on reference + amount (within tolerance) ----------
    if "reference" in bank.columns and "reference" in book.columns:
        bank_ref_idx = {}
        for i, row in bank[bank["reference"] != ""].iterrows():
            bank_ref_idx.setdefault(row["reference"], []).append(i)

        for j, brow in book[book["reference"] != ""].iterrows():
            if book.at[j, "_matched"]:
                continue
            candidates = bank_ref_idx.get(brow["reference"], [])
            for i in candidates:
                if bank.at[i, "_matched"]:
                    continue
                if abs(bank.at[i, "amount"] - brow["amount"]) <= amount_tolerance:
                    bank.at[i, "_matched"] = True
                    book.at[j, "_matched"] = True
                    matched_pairs.append((i, j, "Exact (Reference + Amount)"))
                    break
    step += 1
    if progress_callback:
        progress_callback(step / total_steps, "Matched by reference number...")

    # ---------- PASS 2: match on amount + date within tolerance window ----------
    remaining_bank = bank[~bank["_matched"]].copy()
    remaining_book = book[~book["_matched"]].copy()

    # group remaining bank rows by rounded amount for faster lookup
    bank_by_amount = {}
    for i, row in remaining_bank.iterrows():
        bank_by_amount.setdefault(round(row["amount"], 2), []).append(i)

    for j, brow in remaining_book.iterrows():
        if book.at[j, "_matched"]:
            continue
        key = round(brow["amount"], 2)
        candidates = bank_by_amount.get(key, [])
        best_i, best_diff = None, None
        for i in candidates:
            if bank.at[i, "_matched"]:
                continue
            if pd.isna(bank.at[i, "txn_date"]) or pd.isna(brow["txn_date"]):
                day_diff = 0
            else:
                day_diff = abs((bank.at[i, "txn_date"] - brow["txn_date"]).days)
            if day_diff <= date_tolerance:
                if best_diff is None or day_diff < best_diff:
                    best_i, best_diff = i, day_diff
        if best_i is not None:
            bank.at[best_i, "_matched"] = True
            book.at[j, "_matched"] = True
            matched_pairs.append((best_i, j, "Probable (Amount + Date)"))

    step += 1
    if progress_callback:
        progress_callback(step / total_steps, "Matched by amount + date...")

    # ---------- PASS 3: fuzzy description match for same amount (possible disputed / probable) ----------
    remaining_bank = bank[~bank["_matched"]].copy()
    remaining_book = book[~book["_matched"]].copy()

    if use_fuzzy_description and len(remaining_bank) and len(remaining_book):
        bank_by_amount = {}
        for i, row in remaining_bank.iterrows():
            bank_by_amount.setdefault(round(row["amount"], 2), []).append(i)

        for j, brow in remaining_book.iterrows():
            if book.at[j, "_matched"]:
                continue
            key = round(brow["amount"], 2)
            candidates = bank_by_amount.get(key, [])
            best_i, best_score = None, 0
            for i in candidates:
                if bank.at[i, "_matched"]:
                    continue
                score = fuzz.token_set_ratio(brow["description"], bank.at[i, "description"])
                if score > best_score:
                    best_i, best_score = i, score
            if best_i is not None and best_score >= fuzzy_threshold:
                bank.at[best_i, "_matched"] = True
                book.at[j, "_matched"] = True
                matched_pairs.append((best_i, j, f"Probable (Description match {best_score:.0f}%)"))

    step += 1
    if progress_callback:
        progress_callback(step / total_steps, "Matched by description similarity...")

    # ---------- DISPUTED: same reference, amount differs ----------
    if "reference" in bank.columns and "reference" in book.columns:
        remaining_bank = bank[~bank["_matched"]]
        remaining_book = book[~book["_matched"]]
        bank_ref_idx = {}
        for i, row in remaining_bank[remaining_bank["reference"] != ""].iterrows():
            bank_ref_idx.setdefault(row["reference"], []).append(i)

        for j, brow in remaining_book[remaining_book["reference"] != ""].iterrows():
            candidates = bank_ref_idx.get(brow["reference"], [])
            for i in candidates:
                if bank.at[i, "_matched"] or book.at[j, "_matched"]:
                    continue
                # same reference but amount doesn't match -> dispute
                bank.at[i, "_matched"] = True
                book.at[j, "_matched"] = True
                disputed_pairs.append((i, j, "Amount mismatch on same reference"))
                break

    # ---------- Build output frames ----------
    matched_rows = []
    for i, j, method in matched_pairs:
        b, k = bank.loc[i], book.loc[j]
        matched_rows.append({
            "Match Type": method,
            "Bank Date": b["txn_date"], "Bank Description": b["description"],
            "Bank Reference": b["reference"], "Bank Amount": b["amount"],
            "Book Date": k["txn_date"], "Book Description": k["description"],
            "Book Reference": k["reference"], "Book Amount": k["amount"],
            "Difference": round(b["amount"] - k["amount"], 2),
        })
    matched_df = pd.DataFrame(matched_rows)

    disputed_rows = []
    for i, j, reason in disputed_pairs:
        b, k = bank.loc[i], book.loc[j]
        disputed_rows.append({
            "Dispute Reason": reason,
            "Bank Date": b["txn_date"], "Bank Description": b["description"],
            "Bank Reference": b["reference"], "Bank Amount": b["amount"],
            "Book Date": k["txn_date"], "Book Description": k["description"],
            "Book Reference": k["reference"], "Book Amount": k["amount"],
            "Difference": round(b["amount"] - k["amount"], 2),
        })
    disputed_df = pd.DataFrame(disputed_rows)

    unmatched_bank_df = bank[~bank["_matched"]][
        ["txn_date", "description", "reference", "amount"]
    ].rename(columns={
        "txn_date": "Date", "description": "Description",
        "reference": "Reference", "amount": "Amount"
    }).reset_index(drop=True)

    unmatched_book_df = book[~book["_matched"]][
        ["txn_date", "description", "reference", "amount"]
    ].rename(columns={
        "txn_date": "Date", "description": "Description",
        "reference": "Reference", "amount": "Amount"
    }).reset_index(drop=True)

    summary = {
        "total_bank_rows": len(bank),
        "total_book_rows": len(book),
        "matched_count": len(matched_df),
        "disputed_count": len(disputed_df),
        "unmatched_bank_count": len(unmatched_bank_df),
        "unmatched_book_count": len(unmatched_book_df),
        "matched_amount": matched_df["Bank Amount"].sum() if len(matched_df) else 0.0,
        "disputed_amount": disputed_df["Difference"].abs().sum() if len(disputed_df) else 0.0,
        "unmatched_bank_amount": unmatched_bank_df["Amount"].sum() if len(unmatched_bank_df) else 0.0,
        "unmatched_book_amount": unmatched_book_df["Amount"].sum() if len(unmatched_book_df) else 0.0,
    }

    return {
        "matched": matched_df,
        "disputed": disputed_df,
        "unmatched_bank": unmatched_bank_df,
        "unmatched_book": unmatched_book_df,
        "summary": summary,
    }
