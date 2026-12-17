"""Generate Excel management reports, JSON/CSV exports, and individual DOCX/XLSX kits."""

from __future__ import annotations

import csv
import json
from pathlib import Path
import shutil

import docx
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .pdf_triage import TriagedRecord


def generate_management_outputs(records: list[TriagedRecord], output_dir: Path) -> dict[str, Path]:
    """Export Excel summary/details workbook, JSON database, and UTF-8-SIG CSV."""
    output_dir.mkdir(parents=True, exist_ok=True)
    xlsx_path = output_dir / "management_report.xlsx"
    json_path = output_dir / "records_export.json"
    csv_path = output_dir / "records_export.csv"

    # 1. JSON export
    json_path.write_text(
        json.dumps([r.to_dict() for r in records], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    # 2. CSV export (UTF-8-SIG semicolon-delimited for Excel compatibility)
    fieldnames = list(records[0].to_dict().keys()) if records else []
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, delimiter=";")
        writer.writeheader()
        for rec in records:
            writer.writerow(rec.to_dict())

    # 3. Excel management report with Executive Summary + Detailed Records
    wb = openpyxl.Workbook()
    ws_sum = wb.active
    ws_sum.title = "Executive Summary"
    ws_det = wb.create_sheet(f"Detailed Records ({len(records)})")

    header_fill = PatternFill("solid", fgColor="1F4E78")
    header_font = Font(color="FFFFFF", bold=True)

    det_headers = [
        "Record ID", "Client Name", "Tax ID", "Tax ID Valid", "City", "State",
        "Street", "Number", "Neighborhood", "Postal Code", "Item",
        "Purchase Date", "Due Date", "Total Amount", "Paid Amount",
        "Remaining Balance", "Category", "Target Folder", "Notes", "Source MD5",
    ]
    ws_det.append(det_headers)
    for col_idx in range(1, len(det_headers) + 1):
        cell = ws_det.cell(1, col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for rec in records:
        ws_det.append([
            rec.record_id, rec.client_name, rec.formatted_cpf or rec.raw_cpf,
            "YES" if rec.cpf_valid else "NO", rec.city, rec.state,
            rec.street, rec.house_number, rec.neighborhood, rec.cep,
            rec.item_description, rec.purchase_date, rec.due_date,
            rec.total_amount, rec.paid_amount, rec.remaining_balance,
            rec.category, rec.target_folder, rec.notes, rec.source_md5,
        ])

    for row_idx in range(2, len(records) + 2):
        for col_idx in (14, 15, 16):
            ws_det.cell(row_idx, col_idx).number_format = "#,##0.00"

    for col_idx in range(1, len(det_headers) + 1):
        col_letter = get_column_letter(col_idx)
        max_len = max(
            len(str(ws_det.cell(r, col_idx).value or ""))
            for r in range(1, len(records) + 2)
        )
        ws_det.column_dimensions[col_letter].width = min(max_len + 4, 38)

    # Executive Summary sheet with dynamic Excel formulas
    ws_sum.append(["Category", "Record Count", "Total Remaining Balance"])
    for col_idx in range(1, 4):
        cell = ws_sum.cell(1, col_idx)
        cell.fill = header_fill
        cell.font = header_font

    categories = ["ELIGIBLE_PRIMARY", "ELIGIBLE_OTHER", "TIME_BARRED", "DATA_PENDING"]
    det_sheet_ref = f"'{ws_det.title}'"
    last_row = len(records) + 1
    for row_idx, cat in enumerate(categories, start=2):
        ws_sum.cell(row_idx, 1, cat)
        ws_sum.cell(row_idx, 2, f'=COUNTIF({det_sheet_ref}!Q2:Q{last_row}, A{row_idx})')
        ws_sum.cell(row_idx, 3, f'=SUMIF({det_sheet_ref}!Q2:Q{last_row}, A{row_idx}, {det_sheet_ref}!P2:P{last_row})')
        ws_sum.cell(row_idx, 3).number_format = "#,##0.00"

    ws_sum.cell(6, 1, "TOTAL").font = Font(bold=True)
    ws_sum.cell(6, 2, "=SUM(B2:B5)").font = Font(bold=True)
    ws_sum.cell(6, 3, "=SUM(C2:C5)").font = Font(bold=True)
    ws_sum.cell(6, 3).number_format = "#,##0.00"
    ws_sum.column_dimensions["A"].width = 24
    ws_sum.column_dimensions["B"].width = 16
    ws_sum.column_dimensions["C"].width = 26

    wb.save(xlsx_path)
    return {"xlsx": xlsx_path, "json": json_path, "csv": csv_path}


def generate_eligible_kits(records: list[TriagedRecord], kits_root: Path) -> list[Path]:
    """Create individual DOCX summary, calculation XLSX, and copied PDF per eligible record."""
    kits_root.mkdir(parents=True, exist_ok=True)
    generated_dirs: list[Path] = []

    for rec in records:
        if not rec.category.startswith("ELIGIBLE"):
            continue
        slug = f"{rec.record_id}_{rec.client_name.upper().replace(' ', '_')}"
        kit_dir = kits_root / slug
        kit_dir.mkdir(parents=True, exist_ok=True)

        # 1. Copy triaged PDF
        shutil.copy2(rec.organized_path, kit_dir / f"SOURCE_RECORD_{rec.record_id}.pdf")

        # 2. Generate DOCX statement
        doc = docx.Document()
        doc.add_heading(f"Account Statement — {rec.client_name}", level=1)
        doc.add_paragraph(f"Jurisdiction: {rec.city}-{rec.state}")
        doc.add_paragraph(
            f"Address: {rec.street}, {rec.house_number}, {rec.neighborhood} - CEP {rec.cep}"
        )
        doc.add_paragraph(f"Tax ID: {rec.formatted_cpf}")
        doc.add_paragraph(f"Item: {rec.item_description} (Purchased on {rec.purchase_date})")

        if rec.paid_amount == 0:
            payment_text = (
                f"No payments were recorded, leaving the full outstanding balance of "
                f"{rec.remaining_balance:.2f}."
            )
        else:
            payment_text = (
                f"Partial payments totaling {rec.paid_amount:.2f} were recorded out of "
                f"{rec.total_amount:.2f}, leaving an unpaid balance of {rec.remaining_balance:.2f}."
            )
        doc.add_paragraph(payment_text)
        doc.save(kit_dir / f"STATEMENT_{rec.record_id}.docx")

        # 3. Generate calculation XLSX with formula
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Balance Calculation"
        ws.append(["Field", "Value"])
        ws.append(["Client", rec.client_name])
        ws.append(["Reference Due Date", rec.due_date])
        ws.append(["Total Contract Amount", rec.total_amount])
        ws.append(["Total Paid", rec.paid_amount])
        ws.append(["Remaining Principal", "=B4-B5"])
        ws["B6"].number_format = "#,##0.00"
        wb.save(kit_dir / f"CALCULATION_{rec.record_id}.xlsx")

        generated_dirs.append(kit_dir)

    return generated_dirs


def verify_batch_integrity(
    source_dir: Path,
    records: list[TriagedRecord],
    outputs: dict[str, Path],
) -> dict[str, int]:
    """Verify zero data loss, zero empty files, and exact count parity across outputs."""
    originals = list(source_dir.glob("*.pdf"))
    copied_files = [Path(r.organized_path) for r in records]
    json_records = json.loads(outputs["json"].read_text(encoding="utf-8"))
    with outputs["csv"].open("r", encoding="utf-8-sig") as f:
        csv_rows = list(csv.DictReader(f, delimiter=";"))

    zero_byte = [p for p in copied_files if not p.exists() or p.stat().st_size == 0]
    assert len(originals) == len(records) == len(copied_files) == len(json_records) == len(csv_rows), (
        "Count mismatch between source PDFs, triaged copies, JSON, and CSV exports."
    )
    assert not zero_byte, f"Found missing or 0-byte copied files: {zero_byte}"

    return {
        "originals": len(originals),
        "triaged_copies": len(copied_files),
        "json_records": len(json_records),
        "csv_rows": len(csv_rows),
        "zero_byte_files": len(zero_byte),
    }
