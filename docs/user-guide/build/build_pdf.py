"""Build docs/user-guide/StockPulse-User-Guide.pdf from README.md + img/ (screenshots embedded).

    python docs/user-guide/build/build_pdf.py

Converts the Markdown to print-styled HTML (cover page, one section per page, captioned figures),
then prints it to PDF with headless Chrome via Playwright (render.js). Needs `npm install` in this
folder (marked, playwright-core) (Chrome itself must be installed).
"""
import base64
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

import tempfile

HERE = Path(__file__).resolve().parent
GUIDE = HERE.parent
SRC = GUIDE / "README.md"
OUT_HTML = HERE / "guide.html"
OUT_PDF = GUIDE / "StockPulse-User-Guide.pdf"


def embed(src: str) -> str:
    data = (GUIDE / src).read_bytes()
    return "data:image/png;base64," + base64.b64encode(data).decode()


def md(text: str) -> str:
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as fh:
        fh.write(text)
    out = subprocess.run(["node", str(HERE / "md.js"), fh.name], check=True, capture_output=True, cwd=HERE)
    Path(fh.name).unlink()
    return out.stdout.decode("utf-8")


def to_html(md_text: str) -> str:
    # Drop the H1 + intro up to the first rule (the cover replaces it) and the Markdown TOC links.
    body_md = md_text.split("\n---\n", 1)[1]
    body_md = re.sub(r"## Contents\n.*?\n---\n", "", body_md, flags=re.S)
    intro = md_text.split("\n---\n", 1)[0].split("\n", 1)[1]
    html = md(body_md)
    intro_html = md(intro)

    # Stand-alone screenshots -> captioned figures.
    html = re.sub(r'<p><img src="([^"]+)" alt="([^"]*)" ?/?></p>',
                  lambda m: f'<figure><img src="{embed(m[1])}" alt="{m[2]}"><figcaption>{m[2]}</figcaption></figure>', html)
    # Side-by-side phone shots (raw HTML block).
    html = re.sub(r'<img src="(img/[^"]+)" alt="([^"]*)" width="\d+">',
                  lambda m: f'<figure class="phone"><img src="{embed(m[1])}" alt="{m[2]}"><figcaption>{m[2]}</figcaption></figure>', html)
    html = html.replace("&nbsp;&nbsp;", "")
    # The phone pair sits in a raw <p>; a figure can't live in a <p>, so use a flex row instead.
    html = re.sub(r"<p>\s*(<figure class=\"phone\">.*?</figure>)\s*(<figure class=\"phone\">.*?</figure>)\s*</p>",
                  r'<div class="phones">\1\2</div>', html, flags=re.S)

    toc = "".join(f'<li>{re.sub(r"^\d+\. ", "", t)}</li>'
                  for t in re.findall(r"<h2[^>]*>(.*?)</h2>", html))
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>StockPulse user guide</title>
<style>
@page {{ size: A4; margin: 16mm 15mm 18mm; }}
* {{ box-sizing: border-box; }}
body {{ font-family: "Segoe UI", system-ui, -apple-system, Arial, sans-serif; color: #1f2430; font-size: 10.5pt; line-height: 1.5; margin: 0; }}
h2 {{ font-size: 20pt; margin: 0 0 6mm; padding-bottom: 2mm; border-bottom: 3px solid #34d399; break-before: page; color: #0f172a; }}
hr {{ display: none; }}  /* section rules: each H2 already starts a page */
h3 {{ font-size: 13.5pt; margin: 7mm 0 2mm; color: #0f172a; break-after: avoid; }}
p, ul, ol {{ margin: 0 0 3mm; }}
li {{ margin-bottom: 1mm; }}
strong {{ color: #0f172a; }}
a {{ color: #047857; text-decoration: none; }}
code {{ background: #eef2f6; padding: 0 3px; border-radius: 3px; font-size: 9.5pt; }}
blockquote {{ margin: 3mm 0; padding: 2.5mm 4mm; background: #ecfdf5; border-left: 4px solid #34d399; border-radius: 0 6px 6px 0; }}
blockquote p {{ margin: 0; }}
table {{ width: 100%; border-collapse: collapse; margin: 3mm 0 4mm; font-size: 9.5pt; break-inside: auto; }}
th {{ background: #0f172a; color: #fff; text-align: left; padding: 2mm 2.5mm; font-weight: 600; }}
td {{ padding: 1.8mm 2.5mm; border-bottom: 1px solid #e2e8f0; vertical-align: top; }}
tr {{ break-inside: avoid; }}
tr:nth-child(even) td {{ background: #f8fafc; }}
figure {{ margin: 4mm 0 5mm; text-align: center; break-inside: avoid; }}
figure img {{ max-width: 100%; max-height: 205mm; border: 1px solid #cbd5e1; border-radius: 6px; box-shadow: 0 1px 4px rgba(15,23,42,.15); }}
figcaption {{ font-size: 8.5pt; color: #64748b; margin-top: 1.5mm; font-style: italic; }}
.phones {{ display: flex; justify-content: center; gap: 10mm; break-inside: avoid; }}
figure.phone img {{ max-height: 150mm; }}
.cover {{ height: 255mm; display: flex; flex-direction: column; justify-content: center; padding: 0 8mm; }}
.cover .badge {{ display: inline-block; width: 22mm; height: 22mm; border-radius: 6mm; background: linear-gradient(135deg, #34d399, #60a5fa); margin-bottom: 8mm; }}
.cover h1 {{ font-size: 40pt; margin: 0; color: #0f172a; letter-spacing: -0.5pt; }}
.cover .sub {{ font-size: 15pt; color: #475569; margin: 2mm 0 10mm; }}
.cover .meta {{ font-size: 10pt; color: #64748b; margin-top: 12mm; }}
.cover .intro {{ font-size: 10.5pt; max-width: 165mm; }}
.toc h2 {{ break-before: page; }}
.toc ol {{ columns: 1; font-size: 12pt; line-height: 2; padding-left: 8mm; }}
</style></head><body>
<section class="cover">
  <div class="badge"></div>
  <h1>StockPulse</h1>
  <div class="sub">User guide: every feature, how to use it, and why it helps</div>
  <div class="intro">{intro_html}</div>
  <div class="meta">Version of {date.today().strftime("%d %B %Y")} · https://stock-pulse-green.vercel.app</div>
</section>
<section class="toc"><h2>Contents</h2><ol>{toc}</ol></section>
{html}
</body></html>"""


def main() -> None:
    OUT_HTML.write_text(to_html(SRC.read_text(encoding="utf-8")), encoding="utf-8")
    subprocess.run(["node", str(HERE / "render.js"), str(OUT_HTML), str(OUT_PDF)], check=True, cwd=HERE)
    print("wrote", OUT_PDF)


if __name__ == "__main__":
    sys.exit(main())
