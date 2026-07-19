"""
parser.py
---------
Reads bank statement / bank book files (Excel, CSV, PDF) and turns them
into clean pandas DataFrames that the reconciliation engine can use.

Supported inputs:
    - .xlsx / .xls   (via pandas + openpyxl)
    - .csv           (via pandas)
    - .pdf           (via pdfplumber, table extraction)
"""

import io
import re
import pandas as pd
import pdfplumber


def read_any_file(uploaded_file):
    """
    Reads an uploaded file (Streamlit UploadedFile or file path) and returns
    a dict: {"sheets": {sheet_name: DataFrame}, "type": "excel"/"csv"/"pdf"}

    For excel files with multiple sheets, all sheets are returned so the
    user can pick the correct one in the UI.
    """
    name = getattr(uploaded_file, "name", str(uploaded_file))
    lower = name.lower()

    if lower.endswith((".xlsx", ".xls")):
        raw = uploaded_file.read() if hasattr(uploaded_file, "read") else open(uploaded_file, "rb").read()
        xls = pd.ExcelFile(io.BytesIO(raw))
        sheets = {}
        for sh in xls.sheet_names:
            df = pd.read_excel(xls, sheet_name=sh, dtype=str, header=None)
            sheets[sh] = df
        return {"sheets": sheets, "type": "excel"}

    elif lower.endswith(".csv"):
        raw = uploaded_file.read() if hasattr(uploaded_file, "read") else open(uploaded_file, "rb").read()
        text = raw.decode("utf-8", errors="ignore")
        df = pd.read_csv(io.StringIO(text), dtype=str, header=None)
        return {"sheets": {"CSV Data": df}, "type": "csv"}

    elif lower.endswith(".pdf"):
        raw = uploaded_file.read() if hasattr(uploaded_file, "read") else open(uploaded_file, "rb").read()
        all_rows = []
        with pdfplumber.open(io.BytesIO(raw)) as pdf:
            for page in pdf.pages:
                tables = page.extract_tables()
                for table in tables:
                    for row in table:
                        all_rows.append(row)
        if not all_rows:
            # fallback: try extracting text lines if no tables were detected
            with pdfplumber.open(io.BytesIO(raw)) as pdf:
                lines = []
                for page in pdf.pages:
                    text = page.extract_text() or ""
                    lines.extend(text.split("\n"))
            df = pd.DataFrame({0: lines})
            return {"sheets": {"PDF Text (unstructured)": df}, "type": "pdf_text"}

        max_cols = max(len(r) for r in all_rows)
        norm_rows = [r + [None] * (max_cols - len(r)) for r in all_rows]
        df = pd.DataFrame(norm_rows)
        return {"sheets": {"PDF Table": df}, "type": "pdf"}

    else:
        raise ValueError(f"Unsupported file type: {name}")


def guess_header_row(df, max_scan=15):
    """
    Heuristic: scan the first `max_scan` rows and find the row most likely
    to be the header (contains words like Date, Debit, Credit, Amount, etc.)
    """
    keywords = ["date", "debit", "credit", "amount", "description",
                "narration", "particulars", "reference", "cheque", "balance", "voucher"]
    best_row, best_score = 0, -1
    for i in range(min(max_scan, len(df))):
        row_vals = [str(v).strip().lower() for v in df.iloc[i].tolist() if v is not None]
        score = sum(1 for v in row_vals for k in keywords if k in v)
        if score > best_score:
            best_score = score
            best_row = i
    return best_row if best_score > 0 else 0


def build_dataframe_with_header(df_raw, header_row):
    """Given the raw dataframe and chosen header row index, rebuild a proper
    DataFrame with correct column names and drop rows above header."""
    header = df_raw.iloc[header_row].tolist()
    header = [str(h).strip() if h is not None and str(h).strip() != "" else f"col_{i}"
              for i, h in enumerate(header)]
    # de-duplicate column names
    seen = {}
    clean_header = []
    for h in header:
        if h in seen:
            seen[h] += 1
            clean_header.append(f"{h}_{seen[h]}")
        else:
            seen[h] = 0
            clean_header.append(h)

    body = df_raw.iloc[header_row + 1:].reset_index(drop=True)
    body.columns = clean_header
    # drop fully empty rows
    body = body.dropna(how="all")
    return body


def clean_amount(value):
    """Convert a messy amount string (with commas, Rs, parentheses for
    negative, etc.) into a float. Returns 0.0 if it can't parse."""
    if value is None:
        return 0.0
    s = str(value).strip()
    if s == "" or s.lower() in ("nan", "none", "-"):
        return 0.0
    negative = False
    if s.startswith("(") and s.endswith(")"):
        negative = True
        s = s[1:-1]
    s = re.sub(r"[^\d.\-]", "", s)
    if s in ("", "-", "."):
        return 0.0
    try:
        val = float(s)
    except ValueError:
        return 0.0
    return -abs(val) if negative else val


def clean_date(value):
    """Try to parse a date value into pandas Timestamp (day-first friendly,
    since PTV/Pakistani bank statements typically use DD/MM/YYYY)."""
    if value is None:
        return pd.NaT
    s = str(value).strip()
    if s == "" or s.lower() in ("nan", "none"):
        return pd.NaT
    for dayfirst in (True, False):
        try:
            dt = pd.to_datetime(s, dayfirst=dayfirst, errors="raise")
            return dt
        except Exception:
            continue
    return pd.to_datetime(s, errors="coerce")
