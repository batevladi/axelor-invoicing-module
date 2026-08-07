import copy

import pytest

import generate_invoice as g

RULES = g.load_rules()


def _gbp_data():
    data = copy.deepcopy(g.TEST_INVOICES["gb"])
    data["invoice"]["currency"] = {"code": "GBP", "name": "Pound Sterling"}
    data["invoice"]["exTaxTotal"] = "40833.33"
    data["invoice"]["taxTotal"] = "0"
    data["invoice"]["inTaxTotal"] = "40833.33"
    data["invoice"]["companyExTaxTotal"] = "47636.16"
    data["invoice"]["companyTaxTotal"] = "0"
    data["invoice"]["companyInTaxTotal"] = "47636.16"
    return data


def test_gbp_invoice_uses_the_pound_symbol():
    html = g.render_invoice_html(_gbp_data(), RULES)
    assert "£40,833.33" in html
    assert "€40,833.33" not in html


def test_gbp_invoice_labels_name_the_currency():
    html = g.render_invoice_html(_gbp_data(), RULES)
    assert "Net Amount in GBP:" in html
    assert "Total Amount in GBP:" in html
    assert "in Euro:" not in html


def test_gbp_invoice_words_are_in_pounds():
    html = g.render_invoice_html(_gbp_data(), RULES)
    assert "паунда и 33 пенса" in html
    assert "Евро" not in html


def test_gbp_invoice_shows_the_eur_equivalent_and_rate():
    html = g.render_invoice_html(_gbp_data(), RULES)
    assert "Equivalent in EUR" in html
    assert "€47,636.16" in html
    assert "1 GBP = 1.1666 EUR" in html


def test_zero_rated_foreign_invoice_omits_base_and_vat_equivalents():
    html = g.render_invoice_html(_gbp_data(), RULES)
    assert "Net equivalent in EUR" not in html
    assert "VAT equivalent in EUR" not in html


def test_vat_bearing_foreign_invoice_shows_base_and_vat_equivalents():
    data = _gbp_data()
    data["invoice"].update({
        "exTaxTotal": "1000.00", "taxTotal": "200.00", "inTaxTotal": "1200.00",
        "companyExTaxTotal": "1166.60", "companyTaxTotal": "233.32",
        "companyInTaxTotal": "1399.92",
    })
    html = g.render_invoice_html(data, RULES)
    assert "Net equivalent in EUR" in html
    assert "VAT equivalent in EUR" in html
    assert "€233.32" in html


def test_rate_row_is_omitted_when_totals_are_zero():
    data = _gbp_data()
    data["invoice"].update({
        "exTaxTotal": "0", "taxTotal": "0", "inTaxTotal": "0",
        "companyExTaxTotal": "0", "companyTaxTotal": "0", "companyInTaxTotal": "0",
    })
    html = g.render_invoice_html(data, RULES)
    assert "Exchange rate" not in html


@pytest.mark.parametrize("mutate", [
    lambda inv: inv.update({"companyExTaxTotal": None, "companyTaxTotal": None,
                            "companyInTaxTotal": None}),
    lambda inv: [inv.pop(k) for k in ("companyExTaxTotal", "companyTaxTotal",
                                      "companyInTaxTotal")],
    lambda inv: inv.update({"companyExTaxTotal": "0", "companyTaxTotal": "0",
                            "companyInTaxTotal": "0"}),
], ids=["none", "absent", "zero"])
def test_no_false_zero_equivalent_when_company_totals_are_unset(mutate):
    # Axelor's validate step zeroes these; a wrong чл.114 row is worse than none.
    data = _gbp_data()
    mutate(data["invoice"])
    html = g.render_invoice_html(data, RULES)
    assert "Equivalent in EUR" not in html
    assert "Exchange rate" not in html
    assert "€0.00" not in html


def test_partially_patched_company_totals_still_derive_the_rate():
    data = _gbp_data()
    data["invoice"]["companyExTaxTotal"] = None
    html = g.render_invoice_html(data, RULES)
    assert "€47,636.16" in html
    assert "1 GBP = 1.1666 EUR" in html


def test_round_rate_is_not_rendered_in_scientific_notation():
    data = _gbp_data()
    data["invoice"]["companyExTaxTotal"] = "4083333.00"
    data["invoice"]["companyInTaxTotal"] = "4083333.00"
    html = g.render_invoice_html(data, RULES)
    assert "1 GBP = 100 EUR" in html
    assert "E+" not in html


def test_eur_invoices_keep_the_euro_wording_and_show_no_equivalent():
    for variant in ("uk", "eu", "gb", "bg"):
        html = g.render_invoice_html(g.generate_test_invoice(variant), RULES)
        assert "Net Amount in Euro:" in html, variant
        assert "Equivalent in EUR" not in html, variant
        assert "Exchange rate" not in html, variant


def test_eu_zone_still_suppresses_the_symbol_for_eur():
    html = g.render_invoice_html(g.generate_test_invoice("eu"), RULES)
    assert "€" not in html


def test_eu_zone_does_not_suppress_a_foreign_symbol():
    data = copy.deepcopy(g.TEST_INVOICES["eu"])
    data["invoice"]["currency"] = {"code": "GBP"}
    html = g.render_invoice_html(data, RULES)
    assert "£" in html


def test_gbp_fixture_renders_end_to_end():
    html = g.render_invoice_html(g.generate_test_invoice("gbp"), RULES)
    assert "£40,833.33" in html
    assert "Total Amount in GBP:" in html
    assert "четиридесет хиляди осемстотин тридесет и три паунда и 33 пенса" in html
    assert "€47,636.16" in html
    assert "1 GBP = 1.1666 EUR" in html


@pytest.mark.parametrize("field", ["companyInTaxTotal", "companyExTaxTotal"])
@pytest.mark.parametrize("empty", [None, "0"])
def test_partial_patch_never_prints_a_false_zero_equivalent(field, empty):
    # Only one company total patched: show nothing rather than a wrong чл.114 row.
    data = _gbp_data()
    data["invoice"][field] = empty
    html = g.render_invoice_html(data, RULES)
    assert "€0.00" not in html


def test_vat_equivalent_row_is_skipped_when_its_own_amount_is_unset():
    data = _gbp_data()
    data["invoice"].update({
        "exTaxTotal": "1000.00", "taxTotal": "200.00", "inTaxTotal": "1200.00",
        "companyExTaxTotal": "1166.60", "companyTaxTotal": None,
        "companyInTaxTotal": "1399.92",
    })
    html = g.render_invoice_html(data, RULES)
    assert "€0.00" not in html
    assert "VAT equivalent in EUR" not in html
    # The total equivalent is still available and must still render.
    assert "€1,399.92" in html
