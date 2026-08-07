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
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
RULES_FILE = os.path.join(SCRIPT_DIR, "invoice_rules.json")
STAMP_FILE = os.path.join(SCRIPT_DIR, "assets", "stamp_signature.png")


def load_env_file(server):
    """Load environment from .env file based on server target."""
    env_file = os.path.join(SCRIPT_DIR, f".env.{server}")
    if os.path.exists(env_file):
        with open(env_file) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, val = line.split("=", 1)
                    os.environ.setdefault(key.strip(), val.strip())


def get_config():
    return {
        "url": os.environ.get("AXELOR_URL", "http://localhost:8080"),
        "user": os.environ.get("AXELOR_USER", "admin"),
        "password": os.environ.get("AXELOR_PASS", "admin"),
        "output_dir": os.environ.get("INVOICE_OUTPUT_DIR", "/tmp/invoices"),
    }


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


DEFAULT_CURRENCY_CODE = "EUR"


def resolve_currency(data, rules):
    """Resolve the invoice's currency into a render-ready dict.

    Axelor's /fetch ignores the fields list for nested relations, so
    invoice.currency arrives as {code, name, id} with no symbol. The symbol and
    all Bulgarian nouns therefore come from invoice_rules.json; anything not
    listed there degrades to the ISO code, which is readable and never wrong.
    """
    cur = (data.get("invoice") or {}).get("currency") or {}
    code = (cur.get("code") or DEFAULT_CURRENCY_CODE).strip().upper() or DEFAULT_CURRENCY_CODE
    defined = (rules.get("currencies") or {}).get(code) or {}
    return {
        "code": code,
        "symbol": cur.get("symbol") or defined.get("symbol") or code,
        "label_en": defined.get("label_en") or code,
        "gender": defined.get("gender") or "m",
        "major_one": defined.get("major_one") or code,
        "major_many": defined.get("major_many") or code,
        "minor_one": defined.get("minor_one") or "",
        "minor_many": defined.get("minor_many") or "",
    }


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
        data = resp.json()
        # Axelor returns HTTP 200 with status < 0 on a query/parse error; don't
        # silently swallow that as an empty result set (consistent with fetch()).
        if data.get("status") != 0:
            raise RuntimeError(f"API error: {data}")
        return data.get("data", [])


