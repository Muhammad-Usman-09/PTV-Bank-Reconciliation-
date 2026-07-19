"""
PTV Headquarters — Bank Reconciliation System
Accounts Section

Run with:  streamlit run app.py
"""

import streamlit as st
import pandas as pd
from datetime import datetime

from core.parser import read_any_file, guess_header_row, build_dataframe_with_header, clean_amount, clean_date
from core.matcher import reconcile
from core.exporter import export_to_excel

st.set_page_config(
    page_title="PTV Bank Reconciliation System",
    page_icon="🏦",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------- styling --
st.markdown("""
<style>
    .main-header {
        background: linear-gradient(90deg, #1F4E78, #2E75B6);
        padding: 1.2rem 1.5rem; border-radius: 10px; color: white; margin-bottom: 1.2rem;
    }
    .main-header h1 { margin: 0; font-size: 1.6rem; }
    .main-header p { margin: 0.2rem 0 0 0; opacity: 0.9; font-size: 0.9rem; }
    div[data-testid="stMetric"] {
        background: #f7f9fb; border: 1px solid #e3e8ee; border-radius: 10px;
        padding: 0.8rem 1rem;
    }
    .step-box {
        background: #f0f4f8; border-left: 4px solid #2E75B6; padding: 0.6rem 1rem;
        border-radius: 6px; margin-bottom: 0.8rem; font-size: 0.92rem;
    }
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div class="main-header">
    <h1>🏦 PTV Headquarters — Bank Reconciliation System</h1>
    <p>Accounts Section &nbsp;|&nbsp; Automated matching of Bank Statement vs. Bank Book</p>
</div>
""", unsafe_allow_html=True)

# ------------------------------------------------------------- session ----
if "step" not in st.session_state:
    st.session_state.step = 1
if "results" not in st.session_state:
    st.session_state.results = None


def reset_all():
    for key in list(st.session_state.keys()):
        del st.session_state[key]
    st.session_state.step = 1


with st.sidebar:
    st.header("⚙️ Settings")
    date_tolerance = st.slider("Date matching tolerance (days)", 0, 15, 3,
                                help="Bank often clears a transaction a few days after it's recorded in the book. Increase this if you see genuine matches falling into 'Unmatched'.")
    amount_tolerance = st.number_input("Amount tolerance (Rs.)", min_value=0.0, max_value=100.0, value=0.5, step=0.5,
                                        help="Allows tiny rounding differences to still count as a match.")
    use_fuzzy = st.checkbox("Use description similarity matching", value=True,
                             help="When reference numbers aren't available, match transactions with same amount and similar description text.")
    fuzzy_threshold = st.slider("Description similarity threshold (%)", 50, 100, 80, disabled=not use_fuzzy)
    st.divider()
    st.caption("PTV Accounts — Bank Reconciliation Tool v1.0")
    if st.button("🔄 Start Over / New Reconciliation", use_container_width=True):
        reset_all()
        st.rerun()

# ==================================================================
# STEP 1: FILE UPLOAD
# ==================================================================
st.markdown('<div class="step-box"><b>Step 1</b> — Upload the Bank Statement and the Bank Book files (Excel, CSV, or PDF)</div>', unsafe_allow_html=True)

col1, col2 = st.columns(2)
with col1:
    st.subheader("🏦 Bank Statement")
    bank_file = st.file_uploader("Upload file received from the bank", type=["xlsx", "xls", "csv", "pdf"], key="bank_upload")
with col2:
    st.subheader("📗 Bank Book (Ledger)")
    book_file = st.file_uploader("Upload PTV's internal bank book", type=["xlsx", "xls", "csv", "pdf"], key="book_upload")

if not bank_file or not book_file:
    st.info("⬆️ Please upload both files to continue.")
    st.stop()

# ------------------------------------------------------ read raw files ----
try:
    bank_raw = read_any_file(bank_file)
    book_raw = read_any_file(book_file)
except Exception as e:
    st.error(f"Could not read one of the files: {e}")
    st.stop()

st.success("✅ Both files loaded successfully.")

# ==================================================================
# STEP 2: SHEET SELECTION (if multiple) + HEADER ROW + COLUMN MAPPING
# ==================================================================
st.markdown('<div class="step-box"><b>Step 2</b> — Confirm which columns represent Date, Description, Reference and Amount for each file</div>', unsafe_allow_html=True)


def sheet_and_header_picker(raw, label, key_prefix):
    sheet_names = list(raw["sheets"].keys())
    sheet_choice = st.selectbox(f"{label} — sheet/table to use", sheet_names, key=f"{key_prefix}_sheet")
    df_raw = raw["sheets"][sheet_choice]
    default_header = guess_header_row(df_raw)
    header_row = st.number_input(f"{label} — which row number is the header?", min_value=0,
                                  max_value=max(0, len(df_raw) - 1), value=default_header,
                                  key=f"{key_prefix}_header")
    df = build_dataframe_with_header(df_raw, header_row)
    with st.expander(f"👀 Preview: {label}"):
        st.dataframe(df.head(8), use_container_width=True)
    return df


c1, c2 = st.columns(2)
with c1:
    st.markdown("**Bank Statement**")
    bank_df_raw = sheet_and_header_picker(bank_raw, "Bank Statement", "bank")
with c2:
    st.markdown("**Bank Book**")
    book_df_raw = sheet_and_header_picker(book_raw, "Bank Book", "book")


def guess_col(columns, keywords):
    cols_lower = {c: str(c).lower() for c in columns}
    for c, low in cols_lower.items():
        for kw in keywords:
            if kw in low:
                return c
    return columns[0] if len(columns) else None


def column_mapper(df, label, key_prefix):
    cols = list(df.columns)
    none_option = "— None —"
    options_with_none = [none_option] + cols

    date_guess = guess_col(cols, ["date"])
    desc_guess = guess_col(cols, ["desc", "narration", "particular", "detail"])
    ref_guess = guess_col(cols, ["ref", "cheque", "chq", "voucher", "instrument"])
    debit_guess = guess_col(cols, ["debit", "withdraw"])
    credit_guess = guess_col(cols, ["credit", "deposit"])
    amount_guess = guess_col(cols, ["amount", "amt"])

    st.markdown(f"**{label} — Column Mapping**")
    m1, m2, m3 = st.columns(3)
    with m1:
        date_col = st.selectbox("Date column", cols, index=cols.index(date_guess) if date_guess in cols else 0, key=f"{key_prefix}_date")
        ref_col = st.selectbox("Reference / Cheque No. column", options_with_none,
                                index=(options_with_none.index(ref_guess) if ref_guess in options_with_none else 0),
                                key=f"{key_prefix}_ref")
    with m2:
        desc_col = st.selectbox("Description column", cols, index=cols.index(desc_guess) if desc_guess in cols else 0, key=f"{key_prefix}_desc")
        amount_mode = st.radio("Amount format", ["Single Amount column", "Separate Debit/Credit columns"],
                                key=f"{key_prefix}_mode",
                                index=1 if (debit_guess and credit_guess and debit_guess != credit_guess) else 0)
    with m3:
        if amount_mode == "Single Amount column":
            amount_col = st.selectbox("Amount column", cols, index=cols.index(amount_guess) if amount_guess in cols else 0, key=f"{key_prefix}_amt")
            debit_col, credit_col = None, None
        else:
            debit_col = st.selectbox("Debit column", cols, index=cols.index(debit_guess) if debit_guess in cols else 0, key=f"{key_prefix}_debit")
            credit_col = st.selectbox("Credit column", cols, index=cols.index(credit_guess) if credit_guess in cols else 0, key=f"{key_prefix}_credit")
            amount_col = None

    out = pd.DataFrame()
    out["txn_date"] = df[date_col].apply(clean_date)
    out["description"] = df[desc_col].astype(str)
    out["reference"] = df[ref_col].astype(str) if ref_col != none_option else ""

    if amount_mode == "Single Amount column":
        out["amount"] = df[amount_col].apply(clean_amount)
    else:
        debit_vals = df[debit_col].apply(clean_amount).abs()
        credit_vals = df[credit_col].apply(clean_amount).abs()
        out["amount"] = credit_vals - debit_vals

    out = out.dropna(subset=["txn_date"], how="all")
    out = out[~((out["description"].str.strip() == "") & (out["amount"] == 0))]
    return out.reset_index(drop=True)


c3, c4 = st.columns(2)
with c3:
    bank_std = column_mapper(bank_df_raw, "Bank Statement", "bankmap")
with c4:
    book_std = column_mapper(book_df_raw, "Bank Book", "bookmap")

st.caption(f"Bank Statement: **{len(bank_std)}** transactions detected  |  Bank Book: **{len(book_std)}** transactions detected")

# ==================================================================
# STEP 3: RUN RECONCILIATION
# ==================================================================
st.markdown('<div class="step-box"><b>Step 3</b> — Run the reconciliation</div>', unsafe_allow_html=True)

run = st.button("🚀 Run Reconciliation", type="primary", use_container_width=True)

if run:
    if len(bank_std) == 0 or len(book_std) == 0:
        st.error("One of the mapped tables has 0 transactions. Please check the header row / column mapping above.")
        st.stop()

    progress = st.progress(0.0, text="Starting reconciliation...")

    def cb(pct, msg):
        progress.progress(pct, text=msg)

    with st.spinner("Analyzing transactions..."):
        results = reconcile(
            bank_std, book_std,
            date_tolerance=date_tolerance,
            amount_tolerance=amount_tolerance,
            use_fuzzy_description=use_fuzzy,
            fuzzy_threshold=fuzzy_threshold,
            progress_callback=cb,
        )
    progress.progress(1.0, text="Done!")
    st.session_state.results = results
    st.session_state.bank_file_name = bank_file.name
    st.session_state.book_file_name = book_file.name

# ==================================================================
# STEP 4: RESULTS DASHBOARD
# ==================================================================
if st.session_state.results:
    results = st.session_state.results
    s = results["summary"]

    st.markdown("---")
    st.subheader("📊 Reconciliation Summary")

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Bank Statement Rows", s["total_bank_rows"])
    k2.metric("Bank Book Rows", s["total_book_rows"])
    k3.metric("✅ Matched", s["matched_count"])
    k4.metric("⚠️ Disputed", s["disputed_count"])
    k5.metric("❌ Unmatched (Total)", s["unmatched_bank_count"] + s["unmatched_book_count"])

    total_txns = max(1, s["total_bank_rows"] + s["total_book_rows"])
    match_rate = (2 * s["matched_count"]) / total_txns * 100
    st.progress(min(match_rate / 100, 1.0), text=f"Match rate: {match_rate:.1f}%")

    tab1, tab2, tab3, tab4 = st.tabs([
        f"✅ Matched ({s['matched_count']})",
        f"⚠️ Disputed ({s['disputed_count']})",
        f"❌ In Bank only ({s['unmatched_bank_count']})",
        f"❌ In Book only ({s['unmatched_book_count']})",
    ])

    with tab1:
        st.dataframe(results["matched"], use_container_width=True, height=420)
    with tab2:
        if s["disputed_count"] > 0:
            st.warning("These have the same reference number on both sides, but the amount does not match. Needs manual review.")
        st.dataframe(results["disputed"], use_container_width=True, height=420)
    with tab3:
        st.info("These appear in the Bank Statement but were NOT found in PTV's Bank Book.")
        st.dataframe(results["unmatched_bank"], use_container_width=True, height=420)
    with tab4:
        st.info("These appear in PTV's Bank Book but were NOT found in the Bank Statement.")
        st.dataframe(results["unmatched_book"], use_container_width=True, height=420)

    st.markdown("---")
    st.subheader("📤 Export Report")

    excel_buffer = export_to_excel(
        results,
        statement_name=st.session_state.get("bank_file_name", "Bank Statement"),
        book_name=st.session_state.get("book_file_name", "Bank Book"),
    )

    st.download_button(
        label="⬇️ Download Full Reconciliation Report (Excel)",
        data=excel_buffer,
        file_name=f"PTV_Bank_Reconciliation_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
        use_container_width=True,
    )

    dl1, dl2, dl3 = st.columns(3)
    with dl1:
        st.download_button("Download Disputed only (CSV)", results["disputed"].to_csv(index=False).encode("utf-8"),
                            file_name="disputed_transactions.csv", mime="text/csv", use_container_width=True)
    with dl2:
        st.download_button("Download Unmatched-Bank only (CSV)", results["unmatched_bank"].to_csv(index=False).encode("utf-8"),
                            file_name="unmatched_bank_only.csv", mime="text/csv", use_container_width=True)
    with dl3:
        st.download_button("Download Unmatched-Book only (CSV)", results["unmatched_book"].to_csv(index=False).encode("utf-8"),
                            file_name="unmatched_book_only.csv", mime="text/csv", use_container_width=True)
