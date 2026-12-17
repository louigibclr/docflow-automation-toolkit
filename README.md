# DocFlow Automation Toolkit

Modular Python toolkit for **automated PDF triage, mathematical data validation, postal address normalization, and structured `.xlsx` / `.docx` / `.json` / `.csv` report generation**.

Designed for high-volume document operations where raw PDFs must stay untouched (`shutil.copy2`), every record must pass strict integrity gates, and outputs must reconcile 100% with inputs.

---

## Pipeline Architecture

```mermaid
flowchart LR
    A[Raw PDFs] -->|MD5 + PyMuPDF Extraction| B[Validation Engine]
    B -->|Mod-11 Tax ID & 5-Yr Cutoff| C{Triage Classifier}
    B -->|ViaCEP REST + House # Lock| C
    C -->|Copy Only| D[01_ELIGIBLE_PRIMARY / 02_OTHER / 03_TIME_BARRED / 04_PENDING]
    D --> E[management_report.xlsx + JSON + CSV]
    D --> F[Individual .docx & .xlsx Kits]
    E --> G[Post-Batch Parity Gate]
```

## Key Engineering Safeguards

* **Non-Destructive Copy-Only Workflow:** Original files are never moved, renamed, or overwritten; every file is MD5-hashed and verified after copy (`originals == copied == json == csv`, `0` zero-byte files).
* **Deterministic Mathematical Validation:** Includes Mod-11 Tax ID (CPF) check-digit verification, exact date-cutoff expiration checks, and balance reconciliation (`total - sum(payments)`).
* **Address Normalization Without Data Loss:** Standardizes misspelled street and neighborhood names against official postal lookups (ViaCEP) while strictly locking the original house number.
* **Formula-Driven Excel Reports:** Generates styled multi-sheet workbooks (`Executive Summary` using `COUNTIF`/`SUMIF`/`SUM` formulas + `Detailed Records`) alongside `.docx` statements that handle zero-payment edge cases cleanly.

---

## Quick Start (3 Commands)

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Run the end-to-end synthetic demo (generates 4 sample PDFs, triages them, and builds reports/kits)
python -m docflow demo --out ./demo_output

# 3. Run the unit & integration test suite
python -m unittest discover -s tests -v
```
