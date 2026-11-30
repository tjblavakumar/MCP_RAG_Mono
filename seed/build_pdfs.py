"""Build the fictional SuperMart PDFs from the Markdown sources in seed/docs/supermart/.

Markdown subset: '#', '##', '###', paragraphs, '- ' bullets, **bold** (markers removed).
One page per '##' section. ASCII only. Fixed creation date so the output is reproducible.
"""
import re
from datetime import datetime, timezone
from pathlib import Path

from fpdf import FPDF
from fpdf.enums import XPos, YPos

SOURCE_DIR = Path(__file__).resolve().parent / "docs" / "supermart"
FOOTER = "FICTIONAL DEMO DOCUMENT - not a real SuperMart policy"
_FIXED_DATE = datetime(2026, 11, 30, tzinfo=timezone.utc)


class _Pdf(FPDF):
    def footer(self) -> None:
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.cell(0, 8, f"{FOOTER}  |  Page {self.page_no()}", align="C")


def _clean(text: str) -> str:
    text = text.replace("**", "")
    return text.encode("ascii", "replace").decode("ascii")


def markdown_to_pdf(markdown: str, out_path: Path) -> int:
    """Render the Markdown to out_path and return the page count."""
    pdf = _Pdf(format="A4")
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.set_creation_date(_FIXED_DATE)
    pdf.add_page()
    first_section = True
    full = {"new_x": XPos.LMARGIN, "new_y": YPos.NEXT}
    for raw in markdown.splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        pdf.set_x(pdf.l_margin)
        if line.startswith("### "):
            pdf.set_font("Helvetica", "B", 11)
            pdf.multi_cell(0, 6, _clean(line[4:]), **full)
            pdf.ln(1)
        elif line.startswith("## "):
            if not first_section:
                pdf.add_page()
            first_section = False
            pdf.set_font("Helvetica", "B", 14)
            pdf.multi_cell(0, 8, _clean(line[3:]), **full)
            pdf.ln(2)
        elif line.startswith("# "):
            pdf.set_font("Helvetica", "B", 17)
            pdf.multi_cell(0, 9, _clean(line[2:]), **full)
            pdf.ln(3)
        elif line.startswith("- "):
            pdf.set_font("Helvetica", "", 11)
            pdf.set_x(pdf.l_margin + 4)
            pdf.multi_cell(0, 6, "- " + _clean(line[2:]), **full)
            pdf.ln(1)
        else:
            pdf.set_font("Helvetica", "", 11)
            pdf.multi_cell(0, 6, _clean(line), **full)
            pdf.ln(2)
    pdf.output(str(out_path))
    return pdf.page_no()


def build_all(out_dir: Path) -> dict[str, Path]:
    """Build every SuperMart PDF into out_dir. Returns {markdown stem: pdf path}."""
    out_dir.mkdir(parents=True, exist_ok=True)
    built: dict[str, Path] = {}
    for md in sorted(SOURCE_DIR.glob("*.md")):
        target = out_dir / (re.sub(r"[^a-z0-9_]", "_", md.stem) + ".pdf")
        markdown_to_pdf(md.read_text(encoding="utf-8"), target)
        built[md.stem] = target
    return built


if __name__ == "__main__":
    import sys

    destination = Path(sys.argv[1] if len(sys.argv) > 1 else "build")
    for name, path in build_all(destination).items():
        print(f"{name} -> {path}")
