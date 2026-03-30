#!/usr/bin/env python3
"""
Bulgarian Bilingual Invoice PDF Generator for Axelor ERP
Fetches invoice data from Axelor REST API and generates PDF
matching the Bulgarian Фактура / Invoice format.
"""

import argparse
import base64
import json
import os
import sys
from decimal import Decimal, ROUND_HALF_UP

import requests
from weasyprint import HTML

# --- Configuration ---
AXELOR_URL = os.environ.get("AXELOR_URL", "http://localhost:8080")
AXELOR_USER = os.environ.get("AXELOR_USER", "admin")
AXELOR_PASS = os.environ.get("AXELOR_PASS", "admin")
OUTPUT_DIR = os.environ.get("INVOICE_OUTPUT_DIR", "/tmp/invoices")
RULES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "invoice_rules.json")
STAMP_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "stamp_signature.png")


def load_rules():
    with open(RULES_FILE) as f:
        return json.load(f)


def detect_tax_zone(customer_vat, rules):
    """Detect tax zone from customer VAT number prefix."""
    if not customer_vat:
        return rules["tax_zones"]["NON_EU"]

    vat = customer_vat.strip().upper()

    # Bulgarian customer
    if vat.startswith("BG"):
        return rules["tax_zones"]["BG"]

    # Check EU prefixes
    eu_prefixes = rules.get("eu_country_prefixes", [])
    for prefix in eu_prefixes:
        if vat.startswith(prefix):
            return rules["tax_zones"]["EU"]

    # Non-EU (GB, US, etc. or no recognized prefix)
    return rules["tax_zones"]["NON_EU"]


class AxelorClient:
    """Simple Axelor REST API client."""

    def __init__(self, url, username, password):
        self.url = url.rstrip("/")
        self.session = requests.Session()
        self._login(username, password)

    def _login(self, username, password):
        resp = self.session.post(
            f"{self.url}/callback",
            json={"username": username, "password": password},
        )
        resp.raise_for_status()

    def fetch(self, model, record_id, fields=None):
        endpoint = f"{self.url}/ws/rest/{model}/{record_id}/fetch"
        payload = {"fields": fields} if fields else {}
        resp = self.session.post(endpoint, json={"data": payload})
        resp.raise_for_status()
        data = resp.json()
        if data.get("status") != 0:
            raise RuntimeError(f"API error: {data}")
        return data["data"][0]

    def search(self, model, domain=None, fields=None, limit=1):
        endpoint = f"{self.url}/ws/rest/{model}/search"
        payload = {
            "data": {"_domain": domain, "_domainContext": {}},
            "fields": fields or [],
            "limit": limit,
        }
        resp = self.session.post(endpoint, json=payload)
        resp.raise_for_status()
        return resp.json().get("data", [])


