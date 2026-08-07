"""Currency resolution and the ЗДДС чл.114 EUR-equivalent policy.

Pure: takes plain dicts, returns plain data. Knows nothing about HTML or
WeasyPrint, so the legal rules here are testable without rendering a document.
"""

from decimal import Decimal, ROUND_HALF_UP

from rules import load_rules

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


def default_currency():
    """The EUR fallback used when an invoice carries no currency."""
    return resolve_currency({}, load_rules())


def derive_rate(company_amount, invoice_amount):
    """Exchange rate as a display string, or None when it cannot be derived.

    Axelor stores no rate on the Invoice record, so it is derived from a
    company/invoice total pair. Both sides must be non-zero or the quotient is
    meaningless. Trailing zeros are stripped without Decimal.normalize(), which
    renders round rates in scientific notation (100 -> 1E+2).
    """
    if not company_amount or not invoice_amount:
        return None
    rate = (company_amount / invoice_amount).quantize(
        Decimal("0.000001"), rounding=ROUND_HALF_UP
    )
    return f"{rate:f}".rstrip("0").rstrip(".")


def eur_equivalent_rows(inv, currency, ex_tax, tax, in_tax):
    """(label, value) rows for the чл.114 EUR-equivalent block.

    Empty for EUR invoices, which need no equivalent at all. Values are Decimal
    for money rows and str for the rate row.

    Axelor's validate step zeroes the company amounts until they are re-patched
    (see bg-coa/README.md) and can leave them partially patched, so every row is
    gated on its own amount. A missing чл.114 row is acceptable; a false 0.00 is
    not.
    """
    if currency["code"] == DEFAULT_CURRENCY_CODE:
        return []

    co_ex = Decimal(str(inv.get("companyExTaxTotal") or 0))
    co_tax = Decimal(str(inv.get("companyTaxTotal") or 0))
    co_in = Decimal(str(inv.get("companyInTaxTotal") or 0))
    if not co_in:
        return []

    rows = []
    if tax != 0 and co_ex and co_tax:
        rows.append(("Данъчна основа / Net equivalent in EUR:", co_ex))
        rows.append(("ДДС / VAT equivalent in EUR:", co_tax))
    rows.append(("Равностойност / Equivalent in EUR:", co_in))

    rate = derive_rate(co_ex, ex_tax) or derive_rate(co_in, in_tax)
    if rate:
        rows.append((
            "Валутен курс / Exchange rate:",
            f"1 {currency['code']} = {rate} {DEFAULT_CURRENCY_CODE}",
        ))
    return rows
