"""
exporter.py
-----------
Exports reconciliation results into a single, nicely formatted multi-sheet
Excel workbook that PTV accounts staff can directly print / file / email.
"""

import io
import pandas as pd
from datetime import datetime


def export_to_excel(results, statement_name="Bank Statement", book_name="Bank Book"):
    """
    results: dict returned by matcher.reconcile()
    Returns: BytesIO buffer containing the .xlsx file
    """
    buffer = io.BytesIO()

    with pd.ExcelWriter(buffer, engine="xlsxwriter", datetime_format="dd-mmm-yyyy") as writer:
        workbook = writer.book

        header_fmt = workbook.add_format({
            "bold": True, "bg_color": "#1F4E78", "font_color": "white",
            "border": 1, "align": "center", "valign": "vcenter"
        })
        title_fmt = workbook.add_format({"bold": True, "font_size": 14, "font_color": "#1F4E78"})
        subtitle_fmt = workbook.add_format({"italic": True, "font_size": 10, "font_color": "#555555"})
        money_fmt = workbook.add_format({"num_format": "#,##0.00"})
        matched_fmt = workbook.add_format({"bg_color": "#E2EFDA"})
        disputed_fmt = workbook.add_format({"bg_color": "#FCE4D6"})
        unmatched_fmt = workbook.add_format({"bg_color": "#FFF2CC"})

        # ---------------- SUMMARY SHEET ----------------
        ws = workbook.add_worksheet("Summary")
        writer.sheets["Summary"] = ws
        ws.write("A1", "PTV Headquarters — Bank Reconciliation Report", title_fmt)
        ws.write("A2", f"Statement: {statement_name}   |   Book: {book_name}", subtitle_fmt)
        ws.write("A3", f"Generated: {datetime.now().strftime('%d-%b-%Y %H:%M')}", subtitle_fmt)

        s = results["summary"]
        rows = [
            ("Total transactions in Bank Statement", s["total_bank_rows"], ""),
            ("Total transactions in Bank Book", s["total_book_rows"], ""),
            ("", "", ""),
            ("Matched transactions", s["matched_count"], s["matched_amount"]),
            ("Disputed transactions (amount mismatch)", s["disputed_count"], s["disputed_amount"]),
            ("Unmatched — in Bank Statement only", s["unmatched_bank_count"], s["unmatched_bank_amount"]),
            ("Unmatched — in Bank Book only", s["unmatched_book_count"], s["unmatched_book_amount"]),
        ]
        ws.write_row("A5", ["Category", "Count", "Amount (Rs.)"], header_fmt)
        r = 5
        for label, count, amount in rows:
            ws.write(r, 0, label)
            ws.write(r, 1, count)
            if amount != "":
                ws.write(r, 2, amount, money_fmt)
            r += 1
        ws.set_column("A:A", 45)
        ws.set_column("B:C", 20)

        # ---------------- MATCHED SHEET ----------------
        matched = results["matched"]
        matched.to_excel(writer, sheet_name="Matched", index=False, startrow=1)
        ws2 = writer.sheets["Matched"]
        ws2.write(0, 0, f"Matched Transactions ({len(matched)})", title_fmt)
        _format_sheet(ws2, matched, header_fmt, matched_fmt, money_cols=["Bank Amount", "Book Amount", "Difference"])

        # ---------------- DISPUTED SHEET ----------------
        disputed = results["disputed"]
        disputed.to_excel(writer, sheet_name="Disputed", index=False, startrow=1)
        ws3 = writer.sheets["Disputed"]
        ws3.write(0, 0, f"Disputed Transactions — Needs Review ({len(disputed)})", title_fmt)
        _format_sheet(ws3, disputed, header_fmt, disputed_fmt, money_cols=["Bank Amount", "Book Amount", "Difference"])

        # ---------------- UNMATCHED (BANK ONLY) ----------------
        ub = results["unmatched_bank"]
        ub.to_excel(writer, sheet_name="Unmatched-BankOnly", index=False, startrow=1)
        ws4 = writer.sheets["Unmatched-BankOnly"]
        ws4.write(0, 0, f"In Bank Statement but NOT in Bank Book ({len(ub)})", title_fmt)
        _format_sheet(ws4, ub, header_fmt, unmatched_fmt, money_cols=["Amount"])

        # ---------------- UNMATCHED (BOOK ONLY) ----------------
        uk = results["unmatched_book"]
        uk.to_excel(writer, sheet_name="Unmatched-BookOnly", index=False, startrow=1)
        ws5 = writer.sheets["Unmatched-BookOnly"]
        ws5.write(0, 0, f"In Bank Book but NOT in Bank Statement ({len(uk)})", title_fmt)
        _format_sheet(ws5, uk, header_fmt, unmatched_fmt, money_cols=["Amount"])

    buffer.seek(0)
    return buffer


def _format_sheet(ws, df, header_fmt, row_fmt, money_cols=None):
    money_cols = money_cols or []
    if df.empty:
        return
    for col_idx, col in enumerate(df.columns):
        ws.write(1, col_idx, col, header_fmt)
        width = max(14, min(40, int(df[col].astype(str).map(len).max() if len(df) else 14) + 4))
        ws.set_column(col_idx, col_idx, width)
    ws.freeze_panes(2, 0)
    ws.autofilter(1, 0, 1 + len(df), len(df.columns) - 1)