def fetch_invoice_data(client, invoice_id):
    """Fetch complete invoice data with related entities."""
    inv = client.fetch(
        "com.axelor.apps.account.db.Invoice",
        invoice_id,
        [
            "invoiceId", "invoiceDate", "dueDate", "originDate",
            "exTaxTotal", "taxTotal", "inTaxTotal",
            "partner", "partner.fullName", "partner.name",
            "partner.taxNbr", "partner.registrationCode",
            "partner.fixedPhone", "partner.mainAddress",
            "contactPartner", "contactPartner.fullName",
            "company", "company.name",
            "companyBankDetails",
            "currency", "currency.symbol", "currency.code",
            "invoiceLineList",
            "paymentCondition", "paymentCondition.name",
            "paymentMode", "paymentMode.name",
            "note", "specificNotes", "headOfficeAddress",
            "addressStr", "operationTypeSelect", "statusSelect",
            "partnerTaxNbr",
        ],
    )

    # Fetch partner details
    partner_id = inv.get("partner", {}).get("id")
    partner = {}
    if partner_id:
        partner = client.fetch(
            "com.axelor.apps.base.db.Partner",
            partner_id,
            [
                "fullName", "name", "firstName", "taxNbr",
                "registrationCode", "fixedPhone", "mobilePhone",
                "mainAddress", "emailAddress",
                "simpleFullName", "headOfficeAddress",
            ],
        )
        # Fetch main address
        addr_id = partner.get("mainAddress", {}).get("id") if partner.get("mainAddress") else None
        if addr_id:
            addr = client.fetch("com.axelor.apps.base.db.Address", addr_id, ["fullName", "city"])
            partner["_address"] = addr

    # Fetch contact partner (МОЛ)
    contact_id = inv.get("contactPartner", {}).get("id")
    contact = {}
    if contact_id:
        contact = client.fetch(
            "com.axelor.apps.base.db.Partner",
            contact_id,
            ["fullName", "simpleFullName"],
        )

    # Fetch company details
    company_id = inv.get("company", {}).get("id")
    company = {}
    if company_id:
        company = client.fetch(
            "com.axelor.apps.base.db.Company",
            company_id,
            [
                "name", "taxNumberList", "address",
                "partner", "currency", "bankDetailsList",
            ],
        )
        # Fetch company partner for tax/registration info
        cp_id = company.get("partner", {}).get("id")
        if cp_id:
            company["_partner"] = client.fetch(
                "com.axelor.apps.base.db.Partner",
                cp_id,
                [
                    "fullName", "name", "taxNbr", "registrationCode",
                    "fixedPhone", "mainAddress", "headOfficeAddress",
                ],
            )
            ca_id = company["_partner"].get("mainAddress", {}).get("id")
            if ca_id:
                company["_address"] = client.fetch(
                    "com.axelor.apps.base.db.Address", ca_id, ["fullName", "city"]
                )

    # Fetch bank details
    bank_id = inv.get("companyBankDetails", {}).get("id")
    bank = {}
    if bank_id:
        bank = client.fetch(
            "com.axelor.apps.base.db.BankDetails",
            bank_id,
            ["iban", "bankCode", "bank", "bank.fullName", "bank.code", "ownerName"],
        )
        b_id = bank.get("bank", {}).get("id")
        if b_id:
            bank["_bank"] = client.fetch(
                "com.axelor.apps.base.db.Bank", b_id, ["fullName", "code", "bankName"]
            )

    # Fetch invoice lines
    lines = []
    for line_ref in inv.get("invoiceLineList", []):
        line = client.fetch(
            "com.axelor.apps.account.db.InvoiceLine",
            line_ref["id"],
            [
                "sequence", "productName", "name", "description",
                "qty", "price", "exTaxTotal", "inTaxTotal",
                "taxRate", "unit", "unit.name",
            ],
        )
        lines.append(line)
    lines.sort(key=lambda x: x.get("sequence", 0))

    return {
        "invoice": inv,
        "partner": partner,
        "contact": contact,
        "company": company,
        "bank": bank,
        "lines": lines,
    }


