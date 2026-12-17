"""Synthetic PDF generator, MD5 inventory, structured text extraction, and copy-based triage."""

from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import date, datetime
import hashlib
from pathlib import Path
import re
import shutil

import pymupdf

from .address_normalizer import normalize_address
from .validators import is_time_barred, reconcile_balance, validate_cpf_mod11


@dataclass
class TriagedRecord:
    record_id: str
    client_name: str
    raw_cpf: str
    formatted_cpf: str
    cpf_valid: bool
    city: str
    state: str
    street: str
    house_number: str
    neighborhood: str
    cep: str
    item_description: str
    purchase_date: str
    due_date: str
    total_amount: float
    paid_amount: float
    remaining_balance: float
    has_discrepancy: bool
    category: str
    target_folder: str
    organized_filename: str
    organized_path: str
    source_filename: str
    source_md5: str
    page_count: int
    notes: str

    def to_dict(self) -> dict:
        return asdict(self)


def compute_md5(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _make_valid_cpf(nine_digits: str) -> str:
    digits = [int(c) for c in nine_digits[:9]]
    for weight_start in (10, 11):
        total = sum(d * (weight_start - idx) for idx, d in enumerate(digits))
        chk = (total * 10) % 11
        digits.append(0 if chk == 10 else chk)
    raw = "".join(str(d) for d in digits)
    return f"{raw[:3]}.{raw[3:6]}.{raw[6:9]}-{raw[9:]}"


def generate_synthetic_pdfs(target_dir: Path, reference_date: date | None = None) -> list[Path]:
    """Generate 4 synthetic sample PDF files for offline triage testing and demo runs."""
    target_dir.mkdir(parents=True, exist_ok=True)
    ref = reference_date or date.today()
    recent_year = ref.year - 1
    old_year = ref.year - 6

    samples = [
        {
            "filename": "record_sample_01.pdf",
            "lines": [
                "ACCOUNT RECEIVABLE CONTROL SHEET",
                "Client Name: Alice Morgan",
                f"Tax ID (CPF): {_make_valid_cpf('428193750')}",
                "City: Santana | State: AP",
                "Street: Av Castro Alves (typo) | Number: 142 | Neighborhood: Cntro | CEP: 68925-000",
                "Item: 1 (one) Modular Office Desk",
                f"Purchase Date: 15/03/{recent_year}",
                f"Last Payment Date: 20/05/{recent_year}",
                "Total Amount: 1200.00",
                "Payments: 200.00, 150.00",
                "Reported Balance: 850.00",
            ],
        },
        {
            "filename": "record_sample_02.pdf",
            "lines": [
                "ACCOUNT RECEIVABLE CONTROL SHEET",
                "Client Name: Bruno Ferreira",
                f"Tax ID (CPF): {_make_valid_cpf('519284630')}",
                "City: Curitiba | State: PR",
                "Street: Av 7 de Setembro | Number: 980 | Neighborhood: Reboucas | CEP: 80230-000",
                "Item: 1 (one) Ergonomic Chair",
                f"Purchase Date: 10/06/{recent_year}",
                f"First Due Date: 10/07/{recent_year}",
                "Total Amount: 950.00",
                "Payments: 0.00",
                "Reported Balance: 950.00",
            ],
        },
        {
            "filename": "record_sample_03_expired.pdf",
            "lines": [
                "ACCOUNT RECEIVABLE CONTROL SHEET",
                "Client Name: Carlos Andrade",
                f"Tax ID (CPF): {_make_valid_cpf('617392540')}",
                "City: Macapa | State: AP",
                "Street: Av FAB | Number: 55 | Neighborhood: Centro | CEP: 68900-010",
                "Item: 1 (one) Industrial Printer",
                f"Purchase Date: 05/02/{old_year}",
                f"Last Payment Date: 10/04/{old_year}",
                "Total Amount: 1800.00",
                "Payments: 300.00",
                "Reported Balance: 1500.00",
            ],
        },
        {
            "filename": "record_sample_04_invalid_cpf.pdf",
            "lines": [
                "ACCOUNT RECEIVABLE CONTROL SHEET",
                "Client Name: Diana Costa",
                "Tax ID (CPF): 123.456.789-00",
                "City: Santana | State: AP",
                "Street: Av Castro Alves | Number: 301 | Neighborhood: Centro | CEP: 68925-000",
                "Item: 1 (one) POS Terminal Kit",
                f"Purchase Date: 18/08/{recent_year}",
                f"First Due Date: 18/09/{recent_year}",
                "Total Amount: 640.00",
                "Payments: 140.00",
                "Reported Balance: 500.00",
            ],
        },
    ]

    created: list[Path] = []
    for sample in samples:
        pdf_path = target_dir / sample["filename"]
        doc = pymupdf.open()
        page = doc.new_page(width=595, height=842)
        y = 72
        for idx, line in enumerate(sample["lines"]):
            fontsize = 14 if idx == 0 else 11
            page.insert_text((56, y), line, fontsize=fontsize, fontname="helv")
            y += 24 if idx == 0 else 20
        doc.save(pdf_path)
        doc.close()
        created.append(pdf_path)
    return created


def _extract_field(text: str, label: str) -> str:
    m = re.search(rf"^{re.escape(label)}:\s*(.+)$", text, flags=re.M | re.I)
    return m.group(1).strip() if m else ""


def _parse_br_date(raw: str) -> date:
    return datetime.strptime(raw.strip(), "%d/%m/%Y").date()


def triage_directory(
    source_dir: Path,
    output_dir: Path,
    primary_city: str = "Santana",
    reference_date: date | None = None,
    offline_cep: bool = True,
) -> list[TriagedRecord]:
    """Read source PDFs without modifying them, validate rules, and copy into triaged folders."""
    ref = reference_date or date.today()
    pdfs = sorted(source_dir.glob("*.pdf"))
    if not pdfs:
        raise FileNotFoundError(f"No PDF files found in {source_dir}")

    output_dir.mkdir(parents=True, exist_ok=True)
    name_counts: dict[str, int] = {}
    records: list[TriagedRecord] = []

    for idx, pdf_path in enumerate(pdfs, start=1):
        md5_hex = compute_md5(pdf_path)
        doc = pymupdf.open(pdf_path)
        page_count = len(doc)
        text = "\n".join(page.get_text("text") for page in doc)
        doc.close()

        client_name = _extract_field(text, "Client Name") or f"UNNAMED_{idx}"
        raw_cpf = _extract_field(text, "Tax ID (CPF)")
        cpf_valid, formatted_cpf = validate_cpf_mod11(raw_cpf)

        city_line = _extract_field(text, "City")
        city_match = re.match(r"([^|]+?)\s*\|\s*State:\s*([A-Za-z]{2})", city_line)
        city = city_match.group(1).strip() if city_match else city_line.strip()
        state = city_match.group(2).strip().upper() if city_match else "AP"

        addr_line = _extract_field(text, "Street")
        m_addr = re.match(
            r"([^|]+?)\s*\|\s*Number:\s*([^|]+?)\s*\|\s*Neighborhood:\s*([^|]+?)\s*\|\s*CEP:\s*(.+)$",
            addr_line,
        )
        if m_addr:
            raw_street, house_num, raw_neigh, cep = (x.strip() for x in m_addr.groups())
        else:
            raw_street, house_num, raw_neigh, cep = addr_line, "S/N", "", ""

        norm_addr = normalize_address(
            raw_street, house_num, raw_neigh, cep, offline_only=offline_cep
        )

        item_desc = _extract_field(text, "Item")
        purchase_dt = _parse_br_date(_extract_field(text, "Purchase Date"))
        last_pay_raw = _extract_field(text, "Last Payment Date")
        first_due_raw = _extract_field(text, "First Due Date")
        due_dt = _parse_br_date(last_pay_raw or first_due_raw)

        total_amount = float(_extract_field(text, "Total Amount") or 0.0)
        payments_raw = _extract_field(text, "Payments")
        payments = [
            float(x.strip())
            for x in payments_raw.split(",")
            if x.strip()
        ]
        reported_raw = _extract_field(text, "Reported Balance")
        reported_balance = float(reported_raw) if reported_raw else None
        recon = reconcile_balance(total_amount, payments, reported_balance)

        expired = is_time_barred(purchase_dt, ref, years=5)
        notes: list[str] = []
        if expired:
            category = "TIME_BARRED"
            target_folder = "03_TIME_BARRED"
            notes.append("Exceeds 5-year statute of limitations.")
        elif not cpf_valid:
            category = "DATA_PENDING"
            target_folder = "04_DATA_PENDING"
            notes.append("Invalid Tax ID (Mod-11 check failed).")
        elif city.lower() == primary_city.lower():
            category = "ELIGIBLE_PRIMARY"
            target_folder = "01_ELIGIBLE_PRIMARY"
            notes.append("Validated and ready for document kit generation.")
        else:
            category = "ELIGIBLE_OTHER"
            target_folder = "02_ELIGIBLE_OTHER"
            notes.append(f"Validated for secondary jurisdiction ({city}-{state}).")

        if recon["has_discrepancy"]:
            notes.append(f"Balance discrepancy: {recon['discrepancy_amount']:.2f}")

        safe_key = f"{target_folder}:{client_name.upper()}"
        name_counts[safe_key] = name_counts.get(safe_key, 0) + 1
        suffix = f" (Record {name_counts[safe_key]})" if name_counts[safe_key] > 1 else ""
        safe_id_tag = formatted_cpf if cpf_valid else category
        organized_filename = f"{client_name.upper()}{suffix} - {safe_id_tag}.pdf"

        dest_dir = output_dir / target_folder
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest_path = dest_dir / organized_filename
        shutil.copy2(pdf_path, dest_path)

        records.append(
            TriagedRecord(
                record_id=f"REC-{idx:04d}",
                client_name=client_name,
                raw_cpf=raw_cpf,
                formatted_cpf=formatted_cpf,
                cpf_valid=cpf_valid,
                city=norm_addr["city"] or city,
                state=norm_addr["state"] or state,
                street=norm_addr["street"],
                house_number=norm_addr["house_number"],
                neighborhood=norm_addr["neighborhood"],
                cep=norm_addr["cep"],
                item_description=item_desc,
                purchase_date=purchase_dt.isoformat(),
                due_date=due_dt.isoformat(),
                total_amount=recon["total_amount"],
                paid_amount=recon["total_paid"],
                remaining_balance=recon["computed_balance"],
                has_discrepancy=recon["has_discrepancy"],
                category=category,
                target_folder=target_folder,
                organized_filename=organized_filename,
                organized_path=str(dest_path),
                source_filename=pdf_path.name,
                source_md5=md5_hex,
                page_count=page_count,
                notes=" ".join(notes),
            )
        )

    return records
