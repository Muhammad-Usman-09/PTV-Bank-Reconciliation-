# PTV Headquarters — Bank Reconciliation System
### Accounts Section — Automated Bank Statement vs. Bank Book Matching

---

## Ye software kya karta hai (Overview)

Ye system Accounts section ka manual reconciliation ka kaam automate karta hai:

1. Aap **Bank Statement** (jo bank se ata hai) aur **Bank Book** (PTV ki apni ledger) — dono ko **Excel, CSV, ya PDF** format me upload karte hain.
2. System khud har transaction ko dono files me compare karta hai:
   - Pehle **Cheque/Reference number + Amount** se match karta hai (sab se strong match)
   - Phir **Amount + Date** (kuch din ka tolerance) se match karta hai
   - Phir agar reference na ho to **description similarity** se match karta hai
   - Jahan reference same ho lekin **amount mismatch** ho — usay **"Disputed"** mark karta hai
   - Jo kisi tarah match na ho — unhein **"Unmatched"** list me daal deta hai (Bank-only ya Book-only)
3. Ek click me **poori Excel report export** ho jati hai (color-coded, separate sheets: Matched / Disputed / Unmatched-Bank / Unmatched-Book) jo direct file/print ke liye ready hai.

Large files (hazaron transactions) bhi handle kar sakta hai.

---

## Installation (Sirf pehli baar karna hai)

### Requirement
- **Python 3.9 ya usse upar** installed hona chahiye.
  - Agar install nahi hai: https://www.python.org/downloads/ se download karein.
  - **IMPORTANT (Windows par):** Install karte waqt neeche diya "**Add Python to PATH**" checkbox zaroor tick karein.

### Windows par run karna
1. Is folder ko kahin bhi extract/copy kar lein (e.g. Desktop par).
2. `run_windows.bat` file par **double-click** karein.
3. Pehli baar chalane par ye zaroori packages khud install karega (internet chahiye hoga) — thora time lagega.
4. Uske baad browser me app khud khul jayegi (`http://localhost:8501`).
5. Jab tak app use karni ho, us black window (Command Prompt) ko band na karein.

### Mac / Linux par run karna
Terminal me is folder ke andar ja kar:
```bash
./run_mac_linux.sh
```

### Manual run (agar scripts kaam na karein)
```bash
pip install -r requirements.txt
streamlit run app.py
```

---

## Use kaise karna hai (Step by step)

1. **Step 1:** Bank Statement aur Bank Book files upload karein (Excel/CSV/PDF).
2. **Step 2:** System khud sheet, header row, aur columns (Date/Description/Reference/Amount) guess kar lega — agar galat ho to dropdown se khud sahi select kar lein. Ye important hai kyunke har bank ka statement format mukhtalif hota hai.
3. **Step 3:** "Run Reconciliation" button dabayein.
4. **Results:** 4 tabs me results milenge:
   - ✅ **Matched** — jo dono jaga sahi match hue
   - ⚠️ **Disputed** — same reference lekin amount farq hai (manual review chahiye)
   - ❌ **In Bank only** — bank statement me hai, book me nahi mila
   - ❌ **In Book only** — book me hai, bank statement me nahi mila
5. **Export:** "Download Full Reconciliation Report (Excel)" button se poori color-coded report download ho jayegi. Individual CSV bhi download kar sakte hain (Disputed / Unmatched).

---

## Settings (Sidebar me)

- **Date matching tolerance:** Kitne din ka farq allow karna hai (bank kabhi kabhi 2-3 din baad clear karti hai). Default: 3 din.
- **Amount tolerance:** Chhoti rounding differences allow karne ke liye. Default: Rs. 0.5.
- **Description similarity matching:** Agar reference number available na ho to description (text) ki similarity se match karta hai.

---

## Sample Data (Testing ke liye)

`sample_data/` folder me test ke liye 2 sample files maujood hain:
- `bank_statement_sample.xlsx`
- `bank_book_sample.xlsx`

Inhein upload kar ke pehle system try kar sakte hain, taake samajh aa jaye ye kaise kaam karta hai — phir real PTV data ke sath use karein.

Naye sample files generate karne ho to:
```bash
python3 sample_data/generate_samples.py
```

---

## Technical Details (IT ke liye)

- **Language:** Python 3
- **Frontend:** Streamlit (browser-based, no separate installation needed for end-users beyond Python)
- **File parsing:** pandas, openpyxl (Excel), pdfplumber (PDF table extraction)
- **Matching engine:** Custom rule-based + fuzzy matching (rapidfuzz)
- **Export:** XlsxWriter (formatted, multi-sheet, color-coded Excel reports)

### Folder Structure
```
ptv_reconciliation/
├── app.py                     # Main application (run this)
├── requirements.txt           # Python dependencies
├── run_windows.bat            # One-click launcher for Windows
├── run_mac_linux.sh           # One-click launcher for Mac/Linux
├── core/
│   ├── parser.py              # Reads Excel/CSV/PDF into clean tables
│   ├── matcher.py             # The reconciliation matching logic
│   └── exporter.py            # Builds the formatted Excel report
├── sample_data/
│   └── generate_samples.py    # Creates test files
└── README.md
```

### Data Privacy Note
Ye system **100% local** chalta hai — aap ke computer par hi. Koi bhi financial data internet par upload nahi hota. (Sirf pehli dafa packages install karne ke liye internet chahiye hota hai.)

---

## Future Improvements (agar chahiye ho to add karwa sakte hain)

- Multi-currency support
- Multiple bank accounts ek sath reconcile karna
- Login/user accounts (multiple staff members ke liye)
- Historical reconciliation records save karna (database)
- Email/PDF report auto-generation
- OCR support for scanned (image-based) PDF statements
