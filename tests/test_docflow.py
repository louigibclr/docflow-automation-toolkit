"""Unit and end-to-end tests for DocFlow Automation Toolkit."""

from datetime import date
from pathlib import Path
import sys
import tempfile
import unittest

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from docflow.address_normalizer import normalize_address  # noqa: E402
from docflow.pdf_triage import generate_synthetic_pdfs, triage_directory  # noqa: E402
from docflow.report_generator import (  # noqa: E402
    generate_eligible_kits,
    generate_management_outputs,
    verify_batch_integrity,
)
from docflow.validators import (  # noqa: E402
    is_time_barred,
    reconcile_balance,
    validate_cpf_mod11,
)


class TestDocFlowToolkit(unittest.TestCase):
    def test_cpf_mod11_validation(self):
        valid, fmt = validate_cpf_mod11("11144477735")
        self.assertTrue(valid)
        self.assertEqual(fmt, "111.444.777-35")

        invalid, _ = validate_cpf_mod11("123.456.789-00")
        self.assertFalse(invalid)

        repeated, _ = validate_cpf_mod11("111.111.111-11")
        self.assertFalse(repeated)

    def test_statute_of_limitations_5_years(self):
        ref = date(2026, 12, 17)
        self.assertTrue(is_time_barred(date(2021, 12, 16), ref, years=5))
        self.assertFalse(is_time_barred(date(2021, 12, 17), ref, years=5))
        self.assertFalse(is_time_barred(date(2024, 5, 1), ref, years=5))

    def test_balance_reconciliation(self):
        res = reconcile_balance(1200.0, [200.0, 150.0], reported_balance=850.0)
        self.assertEqual(res["total_paid"], 350.0)
        self.assertEqual(res["computed_balance"], 850.0)
        self.assertFalse(res["has_discrepancy"])

        res_bad = reconcile_balance(1000.0, [200.0], reported_balance=750.0)
        self.assertTrue(res_bad["has_discrepancy"])
        self.assertEqual(res_bad["discrepancy_amount"], 50.0)

    def test_address_normalization_preserves_house_number(self):
        addr = normalize_address("Av Castro Alves (typo)", "142", "Cntro", "68925-000", offline_only=True)
        self.assertEqual(addr["street"], "Avenida Castro Alves")
        self.assertEqual(addr["neighborhood"], "Centro")
        self.assertEqual(addr["house_number"], "142")
        self.assertEqual(addr["cep"], "68925-000")

    def test_end_to_end_synthetic_triage_and_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            raw_dir = tmp_path / "raw"
            triaged_dir = tmp_path / "triaged"
            kits_dir = tmp_path / "kits"

            pdfs = generate_synthetic_pdfs(raw_dir, reference_date=date(2026, 12, 17))
            self.assertEqual(len(pdfs), 4)

            records = triage_directory(
                raw_dir,
                triaged_dir,
                primary_city="Santana",
                reference_date=date(2026, 12, 17),
                offline_cep=True,
            )
            cats = [r.category for r in records]
            self.assertEqual(cats, ["ELIGIBLE_PRIMARY", "ELIGIBLE_OTHER", "TIME_BARRED", "DATA_PENDING"])

            outputs = generate_management_outputs(records, triaged_dir)
            kits = generate_eligible_kits(records, kits_dir)
            integrity = verify_batch_integrity(raw_dir, records, outputs)

            self.assertEqual(integrity["originals"], 4)
            self.assertEqual(integrity["zero_byte_files"], 0)
            self.assertEqual(len(kits), 2)

            wb = openpyxl.load_workbook(outputs["xlsx"], data_only=False)
            self.assertIn("Executive Summary", wb.sheetnames)
            self.assertEqual(wb["Executive Summary"]["B6"].value, "=SUM(B2:B5)")


if __name__ == "__main__":
    unittest.main()
