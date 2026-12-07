#!/usr/bin/env python3
"""CLI tool to customize Vasilija's CV for any pasted or file-imported job role."""

import argparse
import os
import re
import sys

from export import (
    build_document_name,
    build_letter_document_name,
    export_docx,
    export_letter_docx,
    export_letter_pdf,
    export_pdf,
)
from tailor import generate_motivation_letter, load_base_cv, tailor_cv


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", text).strip("_")
    return slug[:50] or "Tailored_Role"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Customize Vasilija Suljagic's CV for a target job role / description."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--job", "-j", type=str, help="Job role / description text.")
    group.add_argument("--job-file", "-f", type=str, help="Path to a text file containing the job description.")
    parser.add_argument("--title", "-t", type=str, default="", help="Optional target job title override.")
    parser.add_argument("--cv-data", type=str, default=None, help="Optional path to custom cv_data.json.")
    parser.add_argument(
        "--format",
        choices=["pdf", "docx", "both"],
        default="both",
        help="Output format (default: both).",
    )
    parser.add_argument(
        "--output-dir",
        "-o",
        type=str,
        default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "outputs"),
        help="Output directory (default: ./outputs).",
    )
    parser.add_argument("--llm", action="store_true", help="Use OpenAI/Anthropic API to polish wording (requires API key env var).")
    parser.add_argument("--provider", choices=["openai", "anthropic"], default="openai", help="LLM provider when --llm is set.")
    parser.add_argument("--letter", action="store_true", help="Also generate a personalized motivation letter (PDF/DOCX).")
    parser.add_argument("--company", type=str, default="", help="Optional company name for the motivation letter.")
    # Feature: Live Prompt CLI flags to include extra experience/tasks in CV & Motivation Letter
    parser.add_argument("--include", type=str, default="", help="Extra experience or task to include in both CV and Motivation Letter.")
    parser.add_argument(
        "--placement",
        choices=["auto", "latest_role", "projects", "summary_and_role"],
        default="auto",
        help="Where to place --include in the CV (default: auto / where applicable).",
    )

    args = parser.parse_args()

    if args.job_file:
        with open(args.job_file, "r", encoding="utf-8") as fh:
            job_text = fh.read()
    else:
        job_text = args.job

    if not job_text.strip():
        print("Error: job description is empty.", file=sys.stderr)
        return 1

    base_cv = load_base_cv(args.cv_data)
    result = tailor_cv(
        base_cv=base_cv,
        job_text=job_text,
        job_title=args.title,
        use_llm=args.llm,
        provider=args.provider,
        custom_prompt=args.include,
        custom_placement=args.placement,
    )

    cv = result["cv"]
    analysis = result["analysis"]

    os.makedirs(args.output_dir, exist_ok=True)
    # Change: use '<person name>-<role name> - CV <current month> <current year>'
    base_filename = build_document_name(cv, analysis["detected_title"])

    written = []
    if args.format in ("pdf", "both"):
        pdf_path = os.path.join(args.output_dir, f"{base_filename}.pdf")
        export_pdf(cv, pdf_path, role_name=analysis["detected_title"])
        written.append(pdf_path)

    if args.format in ("docx", "both"):
        docx_path = os.path.join(args.output_dir, f"{base_filename}.docx")
        export_docx(cv, docx_path)
        written.append(docx_path)

    # Feature: optionally generate personalized motivation letter alongside CV
    if args.letter:
        letter = generate_motivation_letter(
            base_cv=base_cv,
            tailored_cv=cv,
            analysis=analysis,
            job_text=job_text,
            company_name=args.company,
            use_llm=args.llm,
            provider=args.provider,
            custom_prompt=args.include,
        )
        letter_base = build_letter_document_name(letter, analysis["detected_title"])
        if args.format in ("pdf", "both"):
            l_pdf = os.path.join(args.output_dir, f"{letter_base}.pdf")
            export_letter_pdf(letter, l_pdf, role_name=analysis["detected_title"])
            written.append(l_pdf)
        if args.format in ("docx", "both"):
            l_docx = os.path.join(args.output_dir, f"{letter_base}.docx")
            export_letter_docx(letter, l_docx, role_name=analysis["detected_title"])
            written.append(l_docx)

    print(f"Detected Role : {analysis['detected_title']}")
    print(f"ATS Match     : {analysis['match_score']}%")
    print(f"Mode          : {analysis['mode']}")
    print(f"Matched       : {', '.join(analysis['matched_keywords']) or 'None'}")
    print(f"Missing in CV : {', '.join(analysis['missing_keywords']) or 'None'}")
    print("Changes:")
    for ch in analysis["changes_summary"]:
        print(f"  - {ch}")
    print("Saved files:")
    for path in written:
        print(f"  - {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