def fetch_invoice_data(client, invoice_id):
    """Fetch complete invoice data with related entities."""
    inv = client.fetch(
        "com.axelor.apps.account.db.Invoice",
        invoice_id,
        [
            "invoiceId", "invoiceDate", "dueDate", "originDate",
            "exTaxTotal", "taxTotal", "inTaxTotal",
            "companyExTaxTotal", "companyTaxTotal", "companyInTaxTotal",
            "partner", "partner.fullName", "partner.name",
            "partner.taxNbr", "partner.registrationCode",
            "partner.fixedPhone", "partner.mainAddress",
            "contactPartner", "contactPartner.fullName",
            "company", "company.name",
            "companyBankDetails",
            "currency", "currency.symbol", "currency.code",
            "invoiceLineList", "invoiceLineTaxList",
            "paymentCondition", "paymentCondition.name",
            "paymentMode", "paymentMode.name",
            "note", "specificNotes", "headOfficeAddress",
            "addressStr", "operationTypeSelect", "statusSelect",
            "partnerTaxNbr",
        ],
    )

    # Fetch partner details
    partner_id = (inv.get("partner") or {}).get("id")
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
        addr_id = (partner.get("mainAddress") or {}).get("id")
        if addr_id:
            addr = client.fetch("com.axelor.apps.base.db.Address", addr_id, ["fullName", "city"])
            partner["_address"] = addr

    # Fetch contact partner (МОЛ)
    # Fetch customer contact (МОЛ) — from invoice's contactPartner,
    # or fall back to the customer partner's main contact
    contact_ref = inv.get("contactPartner") or {}
    contact_id = contact_ref.get("id")
    contact = {}
    if contact_id:
        contact = client.fetch(
            "com.axelor.apps.base.db.Partner",
            contact_id,
            ["name", "firstName", "fullName", "simpleFullName", "isMainContact"],
        )
    if not contact and partner_id:
        # Look up main contact from customer partner's contact list
        cust_partner = client.fetch(
            "com.axelor.apps.base.db.Partner", partner_id,
            ["contactPartnerSet"],
        )
        for c_ref in (cust_partner.get("contactPartnerSet") or []):
            c = client.fetch(
                "com.axelor.apps.base.db.Partner", c_ref["id"],
                ["name", "firstName", "fullName", "simpleFullName", "isMainContact"],
            )
            if c.get("isMainContact"):
                contact = c
                break

    # Fetch company details
    company_id = (inv.get("company") or {}).get("id")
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
        cp_id = (company.get("partner") or {}).get("id")
        if cp_id:
            company["_partner"] = client.fetch(
                "com.axelor.apps.base.db.Partner",
                cp_id,
                [
                    "fullName", "name", "taxNbr", "registrationCode",
                    "fixedPhone", "mainAddress", "headOfficeAddress",
                    "contactPartnerSet",
                ],
            )
            ca_id = (company["_partner"].get("mainAddress") or {}).get("id")
            if ca_id:
                company["_address"] = client.fetch(
                    "com.axelor.apps.base.db.Address", ca_id, ["fullName", "city"]
                )
            # Find the main/key contact of the company partner
            company["_key_contact"] = None
            for cref in (company["_partner"].get("contactPartnerSet") or []):
                cp_contact = client.fetch(
                    "com.axelor.apps.base.db.Partner",
                    cref["id"],
                    ["name", "firstName", "simpleFullName", "fullName",
                     "isMainContact", "isKeyAccount"],
                )
                if cp_contact.get("isMainContact"):
                    # Format as "FirstName LastName"
                    first = cp_contact.get("firstName") or ""
                    last = cp_contact.get("name") or ""
                    company["_key_contact"] = f"{first} {last}".strip() or cp_contact.get("simpleFullName", "")
                    break

    # Fetch bank details — from invoice first, fallback to company's first bank account
    bank_id = (inv.get("companyBankDetails") or {}).get("id")
    if not bank_id and company:
        bank_list = company.get("bankDetailsList") or []
        if bank_list:
            bank_id = bank_list[0].get("id")
    bank = {}
    if bank_id:
        bank = client.fetch(
            "com.axelor.apps.base.db.BankDetails",
            bank_id,
            ["iban", "bankCode", "bank", "bank.fullName", "bank.code", "ownerName"],
        )
        b_id = (bank.get("bank") or {}).get("id")
        if b_id:
            bank["_bank"] = client.fetch(
                "com.axelor.apps.base.db.Bank", b_id, ["fullName", "code", "bankName"]
            )

    # Fetch invoice lines (including tax details)
    lines = []
    for line_ref in inv.get("invoiceLineList", []):
        line = client.fetch(
            "com.axelor.apps.account.db.InvoiceLine",
            line_ref["id"],
            [
                "sequence", "productName", "name", "description",
                "qty", "price", "exTaxTotal", "inTaxTotal",
                "taxRate", "taxCode", "taxLineSet",
                "unit", "unit.name", "product",
            ],
        )
        # Resolve tax codes from taxLineSet
        tax_codes = []
        for tl_ref in (line.get("taxLineSet") or []):
            tl = client.fetch("com.axelor.apps.account.db.TaxLine", tl_ref["id"],
                              ["tax", "tax.code", "tax.name", "value"])
            tax_ref = tl.get("tax") or {}
            tax_code = tax_ref.get("code") or ""
            if tax_code:
                tax_codes.append(tax_code)
        line["_taxCodes"] = tax_codes

        # Resolve product type (service vs storable/non-storable)
        prod_id = (line.get("product") or {}).get("id")
        line["_productType"] = "service"  # default
        if prod_id:
            prod = client.fetch("com.axelor.apps.base.db.Product", prod_id,
                                ["productTypeSelect"])
            line["_productType"] = prod.get("productTypeSelect", "service")

        lines.append(line)
    lines.sort(key=lambda x: x.get("sequence", 0))

    # Fetch tax breakdown (one entry per distinct tax rate)
    tax_breakdown = []
    for tl_ref in (inv.get("invoiceLineTaxList") or []):
        tl = client.fetch(
            "com.axelor.apps.account.db.InvoiceLineTax",
            tl_ref["id"],
            ["taxLine", "exTaxBase", "taxTotal", "inTaxTotal"],
        )
        # Resolve tax line for code and rate
        tl_line_id = (tl.get("taxLine") or {}).get("id")
        tax_code = ""
        tax_rate = Decimal("0")
        if tl_line_id:
            tl_line = client.fetch(
                "com.axelor.apps.account.db.TaxLine", tl_line_id,
                ["tax", "tax.code", "tax.name", "value"],
            )
            tax_code = (tl_line.get("tax") or {}).get("code", "")
            tax_rate = Decimal(str(tl_line.get("value", 0)))
        tax_breakdown.append({
            "tax_code": tax_code,
            "rate": tax_rate,
            "base": Decimal(str(tl.get("exTaxBase", 0))),
            "tax_amount": Decimal(str(tl.get("taxTotal", 0))),
            "total": Decimal(str(tl.get("inTaxTotal", 0))),
        })

    return {
        "invoice": inv,
        "partner": partner,
        "contact": contact,
        "company": company,
        "bank": bank,
        "lines": lines,
        "tax_breakdown": tax_breakdown,
    }


