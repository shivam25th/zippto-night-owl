"""Render report/REPORT.md (+ answers appendix) and report/CFO_MEMO.md to PDF with headless Edge/Chrome.

Usage: python report/build_pdf.py
"""
import shutil
import subprocess
from pathlib import Path

import markdown

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CSS = """<style>
body{font-family:Segoe UI,Arial,sans-serif;font-size:10.5pt;line-height:1.45;color:#222;max-width:900px;margin:auto}
h1{font-size:19pt;margin-bottom:4px} h2{font-size:14pt;border-bottom:2px solid #d9480f;padding-bottom:2px;margin-top:22px}
h3{font-size:12pt} table{border-collapse:collapse;margin:8px 0;font-size:9pt;width:100%}
th,td{border:1px solid #ccc;padding:3px 6px;text-align:left;vertical-align:top} th{background:#f3f0ee}
code{background:#f4f4f4;font-size:8.5pt} pre{background:#f7f7f7;padding:6px;font-size:8pt;white-space:pre-wrap}
img{max-width:100%} .memo{font-size:9.4pt;line-height:1.35} .memo h1{font-size:15pt} .memo h2{margin-top:10px} @page{size:A4;margin:14mm}
</style>"""


def browser() -> str:
    for p in [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              shutil.which("chromium") or "", shutil.which("google-chrome") or ""]:
        if p and Path(p).exists():
            return p
    raise SystemExit("No Edge/Chrome found for PDF printing")


def render(md_text: str, name: str, cls: str = "") -> None:
    html = markdown.markdown(md_text, extensions=["tables", "fenced_code"])
    html_path = HERE / f"{name}.html"
    html_path.write_text(f"<html><head><meta charset='utf-8'>{CSS}</head><body class='{cls}'>{html}</body></html>",
                         encoding="utf-8")
    pdf = HERE / f"{name}.pdf"
    subprocess.run([browser(), "--headless", "--disable-gpu", "--no-pdf-header-footer",
                    f"--print-to-pdf={pdf}", html_path.as_uri()], check=True, capture_output=True, timeout=120)
    html_path.unlink()
    print("wrote", pdf)


report = (HERE / "REPORT.md").read_text(encoding="utf-8")
answers = (ROOT / "outputs" / "answers.md").read_text(encoding="utf-8").replace("# Answers to the 12 questions", "## Appendix: queries and outputs for the 12 questions")
memo = (HERE / "CFO_MEMO.md").read_text(encoding="utf-8")
render(report + "\n\n" + answers + "\n\n<div style='page-break-before:always'></div>\n\n" + memo, "Zippto_Night_Owl_Report")
render(memo, "CFO_Memo", "memo")
