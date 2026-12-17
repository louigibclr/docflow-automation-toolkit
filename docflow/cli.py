"""Command-line interface for DocFlow Automation Toolkit."""

from __future__ import annotations

import argparse
from pathlib import Path

from .pdf_triage import generate_synthetic_pdfs, triage_directory
from .report_generator import (
    generate_eligible_kits,
    generate_management_outputs,
    verify_batch_integrity,
)


def run_demo(out_dir: Path) -> int:
    raw_dir = out_dir / "00_raw_synthetic_pdfs"
    triaged_dir = out_dir / "01_triaged"
    kits_dir = out_dir / "02_eligible_kits"

    generate_synthetic_pdfs(raw_dir)
    records = triage_directory(raw_dir, triaged_dir, primary_city="Santana", offline_cep=True)
    outputs = generate_management_outputs(records, triaged_dir)
    kits = generate_eligible_kits(records, kits_dir)
    integrity = verify_batch_integrity(raw_dir, records, outputs)

    print("=== DocFlow Demo Completed ===")
    print(f"Integrity check: {integrity}")
    print(f"Management report: {outputs['xlsx']}")
    print(f"Eligible kits generated: {len(kits)}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="docflow",
        description="PDF triage, data validation, and automated DOCX/XLSX report generation.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_demo = sub.add_parser("demo", help="Generate synthetic PDFs and run full triage + kits.")
    p_demo.add_argument("--out", type=Path, default=Path("./demo_output"), help="Output directory")

    p_run = sub.add_parser("triage", help="Run triage on an existing folder of PDFs.")
    p_run.add_argument("--source", type=Path, required=True, help="Directory with source PDFs")
    p_run.add_argument("--out", type=Path, required=True, help="Output directory")
    p_run.add_argument("--primary-city", default="Santana", help="Primary jurisdiction city")
    p_run.add_argument("--online-cep", action="store_true", help="Allow live ViaCEP lookups")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "demo":
        return run_demo(args.out)

    records = triage_directory(
        args.source,
        args.out / "triaged",
        primary_city=args.primary_city,
        offline_cep=not args.online_cep,
    )
    outputs = generate_management_outputs(records, args.out / "triaged")
    generate_eligible_kits(records, args.out / "kits")
    integrity = verify_batch_integrity(args.source, records, outputs)
    print(f"Batch complete: {integrity}")
    return 0