# --- Bulgarian number-to-words ---
# Only 1 and 2 inflect for gender; 3-9 are invariant. Gender is applied per
# scale group: милиард/милион are masculine, хиляда is feminine, and the final
# group takes the currency's own gender.
_UNITS = {
    "m": ["", "един", "два", "три", "четири", "пет", "шест", "седем", "осем", "девет"],
    "f": ["", "една", "две", "три", "четири", "пет", "шест", "седем", "осем", "девет"],
    "n": ["", "едно", "две", "три", "четири", "пет", "шест", "седем", "осем", "девет"],
}
_TEENS = ["десет", "единадесет", "дванадесет", "тринадесет", "четиринадесет",
          "петнадесет", "шестнадесет", "седемнадесет", "осемнадесет", "деветнадесет"]
_TENS = ["", "десет", "двадесет", "тридесет", "четиридесет", "петдесет",
         "шестдесет", "седемдесет", "осемдесет", "деветдесет"]
_HUNDREDS = ["", "сто", "двеста", "триста", "четиристотин", "петстотин",
             "шестстотин", "седемстотин", "осемстотин", "деветстотин"]


def _atoms(n, gender):
    """Atomic Bulgarian words for 0 <= n < 1000, in reading order."""
    out = []
    h, r = divmod(n, 100)
    if h:
        out.append(_HUNDREDS[h])
    if r >= 20:
        out.append(_TENS[r // 10])
        if r % 10:
            out.append(_UNITS[gender][r % 10])
    elif r >= 10:
        out.append(_TEENS[r - 10])
    elif r:
        out.append(_UNITS[gender][r])
    return out


def _join_atoms(atoms):
    """Join atoms with exactly one 'и' before the last."""
    if len(atoms) < 2:
        return "".join(atoms)
    return " ".join(atoms[:-1]) + " и " + atoms[-1]


# (divisor, gender of the count, singular scale word, plural scale word)
_SCALES = [
    (10 ** 9, "m", "милиард", "милиарда"),
    (10 ** 6, "m", "милион", "милиона"),
    (10 ** 3, "f", "хиляда", "хиляди"),
]


def _is_singular(n):
    """Bulgarian: a count ending in 1 but not 11 takes the singular noun."""
    return n % 10 == 1 and n % 100 != 11


def _int_to_words_bg(n, gender):
    """Bulgarian words for a non-negative integer below 10**12."""
    if n < 0:
        raise ValueError(f"cannot render a negative amount in words: {n}")
    if n >= 10 ** 12:
        raise ValueError(f"amount too large to render in words: {n}")
    if n == 0:
        return "нула"

    # Each entry is (rendered text, number of atoms in its numeral). The atom
    # count decides whether the final part needs a connecting 'и': a compound
    # part such as "седемдесет и осем хиляди" already carries one.
    parts = []
    remaining = n
    for divisor, scale_gender, one, many in _SCALES:
        count, remaining = divmod(remaining, divisor)
        if not count:
            continue
        if divisor == 10 ** 3 and count == 1:
            parts.append((one, 1))  # "хиляда", never "една хиляда"
        elif count == 1:
            parts.append((f"{_UNITS[scale_gender][1]} {one}", 1))  # "един милион"
        else:
            # милион/милиард follow the same singular rule as the currency noun
            # ("двадесет и един милион"); хиляда keeps the plural
            # ("двадесет и една хиляди").
            noun = one if (divisor != 10 ** 3 and _is_singular(count)) else many
            atoms = _atoms(count, scale_gender)
            parts.append((f"{_join_atoms(atoms)} {noun}", len(atoms)))

    if remaining:
        final = _atoms(remaining, gender)
        parts.append((_join_atoms(final), len(final)))

    # Exactly one 'и' before the last component, when that component is a
    # single atom — "три хиляди и едно", "един милион и хиляда".
    text, atom_count = parts[-1]
    if len(parts) > 1 and atom_count == 1:
        parts[-1] = ("и " + text, atom_count)

    return " ".join(text for text, _ in parts)


def amount_in_words_bg(amount, currency=None):
    """Render an amount as Bulgarian words in the given currency."""
    if currency is None:
        currency = resolve_currency({"invoice": {}}, load_rules())

    amt = Decimal(str(amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    # Credit notes can carry a negative total; render the magnitude with a
    # "минус" prefix rather than letting _int_to_words_bg raise.
    sign = "минус " if amt < 0 else ""
    amt = abs(amt)
    integer_part = int(amt)
    cents = int((amt - integer_part) * 100)

    words = sign + _int_to_words_bg(integer_part, currency["gender"])
    major = currency["major_one"] if _is_singular(integer_part) else currency["major_many"]
    minor = currency["minor_one"] if _is_singular(cents) else currency["minor_many"]

    tail = f"{cents:02d}" + (f" {minor}" if minor else "")
    return f"{words} {major} и {tail}"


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
    tax_breakdown = data.get("tax_breakdown", [])

    company_partner = company.get("_partner", {})
    company_addr = company.get("_address", {})
    partner_addr = partner.get("_address", {})

    stamp_b64 = load_stamp_b64()

    invoice_number = inv.get("invoiceId", "")
    invoice_date_raw = inv.get("invoiceDate", "")
    origin_date_raw = inv.get("originDate") or invoice_date_raw

    def format_date_bg(date_str):
        """Format YYYY-MM-DD to DD.MM.YYYY (Bulgarian standard)."""
        if not date_str:
            return ""
        parts = date_str.split("-")
        if len(parts) == 3:
            return f"{parts[2]}.{parts[1]}.{parts[0]}"
        return date_str

    invoice_date = format_date_bg(invoice_date_raw)
    origin_date = format_date_bg(origin_date_raw)

    # Detect tax zone from customer VAT
    cust_vat_raw = inv.get("partnerTaxNbr") or partner.get("taxNbr") or ""
    if rules is None:
        rules = load_rules()
    zone = detect_tax_zone(cust_vat_raw, rules)
    currency = resolve_currency(data, rules)
    is_eur = currency["code"] == DEFAULT_CURRENCY_CODE
    # The EU zone prints bare numbers for EUR. A foreign currency always shows
    # its symbol — an unlabelled foreign amount is the bug this fixes.
    show_symbol = zone.get("show_currency_symbol", True) or not is_eur
    currency_symbol = currency["symbol"] if show_symbol else ""

    # Customer info
    cust_name = partner.get("name") or partner.get("simpleFullName") or partner.get("fullName", "")
    cust_vat = inv.get("partnerTaxNbr") or partner.get("taxNbr") or ""
    cust_reg = partner.get("registrationCode") or ""
    cust_city = partner_addr.get("city", {}).get("fullName", "") if isinstance(partner_addr.get("city"), dict) else partner_addr.get("city", "")
    cust_address = inv.get("addressStr") or partner_addr.get("fullName", "")
    # Format customer contact as "FirstName LastName"
    if contact:
        first = contact.get("firstName") or ""
        last = contact.get("name") or ""
        cust_contact = f"{first} {last}".strip() or contact.get("simpleFullName") or contact.get("fullName", "")
    else:
        cust_contact = ""

    # Supplier info
    sup_name = company.get("name", "")
    sup_vat = company_partner.get("taxNbr") or ""
    sup_reg = company_partner.get("registrationCode") or ""
    sup_city = company_addr.get("city", {}).get("fullName", "") if isinstance(company_addr.get("city"), dict) else company_addr.get("city", "")
    sup_address = company_addr.get("fullName", "")
    sup_contact = company.get("_key_contact") or ""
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
    words = amount_in_words_bg(in_tax, currency)

    # Payment info
    payment_mode = inv.get("paymentMode", {})
    payment_mode_name = payment_mode.get("name", "") if isinstance(payment_mode, dict) else ""
    payment_cond = inv.get("paymentCondition", {})
    payment_cond_name = payment_cond.get("name", "") if isinstance(payment_cond, dict) else ""

    # Notes — use zone default if not specified
    # Determine deal description from product types on lines
    # If invoice has a note, use it; otherwise derive from line product types
    notes = inv.get("note", "")
    if not notes:
        product_types = set(l.get("_productType", "service") for l in lines)
        if product_types == {"service"}:
            notes = "Консултантска дейност / Consulting activity"
        elif product_types <= {"storable", "non-storable"}:
            notes = "Търговска дейност / Trading activity"
        else:
            notes = "Консултантска и търговска дейност / Consulting and trading activity"
    specific_notes = inv.get("specificNotes", "") or ""

    def fmt_amount(val):
        """Format an amount in the invoice currency.

        The symbol is suppressed only for EUR in the EU zone; a foreign
        currency always shows its symbol.
        """
        d = Decimal(str(val))
        if show_symbol:
            return f"{currency_symbol}{d:,.2f}"
        else:
            return f"{d:,.0f}" if d == d.to_integral_value() else f"{d:,.2f}"

    def fmt_eur(val):
        """Format an amount in the company's accounting currency."""
        eur = (rules.get("currencies") or {}).get(DEFAULT_CURRENCY_CODE) or {}
        return f"{eur.get('symbol', '€')}{Decimal(str(val)):,.2f}"

    # --- EUR equivalent (ЗДДС чл.114) — foreign-currency invoices only ---
    equiv_rows_html = ""
    co_ex = Decimal(str(inv.get("companyExTaxTotal") or 0))
    co_tax = Decimal(str(inv.get("companyTaxTotal") or 0))
    co_in = Decimal(str(inv.get("companyInTaxTotal") or 0))
    # Axelor's validate step zeroes the company amounts until they are re-patched
    # (see bg-coa/README.md), and it can leave them partially patched. A missing
    # equivalent is acceptable; a false €0.00 on a чл.114 row is not — so every
    # row is gated on its own amount, not on the block as a whole.
    if not is_eur and co_in:
        rows = []
        if tax != 0 and co_ex and co_tax:
            rows.append(("Данъчна основа / Net equivalent in EUR:", fmt_eur(co_ex)))
            rows.append(("ДДС / VAT equivalent in EUR:", fmt_eur(co_tax)))
        rows.append(("Равностойност / Equivalent in EUR:", fmt_eur(co_in)))

        # Axelor stores no rate on the invoice; derive it from the two totals.
        # Both sides must be non-zero, or the quotient is meaningless.
        rate = None
        for company_amt, invoice_amt in ((co_ex, ex_tax), (co_in, in_tax)):
            if company_amt and invoice_amt:
                rate = (company_amt / invoice_amt).quantize(
                    Decimal("0.000001"), rounding=ROUND_HALF_UP
                )
                break
        if rate is not None:
            # Strip trailing zeros without Decimal.normalize(), which renders
            # round rates in scientific notation (100 -> 1E+2).
            rate_str = f"{rate:f}".rstrip("0").rstrip(".")
            rows.append((
                "Валутен курс / Exchange rate:",
                f"1 {currency['code']} = {rate_str} {DEFAULT_CURRENCY_CODE}",
            ))

        equiv_rows_html = "".join(
            f'    <tr>\n        <td class="label-col">{label}</td>\n'
            f'        <td class="amount-col">{value}</td>\n    </tr>\n'
            for label, value in rows
        )

    # Tax display
    place_of_deal = zone.get("place_of_deal", "СОФИЯ / SOFIA\nБългария / Bulgaria").replace("\n", "<br>")

    # All values come directly from Axelor — no recalculation
    # Tax breakdown from invoiceLineTaxList provides per-rate amounts
    tax_legal_basis = rules.get("tax_legal_basis", {})
    reverse_charge_text = ""
    tax_rows_html = ""

    if tax_breakdown:
        for tb in tax_breakdown:
            rate = Decimal(str(tb["rate"]))
            tax_amt = Decimal(str(tb["tax_amount"]))
            code = tb["tax_code"]

            # Pick up legal basis from the first matching tax code
            if not reverse_charge_text and code in tax_legal_basis and tax_legal_basis[code]:
                reverse_charge_text = tax_legal_basis[code]

            # Format the VAT line based on rate and zone
            if rate == 0:
                vat_display = zone.get("vat_display", "zero")
                if vat_display == "dash":
                    display_val = "--"
                elif vat_display == "zero":
                    display_val = "0"
                else:
                    display_val = fmt_amount(tax_amt)
                rate_str = "0%" if vat_display == "zero" else ""
            else:
                rate_str = f"{int(rate)}%"
                display_val = fmt_amount(tax_amt)

            label = f"ДДС / VAT {rate_str}:".strip().rstrip(":") + ":"
            tax_rows_html += f"""    <tr>
        <td class="label-col">{label}</td>
        <td class="amount-col">{display_val}</td>
    </tr>\n"""
    else:
        # Fallback: single tax row from invoice totals
        vat_display = zone.get("vat_display", "amount")
        if tax == 0:
            if vat_display == "dash":
                display_val = "--"
            elif vat_display == "zero":
                display_val = "0"
            else:
                display_val = fmt_amount(tax)
            rate_str = "0%" if vat_display == "zero" else ""
        else:
            rate_pct = int(tax / ex_tax * 100) if ex_tax else 0
            rate_str = f"{rate_pct}%"
            display_val = fmt_amount(tax)

        label = f"ДДС / VAT {rate_str}:".strip().rstrip(":") + ":"
        tax_rows_html = f"""    <tr>
        <td class="label-col">{label}</td>
        <td class="amount-col">{display_val}</td>
    </tr>\n"""

        # Fallback legal basis from line tax codes
        for line in lines:
            for tc in line.get("_taxCodes", []):
                if tc in tax_legal_basis and tax_legal_basis[tc]:
                    reverse_charge_text = tax_legal_basis[tc]
                    break
            if reverse_charge_text:
                break

    # Build line items HTML
    lines_html = ""
    for i, line in enumerate(lines, 1):
        name = line.get("productName") or line.get("name") or ""
        desc = (line.get("description") or "").strip()
        qty = Decimal(str(line.get("qty", 0)))
        price = Decimal(str(line.get("price", 0)))
        total = Decimal(str(line.get("exTaxTotal", 0)))
        name_cell = name
        if desc:
            name_cell += f'<br><span class="line-desc">{desc}</span>'
        lines_html += f"""
        <tr>
            <td class="center">{i}</td>
            <td>{name_cell}</td>
            <td class="center">{int(qty) if qty == qty.to_integral_value() else qty}</td>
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
.line-desc {{
    font-size: 7.5pt;
    color: #777;
}}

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
        <td class="label-col">Данъчна основа / Net Amount in {currency['label_en']}:</td>
        <td class="amount-col">{fmt_amount(ex_tax)}</td>
    </tr>
{tax_rows_html}    <tr>
        <td class="label-col">Сума за плащане / Total Amount in {currency['label_en']}:</td>
        <td class="amount-col">{fmt_amount(in_tax)}</td>
    </tr>
{equiv_rows_html}</table>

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
        <td style="text-align:right">Съставил:&nbsp;&nbsp;<b>{sup_contact if sup_contact else ''}</b></td>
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
            {"sequence": 1, "productName": "Direct Guest Consulting Services (Jan'26)Res", "qty": 433, "price": "7.00", "exTaxTotal": "3031.00", "_taxCodes": ["BG_SALES_EXPORT"], "_taxRates": [0], "_productType": "service"},
            {"sequence": 2, "productName": "Direct Guest Consulting Services (Jan'26) Tel", "qty": 1019, "price": "1.69", "exTaxTotal": "1722.11", "_taxCodes": ["BG_SALES_EXPORT"], "_taxRates": [0], "_productType": "service"},
        ],
        "tax_breakdown": [{"tax_code": "BG_SALES_EXPORT", "rate": "0", "base": "4753.11", "tax_amount": "0", "total": "4753.11"}],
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
            {"sequence": 1, "productName": "Consulting services \u2013 Mar 2026", "qty": 1, "price": "15141", "exTaxTotal": "15141", "_taxCodes": ["BG_SALES_EU"], "_taxRates": [0], "_productType": "service"},
            {"sequence": 2, "productName": "Fleur de Ville Package \u2013 Feb 2026", "qty": 1, "price": "2400", "exTaxTotal": "2400", "_taxCodes": ["BG_SALES_EU"], "_taxRates": [0], "_productType": "service"},
            {"sequence": 3, "productName": "Additional coverage \u2013 Feb 2026", "qty": 1, "price": "180", "exTaxTotal": "180", "_taxCodes": ["BG_SALES_EU"], "_taxRates": [0], "_productType": "service"},
        ],
        "tax_breakdown": [{"tax_code": "BG_SALES_EU", "rate": "0", "base": "17721", "tax_amount": "0", "total": "17721"}],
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
            {"sequence": 1, "productName": "Direct Guest Services SCL (Feb'26) Res", "description": "SCL - February 2026", "qty": 89, "price": "7.90", "exTaxTotal": "703.10", "_taxCodes": ["BG_SALES_EXPORT"], "_taxRates": [0], "_productType": "service"},
            {"sequence": 2, "productName": "Direct Guest Services SCL (Feb'26) Tel", "description": "SCL - February 2026", "qty": 1172, "price": "1.69", "exTaxTotal": "1980.68", "_taxCodes": ["BG_SALES_EXPORT"], "_taxRates": [0], "_productType": "service"},
            {"sequence": 3, "productName": "Direct Guest Services OHS (Feb'26) Res", "description": "OHS - February 2026", "qty": 80, "price": "7.90", "exTaxTotal": "632.00", "_taxCodes": ["BG_SALES_EXPORT"], "_taxRates": [0], "_productType": "service"},
            {"sequence": 4, "productName": "Direct Guest Services OHS (Feb'26) Tel", "description": "OHS - February 2026", "qty": 521, "price": "1.69", "exTaxTotal": "880.49", "_taxCodes": ["BG_SALES_EXPORT"], "_taxRates": [0], "_productType": "service"},
        ],
        "tax_breakdown": [{"tax_code": "BG_SALES_EXPORT", "rate": "0", "base": "4196.27", "tax_amount": "0", "total": "4196.27"}],
    },
    "gbp": {
        "invoice": {
            "invoiceId": "0000000406",
            "invoiceDate": "05.08.2026",
            "originDate": "05.08.2026",
            "currency": {"code": "GBP", "name": "Pound Sterling"},
            "exTaxTotal": "40833.33",
            "taxTotal": "0",
            "inTaxTotal": "40833.33",
            "companyExTaxTotal": "47636.16",
            "companyTaxTotal": "0",
            "companyInTaxTotal": "47636.16",
            "partnerTaxNbr": "GB446123021",
            "addressStr": "C/O Brennan Herriott & Co, 1 Blatchington Road",
            "note": "",
            "paymentMode": {"name": "По банков път // Bank Transfer"},
            "paymentCondition": {"name": "Незабавно плащане // Payment Upon Receipt"},
        },
        "partner": {
            "fullName": "DAVIS ANISTON STALLARD LTD",
            "name": "DAVIS ANISTON STALLARD LTD",
            "taxNbr": "GB446123021",
            "registrationCode": "",
            "_address": {"fullName": "1 Blatchington Road", "city": "Hove BN3 3YP"},
        },
        "contact": {},
        "company": {
            "name": "Бихайв Хоспиталити ООД // Beehive Hospitality LTD",
            "_partner": {
                "fullName": "Beehive Hospitality LTD",
                "name": "Beehive Hospitality LTD",
                "taxNbr": "BG202984336",
                "registrationCode": "202984336",
                "fixedPhone": "+359 2 439 1563",
            },
            "_address": {"fullName": "3A Zhivopisna Str", "city": "Sofia - Bulgaria"},
            "_key_contact": "Vladimir Martinov",
        },
        "bank": {
            "iban": "BG91PRCB92301447324310",
            "_bank": {"fullName": "Pro-credit Bank Bulgaria", "code": "PRCBBGSF"},
        },
        "lines": [
            {"sequence": 1, "productName": "Consulting Operational Service", "qty": 1,
             "price": "40833.33", "exTaxTotal": "40833.33",
             "_taxCodes": ["BG_SALES_EXPORT"], "_taxRates": [0], "_productType": "service"},
        ],
        "tax_breakdown": [{"tax_code": "BG_SALES_EXPORT", "rate": "0",
                           "base": "40833.33", "tax_amount": "0", "total": "40833.33"}],
    },
    "bg": {
        "invoice": {
            "invoiceId": "0000000390",
            "invoiceDate": "15.03.2026",
            "originDate": "15.03.2026",
            "exTaxTotal": "5000.00",
            "taxTotal": "1000.00",
            "inTaxTotal": "6000.00",
            "partnerTaxNbr": "BG123456789",
            "addressStr": "бул. Витоша 100",
            "note": "Консултатска дейност",
            "paymentMode": {"name": "По сметка"},
            "paymentCondition": {"name": "30 дни"},
        },
        "partner": {
            "fullName": "Тест Клиент ЕООД",
            "name": "Тест Клиент ЕООД",
            "taxNbr": "BG123456789",
            "registrationCode": "123456789",
            "_address": {"fullName": "бул. Витоша 100", "city": "София"},
        },
        "contact": {"fullName": "Иван Иванов", "name": "Иванов", "firstName": "Иван"},
        "company": {
            "name": "Бихайв Хоспиталити ООД // Beehive Hospitality LTD",
            "_partner": {
                "fullName": "Beehive Hospitality LTD",
                "name": "Beehive Hospitality LTD",
                "taxNbr": "BG202984336",
                "registrationCode": "202984336",
                "fixedPhone": "+359 2 439 1563",
            },
            "_address": {"fullName": "3A Zhivopisna Str", "city": "Sofia - Bulgaria"},
            "_key_contact": "Vladimir Martinov",
        },
        "bank": {
            "iban": "BG91PRCB92301447324310",
            "_bank": {"fullName": "Pro-credit Bank Bulgaria", "code": "PRCBBGSF"},
        },
        "lines": [
            {"sequence": 1, "productName": "Consulting services \u2013 Mar 2026", "qty": 1, "price": "3000.00", "exTaxTotal": "3000.00", "_taxCodes": ["BG_SALES_20P"], "_taxRates": [20], "_productType": "service"},
            {"sequence": 2, "productName": "Software development \u2013 Mar 2026", "qty": 1, "price": "2000.00", "exTaxTotal": "2000.00", "_taxCodes": ["BG_SALES_20P"], "_taxRates": [20], "_productType": "service"},
        ],
        "tax_breakdown": [{"tax_code": "BG_SALES_20P", "rate": "20", "base": "5000.00", "tax_amount": "1000.00", "total": "6000.00"}],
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
                        help="Test variant: uk (non-EU), eu (EU), gb (non-EU with GB prefix), bg (domestic 20%%)")
    parser.add_argument("--all-tests", action="store_true", help="Generate all test variants")
    parser.add_argument("--server", "-s", default="local", choices=["local", "production"],
                        help="Target server: local (localhost:8080) or production (192.168.1.28)")
    parser.add_argument("--output", "-o", help="Output PDF path")
    args = parser.parse_args()

    # Load env for target server
    load_env_file(args.server)
    cfg = get_config()
    os.makedirs(cfg["output_dir"], exist_ok=True)
    rules = load_rules()

    if args.all_tests:
        for variant in TEST_INVOICES:
            data = generate_test_invoice(variant)
            inv_num = data["invoice"]["invoiceId"]
            output_path = os.path.join(cfg["output_dir"], f"TEST_{variant.upper()}_{inv_num}.pdf")
            html = render_invoice_html(data, rules)
            HTML(string=html).write_pdf(output_path)
            zone = detect_tax_zone(data["invoice"].get("partnerTaxNbr") or "", rules)
            print(f"  [{zone['id']:>6s}] {output_path}")
        return

    if args.test:
        data = generate_test_invoice(args.variant)
        inv_num = data["invoice"]["invoiceId"]
        output_path = args.output or os.path.join(cfg["output_dir"], f"TEST_{args.variant.upper()}_{inv_num}.pdf")
    elif args.invoice_id:
        print(f"Connecting to {cfg['url']}...")
        client = AxelorClient(cfg["url"], cfg["user"], cfg["password"])
        data = fetch_invoice_data(client, args.invoice_id)
        inv_num = data["invoice"].get("invoiceId", str(args.invoice_id))
        partner_name = data["partner"].get("name", "Unknown")
        output_path = args.output or os.path.join(
            cfg["output_dir"], f"INVOICE_{inv_num}_{partner_name}.pdf"
        )
    else:
        parser.error("Provide --invoice-id, --test, or --all-tests")

    html = render_invoice_html(data, rules)
    HTML(string=html).write_pdf(output_path)
    zone = detect_tax_zone(data["invoice"].get("partnerTaxNbr") or "", rules)
    print(f"Invoice generated [{zone['id']}]: {output_path}")


if __name__ == "__main__":
    main()
