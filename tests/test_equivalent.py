from decimal import Decimal

import pytest

import currency as c
from rules import load_rules

RULES = load_rules()
GBP = c.resolve_currency({"invoice": {"currency": {"code": "GBP"}}}, RULES)


def D(v):
    return Decimal(str(v))


@pytest.mark.parametrize("co,inv,expected", [
    ("47636.16", "40833.33", "1.1666"),
    ("4083333.00", "40833.33", "100"),
    ("100.00", "40.00", "2.5"),
    ("0", "40833.33", None),
    ("47636.16", "0", None),
])
def test_derive_rate(co, inv, expected):
    assert c.derive_rate(D(co), D(inv)) == expected


def test_zero_rated_shows_total_and_rate_only():
    rows = c.eur_equivalent_rows(
        {"companyExTaxTotal": "47636.16", "companyTaxTotal": "0",
         "companyInTaxTotal": "47636.16"},
        GBP, ex_tax=D("40833.33"), tax=D(0), in_tax=D("40833.33"),
    )
    assert [label for label, _ in rows] == [
        "Равностойност / Equivalent in EUR:",
        "Валутен курс / Exchange rate:",
    ]
    assert rows[0][1] == D("47636.16")
    assert rows[1][1] == "1 GBP = 1.1666 EUR"


def test_vat_bearing_adds_base_and_vat_rows():
    rows = c.eur_equivalent_rows(
        {"companyExTaxTotal": "1166.60", "companyTaxTotal": "233.32",
         "companyInTaxTotal": "1399.92"},
        GBP, ex_tax=D("1000"), tax=D("200"), in_tax=D("1200"),
    )
    assert [label for label, _ in rows][:2] == [
        "Данъчна основа / Net equivalent in EUR:",
        "ДДС / VAT equivalent in EUR:",
    ]


@pytest.mark.parametrize("inv", [
    {},
    {"companyExTaxTotal": "47636.16", "companyTaxTotal": None, "companyInTaxTotal": None},
    {"companyExTaxTotal": "0", "companyTaxTotal": "0", "companyInTaxTotal": "0"},
])
def test_no_rows_without_a_total_equivalent(inv):
    assert c.eur_equivalent_rows(inv, GBP, D("40833.33"), D(0), D("40833.33")) == []


def test_vat_rows_skipped_when_their_own_amounts_are_unset():
    rows = c.eur_equivalent_rows(
        {"companyExTaxTotal": "1166.60", "companyTaxTotal": None,
         "companyInTaxTotal": "1399.92"},
        GBP, ex_tax=D("1000"), tax=D("200"), in_tax=D("1200"),
    )
    assert not any("equivalent in EUR" in label for label, _ in rows)
    assert rows[0][1] == D("1399.92")