def amount_in_words_bg(amount):
    """Convert amount to Bulgarian words (simplified)."""
    units = ["", "едно", "две", "три", "четири", "пет", "шест", "седем", "осем", "девет"]
    teens = ["десет", "единадесет", "дванадесет", "тринадесет", "четиринадесет",
             "петнадесет", "шестнадесет", "седемнадесет", "осемнадесет", "деветнадесет"]
    tens = ["", "десет", "двадесет", "тридесет", "четиридесет", "петдесет",
            "шестдесет", "седемдесет", "осемдесет", "деветдесет"]
    hundreds = ["", "сто", "двеста", "триста", "четиристотин", "петстотин",
                "шестстотин", "седемстотин", "осемстотин", "деветстотин"]

    def _three_digits(n):
        if n == 0:
            return ""
        parts = []
        h = n // 100
        remainder = n % 100
        if h > 0:
            parts.append(hundreds[h])
        if remainder >= 20:
            t = remainder // 10
            u = remainder % 10
            if u > 0:
                parts.append(tens[t] + " и " + units[u])
            else:
                parts.append(tens[t])
        elif remainder >= 10:
            parts.append(teens[remainder - 10])
        elif remainder > 0:
            if parts:
                parts.append("и " + units[remainder])
            else:
                parts.append(units[remainder])
        return " ".join(parts)

    amt = Decimal(str(amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    integer_part = int(amt)
    cents = int((amt - integer_part) * 100)

    if integer_part == 0:
        words = "нула"
    else:
        groups = []
        remaining = integer_part
        thousands = remaining // 1000
        ones = remaining % 1000

        if thousands > 0:
            if thousands == 1:
                groups.append("хиляда")
            elif thousands < 20:
                groups.append(_three_digits(thousands) + " хиляди")
            else:
                groups.append(_three_digits(thousands) + " хиляди")

        if ones > 0:
            groups.append(_three_digits(ones))

        words = " ".join(groups)

    return f"{words} Евро и {cents} ст"


def load_stamp_b64():
    """Load stamp image as base64 data URI."""
    if os.path.exists(STAMP_FILE):
        with open(STAMP_FILE, "rb") as f:
            return "data:image/png;base64," + base64.b64encode(f.read()).decode()
    return ""


def render_invoice_html(data, rules=None):
    """Render invoice data to HTML matching Bulgarian format."""
    inv = data["invoice"]
    partner = data["partner"]
    contact = data["contact"]
    company = data["company"]
    bank = data["bank"]
    lines = data["lines"]

    company_partner = company.get("_partner", {})
    company_addr = company.get("_address", {})
    partner_addr = partner.get("_address", {})

    stamp_b64 = load_stamp_b64()

    invoice_number = inv.get("invoiceId", "")
    invoice_date = inv.get("invoiceDate", "")
    origin_date = inv.get("originDate", invoice_date)

    # Detect tax zone from customer VAT
    cust_vat_raw = inv.get("partnerTaxNbr", partner.get("taxNbr", ""))
    if rules is None:
        rules = load_rules()
    zone = detect_tax_zone(cust_vat_raw, rules)
    show_symbol = zone.get("show_currency_symbol", True)
    currency_symbol = "€" if show_symbol else ""

    # Customer info
    cust_name = partner.get("fullName", partner.get("name", ""))
    cust_vat = inv.get("partnerTaxNbr", partner.get("taxNbr", ""))
    cust_reg = partner.get("registrationCode", "")
    cust_city = partner_addr.get("city", {}).get("fullName", "") if isinstance(partner_addr.get("city"), dict) else partner_addr.get("city", "")
    cust_address = inv.get("addressStr", partner_addr.get("fullName", ""))
    cust_contact = contact.get("fullName", contact.get("simpleFullName", ""))

    # Supplier info
    sup_name = company.get("name", "")
    sup_vat = company_partner.get("taxNbr", "")
    sup_reg = company_partner.get("registrationCode", "")
    sup_city = company_addr.get("city", {}).get("fullName", "") if isinstance(company_addr.get("city"), dict) else company_addr.get("city", "")
    sup_address = company_addr.get("fullName", "")
    sup_contact = company_partner.get("fullName", "")
    sup_phone = company_partner.get("fixedPhone", "")

    # Bank info
    iban = bank.get("iban", "")
    bank_name = bank.get("_bank", {}).get("fullName", bank.get("_bank", {}).get("bankName", ""))
    bank_code = bank.get("_bank", {}).get("code", bank.get("bankCode", ""))

    # Totals
    ex_tax = Decimal(str(inv.get("exTaxTotal", 0)))
    tax = Decimal(str(inv.get("taxTotal", 0)))
    in_tax = Decimal(str(inv.get("inTaxTotal", 0)))

    # Amount in words
    words = amount_in_words_bg(in_tax)

    # Payment info
    payment_mode = inv.get("paymentMode", {})
    payment_mode_name = payment_mode.get("name", "По сметка / By Bank Transfer EFT") if isinstance(payment_mode, dict) else ""
    payment_cond = inv.get("paymentCondition", {})
    payment_cond_name = payment_cond.get("name", "При получаване / Due upon receipt") if isinstance(payment_cond, dict) else ""

    # Notes — use zone default if not specified
    notes = inv.get("note", "") or zone.get("description_default", "")
    specific_notes = inv.get("specificNotes", "") or ""

    # Tax display driven by zone rules
    vat_display = zone.get("vat_display", "amount")
    vat_label = zone.get("vat_text", "ДДС / VAT:").format(rate=int(tax / ex_tax * 100) if ex_tax else 0)
    reverse_charge_text = zone.get("reverse_charge_text", "")
    place_of_deal = zone.get("place_of_deal", "СОФИЯ / SOFIA\nБългария / Bulgaria").replace("\n", "<br>")

    def fmt_amount(val):
        """Format amount with or without currency symbol per zone."""
        d = Decimal(str(val))
        if show_symbol:
            return f"{currency_symbol}{d:,.2f}"
        else:
            return f"{d:,.0f}" if d == d.to_integral_value() else f"{d:,.2f}"

    # Build line items HTML
    lines_html = ""
    for i, line in enumerate(lines, 1):
        name = line.get("productName") or line.get("name") or ""
        qty = line.get("qty", 0)
        price = Decimal(str(line.get("price", 0)))
        total = Decimal(str(line.get("exTaxTotal", 0)))
        lines_html += f"""
        <tr>
            <td class="center">{i}</td>
            <td>{name}</td>
            <td class="center">{qty:g}</td>
            <td class="right">{fmt_amount(price)}</td>
            <td class="right">{fmt_amount(total)}</td>
        </tr>"""

    # Pad empty rows for consistent look (minimum 3 rows visible)
    for _ in range(max(0, 3 - len(lines))):
        lines_html += """
        <tr class="empty-row">
            <td>&nbsp;</td><td>&nbsp;</td><td>&nbsp;</td><td>&nbsp;</td><td>&nbsp;</td>
        </tr>"""

    html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
@page {{
    size: A4;
    margin: 1.2cm 1.8cm;
}}
body {{
    font-family: 'DejaVu Sans', 'Liberation Sans', Arial, sans-serif;
    font-size: 9.5pt;
    color: #000;
    line-height: 1.35;
}}
h1 {{
    text-align: center;
    font-size: 17pt;
    margin: 0 0 1px 0;
}}
.subtitle {{
    text-align: center;
    font-size: 10pt;
    font-weight: bold;
    margin-bottom: 3px;
}}
.header-right {{
    text-align: right;
    font-size: 9.5pt;
    margin-bottom: 6px;
}}
.header-right b {{
    font-size: 11pt;
}}

/* Two-column header */
.parties {{
    width: 100%;
    margin-top: 6px;
    margin-bottom: 8px;
}}
.parties td {{
    vertical-align: top;
    padding: 2px 4px;
    font-size: 9.5pt;
}}
.parties .label {{
    color: #555;
    font-size: 8pt;
    width: 70px;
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
}}

/* Line items table */
.items {{
    width: 100%;
    border-collapse: collapse;
    margin: 6px 0;
    font-size: 9pt;
}}
.items th {{
    background: #000;
    color: #fff;
    padding: 5px 6px;
    text-align: left;
    font-size: 9pt;
}}
.items td {{
    padding: 3px 6px;
    border-bottom: 1px solid #ddd;
}}
.items tr.empty-row td {{
    border-bottom: none;
}}
.items .center {{ text-align: center; }}
.items .right {{ text-align: right; }}

/* Totals */
.totals {{
    width: 100%;
    margin-top: 5px;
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
    width: 100px;
    font-weight: bold;
}}

/* Words */
.words {{
    margin: 8px 0 6px 0;
    font-size: 9.5pt;
}}

/* Footer details */
.footer-details {{
    width: 100%;
    font-size: 9pt;
    margin-top: 3px;
    border-top: 1px solid #ccc;
    padding-top: 5px;
}}
.footer-details td {{
    padding: 1px 4px;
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

/* Signatures */
.signatures {{
    width: 100%;
    margin-top: 15px;
    font-size: 9.5pt;
    border-top: none;
}}
.signatures td {{
    vertical-align: bottom;
}}
.stamp-area {{
    position: relative;
    display: inline-block;
}}
.stamp-area img {{
    height: 90px;
    vertical-align: middle;
    margin-right: 5px;
}}
.signatures td {{
    width: 50%;
    padding: 4px;
}}
</style>
</head>
<body>

<h1>Фактура / Invoice</h1>
<div class="subtitle">Оригинал / Original</div>

<div class="header-right">
    <span>&#8470;</span>&nbsp;&nbsp;&nbsp;<b>{invoice_number}</b><br>
    Дата / Date:&nbsp;&nbsp;&nbsp;<b>{invoice_date}</b>
</div>

<table class="parties">
    <tr>
        <td class="section-header" colspan="2">Customer<br>Получател</td>
        <td width="20"></td>
        <td class="section-header" colspan="2">Supplier<br>Доставчик</td>
    </tr>
    <tr>
        <td class="label">ДДС №<br><span class="sublabel">VAT #</span></td>
        <td class="value">{cust_vat}</td>
        <td></td>
        <td class="label">ДДС №<br><span class="sublabel">VAT #</span></td>
        <td class="value">{sup_vat}</td>
    </tr>
    <tr>
        <td colspan="2"><b>{cust_name}</b></td>
        <td></td>
        <td colspan="2"><b>{sup_name}</b></td>
    </tr>
    <tr>
        <td class="label">Идент. №<br><span class="sublabel">company reg#</span></td>
        <td class="value">{cust_reg}</td>
        <td></td>
        <td class="label">Идент. №<br><span class="sublabel">company reg#</span></td>
        <td class="value">{sup_reg}</td>
    </tr>
    <tr>
        <td class="label">Град<br><span class="sublabel">city / country</span></td>
        <td class="value">{cust_city}</td>
        <td></td>
        <td class="label">Град<br><span class="sublabel">city / country</span></td>
        <td class="value">{sup_city}</td>
    </tr>
    <tr>
        <td class="label">Адрес<br><span class="sublabel">address</span></td>
        <td class="value">{cust_address}</td>
        <td></td>
        <td class="label">Адрес<br><span class="sublabel">address</span></td>
        <td class="value">{sup_address}</td>
    </tr>
    <tr>
        <td class="label">МОЛ<br><span class="sublabel">director</span></td>
        <td class="value">{cust_contact}</td>
        <td></td>
        <td class="label">МОЛ<br><span class="sublabel">director</span></td>
        <td class="value">{sup_contact}</td>
    </tr>
    <tr>
        <td colspan="2"></td>
        <td></td>
        <td class="label">Телефон<br><span class="sublabel">telephone</span></td>
        <td class="value">{sup_phone}</td>
    </tr>
</table>

<table class="items">
    <thead>
        <tr>
            <th style="width:30px">&#8470;</th>
            <th>Стока / Type of service</th>
            <th style="width:90px" class="center">Количество / Qty</th>
            <th style="width:80px" class="right">Цена / Price</th>
            <th style="width:90px" class="right">Сума / Amount</th>
        </tr>
    </thead>
    <tbody>
        {lines_html}
    </tbody>
</table>

<table class="totals">
    <tr>
        <td class="label-col">Данъчна основа / Net Amount in Euro:</td>
        <td class="amount-col">{fmt_amount(ex_tax)}</td>
    </tr>
    <tr>
        <td class="label-col">{vat_label}</td>
        <td class="amount-col">{'--' if vat_display == 'dash' else ('0' if vat_display == 'zero' else fmt_amount(tax))}</td>
    </tr>
    <tr>
        <td class="label-col">Сума за плащане / Total Amount in Euro:</td>
        <td class="amount-col">{fmt_amount(in_tax)}</td>
    </tr>
</table>

<div class="words">
    <b>Словом:</b>&nbsp; {words}
</div>

<table class="footer-details">
    <tr>
        <td class="fl">Дата на данъчно събитие:<br><span class="fl-sub">fiscal date</span></td>
        <td>{origin_date}</td>
        <td class="fl">Плащане:<br><span class="fl-sub">payment</span></td>
        <td>{payment_mode_name}</td>
    </tr>
    <tr>
        <td class="fl">Основание за нулева ставка:<br><span class="fl-sub">base for 0% VAT</span></td>
        <td>{reverse_charge_text}</td>
        <td class="fl">IBAN:</td>
        <td><b>{iban}</b></td>
    </tr>
    <tr>
        <td class="fl">Условие за плащане:<br><span class="fl-sub">invoice term</span></td>
        <td>{payment_cond_name}</td>
        <td class="fl">Банка/Bank:</td>
        <td>{bank_name}</td>
    </tr>
    <tr>
        <td class="fl">Описание на сделката:<br><span class="fl-sub">description of deal</span></td>
        <td>{notes}</td>
        <td class="fl">Банков код:<br><span class="fl-sub">bank code</span></td>
        <td>{bank_code}</td>
    </tr>
    <tr>
        <td class="fl">Място на сделката:<br><span class="fl-sub">place of deal execution</span></td>
        <td>{place_of_deal}</td>
        <td colspan="2"></td>
    </tr>
</table>

<table class="signatures">
    <tr>
        <td>Получил:</td>
        <td style="text-align:right">Съставил:&nbsp;&nbsp;<b>{sup_contact}</b></td>
    </tr>
</table>

</body>
</html>"""
    return html


TEST_INVOICES = {
    "uk": {
        "invoice": {
            "invoiceId": "0000000380",
            "invoiceDate": "10.02.2026",
            "originDate": "10.02.2026",
            "exTaxTotal": "4753.11",
            "taxTotal": "0",
            "inTaxTotal": "4753.11",
            "partnerTaxNbr": "382837127",
            "addressStr": "Longmoor Road",
            "note": "",
            "paymentMode": {"name": "По сметка / By Bank Transfer EFT"},
            "paymentCondition": {"name": "При получаване"},
        },
        "partner": {
            "fullName": "Old Thorns Golf Hotel & Country Estate Ltd",
            "taxNbr": "382837127",
            "registrationCode": "REG EN&WE #1781016",
            "_address": {"fullName": "Longmoor Road", "city": "Liphook GU30 7PE, UK"},
        },
        "contact": {"fullName": "Cathal Lynch"},
        "company": {
            "name": "BEEHIVE HOSPITALITY LTD",
            "_partner": {
                "fullName": "Vladimir Martinov",
                "taxNbr": "BG202984336",
                "registrationCode": "202984336",
                "fixedPhone": "+359 2 439 1563",
            },
            "_address": {"fullName": "3A Zhivopisna Str", "city": "Sofia - Bulgaria"},
        },
        "bank": {
            "iban": "BG91PRCB92301447324310",
            "_bank": {"fullName": "Pro-credit Bank Bulgaria", "code": "PRCBBGSF"},
        },
        "lines": [
            {"sequence": 1, "productName": "Direct Guest Consulting Services (Jan'26)Res", "qty": 433, "price": "7.00", "exTaxTotal": "3031.00"},
            {"sequence": 2, "productName": "Direct Guest Consulting Services (Jan'26) Tel", "qty": 1019, "price": "1.69", "exTaxTotal": "1722.11"},
        ],
    },
    "eu": {
        "invoice": {
            "invoiceId": "0000000385",
            "invoiceDate": "02.03.2026",
            "originDate": "02.03.2026",
            "exTaxTotal": "17721",
            "taxTotal": "0",
            "inTaxTotal": "17721",
            "partnerTaxNbr": "BE0894232508",
            "addressStr": "Rue Capouillet 50, Boite 28",
            "note": "",
            "paymentMode": {"name": "По сметка"},
            "paymentCondition": {"name": "При получаване / Due upon receipt"},
        },
        "partner": {
            "fullName": "Everland SPRL",
            "taxNbr": "BE0894232508",
            "registrationCode": "",
            "_address": {"fullName": "Rue Capouillet 50, Boite 28", "city": "Brussels - Belgium"},
        },
        "contact": {"fullName": "Avi Haim"},
        "company": {
            "name": "BEEHIVE HOSPITALITY LTD",
            "_partner": {
                "fullName": "Julieta Brandao",
                "taxNbr": "BG202984336",
                "registrationCode": "202984336",
                "fixedPhone": "+359 2 439 1563",
            },
            "_address": {"fullName": "3A Jivopisna Str", "city": "Sofia - Bulgaria"},
        },
        "bank": {
            "iban": "BG91PRCB92301447324310",
            "_bank": {"fullName": "Pro-credit Bank Bulgaria", "code": "PRCBBGSF"},
        },
        "lines": [
            {"sequence": 1, "productName": "Consulting services \u2013 Mar 2026", "qty": 1, "price": "15141", "exTaxTotal": "15141"},
            {"sequence": 2, "productName": "Fleur de Ville Package \u2013 Feb 2026", "qty": 1, "price": "2400", "exTaxTotal": "2400"},
            {"sequence": 3, "productName": "Additional coverage \u2013 Feb 2026", "qty": 1, "price": "180", "exTaxTotal": "180"},
        ],
    },
    "gb": {
        "invoice": {
            "invoiceId": "0000000384",
            "invoiceDate": "02.03.2026",
            "originDate": "02.03.2026",
            "exTaxTotal": "4196.27",
            "taxTotal": "0",
            "inTaxTotal": "4196.27",
            "partnerTaxNbr": "GB168460290",
            "addressStr": "7th Floor, 2 Portman Street,",
            "note": "",
            "paymentMode": {"name": "По сметка / By Bank Transfer EFT"},
            "paymentCondition": {"name": "При получаване"},
        },
        "partner": {
            "fullName": "Sea Containers Hotel Limited",
            "taxNbr": "GB168460290",
            "registrationCode": "REG EN&WE # 07753407",
            "_address": {"fullName": "7th Floor, 2 Portman Street,", "city": "London W1H 6DU"},
        },
        "contact": {"fullName": "PJ Kenny"},
        "company": {
            "name": "BEEHIVE HOSPITALITY LTD",
            "_partner": {
                "fullName": "Vladimir Martinov",
                "taxNbr": "BG202984336",
                "registrationCode": "202984336",
                "fixedPhone": "+359 2 439 1563",
            },
            "_address": {"fullName": "3A Zhivopisna Str", "city": "Sofia - Bulgaria"},
        },
        "bank": {
            "iban": "BG91PRCB92301447324310",
            "_bank": {"fullName": "Pro-credit Bank Bulgaria", "code": "PRCBBGSF"},
        },
        "lines": [
            {"sequence": 1, "productName": "Direct Guest Services SCL (Feb'26) Res", "qty": 89, "price": "7.90", "exTaxTotal": "703.10"},
            {"sequence": 2, "productName": "Direct Guest Services SCL (Feb'26) Tel", "qty": 1172, "price": "1.69", "exTaxTotal": "1980.68"},
            {"sequence": 3, "productName": "Direct Guest Services OHS (Feb'26) Res", "qty": 80, "price": "7.90", "exTaxTotal": "632.00"},
            {"sequence": 4, "productName": "Direct Guest Services OHS (Feb'26) Tel", "qty": 521, "price": "1.69", "exTaxTotal": "880.49"},
        ],
    },
}


def generate_test_invoice(variant="uk"):
    """Generate a test invoice without Axelor for template verification."""
    if variant not in TEST_INVOICES:
        print(f"Unknown variant '{variant}'. Available: {', '.join(TEST_INVOICES.keys())}")
        sys.exit(1)
    return TEST_INVOICES[variant]


def main():
    parser = argparse.ArgumentParser(description="Generate Bulgarian invoice PDF from Axelor")
    parser.add_argument("--invoice-id", type=int, help="Axelor invoice record ID")
    parser.add_argument("--test", action="store_true", help="Generate test invoice without Axelor")
    parser.add_argument("--variant", default="uk", choices=list(TEST_INVOICES.keys()),
                        help="Test variant: uk (non-EU), eu (EU), gb (non-EU with GB prefix)")
    parser.add_argument("--all-tests", action="store_true", help="Generate all test variants")
    parser.add_argument("--output", "-o", help="Output PDF path")
    args = parser.parse_args()

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    rules = load_rules()

    if args.all_tests:
        for variant in TEST_INVOICES:
            data = generate_test_invoice(variant)
            inv_num = data["invoice"]["invoiceId"]
            output_path = os.path.join(OUTPUT_DIR, f"TEST_{variant.upper()}_{inv_num}.pdf")
            html = render_invoice_html(data, rules)
            HTML(string=html).write_pdf(output_path)
            zone = detect_tax_zone(data["invoice"].get("partnerTaxNbr", ""), rules)
            print(f"  [{zone['id']:>6s}] {output_path}")
        return

    if args.test:
        data = generate_test_invoice(args.variant)
        inv_num = data["invoice"]["invoiceId"]
        output_path = args.output or os.path.join(OUTPUT_DIR, f"TEST_{args.variant.upper()}_{inv_num}.pdf")
    elif args.invoice_id:
        client = AxelorClient(AXELOR_URL, AXELOR_USER, AXELOR_PASS)
        data = fetch_invoice_data(client, args.invoice_id)
        inv_num = data["invoice"].get("invoiceId", str(args.invoice_id))
        partner_name = data["partner"].get("name", "Unknown")
        output_path = args.output or os.path.join(
            OUTPUT_DIR, f"INVOICE_{inv_num}_{partner_name}.pdf"
        )
    else:
        parser.error("Provide --invoice-id, --test, or --all-tests")

    html = render_invoice_html(data, rules)
    HTML(string=html).write_pdf(output_path)
    zone = detect_tax_zone(data["invoice"].get("partnerTaxNbr", ""), rules)
    print(f"Invoice generated [{zone['id']}]: {output_path}")


if __name__ == "__main__":
    main()
