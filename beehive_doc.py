#!/usr/bin/env python3
"""
Beehive Hospitality branded document renderer.
Wraps HTML content in corporate branding (logo, colors, fonts, A4 layout)
and renders to PDF via WeasyPrint.

Usage as CLI:
    python3 beehive_doc.py render --html /tmp/doc.html --title "Оферта" --output ~/out.pdf
    python3 beehive_doc.py filename --doc-type оферта --client-code NCFBG

Usage as module:
    from beehive_doc import render_document, generate_filename, get_base_css, embed_logo
"""

import argparse
import base64
import os
import sys
from datetime import date

SCRIPT_DIR = os.path.dirname(os.path.realpath(__file__))
DOCS_DIR = os.path.join(os.path.dirname(SCRIPT_DIR), "docs")

LOGO_HORIZONTAL = os.path.join(DOCS_DIR, "BeehiveLogo_Horizontal.svg")
LOGO_VERTICAL = os.path.join(DOCS_DIR, "BeehiveLogo_Vertical.svg")

# Brand constants
YELLOW = "#FBC90B"
GRAY = "#636366"
BLACK = "#1A1A1A"
WHITE = "#FFFFFF"


def embed_logo(variant="horizontal"):
    """Read SVG logo and return as base64 data URI for HTML embedding."""
    logo_path = LOGO_HORIZONTAL if variant == "horizontal" else LOGO_VERTICAL
    with open(logo_path, "rb") as f:
        encoded = base64.b64encode(f.read()).decode("utf-8")
    return f"data:image/svg+xml;base64,{encoded}"


def get_base_css():
    """Return brand CSS for Beehive Hospitality documents."""
    return f"""
@page {{
    size: A4;
    margin: 1.5cm 1.8cm;
}}
body {{
    font-family: 'DejaVu Sans', 'Liberation Sans', Arial, sans-serif;
    font-size: 10pt;
    color: {BLACK};
    line-height: 1.4;
    margin: 0;
    padding: 0;
}}

/* --- Brand Header --- */
.brand-header {{
    display: flex;
    align-items: center;
    border-bottom: 3px solid {YELLOW};
    padding-bottom: 8px;
    margin-bottom: 12px;
}}
.brand-header img {{
    height: 45px;
}}
.brand-header .doc-title {{
    margin-left: auto;
    font-size: 14pt;
    font-weight: bold;
    color: {BLACK};
}}

/* --- Bilingual Labels --- */
.bilingual {{
    color: #555;
    font-size: 8pt;
}}
.bilingual .sublabel {{
    color: #888;
    font-size: 7pt;
    font-style: italic;
}}

/* --- Two-Column Parties Table --- */
.parties {{
    width: 100%;
    margin: 10px 0;
    border-collapse: collapse;
}}
.parties td {{
    vertical-align: top;
    padding: 2px 4px;
    font-size: 9.5pt;
}}
.parties .label {{
    color: #555;
    font-size: 8pt;
    width: 80px;
}}
.parties .sublabel {{
    color: #888;
    font-size: 7pt;
    font-style: italic;
}}
.parties .value {{
    font-weight: bold;
}}
.parties .section-header {{
    font-size: 9pt;
    color: #555;
    padding-top: 6px;
}}

/* --- Data Table (line items, pricing) --- */
.data-table {{
    width: 100%;
    border-collapse: collapse;
    margin: 10px 0;
    font-size: 9pt;
}}
.data-table th {{
    background: {YELLOW};
    color: {BLACK};
    padding: 6px 8px;
    text-align: left;
    font-size: 9pt;
    font-weight: bold;
}}
.data-table td {{
    padding: 4px 8px;
    border-bottom: 1px solid #ddd;
}}
.data-table .center {{ text-align: center; }}
.data-table .right {{ text-align: right; }}

/* --- Totals --- */
.totals {{
    width: 100%;
    margin-top: 8px;
    font-size: 10pt;
}}
.totals td {{
    padding: 2px 6px;
}}
.totals .label-col {{
    text-align: right;
    font-weight: bold;
}}
.totals .amount-col {{
    text-align: right;
    width: 120px;
    font-weight: bold;
}}

/* --- Footer Details (key-value grid) --- */
.footer-details {{
    width: 100%;
    font-size: 9pt;
    margin-top: 8px;
    border-top: 1px solid #ccc;
    padding-top: 6px;
}}
.footer-details td {{
    padding: 2px 4px;
    vertical-align: top;
}}
.footer-details .fl {{
    color: #555;
    font-size: 8pt;
    width: 140px;
}}
.footer-details .fl-sub {{
    color: #888;
    font-size: 7pt;
    font-style: italic;
}}

/* --- Signature Blocks --- */
.signatures {{
    width: 100%;
    margin-top: 20px;
    font-size: 9.5pt;
}}
.signatures td {{
    vertical-align: bottom;
    padding-top: 30px;
    width: 50%;
}}
.signatures .sig-line {{
    border-top: 1px solid #999;
    padding-top: 4px;
    width: 200px;
}}

/* --- Utilities --- */
.text-right {{ text-align: right; }}
.text-center {{ text-align: center; }}
.bold {{ font-weight: bold; }}
.small {{ font-size: 8pt; }}
.muted {{ color: {GRAY}; }}
.accent-border {{ border-left: 4px solid {YELLOW}; padding-left: 8px; }}
.page-break {{ page-break-after: always; }}
"""


def generate_filename(doc_type, client_code, dt=None):
    """Generate convention-based filename.

    Format: {doc_type}-{client_code}-{YYMMDD}.pdf
    Example: оферта-NCFBG-260417.pdf
    """
    if dt is None:
        dt = date.today()
    date_str = dt.strftime("%y%m%d")
    return f"{doc_type}-{client_code}-{date_str}.pdf"


def render_document(html_body, title, output_path):
    """Wrap HTML body in branded shell and render to PDF.

    Args:
        html_body: HTML content (everything inside <body>)
        title: Document title shown in brand header
        output_path: Full path for the output PDF file

    Returns:
        The output_path on success.
    """
    from weasyprint import HTML as WeasyHTML

    logo_uri = embed_logo("horizontal")
    css = get_base_css()

    full_html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
{css}
</style>
</head>
<body>

<div class="brand-header">
    <img src="{logo_uri}" alt="Beehive Hospitality">
    <span class="doc-title">{title}</span>
</div>

{html_body}

</body>
</html>"""

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    WeasyHTML(string=full_html).write_pdf(output_path)
    return output_path


def main():
    parser = argparse.ArgumentParser(description="Beehive Hospitality document renderer")
    sub = parser.add_subparsers(dest="command")

    # Render subcommand
    render_p = sub.add_parser("render", help="Render HTML to branded PDF")
    render_p.add_argument("--html", required=True, help="Path to HTML body file")
    render_p.add_argument("--title", required=True, help="Document title for header")
    render_p.add_argument("--output", required=True, help="Output PDF path")

    # Filename subcommand
    fname_p = sub.add_parser("filename", help="Generate convention-based filename")
    fname_p.add_argument("--doc-type", required=True, help="Document type (e.g. оферта)")
    fname_p.add_argument("--client-code", required=True, help="Client code (e.g. NCFBG)")

    args = parser.parse_args()

    if args.command == "render":
        with open(args.html, "r", encoding="utf-8") as f:
            html_body = f.read()
        out = render_document(html_body, args.title, args.output)
        print(f"PDF generated: {out}")

    elif args.command == "filename":
        print(generate_filename(args.doc_type, args.client_code))

    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
